'''Tests for fluidsolve.comp_double_wall.'''

# PYLINT DIRECTIVES
# pylint: disable=invalid-name,missing-class-docstring,missing-function-docstring,protected-access

import math
import pytest
import fluidsolve.comp_double_wall as mod
import fluidsolve.comp_resist as res

u = mod.u
Q = 10 * u.m**3 / u.h

def _tube(**kw):
  return mod.Comp_DWTube(L=5, Di_out=80, Do_in=100, medium='water', **kw)

def test_geometry() -> None:
  c = _tube()
  assert c.Dh.to(u.mm).magnitude == pytest.approx(20.0)
  assert c.Aflow.to(u.m**2).magnitude == pytest.approx(math.pi / 4 * (0.1**2 - 0.08**2))
  assert c.kappa == pytest.approx(0.8)

@pytest.mark.parametrize('di,do', [(100, 100), (120, 100), (0, 100)])
def test_invalid_diameters(di, do) -> None:
  with pytest.raises(ValueError):
    mod.Comp_DWTube(L=1, Di_out=di, Do_in=do)

def test_diameter_setter_rejects_invalid() -> None:
  c = _tube()
  with pytest.raises(ValueError):
    c.Di_out = 150
  assert c.Di_out.to(u.mm).magnitude == pytest.approx(80.0)

def test_phi_limits() -> None:
  assert mod.Comp_DWTube(L=1, Di_out=1e-9, Do_in=100).phi == pytest.approx(1.0, abs=0.05)
  assert mod.Comp_DWTube(L=1, Di_out=99.99, Do_in=100).phi == pytest.approx(1.5, abs=1e-2)

def test_laminar_friction_matches_closed_form() -> None:
  c = mod.Comp_DWTube(L=1, Di_out=80, Do_in=100, medium='water')
  q = 0.01 * u.m**3 / u.h
  Re = (c.calcV(q) * c.Dh * c._medium.rho / c._medium.mu).to_base_units().magnitude
  assert Re < 2000
  assert float(c.calcFd(q)) == pytest.approx(64 * c.phi / Re, rel=1e-3)

def test_tube_head_matches_hand_calc() -> None:
  c = _tube()
  fd = float(c.calcFd(Q))
  v = c.calcV(Q).to(u.m/u.s).magnitude
  expected = fd * (5 / 0.02) * v**2 / (2 * 9.80665)
  assert c.calcH(Q).to(u.m).magnitude == pytest.approx(-expected, rel=1e-3)

def test_tube_static_head() -> None:
  c = _tube(Hs_pos=2)
  assert c.calcH(0 * u.m**3 / u.h).to(u.m).magnitude == pytest.approx(2.0)
  assert c.Hs == 2 * u.m

def test_zero_flow() -> None:
  assert _tube().calcH(0 * u.m**3 / u.h).to(u.m).magnitude == pytest.approx(0.0)
  b = mod.Comp_DWBend(Di_out=80, Do_in=100)
  assert b.calcK(0 * u.m**3 / u.h, 1) == 0.0

def test_bend_k_scales_with_n() -> None:
  b1 = mod.Comp_DWBend(n=1, Di_out=80, Do_in=100)
  b3 = mod.Comp_DWBend(n=3, Di_out=80, Do_in=100)
  assert b3.calcK(Q, 1) == pytest.approx(3 * b1.calcK(Q, 1))
  assert b1.calcK(Q, 1) > 0

def test_bend_properties() -> None:
  b = mod.Comp_DWBend(Di_out=80, Do_in=100, R=2.0)
  assert b.R == 2.0
  assert b.A.to(u.degrees).magnitude == pytest.approx(90.0)

def test_bend_long() -> None:
  b = mod.Comp_DWBendLong(n=2, Di_out=80, Do_in=100, Lu=200)
  assert b.calcK(Q, 1) > 0
  assert b.calcH(Q).to(u.m).magnitude < 0

def test_annulus_velocity_not_circular_pipe() -> None:
  dw = mod.Comp_DWBend(Di_out=80, Do_in=100)
  assert dw.calcV(Q).magnitude > res.flsu.Qtov(Q, dw.Do_in).magnitude

def test_to_string() -> None:
  assert 'Dh' in _tube().toString(1)

def test_bypass_outlet_hose_inlet() -> None:
  q = 0.5 * u.m**3 / u.h
  out = mod.Comp_DWOutlet(D=10)
  inl = mod.Comp_DWInlet(D=10)
  hose = mod.Comp_DWHose(L=2, D=10)
  assert out.calcK(q, 1) == pytest.approx(0.57)
  assert inl.calcK(q, 1) == pytest.approx(1.0)
  assert inl.calcK(q, -1) == pytest.approx(0.57)
  total = res.Comp_Serial(comps=[out, hose, inl]).calcH(q)
  assert total.to(u.m).magnitude < out.calcH(q).to(u.m).magnitude

def test_hose_extra_loss() -> None:
  q = 0.5 * u.m**3 / u.h
  plain = mod.Comp_DWHose(L=2, D=10)
  extra = mod.Comp_DWHose(L=2, D=10, K_extra=2.0)
  assert extra.calcK(q, 1) == pytest.approx(plain.calcK(q, 1) + 2.0)
  assert extra.calcH(q).to(u.m).magnitude < plain.calcH(q).to(u.m).magnitude
  assert extra.calcH(0 * u.m**3 / u.h).to(u.m).magnitude == pytest.approx(0.0)
