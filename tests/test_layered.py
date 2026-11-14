"""Validation of the self-written layered elastic solver.

1. closed-form Boussinesq solution for a uniform circular load on a half-space;
2. the governing equations of axisymmetric elasticity, checked by finite
   differences on a single Hankel component with arbitrary coefficients
   (this covers the upward- and downward-decaying terms independently);
3. boundary and interface conditions of a layered system.
"""
import numpy as np
import pytest
from scipy.special import j0

from hwcalc.layered import LayeredSystem

Q, A = 0.7, 106.5


def boussinesq_axis(z, E, nu):
    R = np.hypot(A, z)
    sz = -Q * (1 - z**3 / R**3)
    sr = -Q / 2 * ((1 + 2 * nu) - 2 * (1 + nu) * z / R + z**3 / R**3)
    w = (1 + nu) * Q * A / E * (A / R + (1 - 2 * nu) * (R - z) / A)
    return sz, sr, w


@pytest.mark.parametrize("z", [50.0, 150.0, 300.0])
def test_half_space_matches_boussinesq(z):
    E, nu = 100.0, 0.35
    r = LayeredSystem([(0, E, nu)]).response(Q, A, [(0.0, z)])[0]
    sz, sr, w = boussinesq_axis(z, E, nu)
    assert r["sz"] == pytest.approx(sz, rel=1e-5)
    assert r["sr"] == pytest.approx(sr, rel=1e-4, abs=1e-6)
    assert r["st"] == pytest.approx(sr, rel=1e-4, abs=1e-6)   # sigma_r = sigma_t on the axis
    assert r["w"] == pytest.approx(w, rel=1e-5)
    assert r["tau"] == pytest.approx(0, abs=1e-12) and r["u"] == pytest.approx(0, abs=1e-12)


def test_hand_value_under_centre():
    # z = a: sigma_z = -q (1 - 1/2^1.5) = -0.7 * 0.646447 = -0.452513 MPa
    r = LayeredSystem([(0, 100.0, 0.35)]).response(Q, A, [(0.0, A)])[0]
    assert r["sz"] == pytest.approx(-0.452513, abs=1e-5)


def test_identical_layers_equal_half_space():
    E, nu = 250.0, 0.3
    layered = LayeredSystem([(80, E, nu), (150, E, nu), (0, E, nu)])
    pts = [(0.0, 60.0), (120.0, 200.0), (200.0, 400.0)]
    a = layered.response(Q, A, pts)
    b = LayeredSystem([(0, E, nu)]).response(Q, A, pts, z_min=60.0)
    for x, y in zip(a, b):
        for k in x:
            assert x[k] == pytest.approx(y[k], rel=1e-6, abs=1e-9)


def _component(system, coef, r, z, layer):
    return system.component(np.array([0.012]), coef, r, z, layer)


@pytest.mark.parametrize("layer", [0, 1])
def test_single_component_satisfies_elasticity(layer):
    # arbitrary coefficients; layer 0 is finite (A, C, B, D terms), layer 1 the half-space
    system = LayeredSystem([(300, 1000.0, 0.3), (0, 400.0, 0.4)])
    E, nu = system.E[layer], system.nu[layer]
    coef = np.zeros((1, 2, 4))
    coef[0, 0] = [0.7, -0.4, 1.3, 0.9]
    coef[0, 1] = [-0.8, 0.5, 0.0, 0.0]
    r0, z0, h = 80.0, 120.0 + 300.0 * layer, 1e-3
    f = lambda r, z: {k: v[0] for k, v in _component(system, coef, r, z, layer).items()}
    c = f(r0, z0)
    d_r = {k: (f(r0 + h, z0)[k] - f(r0 - h, z0)[k]) / (2 * h) for k in c}
    d_z = {k: (f(r0, z0 + h)[k] - f(r0, z0 - h)[k]) / (2 * h) for k in c}
    scale = abs(c["sz"]) / r0
    # equilibrium
    assert d_r["sr"] + d_z["tau"] + (c["sr"] - c["st"]) / r0 == pytest.approx(0, abs=1e-6 * scale)
    assert d_r["tau"] + d_z["sz"] + c["tau"] / r0 == pytest.approx(0, abs=1e-6 * scale)
    # Hooke's law with strains from the displacements
    tol = 1e-6 * abs(c["sz"]) / E
    assert d_r["u"] == pytest.approx((c["sr"] - nu * (c["st"] + c["sz"])) / E, abs=tol)
    assert c["u"] / r0 == pytest.approx((c["st"] - nu * (c["sr"] + c["sz"])) / E, abs=tol)
    assert d_z["w"] == pytest.approx((c["sz"] - nu * (c["sr"] + c["st"])) / E, abs=tol)
    assert d_z["u"] + d_r["w"] == pytest.approx(2 * (1 + nu) / E * c["tau"], abs=tol)


def test_surface_and_interface_conditions():
    system = LayeredSystem([(100, 10000.0, 0.25), (200, 10000.0, 0.25), (180, 250.0, 0.35),
                            (0, 50.0, 0.4)])
    m = np.array([0.002, 0.01, 0.05])
    coef = system.solve(m)
    r = 90.0
    top = system.component(m, coef, r, 0.0, 0)
    assert top["sz"] == pytest.approx(-j0(m * r), rel=1e-9)      # unit Hankel load
    assert top["tau"] == pytest.approx(0, abs=1e-9)
    for i, z in enumerate(system.bot[:-1]):
        up = system.component(m, coef, r, z, i)
        dn = system.component(m, coef, r, z, i + 1)
        for k in ("sz", "tau", "w", "u"):                         # bonded interface
            assert up[k] == pytest.approx(dn[k], rel=1e-7, abs=1e-12)
    # the horizontal stress jumps where the modulus changes (layer 2 -> 3) ...
    up, dn = system.component(m, coef, r, 300.0, 1), system.component(m, coef, r, 300.0, 2)
    assert abs(up["sr"][1] - dn["sr"][1]) > 1e-3
    # ... and is continuous where the two layers are identical (layer 1 -> 2)
    up, dn = system.component(m, coef, r, 100.0, 0), system.component(m, coef, r, 100.0, 1)
    assert up["sr"] == pytest.approx(dn["sr"], rel=1e-7, abs=1e-12)


def test_stiff_plate_spreads_load_and_bends():
    soft = LayeredSystem([(0, 50.0, 0.4)])
    plate = LayeredSystem([(300, 10000.0, 0.25), (0, 50.0, 0.4)])
    s = soft.response(Q, A, [(0.0, 300.0)])[0]
    p = plate.response(Q, A, [(0.0, 300.0, 0), (0.0, 300.0, 1)])
    assert abs(p[1]["sz"]) < 0.2 * abs(s["sz"])     # much lower pressure on the subgrade
    assert p[0]["sr"] > 0                           # tension at the bottom of the stiff layer
    assert p[0]["sr"] == pytest.approx(p[0]["st"])  # axis of symmetry


def test_layer_lookup_and_surface_guard():
    system = LayeredSystem([(100, 1.0, 0.3), (200, 1.0, 0.3), (0, 1.0, 0.3)])
    assert [system.layer_of(z) for z in (0, 99.9, 100, 299.9, 300, 1e6)] == [0, 0, 1, 1, 2, 2]
    with pytest.raises(ValueError):
        system.response(Q, A, [(0.0, 0.0)])
