"""Compute everything from data/inputs.json and write results/ (display-rounded values).

    python -m hwcalc.run
"""
import csv
import json
import math

import numpy as np

from . import RESULTS, check, culvert, load_inputs, pavement, wall
from .alignment import Horizontal, Vertical, cross_state, superelevation_rate, transition_length
from .earthwork import cross_section, mass_haul, station_list, terrain, volumes

KEYS = ("ZH", "HY", "QZ", "YH", "HZ")


def kp(s):
    """Chainage label, e.g. K1+234.567."""
    s = round(s, 3)
    return f"K{int(s // 1000)}+{s % 1000:07.3f}"


def R(x, n=3):
    return round(float(x), n)


def build_alignment(inp):
    a, lim = inp["alignment"], inp["limits"]
    V = a["design_speed_kmh"]
    hz = Horizontal(a["points"], a["curves"])
    vt = Vertical(a["vpis"], a["vertical_radii"])
    B_rot = a["lane_width_m"] + a["hard_shoulder_m"]  # centre line to outer edge of hard shoulder
    es, lse, curves, checks = [], [], [], []
    for i, (c, w) in enumerate(zip(hz.curves, a["widening_m"])):
        e = superelevation_rate(V, c["R"], a["side_friction"], a["crown_slope"], lim["e_max"])
        tl = transition_length(B_rot, e, a["crown_slope"], c["Ls"],
                               1 / lim["se_rate_max_inverse"], 1 / lim["se_rate_min_inverse"])
        es.append(e)
        lse.append(tl["L_adopted"])
        n = i + 1
        curves.append({
            "no": n, "R": c["R"], "Ls": c["Ls"], "deflection_deg": R(math.degrees(c["delta"]), 4),
            "direction": "左" if c["sign"] > 0 else "右",
            "T": R(c["T"]), "L": R(c["L"]), "E": R(c["E"]), "p": R(c["p"]), "q": R(c["q"]),
            "arc": R(c["arc"]),
            **{k: kp(c[k]) for k in KEYS},
            "superelevation_pct": R(e * 100, 1),
            "superelevation_reference_pct": a["superelevation_reference_pct"][i],
            "se_length_required_m": R(tl["L_required"], 2),
            "se_length_adopted_m": R(tl["L_adopted"], 1),
            "se_rate_inverse": R(tl["rate_inverse"], 1), "widening_m": w})
        checks += [
            check(f"曲线{n} 圆曲线半径 (m)", c["R"], ">=", lim["R_min_normal"], "S1 表7.3.2 一般值"),
            check(f"曲线{n} 回旋线长度 (m)", c["Ls"], ">=", lim["Ls_min"], "S1 第7.4.3条第3款附表"),
            check(f"曲线{n} 回旋线长度不小于超高过渡所需长度 (m)", c["Ls"], ">=",
                  R(tl["L_required"], 2), "S1 第7.4.3条、条文说明式(7.3)"),
            check(f"曲线{n} 平曲线长度 (m)", R(c["L"]), ">=", lim["curve_len_normal"],
                  "S1 表7.8.1 一般值"),
            check(f"曲线{n} 超高 (%)", R(e * 100, 1), "<=", R(lim["e_max"] * 100, 1), "S1 表7.5.1"),
            check(f"曲线{n} 超高渐变率分母 (不缓于下限)", R(tl["rate_inverse"], 1), "<=",
                  lim["se_rate_min_inverse"], "S1 第7.5.6条"),
            check(f"曲线{n} 超高渐变率分母 (不陡于表列值)", R(tl["rate_inverse"], 1), ">=",
                  lim["se_rate_max_inverse"], "S1 表7.5.4 (绕中线旋转)"),
        ]
    mid_tangents = [hz.curves[i + 1]["ZH"] - hz.curves[i]["HZ"] for i in range(len(hz.curves) - 1)]
    for i, t in enumerate(mid_tangents):
        same = hz.curves[i]["sign"] == hz.curves[i + 1]["sign"]
        need = (lim["tangent_same_factor"] if same else lim["tangent_reverse_factor"]) * V
        checks.append(check(f"曲线{i + 1}与曲线{i + 2}间直线长度 (m)", R(t), ">=", need,
                            "S1 第7.2.2条"))
    grades = [g * 100 for g in vt.grades]
    glen = [b[0] - a_[0] for a_, b in zip(vt.vpis[:-1], vt.vpis[1:])]
    g_max, g_min = max(abs(g) for g in grades), min(abs(g) for g in grades)
    checks += [
        check("最大纵坡 (%)", R(g_max), "<=", lim["grade_max_pct"], "S1 表8.2.1"),
        check("最小纵坡 (%)", R(g_min), ">=", lim["grade_min_pct"], "S1 第8.2.3条"),
        check("最小坡长 (m, 按变坡点间距)", R(min(glen)), ">=", lim["grade_len_min"], "S1 表8.3.1"),
        check("最大纵坡不超过坡长限制表的起算坡度 (%)", R(g_max), "<=",
              lim["critical_length_from_pct"], "S1 表8.3.2"),
    ]
    vcurves = []
    for j, c in enumerate(vt.curves):
        crest = c["kind"] == "crest"
        vcurves.append({"no": j + 1, "station": kp(c["sta"]), "kind": "凸形" if crest else "凹形",
                        "R": c["R"], "omega_pct": R(c["omega"] * 100), "L": R(c["L"], 2),
                        "T": R(c["T"], 2), "E": R(c["E"])})
        checks += [
            check(f"竖曲线{j + 1} 半径 (m)", c["R"], ">=",
                  lim["crest_R_normal"] if crest else lim["sag_R_normal"], "S1 表8.6.1 一般值"),
            check(f"竖曲线{j + 1} 长度 (m)", R(c["L"], 2), ">=", lim["vcurve_len_normal"],
                  "S1 表8.6.1 一般值"),
        ]
    for a_, b in zip(vt.curves[:-1], vt.curves[1:]):
        if a_["sta"] + a_["T"] > b["sta"] - b["T"]:
            raise ValueError("vertical curves overlap")
    resultant = max(
        math.hypot(vt.grade(s), cross_state(hz, s, es, a["widening_m"], lse, a["crown_slope"])[1])
        for s in np.arange(0, hz.length, 5.0))
    checks.append(check("最大合成坡度 (%)", R(resultant * 100, 2), "<=", lim["resultant_max_pct"],
                        "S1 表8.5.1"))
    # flattest point of either lane: the outer lane passes through 0 % in the superelevation transition
    flattest, s_flat = min(
        (math.hypot(vt.grade(s), slope), float(s)) for s in np.arange(0, hz.length, 1.0)
        for slope in cross_state(hz, s, es, a["widening_m"], lse, a["crown_slope"])[:2])
    checks.append(check("最小合成坡度 (%)", R(flattest * 100, 2), ">=", lim["resultant_min_pct"],
                        "S1 第8.5.3条 (小于该值处须做排水处理)"))
    xe, ye, _, _ = hz.at(hz.length)
    res = {
        "design_speed_kmh": V, "length_m": R(hz.length), "length_km": R(hz.length / 1000, 2),
        "end_label": kp(hz.length),
        "roadbed_width_m": R(a["lanes"] * a["lane_width_m"] + 2 * a["hard_shoulder_m"]
                             + 2 * a["earth_shoulder_m"], 2),
        "lane_width_m": a["lane_width_m"], "lanes": a["lanes"],
        "hard_shoulder_m": a["hard_shoulder_m"], "earth_shoulder_m": a["earth_shoulder_m"],
        "crown_slope_pct": R(a["crown_slope"] * 100, 1), "side_friction": a["side_friction"],
        "closure_error_mm": R(math.dist((xe, ye), a["points"][-1]) * 1000, 2),
        "curves": curves, "mid_tangents_m": [R(t) for t in mid_tangents],
        "grades_pct": [R(g) for g in grades], "grade_lengths_m": [R(x) for x in glen],
        "vertical_curves": vcurves, "max_resultant_gradient_pct": R(resultant * 100, 2),
        "min_resultant_gradient_pct": R(flattest * 100, 2), "min_resultant_station": kp(s_flat),
        "checks": checks, "checks_total": len(checks), "checks_met": sum(c["ok"] for c in checks),
        "all_ok": all(c["ok"] for c in checks)}
    return hz, vt, es, lse, res


def element_name(hz, s):
    for i, c in enumerate(hz.curves):
        if c["ZH"] <= s <= c["HZ"]:
            return f"spiral{i + 1}" if (s < c["HY"] or s > c["YH"]) else f"arc{i + 1}"
    return "tangent"


def half_widths(half, widening, sign):
    """(left, right) formation half widths; widening goes on the inside of the curve
    (sign > 0 is a left turn, so the left side is the inside)."""
    return half + (widening if sign > 0 else 0.0), half + (widening if sign < 0 else 0.0)


def build_tables(inp, hz, vt, es, lse, write=True):
    a, ew = inp["alignment"], inp["earthwork"]
    keys = {}
    for i, c in enumerate(hz.curves):
        for k in KEYS:
            keys[round(c[k], 3)] = f"{k}{i + 1}"
    st = station_list(hz.length, ew["station_interval_m"], keys)
    half = a["lanes"] * a["lane_width_m"] / 2 + a["hard_shoulder_m"] + a["earth_shoulder_m"]
    rows, F, C, H = [], [], [], []
    for s in st:
        x, y, th, _ = hz.at(s)
        outer, inner, w, sign = cross_state(hz, s, es, a["widening_m"], lse, a["crown_slope"])
        zd = vt.elevation(s)
        hl, hr = half_widths(half, w, sign)
        f, c, zg = cross_section(hz, s, inp["terrain"], hl, hr, zd,
                                 ew["fill_slope_m"], ew["cut_slope_m"])
        F.append(f)
        C.append(c)
        H.append(zd - zg)
        rows.append([kp(s), keys.get(s, ""), element_name(hz, s), f"{x:.3f}", f"{y:.3f}",
                     f"{math.degrees(th) % 360:.4f}", f"{zd:.3f}", f"{zg:.3f}", f"{zd - zg:.3f}",
                     f"{vt.grade(s) * 100:.3f}", f"{outer * 100:.2f}", f"{inner * 100:.2f}",
                     f"{w:.2f}"])
    sta = np.array(st)
    vf, vc = volumes(sta, F, C)
    mh = mass_haul(sta, vf, vc, ew["fill_factor"])
    if write:
        with open(RESULTS / "chainage_table.csv", "w", newline="", encoding="utf-8") as fh:
            wr = csv.writer(fh, lineterminator="\n")
            wr.writerow(["chainage", "key_point", "element", "x_m", "y_m",
                         "azimuth_deg_ccw_from_x", "design_elev_m", "ground_elev_m",
                         "fill_height_m", "grade_pct", "outer_lane_slope_pct",
                         "inner_lane_slope_pct", "widening_m"])
            wr.writerows(rows)
        with open(RESULTS / "earthwork_table.csv", "w", newline="", encoding="utf-8") as fh:
            wr = csv.writer(fh, lineterminator="\n")
            wr.writerow(["chainage", "fill_area_m2", "cut_area_m2", "fill_volume_m3",
                         "cut_volume_m3", "mass_ordinate_m3"])
            for i, s in enumerate(st):
                wr.writerow([kp(s), f"{F[i]:.2f}", f"{C[i]:.2f}",
                             f"{vf[i - 1]:.1f}" if i else "0.0",
                             f"{vc[i - 1]:.1f}" if i else "0.0", f"{mh['ordinate'][i]:.1f}"])
    i_hi, i_lo = int(np.argmax(H)), int(np.argmin(H))
    return {
        "stations": len(st), "station_interval_m": ew["station_interval_m"],
        "formation_width_m": R(2 * half, 2), "fill_slope_m": ew["fill_slope_m"],
        "cut_slope_m": ew["cut_slope_m"], "fill_factor": ew["fill_factor"],
        "fill_volume_m3": R(vf.sum(), 0), "cut_volume_m3": R(vc.sum(), 0),
        "net_cut_minus_fill_m3": R(vc.sum() - vf.sum(), 0),
        "mass_final_m3": R(abs(mh["final"]), 0),
        "mass_final_kind": "弃方 (挖余)" if mh["final"] > 0 else "借方 (填缺)",
        "mass_max_m3": R(mh["max"][1], 0), "mass_max_station": kp(mh["max"][0]),
        "mass_min_m3": R(mh["min"][1], 0), "mass_min_station": kp(mh["min"][0]),
        "balance_points": [kp(b) for b in mh["balance_points"]],
        "max_fill_height_m": R(H[i_hi], 2), "max_fill_station": kp(st[i_hi]),
        "max_cut_depth_m": R(-H[i_lo], 2), "max_cut_station": kp(st[i_lo])}


def export_dxf(hz, path):
    import ezdxf

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    for name, color in (("CENTERLINE", 1), ("PI_LINES", 8), ("STATIONS", 3), ("KEYPOINTS", 5)):
        doc.layers.add(name, color=color)
    keys = [c[k] for c in hz.curves for k in KEYS]
    ss = sorted(set([float(v) for v in np.arange(0, hz.length, 5.0)] + [hz.length] + keys))
    msp.add_lwpolyline([hz.at(s)[:2] for s in ss], dxfattribs={"layer": "CENTERLINE"})
    msp.add_lwpolyline(hz.points, dxfattribs={"layer": "PI_LINES"})
    for s in [float(v) for v in np.arange(0, hz.length, 100.0)] + [hz.length]:
        x, y, th, _ = hz.at(s)
        nx, ny = -math.sin(th), math.cos(th)
        msp.add_line((x - 5 * nx, y - 5 * ny), (x + 5 * nx, y + 5 * ny),
                     dxfattribs={"layer": "STATIONS"})
        msp.add_text(kp(s), height=6,
                     dxfattribs={"layer": "STATIONS", "insert": (x + 8 * nx, y + 8 * ny),
                                 "rotation": math.degrees(th) + 90})
    for i, c in enumerate(hz.curves):
        for k in KEYS:
            x, y, th, _ = hz.at(c[k])
            nx, ny = math.sin(th), -math.cos(th)
            msp.add_circle((x, y), 1.5, dxfattribs={"layer": "KEYPOINTS"})
            msp.add_text(f"{k}{i + 1} {kp(c[k])}", height=5,
                         dxfattribs={"layer": "KEYPOINTS", "insert": (x + 8 * nx, y + 8 * ny),
                                     "rotation": math.degrees(th) - 90})
    doc.saveas(path)


def build_pavement(inp):
    p = inp["pavement"]
    d = pavement.design(p)
    t, f, r = d["traffic"], d["fatigue"], d["rutting"]
    zh = {"light": "轻", "medium": "中等", "heavy": "重", "very heavy": "特重", "extra heavy": "极重"}

    def M(x):
        return R(x / 1e6, 3)

    return {
        "design_life_years": p["traffic"]["design_life_years"], "aadtt": p["traffic"]["aadtt"],
        "ddf": p["traffic"]["ddf"], "ldf": p["traffic"]["ldf"],
        "growth_pct": R(p["traffic"]["growth"] * 100, 1),
        "design_axle_kN": p["structure"]["load"]["axle_kN"],
        "cumulative_trucks_million": M(t["cumulative_trucks"]), "load_class": t["load_class"],
        "load_class_zh": zh[t["load_class"]],
        "fleet": [{"name": v["name"], "share_pct": R(v["share"] * 100, 1), "ealf_b4": R(e, 3)}
                  for v, e in zip(p["traffic"]["fleet"], t["vehicle_ealf_asphalt"])],
        "N1_asphalt": R(t["asphalt"]["N1"], 1), "Ne_asphalt_million": M(t["asphalt"]["Ne"]),
        "N1_stabilized": R(t["stabilized"]["N1"], 1),
        "Ne_stabilized_million": M(t["stabilized"]["Ne"]),
        "N1_subgrade": R(t["subgrade"]["N1"], 1), "Ne_subgrade_million": M(t["subgrade"]["Ne"]),
        "layers": [{"name": l["name"], "h_mm": l["h"], "E_MPa": l["E"], "nu": l["nu"]}
                   for l in p["structure"]["layers"]],
        "total_thickness_mm": sum(l["h"] for l in p["structure"]["layers"]),
        "stabilized_modulus_factor": p["structure"]["stabilized_modulus_factor"],
        "subgrade_E_MPa": p["structure"]["subgrade_E"],
        "subgrade_E_min_MPa": p["criteria"]["subgrade_E_min"],
        "subgrade_modulus_ok": d["subgrade_modulus_ok"],
        "sigma_t_by_point_MPa": {k: R(v, 4) for k, v in f["sigma_by_point"].items()},
        "sigma_t_MPa": R(f["sigma_t"], 4),
        "Rs_MPa": [l["Rs"] for l in p["structure"]["layers"] if l["kind"] == "stabilized"][-1],
        "lam_E": R(f["lam_E"], 3), "lam_h": R(f["lam_h"], 4), "kT_ref": p["criteria"]["kT_ref"],
        "kT2": R(f["kT2"], 3), "kc": R(f["kc"], 3), "beta": p["criteria"]["beta"],
        "Nf2_million": M(f["Nf2"]), "fatigue_ratio": R(f["ratio"], 2), "fatigue_ok": f["ok"],
        "T_pef": R(r["T_pef"], 1),
        "sublayers": [{"layer": s["layer"], "h_mm": R(s["h"], 1), "z_mm": R(s["z"], 1),
                       "p_MPa": R(s["p"], 4), "kR": R(s["kR"], 3), "rut_mm": R(s["rut"], 3)}
                      for s in r["sublayers"]],
        "rut_total_mm": R(r["total"], 2), "rut_allowable_mm": r["allowable"], "rut_ok": r["ok"],
        "all_ok": bool(f["ok"] and r["ok"] and d["subgrade_modulus_ok"])}


def build_wall(inp):
    w = inp["retaining_wall"]
    d = wall.design(w)
    checks = [
        check("抗滑动稳定系数 Kc", R(d["Kc"]), ">=", w["Kc_min"], "假定值 (未能核到规范条文)"),
        check("抗倾覆稳定系数 K0", R(d["K0"]), ">=", w["K0_min"], "假定值 (未能核到规范条文)"),
        check("基底合力偏心距 e (m)", R(abs(d["e"])), "<=", R(d["e_limit"]),
              "教材做法: 合力作用在基底中间三分之一内"),
        check("基底最大压应力 (kPa)", R(d["sigma_max"], 1), "<=", w["bearing_allowable_kPa"],
              "假定的地基容许承载力"),
    ]
    return {"height_m": w["height"], "top_width_m": w["top_width"], "base_width_m": w["base_width"],
            "gamma_wall": w["gamma_wall"], "gamma_soil": w["gamma_soil"], "phi_deg": w["phi_deg"],
            "delta_deg": w["delta_deg"], "surcharge_kPa": w["surcharge_kPa"],
            "base_friction": w["base_friction"], "Ka": R(d["Ka"], 4), "h0_m": R(d["h0"]),
            "Ea_kN": R(d["Ea"], 2), "Ex_kN": R(d["Ex"], 2), "Ey_kN": R(d["Ey"], 2),
            "arm_m": R(d["arm_y"]), "W_kN": R(d["W"], 2), "V_kN": R(d["V"], 2),
            "M_res_kNm": R(d["M_res"], 2), "M_ovt_kNm": R(d["M_ovt"], 2),
            "sigma_min_kPa": R(d["sigma_min"], 1), "checks": checks,
            "all_ok": all(c["ok"] for c in checks)}


def lowest_edge(inp, hz, vt, es, lse, s, reach):
    """(elevation, chainage) of the lowest roadbed edge within `reach` metres of chainage s,
    with the lane cross slope carried to the edge."""
    a = inp["alignment"]
    half = a["lanes"] * a["lane_width_m"] / 2 + a["hard_shoulder_m"] + a["earth_shoulder_m"]

    def edge(t):
        _, inner, w, _ = cross_state(hz, t, es, a["widening_m"], lse, a["crown_slope"])
        return vt.elevation(t) - (half + w) * inner

    return min((edge(t), float(t)) for t in np.arange(max(s - reach, 0.0),
                                                      min(s + reach, hz.length) + 0.5, 1.0))


def build_culvert(inp, hz, vt, es, lse):
    c = inp["culvert"]
    d = culvert.design(c)
    s = c["station_m"]
    x, y, _, _ = hz.at(s)
    invert = float(terrain(x, y, inp["terrain"]))
    road = vt.elevation(s)
    edge, s_edge = lowest_edge(inp, hz, vt, es, lse, s, c["freeboard_reach_m"])
    checks = [
        check("涵前水深与净高之比 (进口不淹没)", R(d["hw_over_D"]), "<=", c["hw_over_D_max"], "假定值"),
        check("洞内水面以上净空 (m)", R(d["clearance"]), ">=",
              R(c["box_height"] * c["clearance_ratio_min"]), "假定值 (取净高的一个比例)"),
        check("洞内最大流速 (m/s)", R(d["v_max"], 2), "<=", c["velocity_max"], "假定值"),
        check("涵洞附近路基边缘最低点高出涵前水位 (m)", R(edge - invert - d["headwater"], 2), ">=",
              c["freeboard_m"], "S1 第8.1.2条第3款"),
    ]
    return {"station": kp(s), "return_period_years": c["return_period_years"],
            "catchment_km2": c["catchment_km2"], "flow_length_m": c["flow_length_m"],
            "catchment_slope": c["catchment_slope"],
            "runoff_coefficient": c["runoff_coefficient"],
            "tc_min": R(d["tc_min"], 1), "intensity_mm_h": R(d["intensity"], 1),
            "Q_m3s": R(d["Q"], 2), "box_width_m": c["box_width"], "box_height_m": c["box_height"],
            "barrel_slope_pct": R(c["barrel_slope"] * 100, 1), "manning_n": c["manning_n"],
            "hk_m": R(d["hk"]), "vk_ms": R(d["vk"], 2), "h0_m": R(d["h0"]), "v0_ms": R(d["v0"], 2),
            "slope_kind": "陡坡 (正常水深小于临界水深)" if d["steep_slope"] else "缓坡",
            "headwater_m": R(d["headwater"]), "invert_elev_m": R(invert, 2),
            "road_elev_m": R(road, 2), "lowest_edge_elev_m": R(edge, 2),
            "lowest_edge_station": kp(s_edge), "freeboard_reach_m": c["freeboard_reach_m"],
            "checks": checks,
            "all_ok": all(k["ok"] for k in checks)}


def compute(inp=None, write=False):
    """Return (horizontal alignment, dict of all result blocks)."""
    inp = inp or load_inputs()
    hz, vt, es, lse, al = build_alignment(inp)
    res = {"alignment": al, "earthwork": build_tables(inp, hz, vt, es, lse, write=write),
           "pavement": build_pavement(inp), "retaining_wall": build_wall(inp),
           "culvert": build_culvert(inp, hz, vt, es, lse)}
    return hz, res


def main():
    RESULTS.mkdir(exist_ok=True)
    hz, res = compute(write=True)
    for name, data in res.items():
        (RESULTS / f"{name}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    export_dxf(hz, RESULTS / "alignment.dxf")
    print("results written:", ", ".join(sorted(res)))


if __name__ == "__main__":
    main()
