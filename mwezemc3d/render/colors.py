"""Colour schemes for cells, materials and universes."""
from __future__ import annotations

import colorsys
import re

import numpy as np

from ..geometry.model import Model

GOLDEN = 0.618033988749895

# keyword -> RGB (0-255).  Checked in order against material names/compositions.
REALISTIC = [
    (r"\b(b4c|boron carbide|absorber|control|hafnium|ag-?in-?cd|aic)\b", (40, 40, 48)),
    (r"(gadolin|gd2o3|\bgd\b)", (150, 90, 190)),
    (r"(\buo2\b|\bmox\b|\bfuel\b|uranium|\bu235\b|\bpu239\b|922[35]|uo2)", (226, 120, 40)),
    (r"(heavy water|\bd2o\b)", (60, 110, 210)),
    (r"(water|\bh2o\b|moderator|coolant|lwtr)", (70, 160, 235)),
    (r"(zirc|\bzr\b|zry|clad|m5\b|zirlo)", (190, 196, 204)),
    (r"(lead|\bpb\b)", (95, 100, 112)),
    (r"(tungsten|\bw\b)", (120, 120, 130)),
    (r"(steel|ss304|ss316|inconel|iron|\bfe\b|eurofer)", (140, 150, 165)),
    (r"(concrete|cement|baryte)", (200, 190, 165)),
    (r"(graphite|carbon|\bc\b)", (70, 70, 75)),
    (r"(beryllium|\bbe\b)", (210, 210, 180)),
    (r"(lithium|\bli\b|breeder|pbli|li4sio4|li2tio3)", (230, 200, 90)),
    (r"(copper|\bcu\b)", (196, 120, 70)),
    (r"(alumin|\bal\b)", (175, 180, 190)),
    (r"(polyeth|\bpoly\b|plastic|\bch2\b|paraffin)", (240, 240, 225)),
    (r"(sodium|\bna\b)", (200, 200, 140)),
    (r"(helium|\bhe\b|argon|nitrogen|\bgas\b|air|vacuum)", (225, 235, 240)),
    (r"(soil|rock|earth|sand)", (150, 120, 80)),
    (r"(salt|flibe|flinak)", (180, 220, 200)),
]


def distinct_color(i: int, sat: float = 0.62, val: float = 0.92) -> tuple[int, int, int]:
    """Pleasant, well-separated colour for integer *i* (golden-ratio hue walk)."""
    h = (0.08 + i * GOLDEN) % 1.0
    s = sat - 0.12 * ((i // 7) % 3) * 0.5
    v = val - 0.1 * ((i // 3) % 2)
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return int(r * 255), int(g * 255), int(b * 255)


def realistic_color(text: str) -> tuple[int, int, int] | None:
    t = text.lower()
    for pat, rgb in REALISTIC:
        if re.search(pat, t):
            return rgb
    return None


SCHEMES = ("Material", "Realistic", "Cell", "Universe", "Density")


def cell_colors(model: Model, scheme: str = "Material") -> np.ndarray:
    """RGB uint8 array (n_cells, 3), indexed by cell uid."""
    n = len(model.cell_list)
    out = np.zeros((n, 3), dtype=np.uint8)
    scheme = scheme.capitalize()
    mats = sorted({c.material for c in model.cell_list if c.material > 0})
    mat_index = {m: k for k, m in enumerate(mats)}
    unis = sorted(model.universes)
    uni_index = {u: k for k, u in enumerate(unis)}
    dens = np.array([abs(c.density) if c.density else 0.0 for c in model.cell_list])
    dmax = dens.max() if n and dens.max() > 0 else 1.0
    for c in model.cell_list:
        if c.is_void:
            rgb = (214, 226, 236)
        elif scheme == "Cell":
            rgb = distinct_color(c.uid)
        elif scheme == "Universe":
            rgb = distinct_color(uni_index.get(c.universe, 0) * 3 + 1)
        elif scheme == "Density":
            t = (abs(c.density or 0.0) / dmax) ** 0.5
            rgb = _viridis(t)
        elif scheme == "Realistic":
            m = model.materials.get(c.material)
            text = " ".join(filter(None, [m.name if m else "", c.name, m.composition if m else ""]))
            rgb = realistic_color(text) or distinct_color(mat_index[c.material])
        else:
            rgb = distinct_color(mat_index[c.material])
        out[c.uid] = rgb
    return out


def _viridis(t: float) -> tuple[int, int, int]:
    stops = np.array(
        [[68, 1, 84], [59, 82, 139], [33, 145, 140], [94, 201, 98], [253, 231, 37]], dtype=float
    )
    t = min(max(t, 0.0), 1.0) * (len(stops) - 1)
    i = int(min(t, len(stops) - 2))
    f = t - i
    c = stops[i] * (1 - f) + stops[i + 1] * f
    return int(c[0]), int(c[1]), int(c[2])


def colormap(values: np.ndarray, name: str = "turbo", log: bool = True, vmin=None, vmax=None):
    """Map values to RGBA uint8 using matplotlib if present (fallback: viridis)."""
    v = np.asarray(values, float)
    finite = np.isfinite(v) & ((v > 0) if log else True)
    out = np.zeros(v.shape + (4,), dtype=np.uint8)
    if not finite.any():
        return out, (0.0, 1.0)
    w = np.where(finite, v, np.nan)
    if log:
        w = np.log10(np.where(finite, v, 1.0))
        w[~finite] = np.nan
    lo = np.nanmin(w) if vmin is None else (np.log10(vmin) if log else vmin)
    hi = np.nanmax(w) if vmax is None else (np.log10(vmax) if log else vmax)
    if hi <= lo:
        hi = lo + 1
    t = np.clip((w - lo) / (hi - lo), 0, 1)
    try:
        from matplotlib import colormaps

        rgba = colormaps[name](np.nan_to_num(t))
        out[...] = (rgba * 255).astype(np.uint8)
    except Exception:  # pragma: no cover
        flat = np.nan_to_num(t).ravel()
        out.reshape(-1, 4)[:, :3] = np.array([_viridis(x) for x in flat], dtype=np.uint8)
        out[..., 3] = 255
    out[~finite] = 0
    rng = (10**lo, 10**hi) if log else (lo, hi)
    return out, rng
