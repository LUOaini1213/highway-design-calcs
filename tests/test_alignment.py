"""Alignment checks. Expected values are hand calculations shown in the comments."""
import math

import pytest

from hwcalc import check
from hwcalc.alignment import (Horizontal, Vertical, clothoid_curve, cross_state,
                              superelevation_rate, transition_length)
from hwcalc.run import build_alignment, half_widths, kp


def test_clothoid_elements_hand_calc():
    # R = 300, Ls = 60, deflection 60 deg
    # p = 60^2/(24*300) - 60^4/(2688*300^3) = 0.5 - 0.000179 = 0.499821
    # q = 60/2 - 60^3/(240*300^2) = 30 - 0.01 = 29.99
    # T = (300 + p) tan 30 + q = 173.4936 + 29.99 = 203.4836
    # L = 300 (pi/3 - 2*0.1) + 2*60 = 254.1593 + 120 = 374.1593
    # E = (300 + p)/cos 30 - 300 = 46.9873
    g = clothoid_curve(math.radians(60), 300, 60)
    assert g["beta0"] == pytest.approx(0.1)
    assert g["p"] == pytest.approx(0.499821, abs=1e-6)
    assert g["q"] == pytest.approx(29.99, abs=1e-6)
    assert g["T"] == pytest.approx(203.4836, abs=1e-3)
    assert g["L"] == pytest.approx(374.1593, abs=1e-3)
    assert g["E"] == pytest.approx(46.9873, abs=1e-3)
    assert g["arc"] == pytest.approx(254.1593, abs=1e-3)


@pytest.fixture(scope="module")
def hz(_inputs):
    a = _inputs["alignment"]
    return Horizontal(a["points"], a["curves"])


def test_alignment_closes_on_end_point(hz, _inputs):
    # Integrating tangent - clothoid - arc - clothoid - tangent ... must land on the
    # given end point and on the azimuth of the last tangent.
    pts = _inputs["alignment"]["points"]
    x, y, th, k = hz.at(hz.length)
    assert math.dist((x, y), pts[-1]) < 1e-3
    assert th == pytest.approx(math.atan2(pts[-1][1] - pts[-2][1], pts[-1][0] - pts[-2][0]), abs=1e-9)
    assert k == 0.0


def test_key_point_chainages(hz):
    c1, c2 = hz.curves
    # first PI is 950 m from the start: ZH = 950 - T
    assert c1["ZH"] == pytest.approx(950 - c1["T"])
    assert c1["HZ"] - c1["ZH"] == pytest.approx(c1["L"])
    assert c1["HY"] - c1["ZH"] == pytest.approx(80)
    assert c1["HZ"] - c1["YH"] == pytest.approx(80)
    assert c1["QZ"] == pytest.approx((c1["ZH"] + c1["HZ"]) / 2)
    # distance PI1-PI2 = sqrt(970^2 + 515^2) = 1098.237
    assert c2["ZH"] - c1["HZ"] == pytest.approx(1098.237 - c1["T"] - c2["T"], abs=1e-3)
    assert c1["sign"] == 1.0 and c2["sign"] == -1.0   # left turn, then right turn
    assert hz.length == pytest.approx(c2["HZ"] + math.dist((1920, 515), (2810, 60)) - c2["T"])


def test_point_at_end_of_first_clothoid(hz):
    # Local clothoid coordinates at its end (R = 500, Ls = 80), first tangent along +x:
    # x = Ls - Ls^3/(40 R^2) = 80 - 0.0512 = 79.9488
    # y = Ls^2/(6 R) - Ls^4/(336 R^3) = 2.133333 - 0.000975 = 2.132358 (left = +y)
    c1 = hz.curves[0]
    x, y, th, k = hz.at(c1["HY"])
    assert x - c1["ZH"] == pytest.approx(79.9488, abs=1e-3)
    assert y == pytest.approx(2.132358, abs=1e-4)
    assert th == pytest.approx(0.08)            # beta0 = Ls / (2R)
    assert k == pytest.approx(1 / 500)
    # halfway along the clothoid the curvature is half of 1/R
    assert hz.at(c1["ZH"] + 40)[3] == pytest.approx(1 / 1000)
    # on the first tangent
    assert hz.at(100.0)[:3] == pytest.approx((100.0, 0.0, 0.0))


def test_right_turn_has_negative_curvature(hz):
    c2 = hz.curves[1]
    assert hz.at(c2["QZ"])[3] == pytest.approx(-1 / 250)
    assert hz.at(c2["QZ"])[2] < hz.at(c2["ZH"])[2]   # azimuth decreases on a right turn


def test_vertical_curve_hand_calc():
    # VPIs (0,100) (200,104) (500,98): i1 = +2 %, i2 = -2 %, R = 3000
    # omega = -0.04, L = 120, T = 60, E = 60^2/(2*3000) = 0.6
    v = Vertical([(0, 100), (200, 104), (500, 98)], [3000])
    c = v.curves[0]
    assert (c["L"], c["T"], c["E"]) == pytest.approx((120, 60, 0.6)) and c["kind"] == "crest"
    assert v.elevation(100) == pytest.approx(102.0)           # on the first grade
    assert v.elevation(140) == pytest.approx(102.8)           # start of curve
    assert v.elevation(170) == pytest.approx(103.4 - 0.15)    # x = 30: 30^2/6000 = 0.15
    assert v.elevation(200) == pytest.approx(104 - 0.6)
    assert v.elevation(230) == pytest.approx(103.4 - 0.15)
    assert v.elevation(400) == pytest.approx(100.0)           # on the second grade
    assert v.grade(100) == pytest.approx(0.02)
    assert v.grade(170) == pytest.approx(0.02 - 30 / 3000)
    assert v.grade(200) == pytest.approx(0.0)
    assert v.grade(230) == pytest.approx(-0.01)
    assert v.grade(400) == pytest.approx(-0.02)


def test_sag_curve_lifts_grade_line():
    v = Vertical([(0, 100), (200, 96), (500, 102)], [3000])   # -2 % then +2 %
    assert v.curves[0]["kind"] == "sag"
    assert v.elevation(200) == pytest.approx(96 + 0.6)
    assert v.grade(170) == pytest.approx(-0.01)


def test_superelevation_rate():
    # V = 60: V^2/(127 R) - 0.06
    # R = 250: 0.11339 - 0.06 = 0.05339 -> rounded up to 0.055
    # R = 500: 0.05669 - 0.06 < 0      -> crown slope 0.02
    # R = 125: 0.22677 - 0.06 = 0.167  -> capped at 0.08
    assert superelevation_rate(60, 250, 0.06, 0.02, 0.08) == pytest.approx(0.055)
    assert superelevation_rate(60, 500, 0.06, 0.02, 0.08) == pytest.approx(0.02)
    assert superelevation_rate(60, 125, 0.06, 0.02, 0.08) == pytest.approx(0.08)
    assert superelevation_rate(60, 300, 0.06, 0.02, 0.08) == pytest.approx(0.035)  # 0.03449


def test_transition_length():
    # B = 3.5 + 0.75 = 4.25 m, e = 5.5 %, crown 2 %: rise = 4.25 * 0.075 = 0.31875 m
    # required at 1/175: 55.78 m; the 70 m clothoid gives 70/0.31875 = 219.6
    t = transition_length(4.25, 0.055, 0.02, 70, 1 / 175, 1 / 330)
    assert t["L_required"] == pytest.approx(55.78125)
    assert t["L_adopted"] == 70
    assert t["rate_inverse"] == pytest.approx(219.608, abs=1e-3)
    # e = 2 %: rise = 0.17 m; an 80 m clothoid would give 1/470.6 (flatter than 1/330),
    # so the transition is shortened to floor(0.17*330 / 5)*5 = 55 m -> 1/323.5
    t = transition_length(4.25, 0.02, 0.02, 80, 1 / 175, 1 / 330)
    assert t["L_required"] == pytest.approx(29.75)
    assert t["L_adopted"] == 55
    assert t["rate_inverse"] == pytest.approx(323.53, abs=1e-2)


def test_cross_state_along_curve(hz):
    es, ws, lse, crown = [0.02, 0.055], [0.0, 0.8], [55.0, 70.0], 0.02
    c1, c2 = hz.curves
    assert cross_state(hz, 100.0, es, ws, lse, crown) == (-0.02, 0.02, 0.0, 0.0)
    # curve 2, full superelevation and widening on the circular arc
    assert cross_state(hz, c2["QZ"], es, ws, lse, crown) == pytest.approx((0.055, 0.055, 0.8, -1.0))
    # curve 2, halfway along the entry clothoid: outer = -2 % + 7.5 % / 2 = 1.75 %
    assert cross_state(hz, c2["ZH"] + 35, es, ws, lse, crown) == pytest.approx((0.0175, 0.02, 0.4, -1.0))
    # ... and symmetric on the exit clothoid
    assert cross_state(hz, c2["HZ"] - 35, es, ws, lse, crown) == pytest.approx((0.0175, 0.02, 0.4, -1.0))
    # curve 1: the 55 m transition sits at the end of the 80 m clothoid (starts 25 m in)
    assert cross_state(hz, c1["ZH"] + 20, es, ws, lse, crown)[0] == pytest.approx(-0.02)
    assert cross_state(hz, c1["ZH"] + 52.5, es, ws, lse, crown)[0] == pytest.approx(0.0)
    assert cross_state(hz, c1["HY"], es, ws, lse, crown)[:2] == pytest.approx((0.02, 0.02))


def test_check_helper_and_labels():
    assert check("a", 5, ">=", 5, "x")["ok"] is True
    assert check("a", 4.99, ">=", 5, "x")["ok"] is False
    assert check("a", 5, "<=", 5, "x")["ok"] is True
    assert check("a", 5.01, "<=", 5, "x")["ok"] is False
    assert kp(1947.3634) == "K1+947.363"
    assert kp(5.0) == "K0+005.000"
    assert kp(3000.0) == "K3+000.000"


def test_adopted_design_passes_and_reports_expected_values(computed):
    a = computed[1]["alignment"]
    # every check is met except the minimum resultant gradient (S1 clause 8.5.3), see the next test
    assert len(a["checks"]) == a["checks_total"] == 29 and a["checks_met"] == 28
    assert [c["name"] for c in a["checks"] if not c["ok"]] == ["最小合成坡度 (%)"] and not a["all_ok"]
    assert a["roadbed_width_m"] == 10.0      # 2*3.5 + 2*0.75 + 2*0.75
    # rotation width = lane + hard shoulder = 4.25 m: 4.25 * 0.075 * 175 = 55.78 m (curve 2),
    # 4.25 * 0.04 * 175 = 29.75 m (curve 1, shortened transition of 55 m)
    assert [c["se_length_required_m"] for c in a["curves"]] == [29.75, 55.78]
    assert [c["se_length_adopted_m"] for c in a["curves"]] == [55.0, 70.0]
    limits = {c["name"]: c["limit"] for c in a["checks"]}
    assert limits["曲线1与曲线2间直线长度 (m)"] == 120          # reverse curves: 2 x 60
    assert limits["竖曲线1 半径 (m)"] == 2000                   # crest
    assert limits["竖曲线2 半径 (m)"] == 1500                   # sag
    assert a["vertical_curves"][1]["kind"] == "凹形"
    assert [c["superelevation_pct"] for c in a["curves"]] == [2.0, 5.5]
    assert [c["widening_m"] for c in a["curves"]] == [0.0, 0.8]
    assert a["curves"][0]["direction"] == "左" and a["curves"][1]["direction"] == "右"
    # grades: (110.0-105.2)/350 = 1.371 %, (97.7-110.0)/700 = -1.757 %, 21.3/800 = 2.662 %
    assert a["grades_pct"][:3] == [1.371, -1.757, 2.662]
    # vertical curve 1: omega = -1.757 - 1.371 = -3.129 %, L = 6000 * 0.03129 = 187.71
    assert a["vertical_curves"][0]["L"] == pytest.approx(187.71, abs=0.01)
    assert a["vertical_curves"][0]["kind"] == "凸形"
    # resultant gradient is governed by curve 2: hypot(5.5 %, grade there) < 9.5 %
    assert 5.5 <= a["max_resultant_gradient_pct"] <= 6.2


def test_minimum_resultant_gradient(computed, inputs):
    # curve 2 entry: the outer lane goes from -2 % to +5.5 % over the 70 m from ZH = 1877.363,
    # so it is level at 1877.363 + 70 * 2/7.5 = 1896.03. Vertical curve 3 (R = 5000) starts at
    # 1850 - 100.94 = 1749.06 on +2.6625 %: grade at 1896 = 2.6625 - 100 * 146.94/5000 = -0.276 %
    a = computed[1]["alignment"]
    assert a["min_resultant_gradient_pct"] == 0.28 and a["min_resultant_station"] == "K1+896.000"
    # R = 3500 moves the crest back: the flattest place is then the exit of curve 1, 0.59 %
    inputs["alignment"]["vertical_radii"][2] = 3500
    b = build_alignment(inputs)[4]
    assert b["all_ok"] and b["min_resultant_gradient_pct"] == 0.59


def _failed(inputs):
    return {c["name"] for c in build_alignment(inputs)[4]["checks"] if not c["ok"]}


def test_small_radius_is_flagged(inputs):
    inputs["alignment"]["curves"][1]["R"] = 150     # below the 200 m normal minimum
    inputs["alignment"]["widening_m"][1] = 1.0
    assert "曲线2 圆曲线半径 (m)" in _failed(inputs)


def test_short_clothoid_is_flagged(inputs):
    inputs["alignment"]["curves"][1]["Ls"] = 45     # below 50 m and below the 55.78 m needed
    failed = _failed(inputs)
    assert "曲线2 回旋线长度 (m)" in failed
    assert "曲线2 回旋线长度不小于超高过渡所需长度 (m)" in failed
    assert "曲线2 超高渐变率分母 (不陡于表列值)" in failed


def test_steep_grade_and_small_vertical_radius_are_flagged(inputs):
    inputs["alignment"]["vpis"][1][1] = 127.0       # (127 - 105.2)/350 = 6.23 % > 6 %
    inputs["alignment"]["vertical_radii"][1] = 1200  # sag below 1500 m
    failed = _failed(inputs)
    assert {"最大纵坡 (%)", "最大纵坡不超过坡长限制表的起算坡度 (%)", "竖曲线2 半径 (m)"} <= failed


def test_short_grade_and_flat_grade_are_flagged(inputs):
    inputs["alignment"]["vpis"][1] = [120, 105.4]   # 120 m long at 0.167 %
    failed = _failed(inputs)
    assert {"最小坡长 (m, 按变坡点间距)", "最小纵坡 (%)"} <= failed


def test_short_reverse_tangent_and_short_curve_are_flagged(inputs):
    # move PI2 close to PI1 so that the tangent between the reverse curves is < 2V = 120 m
    inputs["alignment"]["points"][2] = [1340, 207]
    inputs["alignment"]["points"][3] = [2230, -248]
    failed = _failed(inputs)
    assert "曲线1与曲线2间直线长度 (m)" in failed
    inputs["alignment"]["points"][3] = [2330, 207]  # small deflection -> short curve
    assert "曲线2 平曲线长度 (m)" in _failed(inputs)


def test_same_direction_curves_need_the_longer_tangent(inputs):
    # mirror the end point so that both curves turn left: the 6V = 360 m rule applies
    inputs["alignment"]["points"][3] = [2130, 1480]
    checks = {c["name"]: c for c in build_alignment(inputs)[4]["checks"]}
    assert checks["曲线1与曲线2间直线长度 (m)"]["limit"] == 360


def test_widening_goes_on_the_inside_of_the_curve():
    assert half_widths(5.0, 0.8, -1.0) == (5.0, 5.8)   # right turn: right side is inside
    assert half_widths(5.0, 0.8, 1.0) == (5.8, 5.0)    # left turn
    assert half_widths(5.0, 0.0, 0.0) == (5.0, 5.0)
