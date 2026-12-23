"""Retaining wall and culvert checks with hand calculations."""
import math

import pytest

from hwcalc import culvert, wall

rad = math.radians


def test_coulomb_reduces_to_rankine():
    # smooth vertical back, level fill: Ka = tan^2(45 - phi/2); phi = 30 -> 1/3
    assert wall.coulomb_ka(rad(30), 0.0) == pytest.approx(1 / 3)
    assert wall.coulomb_ka(rad(35), 0.0) == pytest.approx(math.tan(rad(27.5)) ** 2)


def test_coulomb_hand_values():
    # phi = 30, delta = 20, vertical back, level fill:
    # sqrt(sin50 sin30 / cos20) = sqrt(0.766044*0.5/0.939693) = 0.638441
    # Ka = cos^2 30 / (cos20 * 1.638441^2) = 0.75 / (0.939693 * 2.684489) = 0.29731
    assert wall.coulomb_ka(rad(30), rad(20)) == pytest.approx(0.29731, abs=1e-5)
    # phi = 35, delta = 17.5: sqrt(sin52.5 sin35 / cos17.5) = sqrt(0.793353*0.573576/0.953717) = 0.690750
    # Ka = 0.671010 / (0.953717 * 1.690750^2) = 0.671010 / 2.726331 = 0.24612
    assert wall.coulomb_ka(rad(35), rad(17.5)) == pytest.approx(0.24612, abs=1e-5)
    # sloping backfill increases the pressure, a back leaning into the fill increases it too
    assert wall.coulomb_ka(rad(35), rad(17.5), 0.0, rad(10)) > 0.24612
    assert wall.coulomb_ka(rad(35), rad(17.5), rad(10), 0.0) > 0.24612
    # phi = 30, delta = 0, alpha = 0, beta = 30 (fill at the angle of repose): Ka = cos^2 30 = 0.75
    assert wall.coulomb_ka(rad(30), 0.0, 0.0, rad(30)) == pytest.approx(0.75)


def test_wall_design_hand_calc(_inputs):
    d = wall.design(_inputs["retaining_wall"])
    # h0 = 10/19 = 0.5263 m
    # Ea = 0.5*19*5^2*0.24612*(1 + 2*0.5263/5) = 58.454 * 1.21053 = 70.76 kN/m
    # arm = 5/3 * (5 + 1.5789)/(5 + 1.0526) = 1.6667 * 1.08696 = 1.8116 m
    # Ex = 70.76 cos 17.5 = 67.49, Ey = 70.76 sin 17.5 = 21.28
    # W1 = 23*1.0*5 = 115 at 2.0 m; W2 = 23*0.5*1.5*5 = 86.25 at 1.0 m; V = 222.53
    # M_res = 230 + 86.25 + 21.28*2.5 = 369.45; M_ovt = 67.49*1.8116 = 122.26
    # Kc = 0.4*222.53/67.49 = 1.319; K0 = 369.45/122.26 = 3.022
    # e = 1.25 - (369.45 - 122.26)/222.53 = 0.139 m; B/6 = 0.4167
    # sigma_max = 222.53/2.5 * (1 + 6*0.139/2.5) = 89.01 * 1.3336 = 118.7 kPa
    assert d["h0"] == pytest.approx(0.5263, abs=1e-4)
    assert d["Ea"] == pytest.approx(70.76, abs=0.01)
    assert d["arm_y"] == pytest.approx(1.8116, abs=1e-3)
    assert d["Ex"] == pytest.approx(67.49, abs=0.01) and d["Ey"] == pytest.approx(21.28, abs=0.01)
    assert d["W"] == pytest.approx(201.25) and d["V"] == pytest.approx(222.53, abs=0.01)
    assert d["M_res"] == pytest.approx(369.45, abs=0.02)
    assert d["M_ovt"] == pytest.approx(122.26, abs=0.02)
    assert d["Kc"] == pytest.approx(1.319, abs=1e-3)
    assert d["K0"] == pytest.approx(3.022, abs=2e-3)
    assert d["e"] == pytest.approx(0.139, abs=1e-3) and d["e_limit"] == pytest.approx(2.5 / 6)
    assert d["sigma_max"] == pytest.approx(118.7, abs=0.15)
    assert d["sigma_min"] == pytest.approx(2 * 222.53 / 2.5 - 118.7, abs=0.15)


def test_wall_without_surcharge_and_narrow_base(inputs):
    w = inputs["retaining_wall"]
    w["surcharge_kPa"] = 0.0
    d = wall.design(w)
    assert d["arm_y"] == pytest.approx(5 / 3)                 # triangular pressure diagram
    assert d["Ea"] == pytest.approx(0.5 * 19 * 25 * 0.24612, abs=0.01)
    w["surcharge_kPa"], w["base_width"] = 10.0, 2.2
    # V = 115 + 23*0.5*1.2*5 + 21.28 = 205.28; Kc = 0.4*205.28/67.49 = 1.217 < 1.3
    assert wall.design(w)["Kc"] == pytest.approx(1.217, abs=1e-3)


def test_wall_result_block_flags_failure(inputs):
    from hwcalc.run import build_wall
    assert build_wall(inputs)["all_ok"] is True
    inputs["retaining_wall"]["base_width"] = 2.2
    res = build_wall(inputs)
    assert res["all_ok"] is False
    assert [c["ok"] for c in res["checks"]] == [False, True, True, True]


def test_kirpich_and_rational_hand_calc():
    # tc = 0.0195 * 1600^0.77 * 0.03^-0.385 = 0.0195 * 293.2 * 3.857 = 22.05 min
    assert culvert.kirpich_tc_min(1600, 0.03) == pytest.approx(22.05, abs=0.05)
    # i = 1500 / (22.05 + 12)^0.75 = 1500 / 14.096 = 106.4 mm/h
    assert culvert.intensity_mm_h(22.05, 1500, 12, 0.75) == pytest.approx(106.4, abs=0.1)
    # Q = 0.5 * 72 mm/h * 1 km2 / 3.6 = 10 m3/s
    assert culvert.rational_q(0.5, 72, 1.0) == pytest.approx(10.0)


def test_open_channel_hand_calc():
    # critical depth 1.0 m in a 2 m wide box needs Q = 2 * sqrt(9.81) = 6.26418 m3/s
    assert culvert.critical_depth(2 * math.sqrt(9.81), 2.0) == pytest.approx(1.0)
    # Manning: b = 2, h = 1, n = 0.02, S = 0.01: A = 2, R = 0.5,
    # Q = 2 * 0.5^(2/3) * 0.1 / 0.02 = 2 * 0.629961 * 5 = 6.29961 m3/s
    assert culvert.manning_q(2.0, 1.0, 0.02, 0.01) == pytest.approx(6.29961, abs=1e-5)
    assert culvert.normal_depth(6.29961, 2.0, 0.02, 0.01) == pytest.approx(1.0, abs=1e-5)


def test_culvert_design(_inputs):
    c = _inputs["culvert"]
    d = culvert.design(c)
    # Q = 0.55 * 106.4 * 0.85 / 3.6 = 13.82 m3/s
    assert d["Q"] == pytest.approx(13.82, abs=0.02)
    # hk = ((13.82/3)^2 / 9.81)^(1/3) = (2.1632)^(1/3) = 1.293 m; vk = 13.82/(3*1.293) = 3.56
    assert d["hk"] == pytest.approx(1.293, abs=2e-3)
    assert d["vk"] == pytest.approx(3.56, abs=0.01)
    # at critical flow vk^2 = g hk, so headwater = hk + 1.5 * hk/2 = 1.75 hk
    assert d["headwater"] == pytest.approx(1.75 * d["hk"])
    assert d["hw_over_D"] == pytest.approx(d["headwater"] / 2.5)
    # normal depth satisfies Manning and is below critical on the 1 % slope (steep)
    assert culvert.manning_q(3.0, d["h0"], 0.015, 0.01) == pytest.approx(d["Q"], rel=1e-6)
    assert d["steep_slope"] is True and d["h0"] < d["hk"]
    assert d["clearance"] == pytest.approx(2.5 - d["hk"])
    assert d["v_max"] == pytest.approx(d["v0"]) and d["v0"] == pytest.approx(d["Q"] / 3 / d["h0"])


def test_mild_slope_uses_normal_depth(inputs):
    c = inputs["culvert"]
    c["barrel_slope"] = 0.001
    d = culvert.design(c)
    assert d["steep_slope"] is False and d["h0"] > d["hk"]
    assert d["clearance"] == pytest.approx(2.5 - d["h0"])
    assert d["v_max"] == pytest.approx(d["vk"])


def test_culvert_sits_at_the_low_point_of_the_ground(computed, _inputs):
    from hwcalc.earthwork import terrain
    hz, s = computed[0], _inputs["culvert"]["station_m"]
    ground = [float(terrain(*hz.at(s + d)[:2], _inputs["terrain"])) for d in range(-300, 301)]
    assert ground.index(min(ground)) == 300


def test_culvert_result_block(computed, inputs):
    from hwcalc.run import build_alignment, build_culvert
    c = computed[1]["culvert"]
    assert c["all_ok"] and c["station"] == "K1+063.000"
    # freeboard check: lowest roadbed edge nearby - invert - headwater. Vertical curve 2 (R = 4000)
    # is level at 961.61 + 4000 * 0.0175714 = 1031.9; elevation there 98.636, edge 5 m * 2 % lower
    assert c["lowest_edge_elev_m"] == pytest.approx(98.536, abs=0.006)
    assert c["lowest_edge_station"] == "K1+032.000"
    assert c["checks"][3]["value"] == pytest.approx(c["lowest_edge_elev_m"] - c["invert_elev_m"] - c["headwater_m"], abs=0.011)
    assert c["checks"][1]["limit"] == 0.625          # 0.25 * 2.5 m
    # a 2 m wide box is too small: velocity and headwater checks fail
    inputs["culvert"]["box_width"] = 1.5
    small = build_culvert(inputs, *build_alignment(inputs)[:4])
    assert small["all_ok"] is False and small["checks"][0]["ok"] is False
