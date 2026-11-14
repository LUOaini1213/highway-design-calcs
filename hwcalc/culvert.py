"""Culvert: design discharge by the rational formula and free-surface sizing of a box."""
import math

G = 9.81


def kirpich_tc_min(length_m, slope):
    """Kirpich time of concentration (minutes), L in metres, S in m/m."""
    return 0.0195 * length_m**0.77 * slope**-0.385


def intensity_mm_h(t_min, A, b, n):
    """Assumed intensity-duration curve i = A / (t + b)^n."""
    return A / (t_min + b) ** n


def rational_q(C, i_mm_h, area_km2):
    """Q = C i A / 3.6 (m3/s) with i in mm/h and A in km2."""
    return C * i_mm_h * area_km2 / 3.6


def critical_depth(Q, width):
    return ((Q / width) ** 2 / G) ** (1 / 3)


def manning_q(width, depth, n, slope):
    area = width * depth
    radius = area / (width + 2 * depth)
    return area * radius ** (2 / 3) * math.sqrt(slope) / n


def normal_depth(Q, width, n, slope, hi=50.0):
    lo = 0.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if manning_q(width, mid, n, slope) < Q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def design(c):
    tc = kirpich_tc_min(c["flow_length_m"], c["catchment_slope"])
    i = intensity_mm_h(tc, c["idf_A"], c["idf_b"], c["idf_n"])
    Q = rational_q(c["runoff_coefficient"], i, c["catchment_km2"])
    b, D = c["box_width"], c["box_height"]
    hk = critical_depth(Q, b)
    vk = Q / (b * hk)
    h0 = normal_depth(Q, b, c["manning_n"], c["barrel_slope"])
    v0 = Q / (b * h0)
    steep = h0 < hk
    # free inlet: upstream specific energy = critical energy + entrance loss
    headwater = hk + (1 + c["entrance_loss"]) * vk**2 / (2 * G)
    depth_in_barrel = hk if steep else h0   # deepest free-surface depth inside the barrel
    return {"tc_min": tc, "intensity": i, "Q": Q, "hk": hk, "vk": vk, "h0": h0, "v0": v0,
            "steep_slope": steep, "headwater": headwater, "hw_over_D": headwater / D,
            "clearance": D - depth_in_barrel, "v_max": max(vk, v0)}
