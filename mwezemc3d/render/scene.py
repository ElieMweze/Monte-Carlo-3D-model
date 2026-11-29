"""High-level helpers shared by the GUI and the command line."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np

from ..geometry.bbox import BBox
from ..geometry.model import Model
from .voxel import QUALITY_PRESETS, CellMesh, build_mesh, label_grid


@dataclass
class MeshSettings:
    quality: str = "Normal"
    smoothing: int = 16
    snap: bool = True
    box: Optional[BBox] = None  # region of interest; None = model bounds
    include_void: bool = True  # build skins for void cells too (hidden by default)
    extra: dict = field(default_factory=dict)

    @property
    def n_voxels(self) -> int:
        return QUALITY_PRESETS.get(self.quality, QUALITY_PRESETS["Normal"])


def make_cell_mesh(
    model: Model,
    settings: MeshSettings,
    progress: Optional[Callable[[float, str], None]] = None,
    cancel: Optional[Callable[[], bool]] = None,
) -> Optional[CellMesh]:
    box = settings.box or model.bounds()

    def p1(f):
        if progress:
            progress(0.65 * f, "Classifying voxels with the exact geometry")

    grid = label_grid(model, box, settings.n_voxels, p1, cancel)
    if grid is None:
        return None
    exclude = np.array([c.graveyard or (c.is_void and not settings.include_void) for c in model.cell_list], dtype=bool)

    def p2(f):
        if progress:
            progress(0.65 + 0.35 * f, "Building smooth cell surfaces" if f < 0.7 else "Snapping vertices to exact surfaces")

    return build_mesh(
        grid,
        exclude,
        smoothing=settings.smoothing,
        progress=p2,
        model=model,
        snap_iterations=7 if settings.snap else 0,
    )


def default_visibility(model: Model) -> np.ndarray:
    """Visible by default: every non-void, non-graveyard cell."""
    return np.array([not (c.graveyard or c.is_void) for c in model.cell_list], dtype=bool)


def parse_plane(text: str) -> tuple[int, float]:
    """``"z=10"`` -> (2, 10.0)."""
    axis, _, value = text.partition("=")
    axis = axis.strip().lower()
    if axis not in ("x", "y", "z"):
        raise ValueError(f"plane must look like x=0, y=1.5 or z=-3 (got {text!r})")
    return "xyz".index(axis), float(value)


def cap_slice(model: Model, axis: int, position: float, box: BBox, max_pixels: int = 900, cancel=None):
    """Exact slice used to cap a cut-away (returns a SliceResult)."""
    from .slicer import PLANE_AXES, compute_slice

    ua, va = PLANE_AXES[axis]
    ext = (box.lo[ua], box.hi[ua], box.lo[va], box.hi[va])
    du, dv = ext[1] - ext[0], ext[3] - ext[2]
    if du >= dv:
        w = max_pixels
        h = max(2, int(round(max_pixels * dv / du)))
    else:
        h = max_pixels
        w = max(2, int(round(max_pixels * du / dv)))
    return compute_slice(model, axis, position, ext, w, h, cancel=cancel)


def cap_mesh(res, colors: np.ndarray, visible: np.ndarray, offset: float = 0.0, highlight=None):
    """A flat grid of coloured pixels lying on the slice plane (pyvista)."""
    import pyvista as pv

    from .slicer import PLANE_AXES, colorize

    h, w = res.labels.shape
    umin, umax, vmin, vmax = res.extent
    ua, va = PLANE_AXES[res.axis]
    dims = [1, 1, 1]
    spacing = [1.0, 1.0, 1.0]
    origin = [0.0, 0.0, 0.0]
    dims[ua], dims[va] = w + 1, h + 1
    spacing[ua], spacing[va] = (umax - umin) / w, (vmax - vmin) / h
    origin[ua], origin[va], origin[res.axis] = umin, vmin, res.position + offset
    img = pv.ImageData(dimensions=dims, spacing=spacing, origin=origin)
    rgba = colorize(res, colors, visible, edges=True, highlight=highlight)
    rgba = np.flipud(rgba).reshape(-1, 4)
    img.cell_data["rgba"] = rgba
    keep = np.nonzero(rgba[:, 3] > 0)[0]
    if keep.size == 0:
        return None
    return img.extract_cells(keep)
