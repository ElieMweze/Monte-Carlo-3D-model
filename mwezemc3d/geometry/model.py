"""In-memory representation of a Monte Carlo geometry and its point classifier.

The same structure is produced by the MCNP and the OpenMC readers:

* :class:`Model` — surfaces, cells, universes, lattices and materials;
* :meth:`Model.classify` — for an array of points, the (leaf) cell and the
  material found at each of them, descending through universes, fills,
  lattices and transforms.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .bbox import BBox
from .region import Everything, Node, Transformed
from .surfaces import Plane, Surface
from .transform import Transform

UNDEFINED = -1
MAX_DEPTH = 24


@dataclass
class Material:
    id: int
    name: str = ""
    density: Optional[float] = None
    composition: str = ""

    @property
    def label(self) -> str:
        return f"m{self.id}" + (f"  {self.name}" if self.name else "")


@dataclass
class Cell:
    id: int
    region: Node = field(default_factory=Everything)
    material: int = 0  # 0 = void
    density: Optional[float] = None
    universe: int = 0
    fill: Optional[int] = None  # universe id filling this cell
    lattice: Optional["Lattice"] = None  # lattice filling this cell
    fill_transform: Optional[Transform] = None
    transform: Optional[Transform] = None  # cell (TRCL) transform
    importance: Optional[float] = None
    name: str = ""
    is_lattice_cell: bool = False  # MCNP: the cell *is* the lattice
    graveyard: bool = False
    uid: int = -1
    bbox: BBox = field(default_factory=BBox.infinite)
    card: str = ""

    @property
    def is_void(self) -> bool:
        return self.material == 0

    @property
    def is_leaf(self) -> bool:
        return self.fill is None and self.lattice is None

    def full_region(self) -> Node:
        return Transformed(self.region, self.transform) if self.transform else self.region


@dataclass
class Universe:
    id: int
    cells: list = field(default_factory=list)
    name: str = ""


class Lattice:
    """Maps points to lattice elements: returns element universes and local coords."""

    id: int = 0
    kind: str = "rect"
    outer: Optional[int] = None

    def locate(self, pts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:  # pragma: no cover
        raise NotImplementedError

    def universes_used(self) -> set[int]:  # pragma: no cover
        raise NotImplementedError


class RectLattice(Lattice):
    """Regular grid: ``lower_left``, ``pitch``, ``dims``; ``universes[iz, iy, ix]``.

    ``centered`` selects whether element-local coordinates are relative to the
    element centre (OpenMC) or to the element's lower-left corner.
    """

    def __init__(self, lid, lower_left, pitch, universes, outer=None, centered=True):
        self.id = lid
        self.kind = "rect"
        self.ll = np.asarray(lower_left, float)
        self.pitch = np.asarray(pitch, float)
        self.u = np.asarray(universes, dtype=np.int64)
        if self.u.ndim == 2:
            self.u = self.u[None, :, :]
        self.ndim = len(self.ll)
        self.outer = outer
        self.centered = centered

    @property
    def dims(self):
        nz, ny, nx = self.u.shape
        return (nx, ny, nz)

    def locate(self, pts):
        n = len(pts)
        out = np.full(n, UNDEFINED, dtype=np.int64)
        local = pts.copy()
        nz, ny, nx = self.u.shape
        ix = np.floor((pts[:, 0] - self.ll[0]) / self.pitch[0]).astype(np.int64)
        iy = np.floor((pts[:, 1] - self.ll[1]) / self.pitch[1]).astype(np.int64)
        if self.ndim == 3:
            iz = np.floor((pts[:, 2] - self.ll[2]) / self.pitch[2]).astype(np.int64)
        else:
            iz = np.zeros(n, dtype=np.int64)
        ok = (ix >= 0) & (ix < nx) & (iy >= 0) & (iy < ny) & (iz >= 0) & (iz < nz)
        out[ok] = self.u[iz[ok], iy[ok], ix[ok]]
        off = 0.5 if self.centered else 0.0
        local[:, 0] -= self.ll[0] + (ix + off) * self.pitch[0]
        local[:, 1] -= self.ll[1] + (iy + off) * self.pitch[1]
        if self.ndim == 3:
            local[:, 2] -= self.ll[2] + (iz + off) * self.pitch[2]
        if self.outer is not None:
            out[~ok] = self.outer
            local[~ok] = pts[~ok]
        return out, local

    def universes_used(self):
        s = set(int(v) for v in np.unique(self.u) if v >= 0)
        if self.outer is not None:
            s.add(self.outer)
        return s


class HexLattice(Lattice):
    """Hexagonal lattice given by explicit element centres (2D) and optional axial layers.

    ``centers`` (M, 2) and ``universes`` (n_axial, M).  A point belongs to the
    element with the nearest centre provided it lies inside that hexagon.
    """

    def __init__(self, lid, centers, universes, pitch, orientation="y", axial=None, outer=None, origin=(0.0, 0.0)):
        self.id = lid
        self.kind = "hex"
        self.centers = np.asarray(centers, float)
        self.u = np.atleast_2d(np.asarray(universes, dtype=np.int64))
        self.pitch = float(pitch)
        self.orientation = orientation
        self.axial = axial  # (z0, pz, n) or None
        self.outer = outer
        # normals of the three pairs of flat sides
        base = 90.0 if orientation == "y" else 0.0
        angs = np.radians([base, base + 60.0, base + 120.0])
        self.normals = np.column_stack([np.cos(angs), np.sin(angs)])
        self._tree = None

    def _nearest(self, xy):
        try:
            from scipy.spatial import cKDTree

            if self._tree is None:
                self._tree = cKDTree(self.centers)
            _, idx = self._tree.query(xy)
            return idx
        except ImportError:  # pragma: no cover - scipy is a dependency
            best = np.zeros(len(xy), dtype=np.int64)
            bestd = np.full(len(xy), np.inf)
            for i, c in enumerate(self.centers):
                d = np.sum((xy - c) ** 2, axis=1)
                m = d < bestd
                best[m] = i
                bestd[m] = d[m]
            return best

    def locate(self, pts):
        n = len(pts)
        out = np.full(n, UNDEFINED, dtype=np.int64)
        local = pts.copy()
        xy = pts[:, :2]
        idx = self._nearest(xy)
        d = xy - self.centers[idx]
        inside = np.all(np.abs(d @ self.normals.T) <= 0.5 * self.pitch * (1 + 1e-9), axis=1)
        if self.axial is not None:
            z0, pz, nz = self.axial
            iz = np.floor((pts[:, 2] - z0) / pz).astype(np.int64)
            inside &= (iz >= 0) & (iz < nz)
            izc = np.clip(iz, 0, nz - 1)
            local[:, 2] = pts[:, 2] - (z0 + (izc + 0.5) * pz)
        else:
            izc = np.zeros(n, dtype=np.int64)
        out[inside] = self.u[izc[inside], idx[inside]]
        local[:, 0] = d[:, 0]
        local[:, 1] = d[:, 1]
        if self.outer is not None:
            out[~inside] = self.outer
            local[~inside] = pts[~inside]
        else:
            local[~inside] = pts[~inside]
        return out, local

    def universes_used(self):
        s = set(int(v) for v in np.unique(self.u) if v >= 0)
        if self.outer is not None:
            s.add(self.outer)
        return s


class MCNPLattice(Lattice):
    """MCNP ``LAT=1`` / ``LAT=2`` lattice described by the planes of element [0,0,0].

    ``pairs`` holds, for each lattice direction, the two planes crossed when moving
    to index +1 and -1.  ``fill`` maps (i, j, k) -> universe.
    """

    def __init__(self, lid, pairs, senses, hexagonal, ranges, fill_values, single=None, own_universe=None):
        self.id = lid
        self.kind = "mcnp-hex" if hexagonal else "mcnp-rect"
        self.outer = None
        self.hexagonal = hexagonal
        self.ranges = ranges  # [(i1,i2),(j1,j2),(k1,k2)]
        self.single = single
        self.own = own_universe
        self.dirs = []  # list of (unit outward normal of '+' plane, width, offset fn)
        self._geom = []
        for (sa, sb), (na, nb) in zip(pairs, senses):
            self._geom.append(self._plane_pair(sa, sb, na, nb))
        if fill_values is not None:
            (i1, i2), (j1, j2), (k1, k2) = ranges
            arr = np.asarray(fill_values, dtype=np.int64)
            need = (i2 - i1 + 1) * (j2 - j1 + 1) * (k2 - k1 + 1)
            if arr.size < need:
                arr = np.concatenate([arr, np.full(need - arr.size, UNDEFINED)])
            self.u = arr[:need].reshape(k2 - k1 + 1, j2 - j1 + 1, i2 - i1 + 1)
        else:
            self.u = None

    @staticmethod
    def _plane_pair(sa: Surface, sb: Surface, neg_a: bool, neg_b: bool):
        def normal(s: Surface, neg: bool):
            n = np.array(s.n, float)
            d = s.d
            if s.transform is not None:
                R, t = s.transform.rotation, s.transform.translation
                n_p = R @ n
                d = d + n_p @ t
                n = n_p
            k = np.linalg.norm(n)
            n, d = n / k, d / k
            # outward (away from element 0) unit normal and offset:  g(x) = n.x - d
            if not neg:
                n, d = -n, -d
            return n, d

        na, da = normal(sa, neg_a)
        nb, db = normal(sb, neg_b)
        width = -(da + db)  # since nb ≈ -na:  g_a + g_b = -(da + db)
        if abs(width) < 1e-12:
            width = 1.0
        return na, da, nb, db, abs(width)

    def _index(self, pts, k):
        na, da, nb, db, w = self._geom[k]
        gb = pts @ nb - db
        return np.floor(-gb / w).astype(np.int64), na * w

    def locate(self, pts):
        n = len(pts)
        idx = np.zeros((n, 3), dtype=np.int64)
        local = pts.copy()
        if self.hexagonal and len(self._geom) >= 3:
            # lattice vectors across the first two pairs; nearest-centre search
            na, da, nb, db, w1 = self._geom[0]
            nc, dc, nd, dd, w2 = self._geom[1]
            a = na * w1
            b = nc * w2
            # centre of element 0: midplanes of pairs 1 & 2, on the plane through origin along a x b
            axis = np.cross(a, b)
            axis /= np.linalg.norm(axis)
            M = np.vstack([na, nc, axis])
            rhs = np.array([0.5 * (da - db), 0.5 * (dc - dd), 0.0])
            try:
                c0 = np.linalg.solve(M, rhs)
            except np.linalg.LinAlgError:
                c0 = np.zeros(3)
            dvec = pts - c0
            G = np.array([[a @ a, a @ b], [a @ b, b @ b]])
            rhs2 = np.stack([dvec @ a, dvec @ b], axis=1)
            frac = np.linalg.solve(G, rhs2.T).T
            base = np.floor(frac).astype(np.int64)
            best = None
            bestd = None
            for di in (0, 1):
                for dj in (0, 1):
                    cand = base + np.array([di, dj])
                    cen = cand[:, :1] * a + cand[:, 1:2] * b
                    dd2 = np.sum((dvec - cen - np.outer(dvec @ axis, axis)) ** 2, axis=1)
                    if best is None:
                        best, bestd = cand.copy(), dd2
                    else:
                        m = dd2 < bestd
                        best[m] = cand[m]
                        bestd[m] = dd2[m]
            idx[:, 0], idx[:, 1] = best[:, 0], best[:, 1]
            local -= best[:, :1] * a + best[:, 1:2] * b
            if len(self._geom) >= 4:
                kk, shift = self._index(pts, 3)
                idx[:, 2] = kk
                local -= np.outer(kk, shift)
        else:
            for k in range(min(3, len(self._geom))):
                kk, shift = self._index(pts, k)
                idx[:, k] = kk
                local -= np.outer(kk, shift)
        if self.u is None:
            out = np.full(n, self.single if self.single is not None else UNDEFINED, dtype=np.int64)
            return out, local
        (i1, i2), (j1, j2), (k1, k2) = self.ranges
        ok = (
            (idx[:, 0] >= i1) & (idx[:, 0] <= i2)
            & (idx[:, 1] >= j1) & (idx[:, 1] <= j2)
            & (idx[:, 2] >= k1) & (idx[:, 2] <= k2)
        )
        out = np.full(n, UNDEFINED, dtype=np.int64)
        out[ok] = self.u[idx[ok, 2] - k1, idx[ok, 1] - j1, idx[ok, 0] - i1]
        if self.own is not None:
            out[out == self.own] = UNDEFINED
        out[out == 0] = UNDEFINED
        return out, local

    def universes_used(self):
        if self.u is None:
            return {self.single} if self.single is not None else set()
        return set(int(v) for v in np.unique(self.u) if v > 0 and v != self.own)


# ======================================================================
class Model:
    def __init__(self, code: str = "", filename: str = "", title: str = "") -> None:
        self.code = code
        self.filename = filename
        self.title = title
        self.surfaces: dict[int, Surface] = {}
        self.cells: dict[int, Cell] = {}
        self.universes: dict[int, Universe] = {}
        self.lattices: dict[int, Lattice] = {}
        self.materials: dict[int, Material] = {}
        self.root: int = 0
        self.warnings: list[str] = []
        self.cell_list: list[Cell] = []  # indexed by uid
        self._bounds: Optional[BBox] = None

    # ------------------------------------------------------------------
    def warn(self, msg: str) -> None:
        if msg not in self.warnings:
            self.warnings.append(msg)

    def finalize(self) -> None:
        """Build universes, uids and bounding boxes. Called by the readers."""
        self.cell_list = list(self.cells.values())
        self.universes = {}
        for uid, c in enumerate(self.cell_list):
            c.uid = uid
            self.universes.setdefault(c.universe, Universe(c.universe)).cells.append(c)
        if self.root not in self.universes and self.universes:
            self.root = min(self.universes)
        for c in self.cell_list:
            if c.is_lattice_cell:
                c.bbox = BBox.infinite()
                continue
            try:
                box = c.full_region().bbox()
                if not box.is_finite and not box.is_empty:
                    box = refine_bbox_lp(c.full_region(), box)
                c.bbox = box.padded(1e-6)
            except Exception:  # pragma: no cover - defensive
                c.bbox = BBox.infinite()
        self._bounds = None

    # ------------------------------------------------------------------
    @property
    def n_leaf(self) -> int:
        return sum(1 for c in self.cell_list if c.is_leaf)

    def material_name(self, mid: int) -> str:
        if mid == 0:
            return "void"
        if mid < 0:
            return "undefined"
        m = self.materials.get(mid)
        return m.label if m else f"m{mid}"

    def visible_universes(self) -> list[int]:
        """Universes reachable from the root, in depth-first order."""
        seen: list[int] = []

        def visit(u, depth=0):
            if u in seen or u not in self.universes or depth > MAX_DEPTH:
                return
            seen.append(u)
            for c in self.universes[u].cells:
                if c.fill is not None:
                    visit(c.fill, depth + 1)
                if c.lattice is not None:
                    for v in sorted(c.lattice.universes_used()):
                        visit(v, depth + 1)

        visit(self.root)
        return seen

    def bounds(self) -> BBox:
        """Extent of the model (everything except the outside / graveyard)."""
        if self._bounds is not None:
            return self._bounds
        root = self.universes.get(self.root)
        box = BBox.empty()
        solid = BBox.empty()  # cells with a material, or filled cells
        grave = BBox.infinite()
        if root is not None:
            for c in root.cells:
                if c.graveyard:
                    # the inside of the model is the complement of the graveyard
                    try:
                        grave = grave.intersect(c.full_region().bbox(negated=True))
                    except Exception:  # pragma: no cover
                        pass
                    continue
                if c.bbox.is_finite and not c.bbox.is_empty:
                    box = box.union(c.bbox)
                    if not c.is_void or not c.is_leaf:
                        solid = solid.union(c.bbox)
        if not solid.is_empty and solid.is_finite:
            # big void regions (air, vacuum) around the objects are not interesting
            box = solid.padded(0.04)
        if box.is_empty or not box.is_finite:
            box = grave if grave.is_finite else BBox([-100] * 3, [100] * 3)
        elif grave.is_finite:
            inter = box.intersect(grave)
            if not inter.is_empty:
                box = inter
        # degenerate (2D-infinite) directions
        lo, hi = box.lo.copy(), box.hi.copy()
        for i in range(3):
            if not (math.isfinite(lo[i]) and math.isfinite(hi[i])) or hi[i] - lo[i] <= 0:
                span = np.nanmax(np.where(np.isfinite(hi - lo), hi - lo, np.nan)) if np.any(np.isfinite(hi - lo)) else 200.0
                cen = 0.0 if not math.isfinite(lo[i] + hi[i]) else 0.5 * (lo[i] + hi[i])
                lo[i], hi[i] = cen - span / 2, cen + span / 2
        self._bounds = BBox(lo, hi)
        return self._bounds

    # ------------------------------------------------------------------
    def classify(self, pts: np.ndarray, universe: Optional[int] = None) -> tuple[np.ndarray, np.ndarray]:
        """Return ``(uid, material)`` arrays for each point (``-1`` where undefined)."""
        pts = np.ascontiguousarray(pts, dtype=float).reshape(-1, 3)
        labels = np.full(len(pts), UNDEFINED, dtype=np.int64)
        mats = np.full(len(pts), UNDEFINED, dtype=np.int64)
        if len(pts):
            self._classify(pts, self.root if universe is None else universe, labels, mats, np.arange(len(pts)), 0)
        return labels, mats

    def _classify(self, pts, uni_id, labels, mats, where, depth):
        if depth > MAX_DEPTH:
            self.warn("Maximum universe nesting depth reached (recursive fill?)")
            return
        uni = self.universes.get(uni_id)
        if uni is None:
            self.warn(f"Universe {uni_id} is used but not defined")
            return
        remaining = np.arange(len(pts))
        lo = pts.min(axis=0)
        hi = pts.max(axis=0)
        for cell in uni.cells:
            if remaining.size == 0:
                break
            if not cell.bbox.overlaps(lo, hi):
                continue
            sub = pts[remaining]
            if cell.is_lattice_cell:
                inside = np.ones(len(sub), dtype=bool)
            else:
                cand = cell.bbox.contains_mask(sub) if cell.bbox.is_finite or np.any(np.isfinite(cell.bbox.lo)) or np.any(np.isfinite(cell.bbox.hi)) else np.ones(len(sub), bool)
                if not cand.any():
                    continue
                inside = np.zeros(len(sub), dtype=bool)
                ci = np.nonzero(cand)[0]
                inside[ci] = cell.full_region().evaluate(sub[ci], {})
            if not inside.any():
                continue
            hit = remaining[inside]
            remaining = remaining[~inside]
            p = pts[hit]
            if cell.lattice is None and cell.fill is None:
                labels[where[hit]] = cell.uid
                mats[where[hit]] = cell.material
                continue
            # descend: bring points into the cell's own frame, then the fill frame
            local = cell.transform.to_local(p) if cell.transform is not None else p
            if cell.fill_transform is not None:
                local = cell.fill_transform.to_local(local)
            if cell.lattice is not None:
                us, elocal = cell.lattice.locate(local)
                for u in np.unique(us):
                    m = us == u
                    if u == UNDEFINED:
                        continue
                    self._classify(elocal[m], int(u), labels, mats, where[hit[m]], depth + 1)
            else:
                self._classify(local, cell.fill, labels, mats, where[hit], depth + 1)

    # ------------------------------------------------------------------
    def locate(self, x: float, y: float, z: float) -> dict:
        """Human-readable information about a single point."""
        lab, mat = self.classify(np.array([[x, y, z]]))
        uid = int(lab[0])
        info = {"point": (x, y, z), "uid": uid, "cell": None, "material": int(mat[0])}
        if uid >= 0:
            c = self.cell_list[uid]
            info.update(
                cell=c.id,
                universe=c.universe,
                material_name=self.material_name(c.material),
                density=c.density,
                name=c.name,
            )
        return info

    def summary(self) -> str:
        nmat = len({c.material for c in self.cell_list if c.material > 0})
        b = self.bounds()
        lines = [
            f"Code        : {self.code}",
            f"File        : {self.filename}",
            f"Title       : {self.title}",
            f"Cells       : {len(self.cells)}  ({self.n_leaf} material/void cells)",
            f"Surfaces    : {len(self.surfaces)}",
            f"Universes   : {len(self.universes)}",
            f"Lattices    : {sum(1 for c in self.cell_list if c.lattice is not None)}",
            f"Materials   : {nmat}",
            "Extent (cm) : x [{:.4g}, {:.4g}]  y [{:.4g}, {:.4g}]  z [{:.4g}, {:.4g}]".format(*b.as_list()),
        ]
        if self.warnings:
            lines.append(f"Warnings    : {len(self.warnings)}")
            lines += [f"  - {w}" for w in self.warnings[:30]]
        return "\n".join(lines)


def plane_of(surface: Surface) -> Optional[Plane]:
    return surface if isinstance(surface, Plane) else None


def refine_bbox_lp(region: Node, box: BBox) -> BBox:
    """Tighten an unbounded box with the plane half-spaces at the top level of *region*.

    Solves up to six small linear programmes (exact for convex polyhedra such as
    hexagonal prisms built from general planes).
    """
    from .region import And, Halfspace

    node = region
    tr = None
    if isinstance(node, Transformed):
        tr = node.transform
        node = node.child
    terms = node.children if isinstance(node, And) else [node]
    A, b = [], []
    for t in terms:
        if isinstance(t, Halfspace) and isinstance(t.surface, Plane):
            n = np.array(t.surface.n, float)
            d = t.surface.d
            if t.surface.transform is not None:
                R, tt = t.surface.transform.rotation, t.surface.transform.translation
                n = R @ n
                d = d + n @ tt
            if t.negative:
                A.append(n)
                b.append(d)
            else:
                A.append(-n)
                b.append(-d)
    if len(A) < 3:
        return box
    try:
        from scipy.optimize import linprog
    except ImportError:  # pragma: no cover
        return box
    local = box if tr is None else BBox.infinite()
    bounds = [(None if not np.isfinite(lo) else lo, None if not np.isfinite(hi) else hi) for lo, hi in zip(local.lo, local.hi)]
    lo, hi = local.lo.copy(), local.hi.copy()
    for ax in range(3):
        for sign in (1, -1):
            c = np.zeros(3)
            c[ax] = sign
            try:
                res = linprog(c, A_ub=np.array(A), b_ub=np.array(b), bounds=bounds, method="highs")
            except Exception:  # pragma: no cover
                continue
            if res.status == 0:
                if sign > 0:
                    lo[ax] = max(lo[ax], res.x[ax])
                else:
                    hi[ax] = min(hi[ax], res.x[ax])
            elif res.status == 2:  # infeasible: empty cell
                return BBox.empty()
    out = BBox(lo, hi)
    if tr is not None:
        out = tr.bbox_to_parent(out).intersect(box)
    return out
