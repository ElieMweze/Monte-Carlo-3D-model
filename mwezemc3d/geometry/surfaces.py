"""Implicit surfaces and macrobodies.

Every surface is an implicit function ``f(x, y, z)``: points with ``f < 0`` have
*negative sense* (inside), points with ``f > 0`` positive sense.  Only the sign
is ever used, so macrobodies may use any convenient (non-metric) function.

All evaluations are vectorised over ``(N, 3)`` numpy arrays.
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np

from .bbox import INF, BBox
from .transform import Transform

AXES = {"x": 0, "y": 1, "z": 2}


class GeometryError(ValueError):
    """Raised for inputs the geometry engine cannot understand."""


class Surface:
    """Base class. Sub-classes implement :meth:`_eval` and optionally :meth:`_bbox`."""

    kind = "surface"

    def __init__(self) -> None:
        self.id: int = 0
        self.transform: Optional[Transform] = None
        self.boundary: str = "transmission"  # or 'vacuum', 'reflective', 'white', 'periodic'
        self.coeffs: list[float] = []
        self.name: str = ""

    # ------------------------------------------------------------------
    def evaluate(self, pts: np.ndarray) -> np.ndarray:
        if self.transform is not None:
            pts = self.transform.to_local(pts)
        return self._eval(pts)

    def bbox(self, negative: bool) -> BBox:
        """Box containing the region of the given sense (in the parent frame)."""
        box = self._bbox(negative)
        if self.transform is not None:
            box = self.transform.bbox_to_parent(box)
        return box

    # ------------------------------------------------------------------
    def _eval(self, p: np.ndarray) -> np.ndarray:  # pragma: no cover - abstract
        raise NotImplementedError

    def _bbox(self, negative: bool) -> BBox:
        return BBox.infinite()

    def describe(self) -> str:
        c = " ".join(f"{v:g}" for v in self.coeffs)
        tr = " (transformed)" if self.transform is not None else ""
        return f"{self.kind} {c}{tr}".strip()


# ======================================================================
# Simple surfaces
# ======================================================================
class Plane(Surface):
    kind = "plane"

    def __init__(self, normal, d: float) -> None:
        super().__init__()
        self.n = np.asarray(normal, dtype=float)
        self.d = float(d)

    def _eval(self, p):
        return p @ self.n - self.d

    def _bbox(self, negative):
        nz = np.nonzero(np.abs(self.n) > 1e-12)[0]
        if len(nz) == 1:
            ax = int(nz[0])
            val = self.d / self.n[ax]
            below = negative == (self.n[ax] > 0)
            return BBox.axis(ax, -INF, val) if below else BBox.axis(ax, val, INF)
        return BBox.infinite()


class Sphere(Surface):
    kind = "sphere"

    def __init__(self, center, r: float) -> None:
        super().__init__()
        self.c = np.asarray(center, dtype=float)
        self.r = float(r)

    def _eval(self, p):
        d = p - self.c
        return np.einsum("ij,ij->i", d, d) - self.r * self.r

    def _bbox(self, negative):
        if negative:
            return BBox(self.c - self.r, self.c + self.r)
        return BBox.infinite()


class Cylinder(Surface):
    """Infinite cylinder parallel to an axis."""

    kind = "cylinder"

    def __init__(self, axis: int, c1: float, c2: float, r: float) -> None:
        super().__init__()
        self.axis = axis
        self.others = [i for i in range(3) if i != axis]
        self.c = (float(c1), float(c2))
        self.r = float(r)

    def _eval(self, p):
        a, b = self.others
        return (p[:, a] - self.c[0]) ** 2 + (p[:, b] - self.c[1]) ** 2 - self.r**2

    def _bbox(self, negative):
        if not negative:
            return BBox.infinite()
        box = BBox.infinite()
        for k, ax in enumerate(self.others):
            box.lo[ax] = self.c[k] - self.r
            box.hi[ax] = self.c[k] + self.r
        return box


class Cone(Surface):
    """Cone parallel to an axis: ``rho^2 - t2 (x - x0)^2``; ``sheet`` = 0, +1 or -1."""

    kind = "cone"

    def __init__(self, axis: int, apex, t2: float, sheet: int = 0) -> None:
        super().__init__()
        self.axis = axis
        self.others = [i for i in range(3) if i != axis]
        self.apex = np.asarray(apex, dtype=float)
        self.t2 = float(t2)
        self.sheet = int(sheet)

    def _eval(self, p):
        a, b = self.others
        dx = p[:, self.axis] - self.apex[self.axis]
        rho2 = (p[:, a] - self.apex[a]) ** 2 + (p[:, b] - self.apex[b]) ** 2
        f = rho2 - self.t2 * dx * dx
        if self.sheet:
            wrong = self.sheet * dx < 0
            f = np.where(wrong, np.abs(f) + 1e-12, f)
        return f

    def _bbox(self, negative):
        if negative and self.sheet:
            return BBox.axis(self.axis, *((self.apex[self.axis], INF) if self.sheet > 0 else (-INF, self.apex[self.axis])))
        return BBox.infinite()


class Quadric(Surface):
    """General quadric  Ax²+By²+Cz²+Dxy+Eyz+Fzx+Gx+Hy+Jz+K."""

    kind = "quadric"

    def __init__(self, A, B, C, D, E, F, G, H, J, K) -> None:
        super().__init__()
        self.q = [float(v) for v in (A, B, C, D, E, F, G, H, J, K)]

    def _eval(self, p):
        A, B, C, D, E, F, G, H, J, K = self.q
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        return (
            A * x * x + B * y * y + C * z * z + D * x * y + E * y * z + F * z * x
            + G * x + H * y + J * z + K
        )

    def _bbox(self, negative):
        A, B, C, D, E, F, G, H, J, K = self.q
        # Ellipsoids aligned with the axes (SQ-type) have a finite inside.
        if negative and D == E == F == 0 and A > 0 and B > 0 and C > 0:
            cx, cy, cz = -G / (2 * A), -H / (2 * B), -J / (2 * C)
            rhs = A * cx * cx + B * cy * cy + C * cz * cz - K
            if rhs <= 0:
                return BBox.empty()
            r = np.sqrt(rhs / np.array([A, B, C]))
            c = np.array([cx, cy, cz])
            return BBox(c - r, c + r)
        return BBox.infinite()


class Torus(Surface):
    """Elliptic torus, axis parallel to x, y or z (MCNP TX/TY/TZ, OpenMC x/y/z-torus)."""

    kind = "torus"

    def __init__(self, axis: int, center, A: float, B: float, C: float) -> None:
        super().__init__()
        self.axis = axis
        self.others = [i for i in range(3) if i != axis]
        self.c = np.asarray(center, dtype=float)
        self.A, self.B, self.C = float(A), float(B), float(C)

    def _eval(self, p):
        a, b = self.others
        d = p - self.c
        rho = np.sqrt(d[:, a] ** 2 + d[:, b] ** 2)
        return d[:, self.axis] ** 2 / self.B**2 + (rho - self.A) ** 2 / self.C**2 - 1.0

    def _bbox(self, negative):
        if not negative:
            return BBox.infinite()
        ext = np.full(3, self.A + self.C)
        ext[self.axis] = self.B
        return BBox(self.c - ext, self.c + ext)


class AxisymmetricPoints(Surface):
    """MCNP X/Y/Z surfaces defined by 1-3 (axial, radius) pairs:  rho² - g(x)."""

    kind = "axisym"

    def __init__(self, axis: int, pairs: list[tuple[float, float]]) -> None:
        super().__init__()
        self.axis = axis
        self.others = [i for i in range(3) if i != axis]
        xs = np.array([p[0] for p in pairs], float)
        rs = np.array([p[1] for p in pairs], float)
        self.plane = None
        if len(pairs) == 1 or (len(pairs) == 2 and abs(xs[0] - xs[1]) < 1e-12):
            self.plane = xs[0]
            self.poly = None
        elif len(pairs) == 2:
            # Straight line r = m x + c  ->  rho² - (m x + c)²
            m = (rs[1] - rs[0]) / (xs[1] - xs[0])
            c = rs[0] - m * xs[0]
            self.poly = ("line", m, c)
        else:
            coef = np.polyfit(xs, rs**2, 2)
            self.poly = ("quad", coef)

    def _eval(self, p):
        x = p[:, self.axis]
        if self.plane is not None:
            return x - self.plane
        a, b = self.others
        rho2 = p[:, a] ** 2 + p[:, b] ** 2
        if self.poly[0] == "line":
            _, m, c = self.poly
            if abs(m) < 1e-14:
                return rho2 - c * c
            r = m * x + c
            # One sheet of the cone only (where the generating radius is >= 0).
            return np.where(r >= 0, rho2 - r * r, np.abs(rho2) + 1e-12)
        coef = self.poly[1]
        return rho2 - np.polyval(coef, x)

    def _bbox(self, negative):
        if self.plane is not None:
            return BBox.axis(self.axis, -INF, self.plane) if negative else BBox.axis(self.axis, self.plane, INF)
        return BBox.infinite()


# ======================================================================
# Macrobodies (finite closed solids, negative sense = inside)
# ======================================================================
def _unit(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v)
    if n == 0:
        raise GeometryError("zero-length vector in macrobody")
    return v / n


class Macrobody(Surface):
    kind = "macrobody"
    _box: BBox

    def _bbox(self, negative):
        return self._box.copy() if negative else BBox.infinite()


class RPP(Macrobody):
    kind = "RPP"

    def __init__(self, xmin, xmax, ymin, ymax, zmin, zmax) -> None:
        super().__init__()
        self.lo = np.array([min(xmin, xmax), min(ymin, ymax), min(zmin, zmax)], float)
        self.hi = np.array([max(xmin, xmax), max(ymin, ymax), max(zmin, zmax)], float)
        self._box = BBox(self.lo, self.hi)

    def _eval(self, p):
        return np.max(np.maximum(self.lo - p, p - self.hi), axis=1)


class BOX(Macrobody):
    kind = "BOX"

    def __init__(self, v, a1, a2, a3=None) -> None:
        super().__init__()
        self.v = np.asarray(v, float)
        a1, a2 = np.asarray(a1, float), np.asarray(a2, float)
        if a3 is None:  # infinite box (two vectors only)
            a3 = np.cross(a1, a2) * 1e12
            self.finite3 = False
        else:
            a3 = np.asarray(a3, float)
            self.finite3 = True
        M = np.column_stack([a1, a2, a3])
        self.inv = np.linalg.inv(M)
        corners = np.array([self.v + i * a1 + j * a2 + k * a3 for i in (0, 1) for j in (0, 1) for k in (0, 1)])
        self._box = BBox(corners.min(0), corners.max(0)) if self.finite3 else BBox.infinite()

    def _eval(self, p):
        u = (p - self.v) @ self.inv.T
        f = np.max(np.abs(2 * u[:, :2] - 1), axis=1) - 1
        if self.finite3:
            f = np.maximum(f, np.abs(2 * u[:, 2] - 1) - 1)
        return f


class RCC(Macrobody):
    kind = "RCC"

    def __init__(self, v, h, r) -> None:
        super().__init__()
        self.v = np.asarray(v, float)
        self.h = np.asarray(h, float)
        self.L = float(np.linalg.norm(self.h))
        self.hu = _unit(self.h)
        self.r = float(r)
        pad = self.r * np.sqrt(np.clip(1 - self.hu**2, 0, 1))
        ends = np.array([self.v, self.v + self.h])
        self._box = BBox(ends.min(0) - pad, ends.max(0) + pad)

    def _eval(self, p):
        d = p - self.v
        s = d @ self.hu
        rad2 = np.einsum("ij,ij->i", d, d) - s * s
        return np.maximum.reduce([rad2 - self.r**2, -s, s - self.L])


class TRC(Macrobody):
    kind = "TRC"

    def __init__(self, v, h, r1, r2) -> None:
        super().__init__()
        self.v = np.asarray(v, float)
        self.h = np.asarray(h, float)
        self.L = float(np.linalg.norm(self.h))
        self.hu = _unit(self.h)
        self.r1, self.r2 = float(r1), float(r2)
        rm = max(self.r1, self.r2)
        pad = rm * np.sqrt(np.clip(1 - self.hu**2, 0, 1))
        ends = np.array([self.v, self.v + self.h])
        self._box = BBox(ends.min(0) - pad, ends.max(0) + pad)

    def _eval(self, p):
        d = p - self.v
        s = d @ self.hu
        rad = np.sqrt(np.maximum(np.einsum("ij,ij->i", d, d) - s * s, 0))
        rs = self.r1 + (self.r2 - self.r1) * np.clip(s / self.L, 0, 1)
        return np.maximum.reduce([rad - rs, -s, s - self.L])


class REC(Macrobody):
    kind = "REC"

    def __init__(self, v, h, a1, a2) -> None:
        super().__init__()
        self.v = np.asarray(v, float)
        self.h = np.asarray(h, float)
        self.L = float(np.linalg.norm(self.h))
        self.hu = _unit(self.h)
        self.a1 = np.asarray(a1, float)
        if np.ndim(a2) == 0:
            self.a2 = _unit(np.cross(self.hu, self.a1)) * float(a2)
        else:
            self.a2 = np.asarray(a2, float)
        pad = np.sqrt(self.a1**2 + self.a2**2)
        ends = np.array([self.v, self.v + self.h])
        self._box = BBox(ends.min(0) - pad, ends.max(0) + pad)

    def _eval(self, p):
        d = p - self.v
        s = d @ self.hu
        u = d @ self.a1 / (self.a1 @ self.a1)
        w = d @ self.a2 / (self.a2 @ self.a2)
        return np.maximum.reduce([u * u + w * w - 1, -s, s - self.L])


class RHP(Macrobody):
    """Right hexagonal prism (``RHP``/``HEX``): v, h, r [, s, t]."""

    kind = "RHP"

    def __init__(self, v, h, r, s=None, t=None) -> None:
        super().__init__()
        self.v = np.asarray(v, float)
        self.h = np.asarray(h, float)
        self.L = float(np.linalg.norm(self.h))
        self.hu = _unit(self.h)
        r = np.asarray(r, float)
        if s is None or t is None:
            # rotate r by 60° and 120° about h
            def rot(vec, ang):
                k = self.hu
                return vec * math.cos(ang) + np.cross(k, vec) * math.sin(ang) + k * (k @ vec) * (1 - math.cos(ang))

            s = rot(r, math.pi / 3)
            t = rot(r, 2 * math.pi / 3)
        self.facets = [np.asarray(x, float) for x in (r, s, t)]
        rmax = max(np.linalg.norm(f) for f in self.facets) * 2 / math.sqrt(3)
        pad = rmax * np.sqrt(np.clip(1 - self.hu**2, 0, 1))
        ends = np.array([self.v, self.v + self.h])
        self._box = BBox(ends.min(0) - pad, ends.max(0) + pad)

    def _eval(self, p):
        d = p - self.v
        s = d @ self.hu
        terms = [-s, s - self.L]
        for f in self.facets:
            n2 = f @ f
            terms.append(np.abs(d @ f) / n2 - 1)
        return np.maximum.reduce(terms)


class ELL(Macrobody):
    kind = "ELL"

    def __init__(self, v1, v2, R) -> None:
        super().__init__()
        v1, v2 = np.asarray(v1, float), np.asarray(v2, float)
        R = float(R)
        if R > 0:  # foci and major radius
            self.mode = "foci"
            self.f1, self.f2, self.R = v1, v2, R
            c = 0.5 * (v1 + v2)
            pad = R
        else:  # center, major axis vector, minor radius
            self.mode = "axes"
            self.c, self.major, self.minor = v1, v2, -R
            c = v1
            pad = max(np.linalg.norm(v2), -R)
            self.mu = _unit(v2)
            self.ma = float(np.linalg.norm(v2))
        self._box = BBox(c - pad, c + pad)

    def _eval(self, p):
        if self.mode == "foci":
            return np.linalg.norm(p - self.f1, axis=1) + np.linalg.norm(p - self.f2, axis=1) - 2 * self.R
        d = p - self.c
        s = d @ self.mu
        rad2 = np.einsum("ij,ij->i", d, d) - s * s
        return (s / self.ma) ** 2 + rad2 / self.minor**2 - 1


class WED(Macrobody):
    kind = "WED"

    def __init__(self, v, a1, a2, a3) -> None:
        super().__init__()
        self.v = np.asarray(v, float)
        a1, a2, a3 = (np.asarray(x, float) for x in (a1, a2, a3))
        self.inv = np.linalg.inv(np.column_stack([a1, a2, a3]))
        corners = np.array([self.v + i * a1 + j * a2 + k * a3 for i, j in ((0, 0), (1, 0), (0, 1)) for k in (0, 1)])
        self._box = BBox(corners.min(0), corners.max(0))

    def _eval(self, p):
        u = (p - self.v) @ self.inv.T
        return np.maximum.reduce([-u[:, 0], -u[:, 1], u[:, 0] + u[:, 1] - 1, -u[:, 2], u[:, 2] - 1])


class Complemented(Surface):
    """Utility: a surface with flipped sense (used for macrobody facets)."""

    def __init__(self, inner: Surface) -> None:
        super().__init__()
        self.inner = inner
        self.kind = inner.kind

    def _eval(self, p):
        return -self.inner._eval(p)

    def _bbox(self, negative):
        return self.inner._bbox(not negative)
