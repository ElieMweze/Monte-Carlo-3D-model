"""OpenMC XML reader: ``geometry.xml`` (+ ``materials.xml``) or a single ``model.xml``.

No OpenMC installation is required. From a Python OpenMC script, write the XML
files with ``model.export_to_xml()`` (or ``geometry.export_to_xml()``).
"""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

import numpy as np

from . import surfaces as S
from .model import Cell, HexLattice, Material, Model, RectLattice
from .region import And, Everything, Halfspace, Node, Not, Or, walk
from .transform import Transform

_TOKEN = re.compile(r"\(|\)|\||~|[+-]?\d+")


def _get(elem, name, default=None):
    """Attribute or sub-element text (OpenMC accepts both)."""
    v = elem.get(name)
    if v is None:
        sub = elem.find(name)
        if sub is not None and sub.text is not None:
            v = sub.text
    return default if v is None else v.strip()


def _floats(text) -> list[float]:
    return [float(t) for t in str(text).split()] if text else []


# ----------------------------------------------------------------------
class _RegionParser:
    """OpenMC region grammar: ``|`` union, blank intersection, ``~`` complement."""

    def __init__(self, text: str) -> None:
        self.toks = _TOKEN.findall(text or "")
        self.i = 0

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else None

    def take(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def parse(self) -> Node:
        if not self.toks:
            return Everything()
        return self.expr()

    def expr(self):
        terms = [self.term()]
        while self.peek() == "|":
            self.take()
            terms.append(self.term())
        return terms[0] if len(terms) == 1 else Or(terms)

    def term(self):
        fs = []
        while self.peek() not in (None, "|", ")"):
            fs.append(self.factor())
        if not fs:
            return Everything()
        return fs[0] if len(fs) == 1 else And(fs)

    def factor(self):
        t = self.take()
        if t == "~":
            return Not(self.factor())
        if t == "(":
            n = self.expr()
            if self.peek() == ")":
                self.take()
            return n
        v = int(t)
        return Halfspace(abs(v), v < 0)


def parse_region(text: str) -> Node:
    return _RegionParser(text).parse()


def _surface(stype: str, c: list[float]) -> S.Surface:
    t = stype.lower()
    ax = {"x": 0, "y": 1, "z": 2}
    if t in ("x-plane", "y-plane", "z-plane"):
        n = np.zeros(3)
        n[ax[t[0]]] = 1
        return S.Plane(n, c[0])
    if t == "plane":
        return S.Plane(c[0:3], c[3])
    if t in ("x-cylinder", "y-cylinder", "z-cylinder"):
        return S.Cylinder(ax[t[0]], c[0], c[1], c[2])
    if t == "sphere":
        return S.Sphere(c[0:3], c[3])
    if t in ("x-cone", "y-cone", "z-cone"):
        return S.Cone(ax[t[0]], c[0:3], c[3], 0)
    if t == "quadric":
        A, B, C, D, E, F, G, H, J, K = c[:10]
        return S.Quadric(A, B, C, D, E, F, G, H, J, K)
    if t in ("x-torus", "y-torus", "z-torus"):
        return S.Torus(ax[t[0]], c[0:3], c[3], c[4], c[5])
    raise S.GeometryError(f"unsupported OpenMC surface type '{stype}'")


def _find_root_files(path: Path):
    """Return (geometry element, materials element or None, base file)."""
    if path.is_dir():
        cand = [path / "model.xml", path / "geometry.xml"]
        for c in cand:
            if c.exists():
                path = c
                break
        else:
            raise FileNotFoundError(f"No model.xml or geometry.xml in {path}")
    tree = ET.parse(path)
    root = tree.getroot()
    if root.tag == "model":
        geom = root.find("geometry")
        mats = root.find("materials")
        return geom, mats, path
    if root.tag == "geometry":
        mats = None
        mfile = path.parent / "materials.xml"
        if mfile.exists():
            try:
                mats = ET.parse(mfile).getroot()
            except ET.ParseError:
                mats = None
        return root, mats, path
    raise S.GeometryError(f"{path.name}: root element <{root.tag}> is not <geometry> or <model>")


def read_openmc(path: str | Path) -> Model:
    path = Path(path)
    geom, mats, base = _find_root_files(path)
    if geom is None:
        raise S.GeometryError("No <geometry> element found")
    model = Model("OpenMC", str(base), "")

    # ---------------- materials
    if mats is not None:
        for m in mats.findall("material"):
            mid = int(m.get("id"))
            name = m.get("name", "") or ""
            dens = m.find("density")
            dval = None
            if dens is not None and dens.get("value"):
                try:
                    dval = float(dens.get("value"))
                except ValueError:
                    dval = None
                if dens.get("units") in ("g/cm3", "g/cc", "kg/m3") and dval is not None:
                    dval = -abs(dval) if dens.get("units") != "kg/m3" else -abs(dval) / 1000
            comp = " ".join(
                f"{n.get('name')} {n.get('ao') or n.get('wo') or ''}".strip() for n in m.findall("nuclide")
            )
            model.materials[mid] = Material(mid, name=name, density=dval, composition=comp)

    # ---------------- surfaces
    for s in geom.findall("surface"):
        sid = int(s.get("id"))
        stype = _get(s, "type", "")
        coeffs = _floats(_get(s, "coeffs", ""))
        try:
            surf = _surface(stype, coeffs)
        except (S.GeometryError, IndexError) as exc:
            model.warn(f"Surface {sid}: {exc}")
            continue
        surf.id = sid
        surf.kind = stype
        surf.coeffs = coeffs
        surf.boundary = _get(s, "boundary", "transmission")
        surf.name = s.get("name", "") or ""
        model.surfaces[sid] = surf

    # ---------------- cells
    used_ids: set[int] = set()
    for c in geom.findall("cell"):
        cid = int(c.get("id"))
        uni = int(_get(c, "universe", "0"))
        region = parse_region(_get(c, "region", ""))
        mat_txt = _get(c, "material", None)
        fill = _get(c, "fill", None)
        cell = Cell(cid, region=region, universe=uni, name=c.get("name", "") or "")
        if mat_txt is not None:
            first = mat_txt.split()[0]
            if first.lower() == "void":
                cell.material = 0
            else:
                cell.material = int(first)
                if len(mat_txt.split()) > 1:
                    model.warn(f"Cell {cid}: distributed materials shown with the first material")
            mat = model.materials.get(cell.material)
            cell.density = mat.density if mat else None
        if fill is not None:
            cell.fill = int(fill)
            tr = _get(c, "translation", None)
            rot = _get(c, "rotation", None)
            if tr is not None or rot is not None:
                cell.fill_transform = Transform.from_openmc(
                    _floats(tr) if tr else None, _floats(rot) if rot else None
                )
        elif _get(c, "translation") or _get(c, "rotation"):
            model.warn(f"Cell {cid}: translation/rotation on a material cell is ignored by OpenMC")
        if cid in used_ids:
            model.warn(f"Duplicate cell id {cid}")
        used_ids.add(cid)
        model.cells[cid] = cell

    # ---------------- lattices
    lattices = {}
    for lat in geom.findall("lattice"):
        lid = int(lat.get("id"))
        pitch = _floats(_get(lat, "pitch"))
        ll = _floats(_get(lat, "lower_left"))
        dims = [int(v) for v in _get(lat, "dimension").split()]
        outer = _get(lat, "outer", None)
        uni = [int(v) for v in _get(lat, "universes").split()]
        nx, ny = dims[0], dims[1]
        nz = dims[2] if len(dims) > 2 else 1
        arr = np.array(uni, dtype=np.int64).reshape(nz, ny, nx)
        # rows are listed from the top (largest y) downwards
        arr = arr[:, ::-1, :]
        lattices[lid] = RectLattice(lid, ll, pitch, arr, outer=int(outer) if outer else None, centered=True)

    for lat in geom.findall("hex_lattice"):
        lid = int(lat.get("id"))
        n_rings = int(_get(lat, "n_rings"))
        n_axial = int(_get(lat, "n_axial", "1"))
        orientation = _get(lat, "orientation", "y")
        center = _floats(_get(lat, "center"))
        pitch = _floats(_get(lat, "pitch"))
        outer = _get(lat, "outer", None)
        words = _get(lat, "universes").split()
        try:
            centers, layers = hex_layout(n_rings, n_axial, orientation, words, pitch[0], center[:2])
        except (IndexError, ValueError) as exc:
            model.warn(f"Hex lattice {lid}: cannot read the universes ({exc})")
            continue
        axial = None
        if len(center) > 2 and len(pitch) > 1:
            pz = pitch[1]
            axial = (center[2] - n_axial * pz / 2.0, pz, n_axial)
        hl = HexLattice(lid, centers, layers, pitch[0], orientation, axial, outer=int(outer) if outer else None)
        hl.center_xy = np.array(center[:2])
        lattices[lid] = hl

    # A <cell fill=...> may point at a lattice instead of a universe
    for cell in model.cells.values():
        if cell.fill is not None and cell.fill in lattices:
            cell.lattice = lattices[cell.fill]
            cell.fill = None
    model.lattices = lattices

    # ---------------- resolve surfaces
    for cell in model.cells.values():
        for node in walk(cell.region):
            if isinstance(node, Halfspace):
                surf = model.surfaces.get(node.sid)
                if surf is None:
                    model.warn(f"Cell {cell.id}: surface {node.sid} is not defined")
                    surf = S.Plane([1, 0, 0], 1e30)
                    model.surfaces[node.sid] = surf
                node.surface = surf

    # root universe: the one not used as a fill (OpenMC uses universe 0 by default)
    filled = set()
    for cell in model.cells.values():
        if cell.fill is not None:
            filled.add(cell.fill)
        if cell.lattice is not None:
            filled |= cell.lattice.universes_used()
    unis = {c.universe for c in model.cells.values()}
    roots = sorted(unis - filled)
    model.root = 0 if 0 in unis else (roots[0] if roots else 0)

    # Points outside every root cell are outside the model (OpenMC "vacuum")
    model.finalize()
    for c in model.cell_list:
        if c.universe == model.root and c.is_void and _is_outer_void(c, model):
            c.graveyard = True
    return model


def _is_outer_void(cell: Cell, model: Model) -> bool:
    """A void root cell touching a vacuum boundary on its outside is a 'graveyard'."""
    if cell.bbox.is_finite:
        return False
    return any(
        isinstance(n, Halfspace) and not n.negative and model.surfaces[n.sid].boundary == "vacuum"
        for n in walk(cell.region)
    )


def hex_layout(n_rings, n_axial, orientation, words, pitch, center):
    """Element centres and universes of an OpenMC ``<hex_lattice>``.

    A direct port of OpenMC's ``HexLattice::fill_lattice_x/y`` and
    ``get_local_position``: the universes are a picture of the lattice, rows
    from the top, and the axial levels are listed from the bottom.
    Returns ``centers (M, 2)`` and ``universes (n_axial, M)``.
    """
    n = n_rings
    grid: dict[tuple[int, int], list[int]] = {}
    idx = 0

    def put(i0, i1):
        nonlocal idx
        grid.setdefault((i0, i1), []).append(int(words[idx]))
        idx += 1

    for _m in range(n_axial):
        if orientation == "x":
            i_a, i_y = -(n - 1), n - 1
            for k in range(n - 1):
                for _j in range(k + n):
                    put(i_a + n - 1, i_y + n - 1)
                    i_a += 1
                i_a = -(n - 1)
                i_y -= 1
            for k in range(n):
                i_a = -(n - 1) + k
                for _j in range(2 * n - k - 1):
                    put(i_a + n - 1, i_y + n - 1)
                    i_a += 1
                i_y -= 1
        else:
            i_x, i_a = 1, n - 1
            for k in range(n - 1):
                i_x -= 1
                for _j in range(k + 1):
                    put(i_x + n - 1, i_a + n - 1)
                    i_x += 2
                    i_a -= 1
                i_x -= 2 * (k + 1)
                i_a += k + 1
            for k in range(2 * n - 1):
                if k % 2 == 0:
                    i_x -= 1
                else:
                    i_x += 1
                    i_a -= 1
                for _j in range(n - (k % 2)):
                    put(i_x + n - 1, i_a + n - 1)
                    i_x += 2
                    i_a -= 1
                i_x -= 2 * (n - (k % 2))
                i_a += n - (k % 2)
            for k in range(n - 1):
                i_x += 1
                i_a -= 1
                for _j in range(n - k - 1):
                    put(i_x + n - 1, i_a + n - 1)
                    i_x += 2
                    i_a -= 1
                i_x -= 2 * (n - k - 1)
                i_a += n - k - 1
    keys = list(grid)
    cx, cy = center
    centers = []
    for i0, i1 in keys:
        a, b = i0 - n + 1, i1 - n + 1
        if orientation == "x":
            centers.append((cx + a * pitch + b * pitch / 2.0, cy + math.sqrt(3.0) / 2.0 * b * pitch))
        else:
            centers.append((cx + math.sqrt(3.0) / 2.0 * a * pitch, cy + b * pitch + a * pitch / 2.0))
    layers = np.array([[grid[k][m] for k in keys] for m in range(n_axial)], dtype=np.int64)
    return np.array(centers), layers
