"""Horizontal and vertical alignment geometry (tangent - clothoid - arc), plus
superelevation and widening along the chainage."""
import math

import numpy as np

_GX, _GW = np.polynomial.legendre.leggauss(12)


def clothoid_curve(delta, R, Ls):
    """Symmetric clothoid-arc-clothoid curve elements.

    delta: deflection angle (rad, >0), R: radius, Ls: clothoid length.
    Returns shift p, tangent offset q, tangent length T, curve length L,
    external distance E and clothoid angle beta0 (textbook series formulas).
    """
    beta0 = Ls / (2 * R)
    p = Ls**2 / (24 * R) - Ls**4 / (2688 * R**3)
    q = Ls / 2 - Ls**3 / (240 * R**2)
    T = (R + p) * math.tan(delta / 2) + q
    L = R * (delta - 2 * beta0) + 2 * Ls
    E = (R + p) / math.cos(delta / 2) - R
    return {"beta0": beta0, "p": p, "q": q, "T": T, "L": L, "E": E,
            "arc": R * (delta - 2 * beta0)}


class Horizontal:
    """Centre line built from a start point, PIs (each with R and Ls) and an end point."""

    def __init__(self, points, curves):
        self.points = [tuple(p) for p in points]
        az = [math.atan2(b[1] - a[1], b[0] - a[0])
              for a, b in zip(self.points[:-1], self.points[1:])]
        dist = [math.dist(a, b) for a, b in zip(self.points[:-1], self.points[1:])]
        self.curves = []
        elements = []  # (s0, s1, k0, k1): curvature varies linearly, left turn positive
        s = 0.0
        prev_T = 0.0
        for i, c in enumerate(curves):
            d = (az[i + 1] - az[i] + math.pi) % (2 * math.pi) - math.pi
            sign = 1.0 if d > 0 else -1.0
            g = clothoid_curve(abs(d), c["R"], c["Ls"])
            zh = s + dist[i] - prev_T - g["T"]
            hy = zh + c["Ls"]
            yh = zh + g["L"] - c["Ls"]
            hz = zh + g["L"]
            k = sign / c["R"]
            elements += [(s, zh, 0.0, 0.0), (zh, hy, 0.0, k), (hy, yh, k, k), (yh, hz, k, 0.0)]
            self.curves.append({**c, **g, "delta": abs(d), "sign": sign, "ZH": zh, "HY": hy,
                                "QZ": (hy + yh) / 2, "YH": yh, "HZ": hz,
                                "tangent_before": zh - s})
            s, prev_T = hz, g["T"]
        end = s + dist[-1] - prev_T
        elements.append((s, end, 0.0, 0.0))
        self.length = end
        self.elements = elements
        # state (x, y, azimuth) at the start of each element
        self.states = []
        x, y, th = self.points[0][0], self.points[0][1], az[0]
        for e in elements:
            self.states.append((x, y, th))
            x, y, th = self._advance(x, y, th, e, e[1])

    @staticmethod
    def _advance(x, y, th, e, s):
        s0, s1, k0, k1 = e
        if s1 <= s0:
            return x, y, th
        dk = (k1 - k0) / (s1 - s0)
        n = max(1, int(math.ceil((s - s0) / 20.0)))
        h = (s - s0) / n
        for j in range(n):
            a = j * h
            u = a + (_GX + 1) * h / 2
            ang = th + k0 * u + dk * u**2 / 2
            x += float(np.sum(_GW * np.cos(ang))) * h / 2
            y += float(np.sum(_GW * np.sin(ang))) * h / 2
        u = s - s0
        return x, y, th + k0 * u + dk * u**2 / 2

    def at(self, s):
        """(x, y, azimuth, curvature) at chainage s."""
        s = min(max(s, 0.0), self.length)
        for e, st in zip(self.elements, self.states):
            if s <= e[1] or e is self.elements[-1]:
                x, y, th = self._advance(*st, e, s)
                s0, s1, k0, k1 = e
                k = k0 if s1 <= s0 else k0 + (k1 - k0) * (s - s0) / (s1 - s0)
                return x, y, th, k


class Vertical:
    """Grade line from VPIs [(chainage, elevation)] with parabolic curves of radius R."""

    def __init__(self, vpis, radii):
        self.vpis = [tuple(v) for v in vpis]
        self.grades = [(b[1] - a[1]) / (b[0] - a[0])
                       for a, b in zip(self.vpis[:-1], self.vpis[1:])]
        self.curves = []
        for j, R in enumerate(radii):
            w = self.grades[j + 1] - self.grades[j]
            L = R * abs(w)
            self.curves.append({"sta": self.vpis[j + 1][0], "R": R, "omega": w, "L": L,
                                "T": L / 2, "E": (L / 2) ** 2 / (2 * R),
                                "kind": "crest" if w < 0 else "sag"})

    def elevation(self, s):
        j = 0
        while j < len(self.grades) - 1 and s > self.vpis[j + 1][0]:
            j += 1
        z = self.vpis[j][1] + self.grades[j] * (s - self.vpis[j][0])
        for c in self.curves:
            x = c["T"] - abs(s - c["sta"])  # distance inside the curve from its nearer end
            if x > 0:
                z += math.copysign(x**2 / (2 * c["R"]), c["omega"])
        return z

    def grade(self, s):
        j = 0
        while j < len(self.grades) - 1 and s > self.vpis[j + 1][0]:
            j += 1
        g = self.grades[j]
        for c in self.curves:
            x = c["T"] - abs(s - c["sta"])
            if x > 0:
                g += math.copysign(x / c["R"], c["omega"]) * (1 if s <= c["sta"] else -1)
        return g


def superelevation_rate(V, R, mu, crown, e_max, step=0.005):
    """Design superelevation: e = V^2/(127 R) - mu, rounded up to `step`,
    not less than the crown slope and not more than e_max."""
    e = V**2 / (127.0 * R) - mu
    e = math.ceil(e / step - 1e-9) * step
    return min(max(e, crown), e_max)


def transition_length(B, e, crown, Ls, rate_max, rate_min, step=5.0):
    """Length over which the outer lane rotates about the centre line from -crown to +e.

    Lc = B * (e + crown) / p.  The full clothoid is used unless that would make
    the rate flatter than rate_min; then the transition is shortened (to a
    multiple of `step`) and placed at the circular-curve end of the clothoid.
    """
    rise = B * (e + crown)
    L_min, L_max = rise / rate_max, rise / rate_min
    L = Ls if Ls <= L_max else math.floor(L_max / step) * step
    return {"L_required": L_min, "L_adopted": L, "rate_inverse": L / rise}


def cross_state(hz, s, e_by_curve, w_by_curve, Lse_by_curve, crown):
    """(outer-lane slope, inner-lane slope, widening, turn sign) at chainage s."""
    for c, e, w, Lse in zip(hz.curves, e_by_curve, w_by_curve, Lse_by_curve):
        if c["ZH"] <= s <= c["HZ"]:
            d = min(s - c["ZH"], c["HZ"] - s)  # distance into the nearer clothoid
            t_w = min(d / c["Ls"], 1.0)
            t_e = min(max((d - (c["Ls"] - Lse)) / Lse, 0.0), 1.0)
            outer = -crown + (e + crown) * t_e
            return outer, max(crown, outer), w * t_w, c["sign"]
    return -crown, crown, 0.0, 0.0
