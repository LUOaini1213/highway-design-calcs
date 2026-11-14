"""Pavement checks. Hand calculations are in the comments."""
import pytest

from hwcalc import pavement as pv
from hwcalc.layered import LayeredSystem

C1 = {"asphalt": {"tandem": 2.1, "tridem": 3.2}, "stabilized": {"tandem": 2.6, "tridem": 3.8},
      "subgrade": {"tandem": 4.2, "tridem": 8.7}}


def test_axle_factors_hand_calc():
    # single axle, dual tyres, 90 kN, b = 4: 0.9^4 = 0.6561
    assert pv.axle_ealf(90, "dual", "single", 4, C1["asphalt"]) == pytest.approx(0.6561)
    # single axle, single tyres, 50 kN, b = 4: 4.5 * 0.5^4 = 0.28125
    assert pv.axle_ealf(50, "single", "single", 4, C1["asphalt"]) == pytest.approx(0.28125)
    # tandem, dual tyres, 85 kN per axle, b = 4: 2.1 * 0.85^4 = 2.1 * 0.52200625 = 1.096213
    assert pv.axle_ealf(85, "dual", "tandem", 4, C1["asphalt"]) == pytest.approx(1.096213, abs=1e-6)
    # tridem, dual tyres, 80 kN, b = 5 (subgrade): 8.7 * 0.8^5 = 8.7 * 0.32768 = 2.850816
    assert pv.axle_ealf(80, "dual", "tridem", 5, C1["subgrade"]) == pytest.approx(2.850816)
    # single axle, dual tyres, 90 kN, b = 13: 0.9^13 = 0.2541866
    assert pv.axle_ealf(90, "dual", "single", 13, C1["stabilized"]) == pytest.approx(0.2541866, abs=1e-7)
    # an axle at the design load counts as exactly one
    assert pv.axle_ealf(100, "dual", "single", 13, C1["stabilized"]) == 1.0


def test_vehicle_and_cumulative_axles_hand_calc():
    truck = [{"load_kN": 50, "tyres": "single", "group": "single"},
             {"load_kN": 85, "tyres": "dual", "group": "tandem"}]
    assert pv.vehicle_ealf(truck, 4, C1["asphalt"]) == pytest.approx(0.28125 + 1.096213, abs=1e-6)
    # growth sum for 5 % over 12 years: (1.05^12 - 1)/0.05 = 15.917127
    assert pv.growth_sum(0.05, 12) == pytest.approx(15.917127, abs=1e-6)
    # 1000 trucks/day, DDF 0.5, LDF 0.8, one vehicle type:
    # N1 = 1000*0.5*0.8*1.377463 = 550.985; Ne = N1 * 365 * 15.917127 = 3,201,090
    n1, ne = pv.cumulative_axles(1000, 0.5, 0.8, [{"share": 1.0, "axles": truck}], 4,
                                 C1["asphalt"], 0.05, 12)
    assert n1 == pytest.approx(550.985, abs=1e-3)
    assert ne == pytest.approx(3.20109e6, rel=1e-5)


def test_combine_layers():
    # identical moduli must give the same modulus back
    assert pv.combine(50, 9000, 50, 9000) == pytest.approx((100, 9000))
    assert pv.combine(30, 9000, 70, 9000) == pytest.approx((100, 9000))
    # 40 mm at 10000 MPa on 60 mm at 11000 MPa:
    # (10000*40^3 + 11000*60^3)/100^3 = 3016
    # 3/100 / (1/(10000*40) + 1/(11000*60)) = 0.03 / 4.015152e-6 = 7471.70
    h, E = pv.combine(40, 10000, 60, 11000)
    assert h == 100 and E == pytest.approx(10487.70, abs=0.01)


def test_temperature_factor_hand_calc():
    # lam_E = 1.14 and lam_h = 0.45 make both exponents' corrections zero:
    # A_E = 0.10*1.14 + 0.89 = 1.004, A_h = 0.73*0.45 + 0.67 = 0.9985 -> kT = 1.002494 * k_ref
    assert pv.kT2(1.41, 1.14, 0.45) == pytest.approx(1.002494 * 1.41, abs=1e-5)
    # lam_E = 2.28, lam_h = 0.9: A_E = 1.118, A_h = 1.327,
    # B_E = 0.15 ln 2 = 0.103972, B_h = 0.44 ln 2 = 0.304985
    # kT = 1.118 * 1.327 * 1.2^1.408957 = 1.483586 * 1.292878 = 1.91809
    assert pv.kT2(1.2, 2.28, 0.9) == pytest.approx(1.91809, abs=2e-4)


def test_stabilized_fatigue_life_hand_calc():
    # sigma/Rs = 0.4/1.6 = 0.25; ha + hb = 300 mm
    # kc = 14 exp(-0.0076*300) - 1.47 = 14 * 0.102284 - 1.47 = -0.038023
    # exponent = 13.24 - 12.52*0.25 - 0.038023 - 0.57*1.04 = 9.479177
    # Nf = 1.0 / 1.5 * 10^9.479177 = 3.01424e9 / 1.5 = 2.00949e9
    nf, kc = pv.stabilized_fatigue_life(0.4, 1.6, 100, 200, 1.04, 1.0, 1.5,
                                        13.24, 12.52, 14.0, -0.0076, -1.47)
    assert kc == pytest.approx(-0.038023, abs=1e-5)
    assert nf == pytest.approx(2.00949e9, rel=2e-4)
    # a 10 % higher stress shortens the life by 10^(12.52*0.025) = 2.0559 times
    nf2, _ = pv.stabilized_fatigue_life(0.44, 1.6, 100, 200, 1.04, 1.0, 1.5,
                                        13.24, 12.52, 14.0, -0.0076, -1.47)
    assert nf / nf2 == pytest.approx(2.0559, abs=2e-3)
    # ka multiplies the life
    nf3, _ = pv.stabilized_fatigue_life(0.4, 1.6, 100, 200, 1.04, 0.8, 1.5,
                                        13.24, 12.52, 14.0, -0.0076, -1.47)
    assert nf3 / nf == pytest.approx(0.8)


def test_rut_factor_hand_calc():
    # ha = 100 mm, z = 15 mm:
    # d1 = -1.35e-4*1e4 + 8.18e-2*100 - 14.5 = -7.67
    # d2 = 8.78e-7*1e4 - 1.5e-3*100 + 0.9 = 0.75878
    # kR = (-7.67 + 0.75878*15) * 0.9731^15 = 3.7117 * 0.664301 = 2.46568
    assert pv.rut_factor(15, 100) == pytest.approx(2.46568, abs=2e-4)
    # z = 50 mm: (-7.67 + 37.939) * 0.9731^50 = 30.269 * 0.255765 = 7.7418
    assert pv.rut_factor(50, 100) == pytest.approx(7.7418, abs=2e-3)
    # asphalt thickness above 200 mm is taken as 200 mm
    assert pv.rut_factor(15, 300) == pv.rut_factor(15, 200)
    assert pv.rut_factor(15, 150) != pv.rut_factor(15, 200)


def test_sublayer_rut_hand_calc():
    # 2.31e-8 * kR * T^2.93 * p^1.8 * Ne^0.48 * (h/h0) * R0 with
    # kR = 1, T = 20 (20^2.93 = 6486.6), p = 0.7 (0.7^1.8 = 0.52623),
    # Ne = 1e6 (1e6^0.48 = 758.58), h/h0 = 20/50, R0 = 2.5
    # = 2.31e-8 * 6486.6 * 0.52623 * 758.58 * 0.4 * 2.5 = 0.059814 mm
    assert pv.sublayer_rut(1.0, 20.0, 0.7, 1e6, 20, 50, 2.5) == pytest.approx(0.059814, rel=2e-4)
    assert pv.sublayer_rut(2.0, 20.0, 0.7, 1e6, 40, 50, 5.0) == pytest.approx(8 * 0.059814, rel=2e-4)


def test_dual_wheel_points_and_superposition():
    pts = pv.dual_wheel_points(106.5, 319.5)
    assert pts == {"A": 0.0, "B": 106.5, "D": 133.125, "C": 159.75}
    system = LayeredSystem([(100, 10000.0, 0.25), (200, 10000.0, 0.25), (0, 50.0, 0.4)])
    dual = pv.dual_response(system, 0.7, 106.5, 319.5, 300.0, 1, "st")
    one = system.response(0.7, 106.5, [(0.0, 300.0, 1), (159.75, 300.0, 1), (319.5, 300.0, 1)])
    assert dual["C"] == pytest.approx(2 * one[1]["st"])              # mid-way: two equal shares
    assert dual["A"] == pytest.approx(one[0]["st"] + one[2]["st"])   # under one wheel


@pytest.fixture(scope="module")
def design(_inputs):
    return pv.design(_inputs["pavement"])


def test_design_traffic(design, _inputs):
    t = design["traffic"]
    # trucks in the design lane: 365 * 1500 * 0.55 * 1.0 * 15.917127 = 4.793e6 -> medium (4 to 8)
    assert t["cumulative_trucks"] == pytest.approx(4.79304e6, rel=1e-5)
    assert t["load_class"] == "medium"
    # per-vehicle factors (b = 4), e.g. two-axle truck: 4.5*0.35^4 + 0.9^4 = 0.067528 + 0.6561
    assert t["vehicle_ealf_asphalt"][1] == pytest.approx(0.723628, abs=1e-6)
    # fleet average: 0.25*0.5248 + 0.45*0.723628 + 0.2*1.377463 + 0.1*3.100246 = 1.042350
    # N1 = 1500 * 0.55 * 1.04235 = 859.94
    assert t["asphalt"]["N1"] == pytest.approx(859.94, abs=0.02)
    assert t["asphalt"]["Ne"] == pytest.approx(859.94 * 365 * 15.917127, rel=1e-4)
    assert t["stabilized"]["b"] == 13 and t["subgrade"]["b"] == 5
    assert t["stabilized"]["Ne"] < t["asphalt"]["Ne"] < t["subgrade"]["Ne"]


@pytest.mark.parametrize("aadtt,expected", [(1200, "light"), (2600, "heavy"), (6000, "very heavy"),
                                            (16000, "extra heavy")])
def test_traffic_class_boundaries(_inputs, aadtt, expected):
    # cumulative trucks = aadtt * 0.55 * 365 * 15.917 = aadtt * 3195.4
    # 1200 -> 3.83e6, 2600 -> 8.31e6, 6000 -> 19.17e6, 16000 -> 51.1e6
    import copy
    p = copy.deepcopy(_inputs["pavement"])
    p["traffic"]["aadtt"] = aadtt
    p["structure"]["layers"] = p["structure"]["layers"][:3]   # keep the run short
    assert pv.design(p)["traffic"]["load_class"] == expected


def test_design_fatigue_check(design):
    f = design["fatigue"]
    assert f["sigma_t"] == max(f["sigma_by_point"].values())
    assert 0.3 < f["sigma_t"] < 1.0 and all(v > 0 for v in f["sigma_by_point"].values())
    # equivalent surface: the two asphalt layers (see test_combine_layers)
    assert (f["ha_eq"], f["Ea_eq"]) == pytest.approx((100, 10487.70), abs=0.01)
    # equivalent base: 200 mm at 20000*0.5 = 10000 MPa on 180 mm at 250 MPa
    # (10000*200^3 + 250*180^3)/380^3 = 1484.51; 3/380 / (1/2e6 + 1/45000) = 347.45
    assert (f["hb_eq"], f["Eb_eq"]) == pytest.approx((380, 1831.96), abs=0.05)
    assert f["lam_h"] == pytest.approx(100 / 380)
    # kc for ha + hb = 100 + 200 (the granular subbase is not counted): -0.038023
    assert f["kc"] == pytest.approx(-0.038023, abs=1e-5)
    assert f["ok"] is True and f["ratio"] == pytest.approx(f["Nf2"] / f["Ne2"])
    assert f["Ne2"] == design["traffic"]["stabilized"]["Ne"]


def test_design_rutting_check(design):
    r = design["rutting"]
    # equivalent temperature: 23.3 + 0.016 * 100 = 24.9
    assert r["T_pef"] == pytest.approx(24.9)
    subs = r["sublayers"]
    # 40 mm surface layer in 2 x 20 mm, 60 mm lower layer in 3 x 20 mm (limit 25 mm)
    assert [s["h"] for s in subs] == pytest.approx([20, 20, 20, 20, 20])
    assert [s["z"] for s in subs] == pytest.approx([15, 30, 50, 70, 90])
    assert subs[0]["p"] == 0.7                              # contact pressure at the surface
    ps = [s["p"] for s in subs]
    assert all(a > b > 0.3 for a, b in zip(ps, ps[1:]))     # vertical stress decays with depth
    assert r["total"] == pytest.approx(sum(s["rut"] for s in subs))
    # first sub-layer by hand: 2.31e-8 * 2.46568 * 24.9^2.93 * 0.7^1.8 * Ne^0.48 * 0.4 * 2.5
    ne = design["traffic"]["asphalt"]["Ne"]
    assert subs[0]["rut"] == pytest.approx(
        2.31e-8 * 2.46568 * 24.9**2.93 * 0.52623 * ne**0.48 * 0.4 * 2.5, rel=1e-3)
    assert subs[2]["layer"].startswith("AC-20") and r["ok"] is True
    assert r["total"] <= r["allowable"] == 20


def test_thinner_base_gives_higher_stress_and_shorter_life(_inputs, design):
    import copy
    p = copy.deepcopy(_inputs["pavement"])
    p["structure"]["layers"][2]["h"] = 150
    thin = pv.design(p)["fatigue"]
    assert thin["sigma_t"] > design["fatigue"]["sigma_t"]
    assert thin["Nf2"] < design["fatigue"]["Nf2"]


def test_subgrade_modulus_requirement(_inputs):
    import copy
    p = copy.deepcopy(_inputs["pavement"])
    p["structure"]["subgrade_E"] = 35
    assert pv.design(p)["subgrade_modulus_ok"] is False
