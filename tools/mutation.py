"""Mutation testing: plant one bug at a time and see whether the test suite notices.

    python tools/mutation.py --label first_run     (or: --label final)

Each mutant is a single text replacement in one source file. The suite is run
with `-m "not golden"`, i.e. without the tests that only compare against the
stored results files, so a mutant has to be caught by a hand-calculated check.
Counts are written to results/mutation.json under the given label.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (id, file, original text, mutated text) - the original must occur exactly once
MUTANTS = [
    ("A01 clothoid shift denominator", "hwcalc/alignment.py", "Ls**2 / (24 * R)", "Ls**2 / (12 * R)"),
    ("A02 tangent offset q", "hwcalc/alignment.py", "q = Ls / 2 - Ls**3", "q = Ls / 2 + Ls**3"),
    ("A03 curve length loses one clothoid", "hwcalc/alignment.py", "R * (delta - 2 * beta0) + 2 * Ls", "R * (delta - 2 * beta0) + Ls"),
    ("A04 external distance", "hwcalc/alignment.py", "(R + p) / math.cos(delta / 2) - R", "(R + p) / math.cos(delta / 2) - R - p"),
    ("A05 turn direction", "hwcalc/alignment.py", "sign = 1.0 if d > 0 else -1.0", "sign = 1.0 if d < 0 else -1.0"),
    ("A06 clothoid heading integral", "hwcalc/alignment.py", "ang = th + k0 * u + dk * u**2 / 2", "ang = th + k0 * u + dk * u**2"),
    ("A07 vertical offset", "hwcalc/alignment.py", "math.copysign(x**2 / (2 * c[\"R\"]), c[\"omega\"])", "math.copysign(x**2 / c[\"R\"], c[\"omega\"])"),
    ("A08 vertical curve length", "hwcalc/alignment.py", "L = R * abs(w)", "L = R * abs(w) / 2"),
    ("A09 superelevation constant", "hwcalc/alignment.py", "V**2 / (127.0 * R) - mu", "V**2 / (172.0 * R) - mu"),
    ("A10 superelevation cap ignored", "hwcalc/alignment.py", "return min(max(e, crown), e_max)", "return max(e, crown)"),
    ("A11 transition rise ignores crown", "hwcalc/alignment.py", "rise = B * (e + crown)", "rise = B * e"),
    ("A12 widening not interpolated", "hwcalc/alignment.py", "t_w = min(d / c[\"Ls\"], 1.0)", "t_w = 1.0"),
    ("A13 transition at wrong end of clothoid", "hwcalc/alignment.py", "(d - (c[\"Ls\"] - Lse)) / Lse", "d / Lse"),
    ("A14 grade inside vertical curve", "hwcalc/alignment.py", "(1 if s <= c[\"sta\"] else -1)", "(1 if s >= c[\"sta\"] else -1)"),
    ("E01 fill and cut slope swapped", "hwcalc/earthwork.py", "(-out[mask] / m_fill if fill else out[mask] / m_cut)", "(-out[mask] / m_cut if fill else out[mask] / m_fill)"),
    ("E02 average end area", "hwcalc/earthwork.py", "(np.asarray(fill_areas)[:-1] + np.asarray(fill_areas)[1:]) / 2 * L", "(np.asarray(fill_areas)[:-1] + np.asarray(fill_areas)[1:]) * L"),
    ("E03 mass haul ignores fill factor", "hwcalc/earthwork.py", "np.cumsum(vc - fill_factor * vf)", "np.cumsum(vc - vf)"),
    ("E04 section sampled on the wrong side", "hwcalc/earthwork.py", "gy = y - o * math.cos(th)", "gy = y + o * math.cos(th)"),
    ("E05 cut counted as fill", "hwcalc/earthwork.py", "            if a > 0:\n                fill += a", "            if a < 0:\n                fill += a"),
    ("E06 terrain term", "hwcalc/earthwork.py", "t[\"a1\"] * np.sin(x / t[\"l1\"])", "t[\"a1\"] * np.cos(x / t[\"l1\"])"),
    ("L01 vertical stress kernel", "hwcalc/layered.py", "\"sz\": (1 - nu) * r3 - (2 - nu) * r1", "\"sz\": (1 - nu) * r3 - (2 + nu) * r1"),
    ("L02 tangential stress kernel", "hwcalc/layered.py", "\"st0\": nu * (r3 - r1)", "\"st0\": nu * (r3 + r1)"),
    ("L03 deflection kernel", "hwcalc/layered.py", "(1 - 2 * nu) * r2 - 2 * (1 - nu) * r0", "(1 - 2 * nu) * r2 - (1 - nu) * r0"),
    # L04 in the first run scaled both sides of the u-continuity row by 0.5, which is the same
    # equation (an equivalent mutant, it survived); it was replaced by a real bug for the final run.
    ("L04 interface condition sign", "hwcalc/layered.py", "put(row, i + 1, kb[key] * scale, -1.0)", "put(row, i + 1, kb[key] * scale, 1.0)"),
    ("L05 load transform", "hwcalc/layered.py", "load = q * a * j1(m * a) * wts", "load = q * a * j0(m * a) * wts"),
    ("L06 derivative operator of rising term", "hwcalc/layered.py", "_M2 = np.array([[1.0, -1.0], [0.0, 1.0]])", "_M2 = np.array([[1.0, 1.0], [0.0, 1.0]])"),
    ("P01 single tyre factor", "hwcalc/pavement.py", "1.0 if tyres == \"dual\" else 4.5", "1.0 if tyres == \"dual\" else 1.0"),
    ("P02 group factor dropped", "hwcalc/pavement.py", "c1 = 1.0 if group == \"single\" else c1_table[group]", "c1 = 1.0"),
    ("P03 growth sum", "hwcalc/pavement.py", "((1 + gamma) ** years - 1) / gamma", "(1 + gamma) ** years / gamma"),
    ("P04 days per year", "hwcalc/pavement.py", "return n1, n1 * 365 * growth_sum(gamma, years)", "return n1, n1 * 360 * growth_sum(gamma, years)"),
    ("P05 equivalent modulus", "hwcalc/pavement.py", "+ 3.0 / h / (1 / (E1 * h1)", "+ 1.0 / h / (1 / (E1 * h1)"),
    ("P06 temperature factor exponent", "hwcalc/pavement.py", "k_ref ** (1 + B_h + B_E)", "k_ref ** (B_h + B_E)"),
    ("P07 fatigue reliability term", "hwcalc/pavement.py", "+ kc - 0.57 * beta)", "+ kc + 0.57 * beta)"),
    ("P08 fatigue thickness uses asphalt only", "hwcalc/pavement.py", "kc = c1 * math.exp(c2 * (ha + hb)) + c3", "kc = c1 * math.exp(c2 * ha) + c3"),
    ("P09 rut depth cap", "hwcalc/pavement.py", "ha = min(ha, 200.0)", "ha = min(ha, 2000.0)"),
    ("P10 rut pressure exponent", "hwcalc/pavement.py", "p**1.80", "p**1.08"),
    ("P11 point D position", "hwcalc/pavement.py", "\"D\": (delta + c) / 2", "\"D\": (delta + c) / 3"),
    ("P12 second wheel ignored", "hwcalc/pavement.py", "res[2 * i][key] + res[2 * i + 1][key]", "res[2 * i][key]"),
    ("P13 equivalent temperature", "hwcalc/pavement.py", "mat[\"T_ref_equiv\"] + 0.016 * ha", "mat[\"T_ref_equiv\"] + 0.16 * ha"),
    ("P14 sub-layer depth parameter", "hwcalc/pavement.py", "z = 15.0 if not subs else depth + h / 2", "z = 15.0 if not subs else depth + h"),
    ("P15 fatigue verdict reversed", "hwcalc/pavement.py", "\"ok\": Nf2 >= Ne2}", "\"ok\": Nf2 <= Ne2}"),
    ("P16 stabilized modulus factor not applied", "hwcalc/pavement.py", "(st[\"stabilized_modulus_factor\"] if l[\"kind\"] == \"stabilized\" else 1)", "1"),
    ("W01 Coulomb denominator", "hwcalc/wall.py", "* (1 + root) ** 2)", "* (1 + root))"),
    ("W02 surcharge term", "hwcalc/wall.py", "ka * (1 + 2 * h0 / H)", "ka * (1 + h0 / H)"),
    ("W03 resultant height", "hwcalc/wall.py", "(H + 3 * h0) / (H + 2 * h0)", "(H + 2 * h0) / (H + 2 * h0)"),
    ("W04 triangle lever arm", "hwcalc/wall.py", "x2 = (B - bt) * 2 / 3", "x2 = (B - bt) / 3"),
    ("W05 eccentricity sign", "hwcalc/wall.py", "s_max = V / B * (1 + 6 * e / B)", "s_max = V / B * (1 - 6 * e / B)"),
    ("W06 sliding ignores vertical earth pressure", "hwcalc/wall.py", "V = W1 + W2 + Ey", "V = W1 + W2"),
    ("C01 Kirpich exponent", "hwcalc/culvert.py", "slope**-0.385", "slope**0.385"),
    ("C02 rational formula unit factor", "hwcalc/culvert.py", "C * i_mm_h * area_km2 / 3.6", "C * i_mm_h * area_km2 / 36"),
    ("C03 critical depth exponent", "hwcalc/culvert.py", "** (1 / 3)", "** (1 / 2)"),
    ("C04 hydraulic radius", "hwcalc/culvert.py", "radius = area / (width + 2 * depth)", "radius = area / (width + depth)"),
    ("C05 entrance loss dropped", "hwcalc/culvert.py", "(1 + c[\"entrance_loss\"]) * vk**2", "vk**2"),
    ("C06 steep/mild test reversed", "hwcalc/culvert.py", "steep = h0 < hk", "steep = h0 > hk"),
    ("R01 check relation", "hwcalc/__init__.py", "ok = value >= limit if relation == \">=\" else value <= limit", "ok = value >= limit"),
    ("R02 rotation width without shoulder", "hwcalc/run.py", "B_rot = a[\"lane_width_m\"] + a[\"hard_shoulder_m\"]", "B_rot = a[\"lane_width_m\"]"),
    ("R03 widening on the outside", "hwcalc/run.py", "half + (widening if sign < 0 else 0.0)", "half + (widening if sign > 0 else 0.0)"),
    ("R04 culvert freeboard ignores headwater", "hwcalc/run.py", "R(edge - invert - d[\"headwater\"], 2)", "R(edge - invert, 2)"),
    ("R05 same-direction tangent rule used for reverse curves", "hwcalc/run.py", "same = hz.curves[i][\"sign\"] == hz.curves[i + 1][\"sign\"]", "same = True"),
    ("R06 crest and sag limits swapped", "hwcalc/run.py", "lim[\"crest_R_normal\"] if crest else lim[\"sag_R_normal\"]", "lim[\"sag_R_normal\"] if crest else lim[\"crest_R_normal\"]"),
    ("R07 minimum resultant gradient looks at the inner lane only", "hwcalc/run.py", "a[\"crown_slope\"])[:2])", "a[\"crown_slope\"])[1:2])"),
    ("R08 freeboard measured at the centre line", "hwcalc/run.py", "vt.elevation(t) - (half + w) * inner", "vt.elevation(t)"),
]


def run_suite():
    cmd = [sys.executable, "-m", "pytest", "-x", "-q", "-m", "not golden", "-p", "no:cacheprovider"]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True, choices=["first_run", "final"])
    args = ap.parse_args()

    code, out = run_suite()
    if code != 0:
        sys.exit("the unmutated suite must pass first:\n" + out[-2000:])
    collected = int(re.search(r"(\d+) passed", out).group(1))

    killed, survived = [], []
    for name, rel, old, new in MUTANTS:
        path = ROOT / rel
        raw = path.read_bytes()
        src = raw.decode("utf-8").replace("\r\n", "\n")   # Windows checkouts may use CRLF
        if src.count(old) != 1:
            sys.exit(f"{name}: original text occurs {src.count(old)} times in {rel}")
        try:
            path.write_bytes(src.replace(old, new).encode("utf-8"))
            code, _ = run_suite()
        finally:
            path.write_bytes(raw)
        if code not in (0, 1):
            sys.exit(f"{name}: pytest exit code {code} is not a test result")
        (survived if code == 0 else killed).append(name)
        print(("survived  " if code == 0 else "killed    ") + name, flush=True)

    out_path = ROOT / "results" / "mutation.json"
    data = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    data[args.label] = {"total": len(MUTANTS), "killed": len(killed), "survived": len(survived),
                        "survivors": survived, "tests_collected": collected}
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                        newline="\n")
    print(f"{len(killed)}/{len(MUTANTS)} killed")


if __name__ == "__main__":
    main()
