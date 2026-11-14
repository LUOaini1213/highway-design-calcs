"""Axisymmetric multi-layer elastic half-space under a uniform circular load.

Self-written solver (Love stress function + Hankel transform, fully bonded
interfaces).  Sign convention: z downward, tension positive, w downward.
For one Hankel component the stress function in a layer is
    phi = J0(m r) f(z),
    f = (A + C m t) exp(-m t) + (B + D m s) exp(-m s),   t = z - z_top, s = z_bot - z
(the second term is absent in the bottom half-space).  With the unknowns scaled
by m^3 the derivative rows r_k = f^(k) / m^k give
    sigma_z = J0 [(1-nu) r3 - (2-nu) r1]
    tau_rz  = J1 [nu r2 + (1-nu) r0]
    w       = (1+nu)/(E m) J0 [(1-2nu) r2 - 2(1-nu) r0]
    u       = (1+nu)/(E m) J1 r1
    sigma_r = J0 [nu r3 + (1-nu) r1] - J1/(m r) r1
    sigma_t = nu J0 (r3 - r1) + J1/(m r) r1
"""
import numpy as np
from scipy.special import j0, j1

_M1 = np.array([[-1.0, 1.0], [0.0, -1.0]])  # d/dz on (alpha, beta) of the exp(-m t) term
_M2 = np.array([[1.0, -1.0], [0.0, 1.0]])   # d/dz on (alpha, beta) of the exp(-m s) term
_P1 = [np.linalg.matrix_power(_M1, k) for k in range(4)]
_P2 = [np.linalg.matrix_power(_M2, k) for k in range(4)]


def _rows(m, z, zt, zb):
    """r_k (k = 0..3) as arrays of shape (len(m), 4) for unknowns (A, C, B, D)."""
    t = z - zt
    e1 = np.exp(-m * t)
    v1 = np.stack([e1, m * t * e1], axis=1)
    if np.isinf(zb):
        v2 = np.zeros_like(v1)
    else:
        s = zb - z
        e2 = np.exp(-m * s)
        v2 = np.stack([e2, m * s * e2], axis=1)
    return [np.concatenate([v1 @ _P1[k], v2 @ _P2[k]], axis=1) for k in range(4)]


def _kernels(m, z, zt, zb, E, nu):
    """Rows for sigma_z, tau, E_ref-free w*m, u*m and the two parts of sigma_r/sigma_t."""
    r0, r1, r2, r3 = _rows(m, z, zt, zb)
    c = (1 + nu) / E
    return {"sz": (1 - nu) * r3 - (2 - nu) * r1,
            "tau": nu * r2 + (1 - nu) * r0,
            "w": c * ((1 - 2 * nu) * r2 - 2 * (1 - nu) * r0),
            "u": c * r1,
            "sr0": nu * r3 + (1 - nu) * r1,
            "st0": nu * (r3 - r1),
            "r1": r1}


class LayeredSystem:
    """layers: list of (thickness_mm, E_MPa, nu); the last thickness is ignored (half-space)."""

    def __init__(self, layers):
        self.E = [l[1] for l in layers]
        self.nu = [l[2] for l in layers]
        self.top = [0.0]
        for l in layers[:-1]:
            self.top.append(self.top[-1] + l[0])
        self.bot = self.top[1:] + [np.inf]
        self.n = len(layers)

    def layer_of(self, z):
        for i in range(self.n):
            if z < self.bot[i]:
                return i
        return self.n - 1

    def solve(self, m):
        """Coefficients (len(m), n, 4) for a surface load sigma_z = -J0(m r)."""
        n, N = self.n, 4 * self.n - 2
        M = np.zeros((len(m), N, N))
        rhs = np.zeros((len(m), N))
        Eref = self.E[0]

        def put(row, i, vec, sign=1.0):
            w = 2 if i == n - 1 else 4
            M[:, row, 4 * i:4 * i + w] += sign * vec[:, :w]

        k = _kernels(m, 0.0, self.top[0], self.bot[0], self.E[0], self.nu[0])
        put(0, 0, k["sz"])
        rhs[:, 0] = -1.0
        put(1, 0, k["tau"])
        row = 2
        for i in range(n - 1):
            z = self.bot[i]
            ka = _kernels(m, z, self.top[i], self.bot[i], self.E[i], self.nu[i])
            kb = _kernels(m, z, self.top[i + 1], self.bot[i + 1], self.E[i + 1], self.nu[i + 1])
            for key, scale in (("sz", 1.0), ("tau", 1.0), ("w", Eref), ("u", Eref)):
                put(row, i, ka[key] * scale)
                put(row, i + 1, kb[key] * scale, -1.0)
                row += 1
        x = np.linalg.solve(M, rhs[..., None])[..., 0]
        coef = np.zeros((len(m), n, 4))
        for i in range(n):
            w = 2 if i == n - 1 else 4
            coef[:, i, :w] = x[:, 4 * i:4 * i + w]
        return coef

    def component(self, m, coef, r, z, layer=None):
        """Hankel-component responses at (r, z) for each m (before load integration)."""
        i = self.layer_of(z) if layer is None else layer
        k = _kernels(m, z, self.top[i], self.bot[i], self.E[i], self.nu[i])
        c = coef[:, i, :]
        dot = lambda a: np.einsum("ij,ij->i", a, c)
        J0, J1 = j0(m * r), j1(m * r)
        j1r = np.full_like(m, 0.5) if r == 0 else J1 / (m * r)
        r1 = dot(k["r1"])
        return {"sz": J0 * dot(k["sz"]), "tau": J1 * dot(k["tau"]),
                "w": J0 * dot(k["w"]) / m, "u": J1 * dot(k["u"]) / m,
                "sr": J0 * dot(k["sr0"]) - j1r * r1,
                "st": J0 * dot(k["st0"]) + j1r * r1}

    def response(self, q, a, points, z_min=None):
        """Responses under a uniform pressure q on a circle of radius a.

        points: list of (r, z) or (r, z, layer).  Integrates
        q a * integral( component(m) J1(m a) dm ) with Gauss-Legendre panels.
        Valid for z > 0 (the integrand decays like exp(-m z)).
        """
        zs = [p[1] for p in points]
        z_min = z_min or min(zs)
        if z_min <= 0:
            raise ValueError("response() needs z > 0")
        r_max = max(p[0] for p in points)
        width = np.pi / (a + r_max) / 2
        n_pan = int(np.ceil(40.0 / z_min / width))
        gx, gw = np.polynomial.legendre.leggauss(6)
        edges = np.arange(n_pan + 1) * width
        m = (edges[:-1, None] + (gx + 1) * width / 2).ravel()
        wts = np.tile(gw * width / 2, n_pan)
        coef = self.solve(m)
        load = q * a * j1(m * a) * wts
        out = []
        for p in points:
            comp = self.component(m, coef, p[0], p[1], p[2] if len(p) > 2 else None)
            out.append({k: float(np.sum(v * load)) for k, v in comp.items()})
        return out
