"""Asphalt pavement: traffic loading, trial structure and the two checks that
apply to an asphalt surface on a chemically stabilized base with a granular subbase."""
import math

from .layered import LayeredSystem


def axle_ealf(load_kN, tyres, group, b, c1_table, design_axle=100.0):
    """Equivalent axle load factor of one axle group: n-axle groups are entered
    once with the load per single axle.  EALF = c1 * c2 * (P / Ps)^b."""
    c1 = 1.0 if group == "single" else c1_table[group]
    c2 = 1.0 if tyres == "dual" else 4.5
    return c1 * c2 * (load_kN / design_axle) ** b


def vehicle_ealf(axles, b, c1_table):
    return sum(axle_ealf(a["load_kN"], a["tyres"], a["group"], b, c1_table) for a in axles)


def growth_sum(gamma, years):
    """Sum over the design life of (1 + gamma)^k, k = 0..years-1."""
    return ((1 + gamma) ** years - 1) / gamma


def cumulative_axles(aadtt, ddf, ldf, fleet, b, c1_table, gamma, years):
    """N1 (design-lane equivalent axles per day, first year) and Ne (design life)."""
    per_truck = sum(v["share"] * vehicle_ealf(v["axles"], b, c1_table) for v in fleet)
    n1 = aadtt * ddf * ldf * per_truck
    return n1, n1 * 365 * growth_sum(gamma, years)


def combine(h1, E1, h2, E2):
    """Equivalent thickness and modulus of two stacked layers."""
    h = h1 + h2
    E = (E1 * h1**3 + E2 * h2**3) / h**3 + 3.0 / h / (1 / (E1 * h1) + 1 / (E2 * h2))
    return h, E


def kT2(k_ref, lam_E, lam_h):
    """Temperature factor for fatigue of the chemically stabilized layer."""
    A_E = 0.10 * lam_E + 0.89
    A_h = 0.73 * lam_h + 0.67
    B_E = 0.15 * math.log(lam_E / 1.14)
    B_h = 0.44 * math.log(lam_h / 0.45)
    return A_h * A_E * k_ref ** (1 + B_h + B_E)


def stabilized_fatigue_life(sigma_t, Rs, ha, hb, beta, ka, kt2, a, b, c1, c2, c3):
    """Fatigue life of the chemically stabilized layer (axle repetitions)."""
    kc = c1 * math.exp(c2 * (ha + hb)) + c3
    return ka / kt2 * 10 ** (a - b * sigma_t / Rs + kc - 0.57 * beta), kc


def rut_factor(z, ha):
    """Overall correction factor k_R of a sub-layer at depth parameter z (mm)."""
    ha = min(ha, 200.0)
    d1 = -1.35e-4 * ha**2 + 8.18e-2 * ha - 14.50
    d2 = 8.78e-7 * ha**2 - 1.50e-3 * ha + 0.90
    return (d1 + d2 * z) * 0.9731**z


def sublayer_rut(kR, T_pef, p, Ne, h, h0, R0):
    """Permanent deformation of one asphalt sub-layer (mm)."""
    return 2.31e-8 * kR * T_pef**2.93 * p**1.80 * Ne**0.48 * (h / h0) * R0


def dual_wheel_points(delta, spacing):
    """Offsets of points A, B, D, C from the centre of one wheel, along the axle:
    A wheel centre, B wheel edge, C mid-way between the wheels, D mid-way between B and C."""
    c = spacing / 2
    return {"A": 0.0, "B": delta, "D": (delta + c) / 2, "C": c}


def dual_response(system, q, delta, spacing, z, layer, key):
    """Sum of the two wheels' contributions of `key` at A, B, D, C at depth z."""
    pts = dual_wheel_points(delta, spacing)
    rs = []
    for y in pts.values():
        rs += [(abs(y), z, layer), (abs(spacing - y), z, layer)]
    res = system.response(q, delta, rs)
    return {name: res[2 * i][key] + res[2 * i + 1][key] for i, name in enumerate(pts)}


def design(p):
    """Run the whole pavement calculation from the 'pavement' block of the inputs."""
    tr, st, mat = p["traffic"], p["structure"], p["criteria"]
    years, gamma = tr["design_life_years"], tr["growth"]
    c1 = tr["c1"]
    out = {"traffic": {}}
    trucks = 365 * tr["aadtt"] * tr["ddf"] * tr["ldf"] * growth_sum(gamma, years)
    classes = tr["class_bounds_million"]
    names = ["light", "medium", "heavy", "very heavy", "extra heavy"]
    out["traffic"]["cumulative_trucks"] = trucks
    out["traffic"]["load_class"] = names[sum(trucks / 1e6 >= b for b in classes)]
    for key, b, tab in (("asphalt", 4, c1["asphalt"]), ("stabilized", 13, c1["stabilized"]),
                        ("subgrade", 5, c1["subgrade"])):
        n1, ne = cumulative_axles(tr["aadtt"], tr["ddf"], tr["ldf"], tr["fleet"], b, tab,
                                  gamma, years)
        out["traffic"][key] = {"b": b, "N1": n1, "Ne": ne}
    out["traffic"]["vehicle_ealf_asphalt"] = [vehicle_ealf(v["axles"], 4, c1["asphalt"])
                                              for v in tr["fleet"]]

    L = st["layers"]
    asph = [l for l in L if l["kind"] == "asphalt"]
    base = [l for l in L if l["kind"] in ("stabilized", "granular")]
    stab = [l for l in L if l["kind"] == "stabilized"]
    E_calc = lambda l: l["E"] * (st["stabilized_modulus_factor"] if l["kind"] == "stabilized" else 1)
    system = LayeredSystem([(l["h"], E_calc(l), l["nu"]) for l in L]
                           + [(0.0, st["subgrade_E"], st["subgrade_nu"])])
    ha = sum(l["h"] for l in asph)
    hb = sum(l["h"] for l in stab)
    load = st["load"]

    # --- fatigue of the chemically stabilized base ---
    i_stab = max(i for i, l in enumerate(L) if l["kind"] == "stabilized")
    z_bot = sum(l["h"] for l in L[:i_stab + 1])
    sig = dual_response(system, load["p"], load["delta"], load["spacing"], z_bot, i_stab, "st")
    sigma_t = max(sig.values())
    ha_eq, Ea_eq = asph[0]["h"], E_calc(asph[0])
    for l in asph[1:]:
        ha_eq, Ea_eq = combine(ha_eq, Ea_eq, l["h"], E_calc(l))
    hb_eq, Eb_eq = base[0]["h"], E_calc(base[0])
    for l in base[1:]:
        hb_eq, Eb_eq = combine(hb_eq, Eb_eq, l["h"], E_calc(l))
    lam_E, lam_h = Ea_eq / Eb_eq, ha_eq / hb_eq
    kt = kT2(mat["kT_ref"], lam_E, lam_h)
    f = mat["stabilized_fatigue"]
    Nf2, kc = stabilized_fatigue_life(sigma_t, stab[-1]["Rs"], ha, hb, mat["beta"], mat["ka"], kt,
                                      f["a"], f["b"], f["c1"], f["c2"], f["c3"])
    Ne2 = out["traffic"]["stabilized"]["Ne"]
    out["fatigue"] = {"sigma_by_point": sig, "sigma_t": sigma_t, "Ea_eq": Ea_eq, "Eb_eq": Eb_eq,
                      "ha_eq": ha_eq, "hb_eq": hb_eq, "lam_E": lam_E, "lam_h": lam_h, "kT2": kt,
                      "kc": kc, "Nf2": Nf2, "Ne2": Ne2, "ratio": Nf2 / Ne2, "ok": Nf2 >= Ne2}

    # --- permanent deformation of the asphalt layers ---
    T_pef = mat["T_ref_equiv"] + 0.016 * ha
    Ne3 = out["traffic"]["asphalt"]["Ne"]
    subs, depth, total = [], 0.0, 0.0
    for li, l in enumerate(asph):
        n_sub = int(math.ceil(l["h"] / l["sublayer_max"] - 1e-9))
        h = l["h"] / n_sub
        for _ in range(n_sub):
            z = 15.0 if not subs else depth + h / 2
            if depth == 0:
                p_top = load["p"]  # contact pressure under the wheel
            else:
                pz = dual_response(system, load["p"], load["delta"], load["spacing"], depth, li, "sz")
                p_top = max(-v for v in pz.values())
            kR = rut_factor(z, ha)
            rut = sublayer_rut(kR, T_pef, p_top, Ne3, h, mat["rut_test_h0"], l["R0"])
            subs.append({"layer": l["name"], "h": h, "z": z, "p": p_top, "kR": kR, "rut": rut})
            total += rut
            depth += h
    out["rutting"] = {"T_pef": T_pef, "sublayers": subs, "total": total,
                      "allowable": mat["rut_allowable"], "ok": total <= mat["rut_allowable"]}
    out["subgrade_modulus_ok"] = st["subgrade_E"] >= mat["subgrade_E_min"]
    return out
