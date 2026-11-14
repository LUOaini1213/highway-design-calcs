"""Earthwork checks with closed-form hand calculations."""
import numpy as np
import pytest

from hwcalc.alignment import Horizontal
from hwcalc.earthwork import (cross_section, mass_haul, section_areas, station_list, terrain,
                              volumes)

O = np.arange(-60, 60.25, 0.5)
FLAT = dict(z0=0.0, sx=0.0, sy=0.0, a1=0.0, l1=1.0, a2=0.0, l2=1.0, l3=1.0)


def test_fill_on_level_ground():
    # 10 m formation, 3 m high, 1:1.5 slopes: A = (10 + 1.5*3) * 3 = 43.5 m2
    fill, cut = section_areas(O, np.zeros_like(O), 3.0, 5, 5, 1.5, 1.0)
    assert fill == pytest.approx(43.5, rel=1e-9) and cut == pytest.approx(0, abs=1e-9)


def test_cut_on_level_ground():
    # 10 m formation, 2 m deep, 1:1 slopes: A = (10 + 1*2) * 2 = 24 m2
    fill, cut = section_areas(O, np.zeros_like(O), -2.0, 5, 5, 1.5, 1.0)
    assert cut == pytest.approx(24.0, rel=1e-9) and fill == pytest.approx(0, abs=1e-9)


def test_side_hill_section():
    # ground z = 0.1 * offset, formation level 0 at the centre, half width 5 m
    # right (ground above): triangle 0.5*5*0.5 = 1.25, plus the slope part:
    #   1:1 cut slope meets the ground after x = 0.5/(1 - 0.1) = 0.5556 -> 0.5*0.5*0.5556 = 0.1389
    #   cut = 1.3889 m2
    # left (ground below): 1.25 + 0.5*0.5*x, x = 0.5/(1/1.5 - 0.1) = 0.8824 -> fill = 1.4706 m2
    fill, cut = section_areas(O, 0.1 * O, 0.0, 5, 5, 1.5, 1.0)
    assert cut == pytest.approx(1.3889, abs=1e-4)
    assert fill == pytest.approx(1.4706, abs=1e-4)


def test_widening_on_one_side_only():
    # same ground mirrored (fill on the right), right half width 6 m:
    # fill = 0.5*6*0.6 + 0.5*0.6*[0.6/(1/1.5 - 0.1)] = 1.8 + 0.3176 = 2.1176; cut unchanged
    fill, cut = section_areas(O, -0.1 * O, 0.0, 5, 6, 1.5, 1.0)
    assert fill == pytest.approx(2.1176, abs=1e-4)
    assert cut == pytest.approx(1.3889, abs=1e-4)


def test_toe_inside_first_grid_cell():
    # very low fill: toe only 0.15 m from the edge (inside one 0.5 m grid cell)
    # A = (10 + 1.5*0.1) * 0.1 = 1.015 m2
    fill, cut = section_areas(O, np.zeros_like(O), 0.1, 5, 5, 1.5, 1.0)
    assert fill == pytest.approx(1.015, rel=1e-9)


def test_slope_that_never_reaches_ground_raises():
    with pytest.raises(ValueError):
        section_areas(O, np.zeros_like(O), 100.0, 5, 5, 1.5, 1.0)


def test_average_end_area_volumes():
    # areas 10, 20, 40 m2 at 0, 20, 30 m: (10+20)/2*20 = 300, (20+40)/2*10 = 300
    vf, vc = volumes(np.array([0.0, 20.0, 30.0]), [10, 20, 40], [0, 4, 0])
    assert list(vf) == pytest.approx([300.0, 300.0])
    assert list(vc) == pytest.approx([40.0, 20.0])


def test_mass_haul_hand_calc():
    # fill 100, 0, 50; cut 0, 150, 0; fill factor 1.1
    # ordinates: 0, -110, +40, -15
    # balance points: 20 + 20*110/150 = 34.667 and 40 + 20*40/55 = 54.545
    st = np.array([0.0, 20.0, 40.0, 60.0])
    mh = mass_haul(st, np.array([100.0, 0, 50]), np.array([0.0, 150, 0]), 1.1)
    assert list(mh["ordinate"]) == pytest.approx([0, -110, 40, -15])
    assert mh["balance_points"] == pytest.approx([34.667, 54.545], abs=1e-3)
    assert mh["max"] == (40.0, pytest.approx(40.0))
    assert mh["min"] == (20.0, pytest.approx(-110.0))
    assert mh["final"] == pytest.approx(-15.0)


def test_station_list():
    assert station_list(50.0, 20.0, [33.3334]) == [0.0, 20.0, 33.333, 40.0, 50.0]


def test_terrain_formula():
    t = dict(z0=100.0, sx=0.004, sy=0.012, a1=7.0, l1=230.0, a2=4.0, l2=160.0, l3=420.0)
    # at the origin: 100 + 7 sin 0 + 4 cos 0 = 104
    assert float(terrain(0.0, 0.0, t)) == pytest.approx(104.0)
    # at (230*pi/2, 0): 100 + 0.004*361.283 + 7*1 + 4 cos(361.283/420) = 111.0535
    assert float(terrain(230 * np.pi / 2, 0.0, t)) == pytest.approx(111.0535, abs=1e-3)
    # pure y slope
    assert float(terrain(0.0, 50.0, {**FLAT, "sy": 0.012})) == pytest.approx(0.6)


def test_cross_section_orientation():
    # Straight line heading +x on a plane rising towards +y (the left side) at 10 %:
    # ground is higher on the left (cut there) and lower on the right (fill there).
    # With the right half widened to 6 m only the fill changes (see the tests above).
    hz = Horizontal([(0, 0), (500, 0)], [])
    t = {**FLAT, "sy": 0.1}
    fill, cut, zg = cross_section(hz, 100.0, t, 5, 6, 0.0, 1.5, 1.0)
    assert zg == pytest.approx(0.0)
    assert fill == pytest.approx(2.1176, abs=1e-4)
    assert cut == pytest.approx(1.3889, abs=1e-4)


def test_adopted_design_quantities_are_consistent(computed):
    e = computed[1]["earthwork"]
    assert e["formation_width_m"] == 10.0
    assert e["net_cut_minus_fill_m3"] == pytest.approx(e["cut_volume_m3"] - e["fill_volume_m3"], abs=1.5)
    # final mass ordinate = cut - 1.1 * fill (borrow when negative)
    final = e["cut_volume_m3"] - 1.1 * e["fill_volume_m3"]
    assert e["mass_final_m3"] == pytest.approx(abs(final), abs=2)
    assert e["mass_final_kind"].startswith("借方" if final < 0 else "弃方")
    assert e["mass_min_m3"] <= 0 <= e["mass_max_m3"]
    assert 3 < e["max_fill_height_m"] < 8 and 3 < e["max_cut_depth_m"] < 8
    # 152 stations at 20 m (0 ... 3020) + end point + 10 curve key points
    assert e["stations"] == 163
