'''
Passive hydraulic resistance components.
Most classes in this module inherit from generic base component types.

This module groups components that consume energy in a hydraulic network,
such as static head terms, generic appendages, pipes, bends, reducers,
orifices, and other flow resistances.

Main component families in this module include:

* fixed static head elements,
* generic appendage-based loss models,
* tube and fitting components parameterized by geometry,
* loss elements that can be derived from working-point or coefficient data.

Design rules:

* Mounting direction is port 1 -> port 2.
* Flow direction is given by ``sense``.
* ``sense = +1`` means flow follows mounting direction.
* ``sense = -1`` means flow is opposite to mounting direction.

In practice, most classes in this module implement one of these patterns:

* a fixed head contribution,
* a resistance coefficient or loss relation,
* a geometry-dependent pressure drop derived from diameter, length,
  roughness, and medium properties.

Modeling intent:

* Use these classes to represent passive losses in branches and loops.
* Combine with pump/source components from other modules for full systems.
* Keep ``sense`` explicit when assembling networks so directional loss signs
  stay consistent in both continuity and loop-energy equations.

These classes are intended to be combined inside a network where topology is
handled by the network model and the local hydraulic behavior is handled by
the component itself.

Typical usage:

1. Create a resistance component with its geometric or catalogue data.
2. Set the medium if different from the default.
3. Use ``calcH`` or ``calcP`` to evaluate the hydraulic loss for a flow rate.
4. Insert the component into a network segment.

Example::

  comp = Comp_Hstatic(Hs_pos=3 * u.m)
  head = comp.calcH(1.2 * u.m**3 / u.h, sense=1)

The sign conventions in this module are chosen to stay consistent with the
rest of fluidsolve, especially when the same component is traversed in either
direction during network solving.

For advanced usage, several classes expose helper methods for coefficient
evaluation, making it easier to calibrate components from measured data or
catalogue values before running a network solve.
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
import numpy as np
from scipy.optimize import root
import fluids.units as fu
# module own
import fluidsolve.aux_tools as flsa
import fluidsolve.util      as flsu
import fluidsolve.medium    as flsme
import fluidsolve.comp_base as flsb
import fluidsolve.wpoint    as flswp
# units
u        = flsme.unitRegistry
Quantity = flsme.Quantity  # type: ignore[misc]

# =============================================================================
# STATIC HEIGHT
# =============================================================================
class Comp_Hstatic(flsb.Comp_Base):  # pylint: disable=invalid-name
  ''' Hydraulic component representing fixed static head.
  Can be a pressure source (+) or a resistance term (-).

  Args:
    Hs_pos (int | float | Quantity, optional): Positive (source) static head (default in m).
    Hs_neg (int | float | Quantity, optional): Negative (resistance) static head (default in m).
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _group  : str = 'Resistance'
  _part   : str = 'Hstatic'
  _prefix : str = 'Hs'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: Any) -> Any:
    # reservation for child classes
    self.L = None
    self.D = None
    # arguments
    args_in = flsa.GetArgs(kwargs)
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
    # base class init
    super().__init__(**args_in.restArgs())

  # --------------------------------------------------------------------------
  # PROPERTIES
  @property
  def Hs(self) -> Quantity:
    ''' Component static head property.

    Returns:
      Quantity: Head (in m) property.
    '''
    return self._Hs

  @Hs.setter
  def Hs(self, value: int | float | Quantity) -> None:
    ''' Set static head property.

    Args:
      value (int | float | Quantity): Static Head (default in m).
    '''
    self._Hs = flsa.toUnits(value, u.m)

  def calcH(self, Q: Quantity, sense: int=1, pin: int=1, pout:int=2) -> Quantity:
    '''
    Static head contribution.
    '''
    psense = 1 if pin < pout else -1
    return -self._Hs * self._sign * sense * psense

  # --------------------------------------------------------------------------
  # REPRESENTATION
  def toString(self, detail: int=0) -> str:
    ''' Return string representation.

    Args:
      detail (int, optional): Detail level.

    Returns:
      str: String representation.
    '''
    txt = super().toString(detail).rstrip('\n') + f', Hs: {self._Hs:.2f~P}\n'
    return txt

# =============================================================================
# GENERIC APPENDAGE
# =============================================================================
class Comp_Appendage(flsb.Comp_Base):  # pylint: disable=invalid-name
  ''' Generic resistance component class.

  Args:
    H (int | float | Quantity, optional): Static head when applicable.
    L (int | float | Quantity, optional): Length when applicable.
    D (int | float | Quantity, optional): Diameter when applicable.
    e (float | Quantity, optional): Absolute wall roughness when applicable.
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _group  : str = 'Resistance'
  _part   : str = 'Appendage'
  _prefix : str = 'R'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: Any) -> Any:
    # base class init
    super().__init__(**kwargs)
    # Preserve child-provided geometry when set before super().__init__.
    if not hasattr(self, '_L'):
      self._L = None
    if not hasattr(self, '_D'):
      self._D = None
    # internal variable
    self._K = 0.0

  # --------------------------------------------------------------------------
  # PROPERTIES
  @property
  def K(self) -> int | float:
    ''' Component head loss coefficient property.

    Returns:
      int | float: Head loss coefficient.
    '''
    return self._K

  #@K.setter
  #def K(self, value: int | float) -> None:
  # K cannot be set

  @property
  def Aflow(self) -> Quantity:
    ''' Flow area. Circular default; override for other cross sections. '''
    return (np.pi / 4 * self._D**2).to(u.m**2)

  @property
  def Dh(self) -> Quantity:
    ''' Hydraulic diameter. Circular default (D); override for other cross sections. '''
    return self._D

  @property
  def phi(self) -> float:
    ''' Laminar friction shape factor (f*Re = 64*phi). 1 for a circular pipe. '''
    return 1.0

  # --------------------------------------------------------------------------
  # PHYSICS
  def calcV(self, Q: int | float | Quantity) -> Quantity:
    ''' Mean flow velocity (m/s) from the flow area. '''
    return (abs(flsa.toUnits(Q, u.m**3/u.h)) / self.Aflow).to(u.m/u.s)

  def calcRe(self, Q: int | float | Quantity) -> Quantity:
    ''' Reynolds number on the hydraulic diameter, divided by the shape factor
    (Jones equivalent Reynolds number; plain Reynolds for a circular pipe). '''
    Re = fu.Reynolds(V=self.calcV(Q), D=self.Dh, rho=self._medium.rho, mu=self._medium.mu)
    return Re / self.phi

  def calcFd(self, Q: int | float | Quantity) -> Any:
    ''' Darcy friction factor for the hydraulic diameter. '''
    return fu.friction_factor(self.calcRe(Q), eD=self._e / self.Dh)

  def hasNoFlow(self, Q: int | float | Quantity) -> bool:
    ''' Check for (numerically) zero flow.

    Args:
      Q (int | float | Quantity): Flow rate (plain numbers are m3/h).

    Returns:
      bool: True if the absolute flow is below 1e-15 m3/h (for arrays: for all elements).
    '''
    return bool(np.all(np.abs(abs(flsa.toUnits(Q, u.m**3/u.h)).magnitude) < 1e-15))

  def calcK(self, Q: Quantity, sense: int=1, pin: int=1, pout:int=2) -> float:  # pylint: disable=unused-argument
    '''
    Head loss coefficient.
    Override in subclasses.
    '''
    return 0.0

  def calcH(self, Q: Quantity, sense: int=1, pin: int=1, pout:int=2) -> Quantity:
    '''Calculate head loss from loss coefficient and flow velocity.

    Args:
      Q (Quantity): Flow rate.
      sense (int, optional): Flow direction indicator.
      pin (int, optional): Inlet port index.
      pout (int, optional): Outlet port index.

    Returns:
      Quantity: Head loss in equivalent meters of fluid.
    '''
    Qabs = abs(flsa.toUnits(Q, u.m**3/u.h))
    Hdyn = flsu.KtoH(self.calcK(Qabs, sense, pin, pout), self.calcV(Qabs))
    return Hdyn * self._sign

  def toString(self, detail: int=0) -> str:
    ''' Text representation including static head, length and diameter when set.

    Args:
      detail (int, optional): Level of detail.

    Returns:
      str: Description.
    '''
    txt = super().toString(detail).rstrip('\n')
    if hasattr(self, '_Hs'):
      txt += f', Hs: {self._Hs:.2f~P}'
    if (self._L is not None) and (self._L > 0):
      txt += f', L: {self._L:.2f~P}'
    if (self._D is not None) and (self._D > 0):
      txt += f', D: {self._D:.2f~P}\n'
    return txt

# =============================================================================
# STRAIGHT TUBE
# =============================================================================
class Comp_Tube(Comp_Appendage):  # pylint: disable=invalid-name
  ''' Straight pipe component with friction and static head.

  Args:
    L (int | float | Quantity): Pipe length (default in m).
    D (int | float | Quantity): Inner diameter (default in mm).
    Hs_pos (int | float | Quantity, optional): Positive static head (default in m).
    Hs_neg (int | float | Quantity, optional): Negative static head (default in m).
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _part   : str = 'Tube'
  _prefix : str = 'Tu'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: Any) -> Any:
    # arguments
    args_in = flsa.GetArgs(kwargs)
    self._L = args_in.getArg(
      'L',
      [flsa.vFun.istype(int, float, Quantity),
       flsa.vFun.tounits(u.m)]
    )
    self._D = args_in.getArg(
      'D',
      [flsa.vFun.istype(int, float, Quantity),
       flsa.vFun.tounits(u.mm)]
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
    # base class init
    super().__init__(**args_in.restArgs())

  # --------------------------------------------------------------------------
  # PROPERTIES
  @property
  def L(self) -> Quantity:
    ''' Component length property.

    Returns:
      Quantity: Length (in m) property.
    '''
    return self._L

  @L.setter
  def L(self, value: int | float | Quantity) -> None:
    ''' Set length property.

    Args:
      value (int | float | Quantity): Length (default in m).
    '''
    self._L = flsa.toUnits(value, u.m)

  @property
  def D(self) -> Quantity:
    ''' Component diameter property.

    Returns:
      Quantity: Diameter property.
    '''
    return self._D

  @D.setter
  def D(self, value: int | float | Quantity) -> None:
    ''' Set diameter property.

    Args:
      value (int | float | Quantity): Diameter (default in mm).
    '''
    self._D = flsa.toUnits(value, u.mm)

  @property
  def Hs(self) -> Quantity:
    ''' Component static head property.

    Returns:
      Quantity: Head (in m) property.
    '''
    return self._Hs

  @Hs.setter
  def Hs(self, value: int | float | Quantity) -> None:
    ''' Set static head property.

    Args:
      value (int | float | Quantity): Static Head (default in m).
    '''
    self._Hs = flsa.toUnits(value, u.m)

  # --------------------------------------------------------------------------
  # PHYSICS
  def calcK(self, Q: Quantity, sense: int=1, pin: int=1, pout:int=2) -> float:  # pylint: disable=unused-argument
    ''' Calculate head loss coefficient K.

    Returns:
      int | float: Head loss coefficient K.
    '''
    Qabs = abs(flsa.toUnits(Q, u.m**3/u.h))
    if self.hasNoFlow(Qabs):
      self._K = 0.0
      return self._K
    self._K = (self.calcFd(Qabs) * self._L / self.Dh).to_base_units()
    return self._K

  def calcH(self, Q: Quantity, sense: int=1, pin: int=1, pout:int=2) -> Quantity:
    ''' Calculate head loss in equivalent meters of fluid.

    Returns:
      Quantity: Head loss in equivalent meters of fluid.
    '''
    Qabs = abs(flsa.toUnits(Q, u.m**3/u.h))
    lsense = sense if pin < pout else -sense
    Hdyn = flsu.KtoH(self.calcK(Qabs, 1), self.calcV(Qabs))
    return (Hdyn - self._Hs * lsense) * self._sign

# =============================================================================
# BEND
# =============================================================================
class Comp_Bend(Comp_Appendage):  # pylint: disable=invalid-name
  ''' Hydraulic component representing a pipe bend.

  Args:
    n (int, optional): Number of bends with these properties.
    D (int | float | Quantity, optional): Diameter (mm).
    A (int | float | Quantity, optional): Bend angle (degrees).
    R (int | float, optional): Bend radius (to center of pipe) in times the diameter of the pipe.
    e (float | Quantity, optional): Absolute wall roughness.
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _part : str = 'Bend'
  _prefix : str = 'B'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: int) -> Any:
    # arguments
    args_in = flsa.GetArgs(kwargs)
    self._n: int = args_in.getArg(
      'n',
      [
          flsa.vFun.default(1),
          flsa.vFun.istype(int, float),
          flsa.vFun.totype(int),
      ]
    )
    self._D: float = args_in.getArg(
      'D',
      [
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tounits(u.mm),
      ]
    )
    self._A: Quantity = args_in.getArg(
      'A',
      [
          flsa.vFun.default(90.0 * u.degrees),
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tounits(u.degrees),
      ]
    )
    self._R: float = args_in.getArg(
      'R',
      [
          flsa.vFun.default(1.5),
          flsa.vFun.istype(int, float),
          flsa.vFun.totype(float),
      ]
    )
    # base class init
    super().__init__(**args_in.restArgs())

  # --------------------------------------------------------------------------
  # PROPERTIES
  @property
  def n(self) -> int:
    ''' Fixed number of bends property.

    Returns:
      int: Number of bends.
    '''
    return self._n

  @n.setter
  def n(self, value: int | float) -> Any:
    ''' Set number of bends property.

    Args:
      value (int): Number of bends.
    '''
    self._n = int(value)

  @property
  def D(self) -> Quantity:
    ''' Diameter property.

    Returns:
      int: Diameter (default in mm).
    '''
    return self._D

  @D.setter
  def D(self, value: int | float | Quantity) -> Any:
    ''' Set diameter property.

    Args:
      value (int): Diameter.
    '''
    self._D = flsa.toUnits(value, u.mm)

  @property
  def A(self) -> Quantity:
    ''' Angle of the bend property.

    Returns:
      int: Angle of the bend (default in degrees).
    '''
    return self._A

  @A.setter
  def A(self, value: int | float | Quantity) -> Any:
    ''' Set bend angle property.

    Args:
      value (int): Angle of the bend.
    '''
    self._A = flsa.toUnits(value, u.degrees)

  @property
  def R(self) -> int | float:
    ''' Bend radius (to center of pipe) in times the diameter of the pipe property.

    Returns:
      int: Bend radius (to center of pipe) in times the diameter of the pipe.
    '''
    return self._R

  @R.setter
  def R(self, value: int | float) -> Any:
    ''' Set bend radius property.

    Args:
      value (int): Bend radius (to center of pipe) in times the diameter of the pipe.
    '''
    self._R = float(value)

  # --------------------------------------------------------------------------
  # PHYSICS
  def calcK(self, Q: int | float | Quantity, sense: int=1, pin: int=1, pout:int=2) -> int | float:
    ''' Calculate head loss coefficient K.

    Args:
      Q (int | float | Quantity): Flow rate (default in m3/h).

    Returns:
      int | float: Head loss coefficient K.
    '''
    Qabs = abs(flsa.toUnits(Q, u.m**3/u.h))
    if self.hasNoFlow(Qabs):
      return 0.0
    return float(self._n) * fu.bend_rounded(Di=self._D, angle=self._A, fd=self.calcFd(Qabs), bend_diameters=self._R)

# =============================================================================
# LONG BEND
# =============================================================================
class Comp_BendLong(Comp_Appendage):  # pylint: disable=invalid-name
  ''' Hydraulic component representing a pipe bend.

  Args:
    D (int | float | Quantity, optional): Diameter (in mm).
      Defaults to 100.0*u.mm.
    n (int, optional): Number of bends with these properties.
    A (int | float | Quantity, optional): Bend angle (degrees).
    Lu (int | float, optional): Unimpeded length (mm).
    e (float | Quantity, optional): Absolute wall roughness.
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _part : str = 'BendLong'
  _prefix : str = 'B'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: int) -> Any:
    # arguments
    args_in = flsa.GetArgs(kwargs)
    self._n: int = args_in.getArg(
      'n',
      [
          flsa.vFun.default(1),
          flsa.vFun.istype(int, float),
          flsa.vFun.totype(int),
      ]
    )
    self._D: float = args_in.getArg(
      'D',
      [
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tounits(u.mm),
      ]
    )
    self._A: Quantity = args_in.getArg(
      'A',
      [
          flsa.vFun.default(90.0 * u.degrees),
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tounits(u.degrees),
      ]
    )
    self._Lu: float = args_in.getArg(
      'Lu',
      [
          flsa.vFun.default(0),
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tounits(u.mm),
      ]
    )
    # base class init
    super().__init__(**args_in.restArgs())

  # --------------------------------------------------------------------------
  # PROPERTIES
  @property
  def n(self) -> int:
    ''' Fixed number of bends property.

    Returns:
      int: Number of bends.
    '''
    return self._n

  @n.setter
  def n(self, value: int | float) -> Any:
    ''' Set number of bends property.

    Args:
      value (int): Number of bends.
    '''
    self._n = int(value)

  @property
  def D(self) -> Quantity:
    ''' Diameter property.

    Returns:
      int: Diameter (default in mm).
    '''
    return self._D

  @D.setter
  def D(self, value: int | float | Quantity) -> Any:
    ''' Set diameter property.

    Args:
      value (int): Diameter.
    '''
    self._D = flsa.toUnits(value, u.mm)

  @property
  def A(self) -> Quantity:
    ''' Angle of the bend property.

    Returns:
      int: Angle of the bend (default in degrees).
    '''
    return self._A

  @A.setter
  def A(self, value: int | float | Quantity) -> Any:
    ''' Set bend angle property.

    Args:
      value (int): Angle of the bend.
    '''
    self._A = flsa.toUnits(value, u.degrees)

  @property
  def Lu(self) -> Quantity:
    ''' Unimpeded length property.

    Returns:
      float: Unimpeded length (default in mm).
    '''
    return self._Lu

  @Lu.setter
  def Lu(self, value: int | float | Quantity) -> Any:
    ''' Set Unimpeded length property.

    Args:
      value (int): Unimpeded length.
    '''
    self._Lu = flsa.toUnits(value, u.mm)

  # --------------------------------------------------------------------------
  # PHYSICS
  def calcK(self, Q: int | float | Quantity, sense: int=1, pin: int=1, pout:int=2) -> int | float:
    ''' Calculate head loss coefficient K.

    Args:
      Q (int | float | Quantity): Flow rate (default in m3/h).

    Returns:
      int | float: Head loss coefficient K.
    '''
    Qabs = abs(flsa.toUnits(Q, u.m**3/u.h))
    if self.hasNoFlow(Qabs):
      return 0.0
    Re = self.calcRe(Qabs)
    if self._Lu == 0:
      return float(self._n) * fu.bend_miter(self._A, Re=Re)
    else:
      return float(self._n) * fu.bend_miter(self._A, Re=Re, Di=self._D, L_unimpeded=self._Lu)

# =============================================================================
# PIPE ENTRANCE - EXIT
# =============================================================================
class Comp_Entrance(Comp_Appendage):  # pylint: disable=invalid-name
  ''' Pipe entrance (or exit under reversed flow) component.

  Args:
    D (int | float | Quantity): Diameter (in mm).
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _part   : str = 'Entrance'
  _prefix : str = 'E'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: Any) -> Any:
    # arguments
    args_in = flsa.GetArgs(kwargs)

    self._D = args_in.getArg(
      'D',
      [flsa.vFun.istype(int, float, Quantity),
       flsa.vFun.tounits(u.mm)]
    )
    # base class init
    super().__init__(**args_in.restArgs())

  # --------------------------------------------------------------------------
  # PROPERTIES
  @property
  def D(self) -> Quantity:
    ''' Diameter property.

    Returns:
      int: Diameter (default in mm).
    '''
    return self._D

  @D.setter
  def D(self, value: int | float | Quantity) -> Any:
    ''' Set diameter property.

    Args:
      value (int): Diameter.
    '''
    self._D = flsa.toUnits(value, u.mm)

  # --------------------------------------------------------------------------
  # PHYSICS
  def calcK(self, Q: Quantity, sense: int=1, pin: int=1, pout:int=2) -> float:
    '''Calculate entrance or exit loss coefficient.

    Args:
      Q (Quantity): Flow rate.
      sense (int): Flow direction indicator.
      pin (int, optional): Inlet port index.
      pout (int, optional): Outlet port index.

    Returns:
      float: Loss coefficient for the active flow direction.
    '''
    if (sense > 0 and pin < pout) or (sense < 0 and pin > pout):
      return fu.entrance_sharp()
    else:
      return fu.exit_normal()

# =============================================================================
# PIPE SHARP REDUCTION - DIFFUSOR
# =============================================================================
class Comp_SharpReduction(Comp_Appendage):  # pylint: disable=invalid-name
  ''' Pipe contraction (or diffuser under reversed flow) component.

  Args:
    D1 (int | float | Quantity): Starting (larger) diameter (in mm).
    D2 (int | float | Quantity): Ending (smaller) diameter (in mm).
    n (int, optional): Number of instances in series.
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _part   : str = 'SharpReduction'
  _prefix : str = 'Re'

  def __init__(self, **kwargs: Any) -> Any:
    # arguments
    args_in = flsa.GetArgs(kwargs)
    self._n: str = args_in.getArg(
      'n',
      [
          flsa.vFun.default(1),
          flsa.vFun.istype(int, float),
          flsa.vFun.totype(int),
      ]
    )
    self._D1 = args_in.getArg(
      'D1',
      [flsa.vFun.istype(int, float, Quantity),
       flsa.vFun.tounits(u.mm)]
    )
    self._D2 = args_in.getArg(
      'D2',
      [flsa.vFun.istype(int, float, Quantity),
       flsa.vFun.tounits(u.mm)]
    )
    # base class init
    super().__init__(**args_in.restArgs())
    # some calculations
    if self._D1 < self.D2:
      raise ValueError(f'Error: For sharp reduction {self._name}: D1: {self._D1} must be larger than D2:{self._D2}')

  # --------------------------------------------------------------------------
  # PROPERTIES
  @property
  def n(self) -> int:
    ''' Fixed number of components property.

    Returns:
      int: Number of components.
    '''
    return self._n

  @n.setter
  def n(self, value: int | float) -> Any:
    ''' set number of components property.

    Args:
      value (int): Number of components.
    '''
    self._n = int(value)

  @property
  def D1(self) -> int | float:
    ''' Component starting diameter property.

    Returns:
      Quantity: Starting diameter property.
    '''
    return self._D1.to(u.mm)

  @D1.setter
  def D1(self, value: int | float) -> Any:
    ''' Set starting diameter property.

    Args:
      value (int | float | Quantity): Starting diameter (default in mm).
    '''
    self._D1 = flsa.toUnits(value, u.mm)

  @property
  def D2(self) -> int | float:
    ''' Component ending diameter property.

    Returns:
      Quantity: Ending diameter property.
    '''
    return self._D2.to(u.mm)

  @D2.setter
  def D2(self, value: int | float) -> Any:
    ''' Set diameter property.

    Args:
      value (int | float | Quantity): Diameter (default in mm).
    '''
    self._D2 = value

  # --------------------------------------------------------------------------
  # PHYSICS
  def calcK(self, Q: Quantity, sense: int=1, pin: int=1, pout:int=2) -> float:
    '''Calculate contraction or diffuser loss coefficient.

    Args:
      Q (Quantity): Flow rate.
      sense (int): Flow direction indicator.
      pin (int, optional): Inlet port index.
      pout (int, optional): Outlet port index.

    Returns:
      float: Loss coefficient for the active flow direction.
    '''
    if (sense > 0 and pin < pout) or (sense < 0 and pin > pout):
      return float(self._n) * fu.contraction_sharp(Di1=self._D1, Di2=self._D2)
    else:
      return float(self._n) * fu.diffuser_sharp(Di1=self._D2, Di2=self._D1)

  def calcH(self, Q: Quantity, sense: int=1, pin: int=1, pout:int=2) -> Quantity:
    '''Calculate head loss. K is referenced to the smaller pipe (D2) velocity.

    Returns:
      Quantity: Head loss in equivalent meters of fluid.
    '''
    Qabs = abs(flsa.toUnits(Q, u.m**3/u.h))
    Hdyn = flsu.KtoH(self.calcK(Qabs, sense, pin, pout), flsu.Qtov(Qabs, self._D2))
    return Hdyn * self._sign

# =============================================================================
# PIPE CONICAL REDUCTION - DIFFUSOR
# =============================================================================
class Comp_ConicalReduction(Comp_Appendage):  # pylint: disable=invalid-name
  ''' Conical contraction (or diffuser under reversed flow) component.

  Args:
    n (int | float, optional): Number of components.
    D1 (int | float | Quantity, optional): Starting diameter (mm).
    D2 (int | float | Quantity, optional): Ending diameter (mm).
    L (int | float | Quantity, optional): Contraction length (mm).
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _part : str = 'ConicalReduction'
  _prefix : str = 'Re'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: int) -> None:
    # arguments
    args_in = flsa.GetArgs(kwargs)
    self._n: str = args_in.getArg(
      'n',
      [
          flsa.vFun.default(1),
          flsa.vFun.istype(int, float),
          flsa.vFun.totype(int),
      ]
    )
    self._D1: str = args_in.getArg(
      'D1',
      [
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tounits(u.mm),
      ]
    )
    self._D2: str = args_in.getArg(
      'D2',
      [
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tounits(u.mm),
      ]
    )
    self._L: str = args_in.getArg(
      'L',
      [
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tounits(u.m),
      ]
    )
    # base class init
    super().__init__(**args_in.restArgs())
    # some calculations
    if self._D1 < self.D2:
      raise ValueError(f'Error: For conical reduction {self._name}: D1: {self._D1} must be larger than D2:{self._D2}')

  # --------------------------------------------------------------------------
  # PROPERTIES
  @property
  def n(self) -> int:
    ''' Fixed number of components property.

    Returns:
      int: Number of components.
    '''
    return self._n

  @n.setter
  def n(self, value: int | float) -> Any:
    ''' Set number of components property.

    Args:
      value (int): Number of components.
    '''
    self._n = int(value)

  @property
  def D1(self) -> int | float:
    ''' Component starting diameter property.

    Returns:
      Quantity: Starting diameter property.
    '''
    return self._D1

  @D1.setter
  def D1(self, value: int | float) -> Any:
    ''' Set starting diameter property.

    Args:
      value (int | float | Quantity): Starting diameter (default in mm).
    '''
    self._D1 = flsa.toUnits(value, u.mm)

  @property
  def D2(self) -> int | float:
    ''' Component ending diameter property.

    Returns:
      Quantity: Ending diameter property.
    '''
    return self._D2

  @D2.setter
  def D2(self, value: int | float) -> Any:
    ''' Set diameter property.

    Args:
      value (int | float | Quantity): Diameter (default in mm).
    '''
    self._D2 = flsa.toUnits(value, u.mm)

  # --------------------------------------------------------------------------
  # PHYSICS
  def calcK(self, Q: int | float | Quantity, sense: int=1, pin: int=1, pout:int=2) -> float:
    ''' Calculate head loss coefficient K.

    Returns:
      float: Head loss coefficient K.
    '''
    Qabs = abs(flsa.toUnits(Q, u.m**3/u.h))
    if np.all(np.abs(Qabs.magnitude) < 1e-15):
      return 0.0
    if (sense > 0 and pin < pout) or (sense < 0 and pin > pout):
      Re = fu.Reynolds(V=flsu.Qtov(Qabs, self._D1), D=self._D1, rho=self._medium.rho, mu=self._medium.mu)
      fd = fu.friction_factor(Re, eD=self._e/self._D1)
      return float(self._n) * fu.fittings.contraction_conical(Di1=self._D1, Di2=self._D2, fd=fd, l=self._L)
    else:
      Re = fu.Reynolds(V=flsu.Qtov(Qabs, self._D2), D=self._D2, rho=self._medium.rho, mu=self._medium.mu)
      fd = fu.friction_factor(Re, eD=self._e/self._D2)
      return float(self._n) * fu.fittings.diffuser_conical(Di1=self._D2, Di2=self._D1, l=self._L, fd=fd)

  def calcH(self, Q: Quantity, sense: int=1, pin: int=1, pout:int=2) -> Quantity:
    '''Calculate head loss. K is referenced to the smaller pipe (D2) velocity.

    Returns:
      Quantity: Head loss in equivalent meters of fluid.
    '''
    Qabs = abs(flsa.toUnits(Q, u.m**3/u.h))
    Hdyn = flsu.KtoH(self.calcK(Qabs, sense, pin, pout), flsu.Qtov(Qabs, self._D2))
    return Hdyn * self._sign

# =============================================================================
# PIPE BEVELED ENTRANCE - EXIT
# =============================================================================
class C_EntranceBeveled(Comp_Appendage):  # pylint: disable=invalid-name
  ''' Hydraulic component representing a beveled entrance.
  Reverse-flow behavior is not implemented.

  Args:
    D (int | float | Quantity, optional): Pipe diameter (mm).
    Lb (int | float | Quantity, optional): Bevel length measured parallel to the pipe (mm).
    R (int | float | Quantity, optional): Bevel angle with respect to pipe axis (degrees).

  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _part : str = 'EntranceBeveled'
  _prefix : str = 'E'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: int) -> None:
    # arguments
    args_in = flsa.GetArgs(kwargs)
    args_in.addArgs({
      'part'  : 'EntranceBeveled',
    })
    self._D: str = args_in.getArg(
      'D',
      [
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tounits(u.mm),
      ]
    )
    self._Lb: str = args_in.getArg(
      'Lb',
      [
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tounits(u.mm),
      ]
    )
    self._R: str = args_in.getArg(
      'R',
      [
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tounits(u.degrees),
      ]
    )
    # base class init
    super().__init__(**args_in.restArgs())

  # --------------------------------------------------------------------------
  # PHYSICS
  def calcK(self, Q: int | float | Quantity, sense: int=1, pin: int=1, pout:int=2) -> float:
    ''' Calculate head loss coefficient K.

    Returns:
      int | float: Head loss coefficient K.
    '''
    if (sense > 0 and pin < pout) or (sense < 0 and pin > pout):
      return fu.entrance_beveled(self._D, self._Lb, self._R, method='Rennels')
    else:
      raise ValueError(f'Reverse flow not implemented in Component "{self._name}"')

# =============================================================================
# PLATE HEAT EXCHANGER (PHE)
# =============================================================================
class Comp_PHE(Comp_Appendage):  # pylint: disable=invalid-name
  ''' Hydraulic component representing a plate heat exchanger (PHE).

  Pressure drop is the sum of the channel loss and the port loss.

  Channel loss (Kakac correlation as collected at myengineeringtools.com,
  'Plate Heat Exchanger Pressure Drop Calculation'; original source not verified)::

    dP = 4 f Npasses (L / Dh) G^2 / (2 rho) (mu / mu_wall)^-0.17
    Dh = 2 Dkanaal / Phi
    f  = 19.4 Re^-0.589   (Re < 200)
    f  = 2.99 Re^-0.183   (Re >= 200)

  The viscosity correction (mu / mu_wall)^-0.17 is not applied (wall viscosity is
  unknown, ratio taken as 1).

  Port loss is 1.4 Npasses rho v^2 / 2 at port velocity v (same source). Npoorten
  is not used.

  Args:
    Nplaten (int): Number of plates.
    Npasses (int): Number of passes.
    Phi (float): Ratio of real to projected plate surface.
    Lplaat (int | float | Quantity): Plate length (default in mm).
    Bplaat (int | float | Quantity): Plate width (default in mm).
    Dkanaal (int | float | Quantity): Distance between two plates or channel width (mm).
    Npoorten (int): Number of ports (stored and shown only, not used in the calculation).
    Dpoort (int | float | Quantity): Port diameter (mm).
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _part : str = 'PHE'
  _prefix : str = 'PHE'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: int) -> None:
    # arguments
    args_in = flsa.GetArgs(kwargs)
    self._Nplaten: str = args_in.getArg(
      'Nplaten',
      [
          flsa.vFun.istype(int, float),
          flsa.vFun.totype(int),
      ]
    )
    self._Npasses: str = args_in.getArg(
      'Npasses',
      [
          flsa.vFun.istype(int, float),
          flsa.vFun.totype(int),
      ]
    )
    self._Phi: str = args_in.getArg(
      'Phi',
      [
          flsa.vFun.default(1.0),
          flsa.vFun.istype(int, float),
          flsa.vFun.totype(float),
      ]
    )
    self._Lplaat: str = args_in.getArg(
      'Lplaat',
      [
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tolambda(lambda x: x.to(u.mm) if isinstance(x, Quantity) else x * u.mm),
      ]
    )
    self._Bplaat: str = args_in.getArg(
      'Bplaat',
      [
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tolambda(lambda x: x.to(u.mm) if isinstance(x, Quantity) else x * u.mm),
      ]
    )
    self._Dkanaal: str = args_in.getArg(
      'Dkanaal',
      [
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tolambda(lambda x: x.to(u.mm) if isinstance(x, Quantity) else x * u.mm),
      ]
    )
    self._Npoorten: str = args_in.getArg(
      'Npoorten',
      [
          flsa.vFun.istype(int, float),
          flsa.vFun.totype(int),
      ]
    )
    self._Dpoort: str = args_in.getArg(
      'Dpoort',
      [
          flsa.vFun.istype(int, float, Quantity),
          flsa.vFun.tolambda(lambda x: x.to(u.mm) if isinstance(x, Quantity) else x * u.mm),
      ]
    )
    # base class init
    super().__init__(**args_in.restArgs())

  # --------------------------------------------------------------------------
  # PHYSICS
  def calcK(self, Q: int | float | Quantity, sense: int=1, pin: int=1, pout:int=2) -> float:
    ''' Calculate head loss coefficient K.
        Speed is a derived value calculated using Dpoort.

    Args:
      Q (int | float | Quantity): Flow rate (default in m3/h).

    Returns:
      int | float: Head loss coefficient K.
    '''
    Qabs = abs(Q.to(u.m**3/u.h)) if isinstance(Q, Quantity) else abs(Q) * u.m**3/u.h
    if np.all(np.abs(Qabs.magnitude) < 1e-15):
      return 0.0
    v = Qabs / (self._Dpoort**2*np.pi/4)
    return (abs(self.calcH(Qabs, sense, pin, pout)) * 2 * flsme.CTE_G / (v**2)).to_base_units().magnitude

  def calcH(self, Q: int | float | Quantity, sense: int=1, pin: int=1, pout:int=2) -> float:
    ''' Calculate head loss in equivalent meters of fluid.

    Args:
      Q (int | float | Quantity): Flow rate (default in m3/h).

    Returns:
      Quantity: Head loss in equivalent meters of fluid.
    '''
    Qabs = abs(Q.to(u.m**3/u.h)) if isinstance(Q, Quantity) else abs(Q) * u.m**3/u.h
    if np.all(np.abs(Qabs.magnitude) < 1e-15):
      return 0.0 * u.m
    # drukval in de kanalen
    Dh = 2*self._Dkanaal/self._Phi
    #print(f'Dh= {Dh:.2f~P}')
    Ncp = (self._Nplaten-1)/(2*self._Npasses)
    #print(f'Ncp= {Ncp:.1f}')
    Gc = (Qabs*self._medium.rho / (Ncp*self._Dkanaal*self._Bplaat)).to_base_units()
    #print(f'Gc= {Gc:.3f~P}')
    Re = (Gc*Dh/self._medium.mu).to_base_units()
    Re_m = Re.magnitude
    #print(f'Re= {Re:.0f~P}')
    f = np.where(Re_m < 200, 19.4*Re_m**(-0.589), 2.99*Re_m**(-0.183))
    #print(f'f= {f:.4f}')
    P_kanalen = (4*f*self._Lplaat*self._Npasses/Dh*Gc**2/2/self._medium.rho*(1)**(-0.17)).to('Pa')  # wall viscosity ratio taken as 1
    #print(f'kanalen= {P_kanalen}')
    # drukval in de poorten
    # port loss: 1.4 * Npasses * rho * v^2 / 2
    v_poort = Qabs / (np.pi * self._Dpoort**2 / 4)
    P_poorten = (1.4 * self._Npasses * self._medium.rho * v_poort**2 / 2).to('Pa')
    #print(f'P poorten= {P_poorten}')
    return fu.head_from_P(P=P_kanalen + P_poorten, rho=self._medium.rho).to(u.m) * self._sign

  # --------------------------------------------------------------------------
  # REPRESENTATION
  def toString(self, detail: int=0) -> str:
    ''' Return string representation.

    Args:
      detail (int, optional): Detail level.

    Returns:
      str: String representation.
    '''
    txt = super().toString(detail).rstrip('\n')
    txt += f', Nplates: {self._Nplaten}, Npasses: {self._Npasses}, Phi: {self._Phi}'
    txt += f', Lplate: {self._Lplaat:.1f~P}, Bplate: {self._Bplaat:.1f~P}, Dchannel: {self._Dkanaal:.1f~P}'
    txt += f', Nports: {self._Npoorten}, Dport: {self._Dpoort:.1f~P}\n'
    return txt

# =============================================================================
# SERIAL COMBINATION OF COMPONENTS
# =============================================================================
class Comp_Serial (Comp_Appendage):  # pylint: disable=invalid-name
  ''' Serial combination of components.

  Args:
    comps (list, optional): List of Comp_Base components to connect in series.
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _part : str = 'SERIAL'
  _prefix : str = 'ser'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: int) -> None:
    # arguments
    args_in = flsa.GetArgs(kwargs)
    self._items : list = args_in.getArg(
      'comps',
      [
          flsa.vFun.default([]),
          flsa.vFun.istype(list),
      ]
    )
    # base class init
    super().__init__(**args_in.restArgs())
    # some calculations
    for c in self._items:
      c.medium = self._medium

  # --------------------------------------------------------------------------
  # PROPERTIES
  @property
  def components(self) -> list:
    ''' Components in the series, in flow order.

    Returns:
      list: Component list.
    '''
    return self._items

  def getComp(self, idx: int) -> flsb.Comp_Base:
    ''' Get a component by index.

    Args:
      idx (int): Component index.

    Returns:
      flsb.Comp_Base: The component.
    '''
    return self._items[idx]

  def setComp(self, idx: int, item: flsb.Comp_Base) -> Any:
    ''' Replace a component by index.

    Args:
      idx (int): Component index.
      item (flsb.Comp_Base): New component.

    Returns:
      flsb.Comp_Base: The new component.
    '''
    self._items[idx] = item
    # item.medium = self._medium So item.medium = ... is illegal by design.
    return item

  def addComp(self, item: flsb.Comp_Base) -> Any:
    ''' Append a component to the series.

    Args:
      item (flsb.Comp_Base): Component to add.

    Returns:
      flsb.Comp_Base: The added component.
    '''
    self._items.append(item)
    # item.medium = self._medium So item.medium = ... is illegal by design.
    return item

  # --------------------------------------------------------------------------
  # PHYSICS
  def calcH(self, Q: int | float | Quantity, sense: int=1, pin: int=1, pout:int=2) -> Any:
    '''Calculate total head change across all series components.

    Args:
      Q (int | float | Quantity): Flow rate (default in m3/h).
      sense (int, optional): Flow direction indicator.
      pin (int, optional): Inlet port index.
      pout (int, optional): Outlet port index.

    Returns:
      Any: Summed head change across all components.
    '''
    Qabs = abs(flsa.toUnits(Q, u.m**3/u.h))
    return sum(item.calcH(Qabs, sense, pin, pout) for item in self._items)

  def calcHprofile(self, Q: int | float | Quantity, sense: int, pin: int=1, pout:int=2, incr: bool=False) -> Any:
    '''Calculate per-component head profile for a given flow.

    Args:
      Q (int | float | Quantity): Flow rate (default in m3/h).
      sense (int): Flow direction indicator.
      pin (int, optional): Inlet port index.
      pout (int, optional): Outlet port index.
      incr (bool, optional): If True, accumulate head over the series.

    Returns:
      Any: List of working-point entries for each component and total.
    '''
    Qabs = abs(flsa.toUnits(Q, u.m**3/u.h))
    pts = []
    H = 0 *u.m
    for i, item in enumerate(self._items):
      if incr:
        H = H + item.calcH(Qabs, sense, pin, pout)
      else:
        H = item.calcH(Qabs, sense, pin, pout)
      pts.append(flswp.Wpoint(name=f'{i}:{item.name}', Q=Qabs, H=H))
    H = self.calcH(Qabs, sense, pin, pout)
    pts.append(flswp.Wpoint(name='Tot', Q=Qabs, H=H))
    return pts

  # --------------------------------------------------------------------------
  # REPRESENTATION
  def toString(self, detail: int=0) -> str:
    ''' Return string representation.

    Args:
      detail (int, optional): Detail level.

    Returns:
      str: String representation.
    '''
    txt = super().toString(detail)
    txt += f' Sub-Components: ({len(self._items)}):\n'
    if not self._items:
      txt += '  ---\n'
    else:
      idx_w = max(3, len(str(len(self._items))))
      name_w = max(4, max(len(getattr(item, 'name', item.__class__.__name__)) for item in self._items))
      type_w = max(4, max(len(item.__class__.__name__) for item in self._items))
      ports_w = len('1 -> 2')
      header = f'{"idx":>{idx_w}} | {"Comp":<{name_w}} | {"Type":<{type_w}} | {"Dir":<3} | {"Ports":<{ports_w}}'  # pylint: disable=inconsistent-quotes
      txt += '  ' + header + f'\n  {"-" * len(header)}\n'  # pylint: disable=inconsistent-quotes
      for i, item in enumerate(self._items, start=1):
        compstr = getattr(item, 'name', '-')
        txt += f'  {i:>{idx_w}} | {compstr:<{name_w}} | {item.__class__.__name__:<{type_w}} |  →  | 1 -> 2\n'
    return txt

# =============================================================================
# PARALLEL COMBINATION OF COMPONENTS
# =============================================================================
class Comp_Parallel (Comp_Appendage):  # pylint: disable=invalid-name
  ''' Parallel combination of components.

  Args:
    item (list, optional): List of Comp_Base components to connect in parallel.
    guess (int | float | list, optional): Initial flow guess for the solver (in m3/h).
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _part : str = 'PARALLEL'
  _prefix : str = 'par'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: int) -> None:
    # arguments
    args_in = flsa.GetArgs(kwargs)
    guess = args_in.getArg(
      'guess',
      [
        flsa.vFun.default(None),
        flsa.vFun.istype(int, float, list, tuple, need=None),
      ]
    )
    if guess is None:
      self._guess = [0.5, 2.0, 10.0, 50.0, 200.0]
    elif isinstance(guess, (list, tuple)):
      self._guess = [float(item) for item in guess]
    else:
      self._guess = [float(guess)]
    self._items : list = args_in.getArg(
      'comps',
      [
        flsa.vFun.default([]),
        flsa.vFun.istype(list),
      ]
    )
    # base class init
    super().__init__(**args_in.restArgs())
    # some calculations
    for c in self._items:
      c.medium = self._medium
    #
    self._H = [0.0, 0.0] *u.m
    self._Q = [0.0, 0.0] *u.m**3/u.h
    self._infodict = {}

  # --------------------------------------------------------------------------
  # PROPERTIES
  @property
  def guess(self) -> list:
    ''' Guess values for nonlinear solver retries.

    Returns:
      list : Guess.
    '''
    return self._guess

  @guess.setter
  def guess(self, value: int | float | list) -> Any:
    ''' Set initial guess values for nonlinear solver retries.

    Args:
      value (int | float | list): Guess.
    '''
    self._guess = value

  @property
  def components(self) -> list:
    ''' Components in the parallel branches.

    Returns:
      list: Component list.
    '''
    return self._items

  def getComp(self, idx: int) -> flsb.Comp_Base:
    ''' Get a branch component by index.

    Args:
      idx (int): Component index.

    Returns:
      flsb.Comp_Base: The component.
    '''
    return self._items[idx]

  def setComp(self, idx: int, item: flsb.Comp_Base) -> Any:
    ''' Replace a branch component by index.

    Args:
      idx (int): Component index.
      item (flsb.Comp_Base): New component.

    Returns:
      flsb.Comp_Base: The new component.
    '''
    self._items[idx] = item
    item.medium = self._medium
    return item

  def addComp(self, item: flsb.Comp_Base) -> Any:
    ''' Append a branch component.

    Args:
      item (flsb.Comp_Base): Component to add.

    Returns:
      flsb.Comp_Base: The added component.
    '''
    self._items.append(item)
    #item.medium = self._medium
    return item

  def getH(self) -> Any:
    ''' Get the last calculated head.

    Returns:
      Any: Head from the last calculation.
    '''
    return self._H

  def getQ(self) -> Any:
    ''' Get the last calculated flow rates.

    Returns:
      Any: Flow rate(s) from the last calculation.
    '''
    return self._Q

  # --------------------------------------------------------------------------
  # PHYSICS
  def calcH(self, Q: int | float | Quantity, sense: int=1, pin: int=1, pout:int=2) -> Any:
    '''Solve branch flows and return common head loss for parallel components.

    Args:
      Q (int | float | Quantity): Total flow rate (default in m3/h).
      sense (int, optional): Flow direction indicator.
      pin (int, optional): Inlet port index.
      pout (int, optional): Outlet port index.

    Returns:
      Any: Common head value for the parallel block.
    '''

    def F(Q: list[float], Qtot: int | float) -> list[float]:
      ''' Nonlinear system of equations for parallel flow split.
      Residuals should converge to zero.

      Args:
          Q (list[float]): guess for flow in each branch (in m3/h)
          Qtot (int | float): total flow (in m3/h)

      Returns:
          list[float]: Residual list with:
            differences in head loss between adjacent branches,
            and the flow balance residual.
      '''
      res = []
      for n in range(top):
        res.append(self._items[n].calcH(Q[n], sense, pin, pout).magnitude - self._items[n+1].calcH(Q[n+1], sense, pin, pout).magnitude)
      res.append(sum(Q) - Qtot)
      return res

    Qmag = abs(flsa.toUnits(Q, u.m**3/u.h).magnitude)
    # number of equations
    n_items = len(self._items)
    top = n_items - 1
    x0_list = [np.full(n_items, g, dtype=float) for g in self._guess]
    last_msg = f'Comp_Parallel "{self._name}".calcH: no convergence.'
    methods = ('hybr', 'lm', 'df-sane')
    # Solve the system of equations with retry guesses
    for x0 in x0_list:
      solved = False
      for method in methods:
        root_res = root(F, x0=x0, args=(Qmag,), method=method)
        self._infodict = {'solver': f'root:{method}', 'result': root_res}
        if not root_res.success:
          msg = str(root_res.message)
          last_msg = msg if msg else f'Comp_Parallel "{self._name}".calcH: root[{method}] failed with status={root_res.status}'
          continue
        result_arr = np.asarray(root_res.x, dtype=float)
        if not np.all(np.isfinite(result_arr)):
          last_msg = f'Comp_Parallel "{self._name}".calcH: invalid root {result_arr}'
          continue
        result = result_arr
        solved = True
        break
      if solved:
        break
    else:
      raise flsa.ConvergenceError(last_msg)
    # process result
    self._Q = result *u.m**3/u.h
    self._H = [0.0] * n_items
    for i, item in enumerate(self._items):
      self._H[i] = item.calcH(result[i], sense, pin, pout)
    return self._H[0]

  # --------------------------------------------------------------------------
  # REPRESENTATION
  def toString(self, detail: int=0) -> str:
    ''' Return string representation.

    Args:
      detail (int, optional): Detail level.

    Returns:
      str: String representation.
    '''
    txt = super().toString(detail)
    txt += f' Sub-Components: ({len(self._items)}):\n'
    if not self._items:
      txt += '  ---\n'
    else:
      idx_w = max(3, len(str(len(self._items))))
      name_w = max(4, max(len(getattr(item, 'name', item.__class__.__name__)) for item in self._items))
      type_w = max(4, max(len(item.__class__.__name__) for item in self._items))
      ports_w = len('1 -> 2')
      header = f'{"idx":>{idx_w}} | {"Comp":<{name_w}} | {"Type":<{type_w}} | {"Dir":<3} | {"Ports":<{ports_w}}'  # pylint: disable=inconsistent-quotes
      txt += '  ' + header + f'\n  {"-" * len(header)}\n'  # pylint: disable=inconsistent-quotes
      for i, item in enumerate(self._items, start=1):
        compstr = getattr(item, 'name', '-')
        txt += f'  {i:>{idx_w}} | {compstr:<{name_w}} | {item.__class__.__name__:<{type_w}} |  →  | 1 -> 2\n'
    return txt

# =============================================================================
# PARALLEL COMBINATION OF EXACT 2 COMPONENTS
# =============================================================================
class Comp_Parallel2 (Comp_Appendage):  # pylint: disable=invalid-name
  ''' Parallel combination of exactly two components.

  Args:
    item (list, optional): List of exactly two Comp_Base components to connect in parallel.
    guess (int | float, optional): Initial flow guess for the solver (in m3/h).
  '''
  # --------------------------------------------------------------------------
  # FIXED PROPERTIES
  _part : str = 'PARALLEL2'
  _prefix : str = 'par2'

  # --------------------------------------------------------------------------
  # INITIALIZE
  def __init__(self, **kwargs: int) -> None:
    # arguments
    args_in = flsa.GetArgs(kwargs)
    guess : float = args_in.getArg(
      'guess',
      [
        flsa.vFun.default(None),
        flsa.vFun.istype(int, float, list, tuple, need=None),
      ]
    )
    if guess is None:
      self._guess = [0.5, 2.0, 10.0, 50.0, 200.0]
    elif isinstance(guess, (list, tuple)):
      self._guess = [float(item) for item in guess]
    else:
      self._guess = [float(guess)]
    self._items : list = args_in.getArg(
      'comps',
      [
          flsa.vFun.default([]),
          flsa.vFun.istype(list, tuple),
      ]
    )
    # base class init
    super().__init__(**args_in.restArgs())
    # some calculations
    for c in self._items:
      c.medium = self._medium
    #
    self._H = [0.0, 0.0] *u.m
    self._Q = [0.0, 0.0] *u.m**3/u.h
    self._infodict = {}

  # --------------------------------------------------------------------------
  # PROPERTIES
  @property
  def guess(self) -> list:
    ''' Guess values for nonlinear solver retries.

    Returns:
      list : Guess.
    '''
    return self._guess

  @guess.setter
  def guess(self, value: int | float | list) -> Any:
    ''' Set initial guess values for nonlinear solver retries.

    Args:
      value (int | float | list): Guess.
    '''
    if value is None:
      self._guess = [0.5, 2.0, 10.0, 50.0, 200.0]
    elif isinstance(value, (list, tuple)):
      self._guess = [float(item) for item in value]
    else:
      self._guess = [float(value)]

  @property
  def components(self) -> list:
    ''' Components in the parallel branches.

    Returns:
      list: Component list.
    '''
    return self._items

  def getComp(self, idx: int) -> flsb.Comp_Base:
    ''' Get a branch component by index.

    Args:
      idx (int): Component index.

    Returns:
      flsb.Comp_Base: The component.
    '''
    return self._items[idx]

  def setComp(self, idx: int, item: flsb.Comp_Base) -> Any:
    ''' Replace a branch component by index; it takes the medium of this component.

    Args:
      idx (int): Component index.
      item (flsb.Comp_Base): New component.

    Returns:
      flsb.Comp_Base: The new component.
    '''
    self._items[idx] = item
    item.medium = self._medium
    return item

  def addComp(self, item: flsb.Comp_Base) -> Any:
    ''' Append a branch component; it takes the medium of this component.

    Args:
      item (flsb.Comp_Base): Component to add.

    Returns:
      flsb.Comp_Base: The added component.
    '''
    self._items.append(item)
    item.medium = self._medium
    return item

  def getH(self) -> Any:
    ''' Get the last calculated head.

    Returns:
      Any: Head from the last calculation.
    '''
    return self._H

  def getQ(self) -> Any:
    ''' Get the last calculated flow rates.

    Returns:
      Any: Flow rate(s) from the last calculation.
    '''
    return self._Q

  # --------------------------------------------------------------------------
  # PHYSICS
  def calcH(self, Q: int | float | Quantity, sense: int=1, pin: int=1, pout:int=2) -> Any:
    '''Solve flow split for two parallel branches and return common head.

    Args:
      Q (int | float | Quantity): Total flow rate (default in m3/h).
      sense (int, optional): Flow direction indicator.
      pin (int, optional): Inlet port index.
      pout (int, optional): Outlet port index.

    Returns:
      Any: Common head value for the two-branch parallel block.
    '''

    def F(Q1: float, Qtot: int | float) -> Any:
      ''' Nonlinear equation for two parallel branches.

      Args:
          Q1 (float): guess for flow in branch 1 (in m3/h)
          Qtot (int | float): total flow (in m3/h)

      Returns:
            float: Head-loss difference between the two branches.
      '''
      H0 = self._items[0].calcH(Q1, sense, pin, pout)
      H1 = self._items[1].calcH(Qtot-Q1, sense, pin, pout)
      return (H0-H1).magnitude

    Qmag = abs(flsa.toUnits(Q, u.m**3/u.h).magnitude)
    # Initial guesses for retry strategy
    x0_list = self._guess
    last_msg = f'Comp_Parallel2 "{self._name}".calcH: no convergence.'
    methods = ('hybr', 'lm', 'df-sane')
    # Solve the system of equations with retry guesses
    for x0 in x0_list:
      solved = False
      for method in methods:
        root_res = root(F, x0=x0, args=(Qmag,), method=method)
        self._infodict = {'solver': f'root:{method}', 'result': root_res}
        if not root_res.success:
          msg = str(root_res.message)
          last_msg = f'Comp_Parallel2 "{self._name}".calcH: {msg}' if msg else f'Comp_Parallel2 "{self._name}".calcH: root[{method}] failed with status={root_res.status}'
          continue
        q_mag = float(root_res.x.flat[0])
        if not np.isfinite(q_mag):
          last_msg = f'Comp_Parallel2 "{self._name}".calcH: invalid root Q={q_mag}'
          continue
        solved = True
        break
      if solved:
        break
    else:
      raise flsa.ConvergenceError(last_msg)
    # process result
    self._Q = [q_mag *u.m**3/u.h, (Qmag - q_mag) *u.m**3/u.h]
    self._H = [self._items[0].calcH(self._Q[0], sense, pin, pout), self._items[1].calcH(self._Q[1], sense, pin, pout)]
    return self._H[0]

  # --------------------------------------------------------------------------
  # REPRESENTATION
  def toString(self, detail: int=0) -> str:
    ''' Return string representation.

    Args:
      detail (int, optional): Detail level.

    Returns:
      str: String representation.
    '''
    txt = super().toString(detail)
    txt += f' Sub-Components: ({len(self._items)}):\n'
    if not self._items:
      txt += '  ---\n'
    else:
      idx_w = max(3, len(str(len(self._items))))
      name_w = max(4, max(len(getattr(item, 'name', item.__class__.__name__)) for item in self._items))
      type_w = max(4, max(len(item.__class__.__name__) for item in self._items))
      ports_w = len('1 -> 2')
      header = f'{"idx":>{idx_w}} | {"Comp":<{name_w}} | {"Type":<{type_w}} | {"Dir":<3} | {"Ports":<{ports_w}}'  # pylint: disable=inconsistent-quotes
      txt += '  ' + header + f'\n  {"-" * len(header)}\n'  # pylint: disable=inconsistent-quotes
      for i, item in enumerate(self._items, start=1):
        compstr = getattr(item, 'name', '-')
        txt += f'  {i:>{idx_w}} | {compstr:<{name_w}} | {item.__class__.__name__:<{type_w}} |  →  | 1 -> 2\n'
    return txt
