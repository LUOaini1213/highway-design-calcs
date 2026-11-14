"""Invented terrain, cross-section areas, average-end-area volumes and mass haul."""
import math

import numpy as np


def terrain(x, y, t):
    """Invented analytic ground surface z(x, y); t holds its coefficients."""
    return (t["z0"] + t["sx"] * x + t["sy"] * y
            + t["a1"] * np.sin(x / t["l1"]) + t["a2"] * np.cos(y / t["l2"] + x / t["l3"]))


def section_areas(offsets, ground, z_design, half_left, half_right, m_fill, m_cut):
    """Fill and cut areas (m2) of one cross-section.

    offsets: increasing array (negative = left), ground: ground elevations there.
    The formation is a level line at z_design between -half_left and +half_right;
    beyond each edge a 1:m_fill (down) or 1:m_cut (up) slope runs to the ground.
    """
    o = np.asarray(offsets, float)
    g = np.asarray(ground, float)
    d = np.full_like(o, z_design)
    lo, hi = 0, len(o) - 1
    for side, edge in ((-1, -half_left), (1, half_right)):
        g_edge = float(np.interp(edge, o, g))
        fill = g_edge < z_design
        out = (o - edge) * side  # distance outward from the edge
        mask = out > 0
        d[mask] = z_design + (-out[mask] / m_fill if fill else out[mask] / m_cut)
        idx = np.where(mask)[0] if side == 1 else np.where(mask)[0][::-1]
        po = np.concatenate([[edge], o[idx]])
        ph = np.concatenate([[z_design - g_edge], d[idx] - g[idx]])
        toe = None
        for a in range(len(po) - 1):  # first point where the slope meets the ground
            if (ph[a + 1] <= 0) if fill else (ph[a + 1] >= 0):
                f = ph[a] / (ph[a] - ph[a + 1])
                toe = po[a] + f * (po[a + 1] - po[a])
                break
        if toe is None:
            raise ValueError("slope does not reach the ground inside the section width")
        if side == 1:
            hi = toe
        else:
            lo = toe
    # integrate (d - g) between the toes on a refined grid that includes edges and toes
    xs = np.unique(np.concatenate([o[(o > lo) & (o < hi)], [lo, hi, -half_left, half_right]]))
    gs = np.interp(xs, o, g)
    ds = np.full_like(xs, z_design)
    for side, edge, toe in ((-1, -half_left, lo), (1, half_right, hi)):
        m = (xs - edge) * side > 0
        g_toe = float(np.interp(toe, o, g))
        ds[m] = z_design + (g_toe - z_design) * (xs[m] - edge) / (toe - edge)
    h = ds - gs
    fill = cut = 0.0
    for i in range(len(xs) - 1):
        h0, h1, w = h[i], h[i + 1], xs[i + 1] - xs[i]
        if h0 * h1 < 0:  # sign change inside the strip: split it
            w0 = w * h0 / (h0 - h1)
            parts = ((h0 / 2 * w0), (h1 / 2 * (w - w0)))
        else:
            parts = ((h0 + h1) / 2 * w,)
        for a in parts:
            if a > 0:
                fill += a
            else:
                cut -= a
    return fill, cut


def volumes(stations, fill_areas, cut_areas):
    """Average-end-area volumes for each interval: V = (A1 + A2) / 2 * L."""
    L = np.diff(stations)
    vf = (np.asarray(fill_areas)[:-1] + np.asarray(fill_areas)[1:]) / 2 * L
    vc = (np.asarray(cut_areas)[:-1] + np.asarray(cut_areas)[1:]) / 2 * L
    return vf, vc


def mass_haul(stations, vf, vc, fill_factor):
    """Cumulative mass ordinate: sum(cut - fill_factor * fill), starting at 0."""
    ordinate = np.concatenate([[0.0], np.cumsum(vc - fill_factor * vf)])
    balance = []
    for i in range(1, len(ordinate) - 1):
        a, b = ordinate[i], ordinate[i + 1]
        if a == 0 or a * b < 0:
            balance.append(float(stations[i] + (stations[i + 1] - stations[i]) * a / (a - b)))
    i_max, i_min = int(np.argmax(ordinate)), int(np.argmin(ordinate))
    return {"ordinate": ordinate, "balance_points": balance,
            "max": (float(stations[i_max]), float(ordinate[i_max])),
            "min": (float(stations[i_min]), float(ordinate[i_min])),
            "final": float(ordinate[-1])}


def station_list(length, step, extra=()):
    s = list(np.arange(0.0, length, step)) + [length] + list(extra)
    return sorted({round(float(v), 3) for v in s})


def cross_section(hz, s, t, half_left, half_right, z_design, m_fill, m_cut,
                  reach=60.0, step=0.5):
    x, y, th, _ = hz.at(s)
    o = np.arange(-reach, reach + step / 2, step)
    # left of the direction of travel is the negative-offset side
    gx = x + o * math.sin(th)
    gy = y - o * math.cos(th)
    g = terrain(gx, gy, t)
    fill, cut = section_areas(o, g, z_design, half_left, half_right, m_fill, m_cut)
    return fill, cut, float(terrain(x, y, t))
