"""Gravity retaining wall: Coulomb active pressure and stability checks (per metre run)."""
import math


def coulomb_ka(phi, delta, alpha=0.0, beta=0.0):
    """Coulomb active earth pressure coefficient (angles in radians).

    phi soil friction, delta wall friction, alpha back-face angle from vertical
    (positive when the back leans towards the fill), beta backfill slope.
    """
    root = math.sqrt(math.sin(phi + delta) * math.sin(phi - beta)
                     / (math.cos(alpha + delta) * math.cos(alpha - beta)))
    return math.cos(phi - alpha) ** 2 / (math.cos(alpha) ** 2 * math.cos(alpha + delta)
                                         * (1 + root) ** 2)


def design(w):
    """Trapezoidal wall with a vertical back; moments about the toe."""
    H, bt, B = w["height"], w["top_width"], w["base_width"]
    phi, delta = math.radians(w["phi_deg"]), math.radians(w["delta_deg"])
    ka = coulomb_ka(phi, delta)
    h0 = w["surcharge_kPa"] / w["gamma_soil"]          # surcharge as an equivalent soil height
    Ea = 0.5 * w["gamma_soil"] * H**2 * ka * (1 + 2 * h0 / H)
    arm_y = H / 3 * (H + 3 * h0) / (H + 2 * h0)        # height of the resultant above the base
    Ex, Ey = Ea * math.cos(delta), Ea * math.sin(delta)
    # wall weight: rectangle under the top (at the back) + front triangle
    W1 = w["gamma_wall"] * bt * H
    x1 = B - bt / 2
    W2 = w["gamma_wall"] * 0.5 * (B - bt) * H
    x2 = (B - bt) * 2 / 3
    V = W1 + W2 + Ey
    M_res = W1 * x1 + W2 * x2 + Ey * B                 # vertical back: Ey acts at the heel line
    M_ovt = Ex * arm_y
    Kc = w["base_friction"] * V / Ex
    K0 = M_res / M_ovt
    e = B / 2 - (M_res - M_ovt) / V
    s_max = V / B * (1 + 6 * e / B)
    s_min = V / B * (1 - 6 * e / B)
    return {"Ka": ka, "h0": h0, "Ea": Ea, "Ex": Ex, "Ey": Ey, "arm_y": arm_y, "W": W1 + W2,
            "V": V, "M_res": M_res, "M_ovt": M_ovt, "Kc": Kc, "K0": K0, "e": e,
            "e_limit": B / 6, "sigma_max": s_max, "sigma_min": s_min}
