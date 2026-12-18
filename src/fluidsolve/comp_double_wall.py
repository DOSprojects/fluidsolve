'''
Hydraulic components for the outer (annular) flow of double wall pipes.

The flow runs in the annulus between an inner pipe (outer diameter ``Di_out``)
and an outer pipe (inner diameter ``Do_in``). Geometry related coefficients
(bend radius, miter bends) are taken from the outer pipe, as if the inner pipe
is an unusable part inside it. Velocity and friction use the annulus:

* flow area ``Aflow = pi/4 (Do_in**2 - Di_out**2)``,
* hydraulic diameter ``Dh = Do_in - Di_out``,
* friction by the Jones equivalent-diameter method: the Reynolds number is
  divided by ``phi(kappa)`` (``kappa = Di_out/Do_in``) before the friction
  factor lookup, which is exact for laminar flow.

Classes:

* ``Comp_DWAppendage``: base with annulus geometry and loss-coefficient head,
* ``Comp_DWTube``: straight annulus section,
* ``Comp_DWBend``: rounded bend,
* ``Comp_DWBendLong``: mitered bend,
* ``Comp_DWOutlet``: hole in the outer wall, annulus to bypass hose,
* ``Comp_DWHose``: bypass hose between two double wall sections,
* ``Comp_DWInlet``: hose entering the annulus of the next section.

The last three bridge a single wall bend: jacket flow leaves through a hole,
runs through a small hose and re-enters. They are circular parts (hole and
hose diameter), not annulus parts.
'''
# =============================================================================
# PYLINT DIRECTIVES
# =============================================================================
# pyright: reportAttributeAccessIssue=false
# pylint: disable=no-member

# =============================================================================
# IMPORTS
# =============================================================================
from typing import Any
import math
import numpy as np
import fluids.units as fu
# module own
import fluidsolve.aux_tools as flsa
import fluidsolve.util      as flsu
import fluidsolve.medium    as flsme
import fluidsolve.comp_resist as flsr
# units
u        = flsme.unitRegistry
Quantity = flsme.Quantity  # type: ignore[misc]

# =============================================================================
# BASE FOR DOUBLE WALL COMPONENTS
# =============================================================================
class Comp_DWAppendage(flsr.Comp_Appendage):  # pylint: disable=invalid-name
  ''' Base for components with flow in the annulus of a double wall pipe.

  The inherited loss-coefficient head uses ``D``, which here is the
  equivalent-area diameter ``De`` so the velocity equals ``Q / A``.

  Args:
    Di_out (int | float | Quantity): Outer diameter of the inner pipe (default in mm).
    Do_in (int | float | Quantity): Inner diameter of the outer pipe (default in mm).
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _part   : str = 'DWAppendage'
  _prefix : str = 'DW'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: Any) -> Any:
    args_in = flsa.GetArgs(kwargs)
    self._Di_out = args_in.getArg(
      'Di_out',
      [flsa.vFun.istype(int, float, Quantity),
       flsa.vFun.tounits(u.mm)]
    )
    self._Do_in = args_in.getArg(
      'Do_in',
      [flsa.vFun.istype(int, float, Quantity),
       flsa.vFun.tounits(u.mm)]
    )
    self._checkDiameters()
    super().__init__(**args_in.restArgs())

  def _checkDiameters(self) -> None:
    ''' Validate the diameters.

    Raises:
      ValueError: If not 0 < Di_out < Do_in.
    '''
    if not 0 < self._Di_out.magnitude < self._Do_in.magnitude:
      raise ValueError(f'Need 0 < Di_out < Do_in, got Di_out={self._Di_out}, Do_in={self._Do_in}')

  # --------------------------------------------------------------------------
  # PROPERTIES
  @property
  def Di_out(self) -> Quantity:
    ''' Outer diameter of the inner pipe. '''
    return self._Di_out

  @Di_out.setter
  def Di_out(self, value: int | float | Quantity) -> None:
    old = self._Di_out
    self._Di_out = flsa.toUnits(value, u.mm)
    try:
      self._checkDiameters()
    except ValueError:
      self._Di_out = old
      raise

  @property
  def Do_in(self) -> Quantity:
    ''' Inner diameter of the outer pipe. '''
    return self._Do_in

  @Do_in.setter
  def Do_in(self, value: int | float | Quantity) -> None:
    old = self._Do_in
    self._Do_in = flsa.toUnits(value, u.mm)
    try:
      self._checkDiameters()
    except ValueError:
      self._Do_in = old
      raise

  @property
  def De(self) -> Quantity:
    ''' Diameter of the circle with the same area as the annulus. '''
    return (self._Do_in**2 - self._Di_out**2) ** 0.5

  @property
  def _D(self) -> Quantity:  # pylint: disable=invalid-name
    ''' Diameter used by the inherited ``Comp_Appendage`` head calculation. '''
    return self.De

  @property
  def Dh(self) -> Quantity:
    ''' Hydraulic diameter of the annulus. '''
    return (self._Do_in - self._Di_out).to(u.mm)

  @property
  def kappa(self) -> float:
    ''' Diameter ratio Di_out / Do_in. '''
    return float((self._Di_out / self._Do_in).to_base_units().magnitude)

  @property
  def phi(self) -> float:
    ''' Laminar friction correction of the annulus (f*Re = 64*phi). '''
    k = self.kappa
    return (1 - k)**2 / (1 + k**2 + (1 - k**2) / math.log(k))

  # --------------------------------------------------------------------------
  # REPRESENTATION
  def toString(self, detail: int=0) -> str:
    ''' Text representation including the annulus diameters.

    Args:
      detail (int, optional): Level of detail.

    Returns:
      str: Description.
    '''
    txt = super().toString(detail).rstrip('\n')
    txt += f', Di_out: {self._Di_out:.2f~P}, Do_in: {self._Do_in:.2f~P}, Dh: {self.Dh:.2f~P}\n'
    return txt

# =============================================================================
# STRAIGHT TUBE
# =============================================================================
class Comp_DWTube(Comp_DWAppendage):  # pylint: disable=invalid-name
  ''' Straight annulus section with friction and static head.

  Args:
    L (int | float | Quantity): Length (default in m).
    Hs_pos (int | float | Quantity, optional): Positive static head (default in m).
    Hs_neg (int | float | Quantity, optional): Negative static head (default in m).
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _part   : str = 'DWTube'
  _prefix : str = 'DWTu'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: Any) -> Any:
    args_in = flsa.GetArgs(kwargs)
    self._L = args_in.getArg(
      'L',
      [flsa.vFun.istype(int, float, Quantity),
       flsa.vFun.tounits(u.m)]
    )
    Hs_pos = args_in.getArg(
      'Hs_pos',
      [flsa.vFun.default(0.0*u.m),
       flsa.vFun.istype(int, float, Quantity),
       flsa.vFun.tounits(u.m)]
    )
    Hs_neg = args_in.getArg(
      'Hs_neg',
      [flsa.vFun.default(0.0*u.m),
       flsa.vFun.istype(int, float, Quantity),
       flsa.vFun.tounits(u.m)]
    )
    self._Hs = Hs_pos - Hs_neg
    super().__init__(**args_in.restArgs())

  # --------------------------------------------------------------------------
  # PROPERTIES
  @property
  def L(self) -> Quantity:
    ''' Length. '''
    return self._L

  @L.setter
  def L(self, value: int | float | Quantity) -> None:
    self._L = flsa.toUnits(value, u.m)

  @property
  def Hs(self) -> Quantity:
    ''' Static head. '''
    return self._Hs

  @Hs.setter
  def Hs(self, value: int | float | Quantity) -> None:
    self._Hs = flsa.toUnits(value, u.m)

  # --------------------------------------------------------------------------
  # PHYSICS
  def calcK(self, Q: Quantity, sense: int=1, pin: int=1, pout:int=2) -> float:  # pylint: disable=unused-argument
    ''' Friction coefficient ``fd * L / Dh`` of the annulus (0 at zero flow).

    Args:
      Q (Quantity): Flow rate.
      sense (int): Flow direction indicator.
      pin (int, optional): Inlet port index.
      pout (int, optional): Outlet port index.

    Returns:
      float: Head loss coefficient based on the annulus velocity.
    '''
    if self.hasNoFlow(Q):
      self._K = 0.0
      return self._K
    self._K = (self.calcFd(Q) * self._L / self.Dh).to_base_units()
    return self._K

  def calcH(self, Q: Quantity, sense: int=1, pin: int=1, pout:int=2) -> Quantity:
    ''' Friction head loss plus static head.

    Args:
      Q (Quantity): Flow rate.
      sense (int, optional): Flow direction indicator.
      pin (int, optional): Inlet port index.
      pout (int, optional): Outlet port index.

    Returns:
      Quantity: Head loss in equivalent meters of fluid.
    '''
    Qabs = abs(flsa.toUnits(Q, u.m**3/u.h))
    lsense = sense if pin < pout else -sense
    Hdyn = flsu.KtoH(self.calcK(Qabs, 1), self.calcV(Qabs))
    return (Hdyn - self._Hs * lsense) * self._sign

  def toString(self, detail: int=0) -> str:
    ''' Text representation including length and static head.

    Args:
      detail (int, optional): Level of detail.

    Returns:
      str: Description.
    '''
    txt = super().toString(detail).rstrip('\n')
    txt += f', L: {self._L:.2f~P}, Hs: {self._Hs:.2f~P}\n'
    return txt

# =============================================================================
# BENDS
# =============================================================================
class Comp_DWBend(Comp_DWAppendage):  # pylint: disable=invalid-name
  ''' Rounded bend; radius and Di taken from the outer pipe.

  Args:
    n (int, optional): Number of bends.
    A (int | float | Quantity, optional): Bend angle (degrees).
    R (int | float, optional): Bend radius in outer pipe diameters.
  '''
  _part   : str = 'DWBend'
  _prefix : str = 'DWB'

  def __init__(self, **kwargs: Any) -> Any:
    args_in = flsa.GetArgs(kwargs)
    self._n: int = args_in.getArg(
      'n',
      [flsa.vFun.default(1),
       flsa.vFun.istype(int, float),
       flsa.vFun.totype(int)]
    )
    self._A: Quantity = args_in.getArg(
      'A',
      [flsa.vFun.default(90.0 * u.degrees),
       flsa.vFun.istype(int, float, Quantity),
       flsa.vFun.tounits(u.degrees)]
    )
    self._R: float = args_in.getArg(
      'R',
      [flsa.vFun.default(1.5),
       flsa.vFun.istype(int, float),
       flsa.vFun.totype(float)]
    )
    super().__init__(**args_in.restArgs())

  @property
  def n(self) -> int:
    ''' Number of bends with these properties. '''
    return self._n

  @n.setter
  def n(self, value: int | float) -> None:
    self._n = int(value)

  @property
  def A(self) -> Quantity:
    ''' Bend angle (the property ``A`` is the annulus flow area). '''
    return self._A

  @A.setter
  def A(self, value: int | float | Quantity) -> None:
    self._A = flsa.toUnits(value, u.degrees)

  @property
  def R(self) -> float:
    ''' Bend radius in outer pipe diameters. '''
    return self._R

  @R.setter
  def R(self, value: int | float) -> None:
    self._R = float(value)

  def calcK(self, Q: int | float | Quantity, sense: int=1, pin: int=1, pout:int=2) -> float:  # pylint: disable=unused-argument
    ''' Loss coefficient of the rounded bend(s), annulus friction factor, Di of the outer pipe.

    Args:
      Q (int | float | Quantity): Flow rate.
      sense (int): Flow direction indicator.
      pin (int, optional): Inlet port index.
      pout (int, optional): Outlet port index.

    Returns:
      float: Head loss coefficient based on the annulus velocity.
    '''
    if self.hasNoFlow(Q):
      return 0.0
    return float(self._n) * fu.bend_rounded(Di=self._Do_in, angle=self._A, fd=self.calcFd(Q), bend_diameters=self._R)

class Comp_DWBendLong(Comp_DWAppendage):  # pylint: disable=invalid-name
  ''' Mitered bend; Di taken from the outer pipe.

  Args:
    n (int, optional): Number of bends.
    A (int | float | Quantity, optional): Bend angle (degrees).
    Lu (int | float | Quantity, optional): Unimpeded length (default in mm).
  '''
  _part   : str = 'DWBendLong'
  _prefix : str = 'DWB'

  def __init__(self, **kwargs: Any) -> Any:
    args_in = flsa.GetArgs(kwargs)
    self._n: int = args_in.getArg(
      'n',
      [flsa.vFun.default(1),
       flsa.vFun.istype(int, float),
       flsa.vFun.totype(int)]
    )
    self._A: Quantity = args_in.getArg(
      'A',
      [flsa.vFun.default(90.0 * u.degrees),
       flsa.vFun.istype(int, float, Quantity),
       flsa.vFun.tounits(u.degrees)]
    )
    self._Lu = args_in.getArg(
      'Lu',
      [flsa.vFun.default(0),
       flsa.vFun.istype(int, float, Quantity),
       flsa.vFun.tounits(u.mm)]
    )
    super().__init__(**args_in.restArgs())

  @property
  def n(self) -> int:
    ''' Number of bends with these properties. '''
    return self._n

  @n.setter
  def n(self, value: int | float) -> None:
    self._n = int(value)

  @property
  def A(self) -> Quantity:
    ''' Bend angle (the property ``A`` is the annulus flow area). '''
    return self._A

  @A.setter
  def A(self, value: int | float | Quantity) -> None:
    self._A = flsa.toUnits(value, u.degrees)

  @property
  def Lu(self) -> Quantity:
    ''' Unimpeded length. '''
    return self._Lu

  @Lu.setter
  def Lu(self, value: int | float | Quantity) -> None:
    self._Lu = flsa.toUnits(value, u.mm)

  def calcK(self, Q: int | float | Quantity, sense: int=1, pin: int=1, pout:int=2) -> float:  # pylint: disable=unused-argument
    ''' Loss coefficient of the mitered bend(s), annulus Reynolds number, Di of the outer pipe.

    Args:
      Q (int | float | Quantity): Flow rate.
      sense (int): Flow direction indicator.
      pin (int, optional): Inlet port index.
      pout (int, optional): Outlet port index.

    Returns:
      float: Head loss coefficient based on the annulus velocity.
    '''
    if self.hasNoFlow(Q):
      return 0.0
    Re = self.calcRe(Q)
    if self._Lu == 0:
      return float(self._n) * fu.bend_miter(self._A, Re=Re)
    return float(self._n) * fu.bend_miter(self._A, Re=Re, Di=self._Do_in, L_unimpeded=self._Lu)

# =============================================================================
# BYPASS AROUND A SINGLE WALL BEND
# =============================================================================
class Comp_DWOutlet(flsr.Comp_Entrance):  # pylint: disable=invalid-name
  ''' Sharp-edged hole in the outer wall where jacket flow enters the bypass hose.

  Args:
    D (int | float | Quantity): Hole diameter (default in mm).
  '''
  _part   : str = 'DWOutlet'
  _prefix : str = 'DWO'

class Comp_DWInlet(flsr.Comp_Entrance):  # pylint: disable=invalid-name
  ''' Hole in the outer wall where the bypass hose discharges into the jacket.

  Same as ``Comp_DWOutlet`` with the loss orientation flipped (exit loss in flow direction).

  Args:
    D (int | float | Quantity): Hole diameter (default in mm).
  '''
  _part   : str = 'DWInlet'
  _prefix : str = 'DWI'

  def calcK(self, Q: Quantity, sense: int=1, pin: int=1, pout:int=2) -> float:
    ''' Entrance loss with the orientation flipped, giving the exit loss in flow direction.

    Args:
      Q (Quantity): Flow rate.
      sense (int): Flow direction indicator.
      pin (int, optional): Inlet port index.
      pout (int, optional): Outlet port index.

    Returns:
      float: Head loss coefficient.
    '''
    return super().calcK(Q, -sense, pin, pout)

class Comp_DWHose(flsr.Comp_Tube):  # pylint: disable=invalid-name
  ''' Bypass hose between the outlet and inlet of two double wall sections.

  Args:
    L (int | float | Quantity): Hose length (default in m).
    D (int | float | Quantity): Hose inner diameter (default in mm).
    Hs_pos (int | float | Quantity, optional): Positive static head (default in m).
    Hs_neg (int | float | Quantity, optional): Negative static head (default in m).
    e (int | float | Quantity, optional): Absolute roughness.
    K_extra (int | float, optional): Extra loss coefficient for couplings, barbs and
      curvature, based on hose velocity. Default 0.
  '''
  _part   : str = 'DWHose'
  _prefix : str = 'DWH'

  def __init__(self, **kwargs: Any) -> Any:
    args_in = flsa.GetArgs(kwargs)
    self._K_extra: float = args_in.getArg(
      'K_extra',
      [flsa.vFun.default(0.0),
       flsa.vFun.istype(int, float),
       flsa.vFun.totype(float)]
    )
    super().__init__(**args_in.restArgs())

  @property
  def K_extra(self) -> float:
    ''' Extra loss coefficient on top of friction. '''
    return self._K_extra

  @K_extra.setter
  def K_extra(self, value: int | float) -> None:
    self._K_extra = float(value)

  def calcK(self, Q: Quantity, sense: int=1, pin: int=1, pout:int=2) -> float:
    ''' Friction coefficient plus ``K_extra`` (none at zero flow).

    Args:
      Q (Quantity): Flow rate.
      sense (int): Flow direction indicator.
      pin (int, optional): Inlet port index.
      pout (int, optional): Outlet port index.

    Returns:
      float: Head loss coefficient based on the hose velocity.
    '''
    K = super().calcK(Q, sense, pin, pout)
    if not self.hasNoFlow(Q):
      K = K + self._K_extra
    self._K = K
    return K
