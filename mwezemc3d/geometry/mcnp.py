"""MCNP input reader (cells, surfaces, transforms, materials).

Supported:
    * comments (``c`` cards, ``$`` inline), continuation (``&`` and 5 blanks),
      ``message:`` blocks, tabs;
    * cell cards with ``#n`` / ``#(...)`` complements, unions, ``LIKE n BUT``;
    * cell parameters ``IMP``, ``U``, ``FILL`` (also arrays and ``*FILL``),
      ``LAT=1`` and ``LAT=2``, ``TRCL`` / ``*TRCL`` and the same as data cards;
    * every quadric/torus mnemonic (P, PX..PZ, SO, S, SX..SZ, C/X..C/Z, CX..CZ,
      K/X..K/Z, KX..KZ, SQ, GQ, TX..TZ, X, Y, Z) and the macrobodies RPP, SPH, BOX,
      RCC, RHP/HEX, REC, TRC, ELL, WED;
    * ``TRn`` / ``*TRn`` transforms and ``Mn`` materials (inline comment = name).
"""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Optional

import numpy as np

from . import surfaces as S
from .model import Cell, Material, MCNPLattice, Model
from .region import And, CellRef, Everything, Halfspace, Node, Not, Or, Transformed, walk
from .transform import Transform

_COMMENT = re.compile(r"^ {0,4}[cC]( |$)")
_KEYWORD = re.compile(r"(?:(?<=\s)|^)(\*?[a-zA-Z][a-zA-Z0-9:,]*)\s*(=)?")
_GEOM_TOKEN = re.compile(r"#\s*\(|#\s*\d+|\(|\)|:|[+-]?\d+(?:\.\d+)?")
_FORTRAN_FLOAT = re.compile(r"^([+-]?\d*\.?\d+)([+-]\d+)$")


def _float(tok: str) -> float:
    try:
        return float(tok)
    except ValueError:
        m = _FORTRAN_FLOAT.match(tok)
        if m:
            return float(f"{m.group(1)}e{m.group(2)}")
        raise


def expand_numbers(tokens: list[str]) -> list[str]:
    """Expand MCNP shorthand: ``nR`` (repeat), ``nI`` (interpolate), ``nM`` (multiply), ``nJ``."""
    out: list[str] = []
    for tok in tokens:
        m = re.fullmatch(r"(\d*)([rRiIjJmM])", tok)
        if m and out is not None:
            n = int(m.group(1)) if m.group(1) else 1
            kind = m.group(2).lower()
            if kind == "r" and out:
                out.extend([out[-1]] * n)
            elif kind == "j":
                out.extend(["j"] * n)
            elif kind == "i" and out:
                out.append(f"__interp__{n}")
            elif kind == "m" and out:
                out[-1] = repr(_float(out[-1]) * n)
            continue
        m = re.fullmatch(r"([-+.\deE]+)([mM])", tok)
        if m and out:  # "2m" style multiplier with a float
            out.append(repr(_float(out[-1]) * _float(m.group(1))))
            continue
        out.append(tok)
    # resolve interpolation markers
    res: list[str] = []
    i = 0
    while i < len(out):
        tok = out[i]
        if tok.startswith("__interp__") and res and i + 1 < len(out):
            n = int(tok[len("__interp__"):])
            a, b = _float(res[-1]), _float(out[i + 1])
            res.extend(repr(a + (b - a) * (k + 1) / (n + 1)) for k in range(n))
        else:
            res.append(tok)
        i += 1
    return res


# ======================================================================
def _split_cards(lines: list[str]) -> list[tuple[str, str]]:
    """Join continuation lines. Returns (card text, inline comment) pairs.

    A comment card (``c ...``) directly before a card is kept as ``#c:<text>``.
    """
    cards: list[list] = []
    pending_comment = ""
    cont = False
    for raw in lines:
        line = raw.expandtabs(8).rstrip("\n\r")
        if _COMMENT.match(line):
            pending_comment = line.strip()[1:].strip()
            continue
        text, _, comment = line.partition("$")
        if not text.strip():
            continue
        starts_blank = line[:5] == "     " and bool(cards)
        if (cont or starts_blank) and cards:
            cards[-1][0] += " " + text.strip().rstrip("&")
            if comment.strip() and not cards[-1][1]:
                cards[-1][1] = comment.strip()
        else:
            cards.append([text.strip().rstrip("&"), comment.strip(), pending_comment])
        pending_comment = ""
        cont = text.rstrip().endswith("&")
    return [(c[0], c[1] or "", c[2]) for c in cards]


def split_blocks(text: str) -> tuple[str, list[str], list[str], list[str]]:
    lines = text.splitlines()
    i = 0
    if lines and lines[0].strip().lower().startswith("message:"):
        while i < len(lines) and lines[i].strip():
            i += 1
        i += 1
    title = lines[i].strip() if i < len(lines) else ""
    i += 1
    blocks: list[list[str]] = [[]]
    for line in lines[i:]:
        if not line.strip():
            if blocks[-1]:
                blocks.append([])
            if len(blocks) > 3:
                break
            continue
        blocks[-1].append(line)
    while len(blocks) < 3:
        blocks.append([])
    return title, blocks[0], blocks[1], blocks[2]


# ======================================================================
class _GeomParser:
    def __init__(self, text: str) -> None:
        self.toks = _GEOM_TOKEN.findall(text)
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
        node = self.expr()
        return node

    def expr(self) -> Node:
        terms = [self.term()]
        while self.peek() == ":":
            self.take()
            terms.append(self.term())
        return terms[0] if len(terms) == 1 else Or(terms)

    def term(self) -> Node:
        factors = []
        while self.peek() not in (None, ":", ")"):
            factors.append(self.factor())
        if not factors:
            return Everything()
        return factors[0] if len(factors) == 1 else And(factors)

    def factor(self) -> Node:
        t = self.take()
        if t == "(":
            n = self.expr()
            if self.peek() == ")":
                self.take()
            return n
        if t.startswith("#"):
            rest = t[1:].strip()
            if rest == "(":
                n = self.expr()
                if self.peek() == ")":
                    self.take()
                return Not(n)
            return CellRef(int(rest))
        if "." in t:  # macrobody facet
            sid, facet = t.lstrip("+-").split(".")
            neg = t.startswith("-")
            h = Halfspace(int(sid), neg)
            h.facet = int(facet)  # type: ignore[attr-defined]
            return h
        v = int(t)
        return Halfspace(abs(v), v < 0)


def parse_geometry(text: str) -> Node:
    return _GeomParser(text).parse()


# ======================================================================
def _parse_params(text: str) -> dict[str, str]:
    text = re.sub(r"\s*=\s*", "=", text.strip())
    params: dict[str, str] = {}
    matches = list(_KEYWORD.finditer(text))
    for k, m in enumerate(matches):
        key = m.group(1).lower()
        end = matches[k + 1].start() if k + 1 < len(matches) else len(text)
        params[key] = text[m.end():end].strip()
    return params


def _surface_from_card(mn: str, p: list[float]) -> S.Surface:
    mn = mn.lower()
    ax = {"x": 0, "y": 1, "z": 2}
    try:
        if mn == "p":
            if len(p) >= 9:
                p1, p2, p3 = np.array(p[0:3]), np.array(p[3:6]), np.array(p[6:9])
                n = np.cross(p2 - p1, p3 - p1)
                d = float(n @ p1)
                # MCNP: the origin has negative sense (or (0,0,inf) etc. when through origin)
                if abs(d) < 1e-12:
                    for probe in ([0, 0, 1e6], [0, 1e6, 0], [1e6, 0, 0]):
                        if abs(n @ probe - d) > 1e-6:
                            if n @ probe - d < 0:
                                n, d = -n, -d
                            break
                elif -d > 0:
                    n, d = -n, -d
                return S.Plane(n, d)
            return S.Plane(p[0:3], p[3])
        if mn in ("px", "py", "pz"):
            n = np.zeros(3)
            n[ax[mn[1]]] = 1
            return S.Plane(n, p[0])
        if mn == "so":
            return S.Sphere([0, 0, 0], p[0])
        if mn == "s":
            return S.Sphere(p[0:3], p[3])
        if mn in ("sx", "sy", "sz"):
            c = np.zeros(3)
            c[ax[mn[1]]] = p[0]
            return S.Sphere(c, p[1])
        if mn in ("c/x", "c/y", "c/z"):
            return S.Cylinder(ax[mn[2]], p[0], p[1], p[2])
        if mn in ("cx", "cy", "cz"):
            return S.Cylinder(ax[mn[1]], 0.0, 0.0, p[0])
        if mn in ("k/x", "k/y", "k/z"):
            sheet = int(p[4]) if len(p) > 4 else 0
            return S.Cone(ax[mn[2]], p[0:3], p[3], sheet)
        if mn in ("kx", "ky", "kz"):
            apex = np.zeros(3)
            apex[ax[mn[1]]] = p[0]
            sheet = int(p[2]) if len(p) > 2 else 0
            return S.Cone(ax[mn[1]], apex, p[1], sheet)
        if mn == "sq":
            A, B, C, D, E, F, G, x, y, z = p[:10]
            # A(x-x0)² + ... + 2D(x-x0) + ... + G
            return S.Quadric(
                A, B, C, 0, 0, 0,
                2 * D - 2 * A * x, 2 * E - 2 * B * y, 2 * F - 2 * C * z,
                A * x * x + B * y * y + C * z * z - 2 * D * x - 2 * E * y - 2 * F * z + G,
            )
        if mn == "gq":
            return S.Quadric(*p[:10])
        if mn in ("tx", "ty", "tz"):
            return S.Torus(ax[mn[1]], p[0:3], p[3], p[4], p[5])
        if mn in ("x", "y", "z"):
            pairs = [(p[i], p[i + 1]) for i in range(0, len(p) - 1, 2)]
            return S.AxisymmetricPoints(ax[mn], pairs)
        if mn == "rpp":
            return S.RPP(*p[:6])
        if mn == "sph":
            return S.Sphere(p[0:3], p[3])
        if mn == "box":
            if len(p) >= 12:
                return S.BOX(p[0:3], p[3:6], p[6:9], p[9:12])
            return S.BOX(p[0:3], p[3:6], p[6:9])
        if mn == "rcc":
            return S.RCC(p[0:3], p[3:6], p[6])
        if mn in ("rhp", "hex"):
            if len(p) >= 15:
                return S.RHP(p[0:3], p[3:6], p[6:9], p[9:12], p[12:15])
            return S.RHP(p[0:3], p[3:6], p[6:9])
        if mn == "rec":
            if len(p) >= 12:
                return S.REC(p[0:3], p[3:6], p[6:9], p[9:12])
            return S.REC(p[0:3], p[3:6], p[6:9], p[9])
        if mn == "trc":
            return S.TRC(p[0:3], p[3:6], p[6], p[7])
        if mn == "ell":
            return S.ELL(p[0:3], p[3:6], p[6])
        if mn == "wed":
            return S.WED(p[0:3], p[3:6], p[6:9], p[9:12])
    except (IndexError, ValueError, np.linalg.LinAlgError) as exc:
        raise S.GeometryError(f"bad coefficients for {mn.upper()}: {exc}") from exc
    raise S.GeometryError(f"unsupported surface type {mn.upper()}")


def _parse_transform_values(text: str) -> list[float]:
    return [_float(t) for t in expand_numbers(text.replace("(", " ").replace(")", " ").split()) if t != "j"]


# ======================================================================
def read_mcnp(path: str | Path) -> Model:
    path = Path(path)
    text = path.read_text(errors="replace")
    return parse_mcnp(text, str(path))


def parse_mcnp(text: str, filename: str = "<string>") -> Model:
    title, cell_lines, surf_lines, data_lines = split_blocks(text)
    model = Model("MCNP", filename, title)

    transforms: dict[int, Transform] = {}
    imp_data: Optional[list[str]] = None
    data_cell_params: dict[str, list[str]] = {}

    # ---------------- data block (first: transforms are needed by cells)
    for card, comment, before in _split_cards(data_lines):
        words = card.split()
        if not words:
            continue
        name = words[0].lower()
        m = re.fullmatch(r"(\*?)tr(\d+)", name)
        if m:
            try:
                vals = _parse_transform_values(" ".join(words[1:]))
                transforms[int(m.group(2))] = Transform.from_mcnp(vals, degrees=bool(m.group(1)))
            except Exception as exc:
                model.warn(f"Cannot read {words[0]}: {exc}")
            continue
        m = re.fullmatch(r"m(\d+)", name)
        if m:
            mid = int(m.group(1))
            model.materials[mid] = Material(mid, name=(comment or before)[:60], composition=" ".join(words[1:]))
            continue
        if re.fullmatch(r"imp:[a-z,|#*]+", name) and imp_data is None:
            imp_data = expand_numbers(words[1:])
            continue
        if name in ("u", "fill", "lat", "trcl", "*trcl"):
            data_cell_params[name] = expand_numbers(words[1:])
            continue
        if name.startswith("read"):
            model.warn("READ cards are not followed; include the file content directly")

    # ---------------- surfaces
    for card, comment, _ in _split_cards(surf_lines):
        words = card.split()
        if len(words) < 2:
            continue
        sname = words[0]
        boundary = "transmission"
        if sname.startswith("*"):
            boundary = "reflective"
        elif sname.startswith("+"):
            boundary = "white"
        try:
            sid = int(sname.lstrip("*+"))
        except ValueError:
            model.warn(f"Cannot read surface card: {card[:40]}")
            continue
        k = 1
        tr = None
        try:
            int(words[1])
            n = int(words[1])
            if n > 0:
                tr = transforms.get(n)
                if tr is None:
                    model.warn(f"Surface {sid}: transform TR{n} is not defined")
            else:
                boundary = "periodic"
            k = 2
        except ValueError:
            pass
        mn = words[k]
        try:
            coeffs = [_float(t) for t in expand_numbers(words[k + 1:]) if t != "j"]
            surf = _surface_from_card(mn, coeffs)
        except (S.GeometryError, ValueError, IndexError) as exc:
            model.warn(f"Surface {sid}: {exc}")
            continue
        surf.id = sid
        surf.transform = tr
        surf.boundary = boundary
        surf.coeffs = coeffs
        surf.kind = mn.upper()
        surf.name = comment
        model.surfaces[sid] = surf

    # ---------------- cells
    raw_cells: list[dict] = []
    for card, comment, before in _split_cards(cell_lines):
        words = card.split()
        if len(words) < 2:
            continue
        try:
            cid = int(words[0])
        except ValueError:
            model.warn(f"Cannot read cell card: {card[:40]}")
            continue
        rec: dict = {"id": cid, "card": card, "name": comment or ""}
        rest = card[len(words[0]):].strip()
        if words[1].lower() == "like":
            # j LIKE n BUT params
            m = re.match(r"like\s+(\d+)\s+but\s*(.*)$", rest, re.I)
            if not m:
                model.warn(f"Cell {cid}: cannot read LIKE ... BUT")
                continue
            rec["like"] = int(m.group(1))
            rec["params"] = _parse_params(m.group(2))
            raw_cells.append(rec)
            continue
        try:
            mat = int(words[1])
        except ValueError:
            model.warn(f"Cell {cid}: bad material '{words[1]}'")
            continue
        rest = rest[len(words[1]):].strip()
        dens = None
        if mat != 0:
            dtok = rest.split()[0]
            try:
                dens = _float(dtok)
            except ValueError:
                model.warn(f"Cell {cid}: bad density '{dtok}'")
            rest = rest[len(dtok):].strip()
        km = re.search(r"(?:(?<=[\s)])|^)\*?[a-zA-Z]", rest)
        geom = rest[: km.start()] if km else rest
        params = _parse_params(rest[km.start():]) if km else {}
        rec.update(mat=mat, density=dens, geom=geom, params=params)
        raw_cells.append(rec)

    by_id = {r["id"]: r for r in raw_cells}

    def resolve_like(rec, depth=0):
        if "like" not in rec or depth > 20:
            return rec
        base = by_id.get(rec["like"])
        if base is None:
            model.warn(f"Cell {rec['id']}: LIKE {rec['like']} refers to an unknown cell")
            return None
        base = resolve_like(base, depth + 1)
        if base is None:
            return None
        params = dict(base["params"])
        new = dict(base)
        for key, val in rec["params"].items():
            if key == "mat":
                new["mat"] = int(_float(val))
            elif key == "rho":
                new["density"] = _float(val)
            else:
                params[key] = val
        if new.get("mat", 0) == 0:
            new["density"] = None
        new["params"] = params
        new["id"] = rec["id"]
        new["card"] = rec["card"]
        new["name"] = rec["name"]
        return new

    cells_order: list[int] = []
    for idx, rec in enumerate(raw_cells):
        rec = resolve_like(rec)
        if rec is None:
            continue
        cid = rec["id"]
        try:
            region = parse_geometry(rec["geom"])
        except Exception as exc:
            model.warn(f"Cell {cid}: cannot parse geometry ({exc})")
            continue
        cell = Cell(cid, region=region, material=rec["mat"], density=rec["density"], name=rec["name"], card=rec["card"])
        p = rec["params"]
        # data-card versions of cell parameters
        for key, vals in data_cell_params.items():
            if idx < len(vals) and key not in p and vals[idx] != "j":
                p[key] = vals[idx]
        imp = None
        for key, val in p.items():
            if key.startswith("imp"):
                try:
                    imp = _float(val.split()[0])
                except (ValueError, IndexError):
                    pass
                break
        if imp is None and imp_data is not None and idx < len(imp_data) and imp_data[idx] != "j":
            try:
                imp = _float(imp_data[idx])
            except ValueError:
                pass
        cell.importance = imp
        cell.graveyard = imp == 0
        if "u" in p:
            try:
                cell.universe = abs(int(_float(p["u"].split()[0])))
            except (ValueError, IndexError):
                model.warn(f"Cell {cid}: bad U")
        for key in ("trcl", "*trcl"):
            if key in p:
                cell.transform = _cell_transform(model, cid, p[key], transforms, key.startswith("*"))
        lat = None
        if "lat" in p:
            try:
                lat = int(_float(p["lat"].split()[0]))
            except (ValueError, IndexError):
                model.warn(f"Cell {cid}: bad LAT")
        for key in ("fill", "*fill"):
            if key in p:
                _apply_fill(model, cell, p[key], transforms, key.startswith("*"), lat)
        if lat and getattr(cell, "_lat_pending", None) is None:
            model.warn(f"Cell {cid}: LAT={lat} without FILL")
        model.cells[cid] = cell
        cells_order.append(cid)

    # ---------------- resolve references
    for cell in model.cells.values():
        for node in walk(cell.region):
            if isinstance(node, Halfspace):
                surf = model.surfaces.get(node.sid)
                if surf is None:
                    model.warn(f"Cell {cell.id}: surface {node.sid} is not defined")
                    surf = S.Plane([1, 0, 0], 1e30)  # behaves as "nothing" for -s
                    surf.id = node.sid
                    model.surfaces[node.sid] = surf
                if getattr(node, "facet", None) is not None:
                    model.warn(f"Cell {cell.id}: macrobody facets ({node.sid}.{node.facet}) are approximated by the whole body")
                node.surface = surf
    for cell in model.cells.values():
        for node in walk(cell.region):
            if isinstance(node, CellRef):
                other = model.cells.get(node.cell_id)
                if other is None:
                    model.warn(f"Cell {cell.id}: #{node.cell_id} refers to an unknown cell")
                    node.resolved = Everything()
                else:
                    node.resolved = other.full_region()
    # lattices need the resolved surfaces
    for cell in model.cells.values():
        if getattr(cell, "_lat_pending", None):
            _build_lattice(model, cell)

    model.finalize()
    return model


def _cell_transform(model, cid, text, transforms, degrees) -> Optional[Transform]:
    text = text.strip()
    if text.startswith("("):
        vals = _parse_transform_values(text)
        return Transform.from_mcnp(vals, degrees)
    try:
        n = int(_float(text.split()[0]))
    except (ValueError, IndexError):
        model.warn(f"Cell {cid}: bad TRCL")
        return None
    tr = transforms.get(n)
    if tr is None and n != 0:
        model.warn(f"Cell {cid}: TRCL={n} is not defined")
    return tr


def _apply_fill(model, cell: Cell, text: str, transforms, degrees: bool, lat: Optional[int]) -> None:
    text = text.strip()
    # extract a trailing transform in parentheses for a simple fill
    if ":" not in text.split("(")[0]:
        m = re.match(r"(-?\d+)\s*(\((.*?)\))?", text)
        if not m:
            model.warn(f"Cell {cell.id}: bad FILL '{text}'")
            return
        u = abs(int(m.group(1)))
        tr = None
        if m.group(3) is not None:
            inner = m.group(3).split()
            if len(inner) == 1:
                tr = transforms.get(int(_float(inner[0])))
                if tr is None:
                    model.warn(f"Cell {cell.id}: FILL transform {inner[0]} is not defined")
            else:
                tr = Transform.from_mcnp([_float(v) for v in inner], degrees)
        if lat:
            cell._lat_pending = (lat, None, None, u)  # type: ignore[attr-defined]
        else:
            cell.fill = u
            cell.fill_transform = tr
        return
    # lattice fill array: i1:i2 j1:j2 k1:k2 u u u ...
    if re.search(r"\(", text):
        model.warn(f"Cell {cell.id}: per-element transforms in FILL arrays are ignored")
        text = re.sub(r"\([^)]*\)", " ", text)
    toks = text.split()
    ranges = []
    for t in toks[:3]:
        a, _, b = t.partition(":")
        ranges.append((int(a), int(b)))
    values = [int(_float(v)) for v in expand_numbers(toks[3:]) if v != "j"]
    if not lat:
        model.warn(f"Cell {cell.id}: FILL array without LAT; using the first universe")
        if values:
            cell.fill = abs(values[0])
        return
    cell._lat_pending = (lat, ranges, values, None)  # type: ignore[attr-defined]


def _build_lattice(model: Model, cell: Cell) -> None:
    lat, ranges, values, single = cell._lat_pending  # type: ignore[attr-defined]
    del cell._lat_pending  # type: ignore[attr-defined]
    halfspaces = [n for n in walk(cell.region) if isinstance(n, Halfspace)]
    ordered = []
    seen = set()
    for h in halfspaces:
        if h.sid not in seen:
            seen.add(h.sid)
            ordered.append(h)
    planes = [h for h in ordered if isinstance(h.surface, S.Plane)]
    if len(planes) != len(ordered) or len(planes) < 2:
        model.warn(f"Cell {cell.id}: lattice element must be bounded by planes; lattice ignored")
        if single is not None:
            cell.fill = single
        return
    pairs = []
    senses = []
    for i in range(0, len(planes) - 1, 2):
        pairs.append((planes[i].surface, planes[i + 1].surface))
        senses.append((planes[i].negative, planes[i + 1].negative))
    hexagonal = lat == 2
    if hexagonal:
        # pairs: (1,2) (3,4) (5,6) in-plane, (7,8) axial; we use pairs 0,1 and 3
        if len(pairs) < 3:
            model.warn(f"Cell {cell.id}: LAT=2 needs 6 or 8 planes; lattice ignored")
            return
        use = [pairs[0], pairs[1], pairs[2]] + ([pairs[3]] if len(pairs) > 3 else [])
        use_s = [senses[0], senses[1], senses[2]] + ([senses[3]] if len(senses) > 3 else [])
        pairs, senses = use, use_s
    if ranges is None:
        ranges = [(0, 0)] * 3
    while len(ranges) < 3:
        ranges.append((0, 0))
    cell.lattice = MCNPLattice(cell.id, pairs, senses, hexagonal, ranges, values, single=single, own_universe=cell.universe)
    cell.is_lattice_cell = True
    cell.region = Everything()
    if cell.material:
        model.warn(f"Cell {cell.id}: lattice cell with a material; material ignored")
