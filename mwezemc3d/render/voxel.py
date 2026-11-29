"""3D meshes of the cells: label voxels with the exact classifier, then extract
smooth boundaries between cells with VTK's SurfaceNets.

The result is a :class:`CellMesh`: one triangle soup in which every cell owns a
closed, outward-oriented skin (faces shared by two cells exist once per side),
so any combination of cells can be shown or hidden instantly.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np

from ..geometry.bbox import BBox
from ..geometry.model import Model

QUALITY_PRESETS = {
    "Draft": 400_000,
    "Normal": 1_500_000,
    "High": 5_000_000,
    "Ultra": 14_000_000,
}


def grid_shape(box: BBox, n_voxels: int, max_aspect: float = 3.0) -> tuple[int, int, int]:
    """Voxel counts per axis. Long thin models (e.g. a fuel assembly) get voxels
    stretched along the long axis (at most *max_aspect*) to keep detail across it."""
    size = np.maximum(box.size, 1e-9)
    eff = np.minimum(size, size.min() * max_aspect)  # effective size used for the counts
    h = (np.prod(eff) / n_voxels) ** (1 / 3)
    dims = np.maximum(np.ceil(eff / h).astype(int), 4)
    return int(dims[0]), int(dims[1]), int(dims[2])


@dataclass
class LabelGrid:
    labels: np.ndarray  # (nx, ny, nz) uid / -1
    origin: np.ndarray  # centre of voxel (0,0,0)
    spacing: np.ndarray
    box: BBox


def label_grid(
    model: Model,
    box: BBox,
    n_voxels: int,
    progress: Optional[Callable[[float], None]] = None,
    cancel: Optional[Callable[[], bool]] = None,
) -> Optional[LabelGrid]:
    nx, ny, nz = grid_shape(box, n_voxels)
    spacing = box.size / np.array([nx, ny, nz])
    origin = box.lo + 0.5 * spacing
    xs = origin[0] + spacing[0] * np.arange(nx)
    ys = origin[1] + spacing[1] * np.arange(ny)
    zs = origin[2] + spacing[2] * np.arange(nz)
    labels = np.empty((nx, ny, nz), dtype=np.int32)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    plane = np.column_stack([X.ravel(), Y.ravel(), np.zeros(X.size)])
    per = max(1, int(600_000 // max(plane.shape[0], 1)))
    for k0 in range(0, nz, per):
        if cancel is not None and cancel():
            return None
        ks = range(k0, min(nz, k0 + per))
        pts = np.concatenate([np.column_stack([plane[:, :2], np.full(len(plane), zs[k])]) for k in ks])
        lab, _ = model.classify(pts)
        labels[:, :, k0 : k0 + len(ks)] = lab.reshape(len(ks), nx, ny).transpose(1, 2, 0)
        if progress is not None:
            progress(min(nz, k0 + per) / nz)
    return LabelGrid(labels, origin, spacing, box)


@dataclass
class CellMesh:
    points: np.ndarray  # (P, 3) float32
    normals: np.ndarray  # (P, 3) float32
    faces: np.ndarray  # (F, 3) int64
    face_uid: np.ndarray  # (F,) int32
    grid: LabelGrid

    @property
    def n_faces(self) -> int:
        return len(self.faces)

    def uids(self) -> np.ndarray:
        return np.unique(self.face_uid)

    def submesh(self, visible_uids: np.ndarray):
        """PolyData of the faces of visible cells (pyvista)."""
        import pyvista as pv

        mask = visible_uids[self.face_uid]
        faces = self.faces[mask]
        cells = np.empty((len(faces), 4), dtype=np.int64)
        cells[:, 0] = 3
        cells[:, 1:] = faces
        mesh = pv.PolyData(self.points, cells.ravel())
        mesh.point_data["Normals"] = self.normals
        mesh.point_data.active_normals_name = "Normals"
        mesh.cell_data["uid"] = self.face_uid[mask]
        return mesh


def build_mesh(
    grid: LabelGrid,
    exclude: Optional[np.ndarray] = None,
    smoothing: int = 16,
    progress: Optional[Callable[[float], None]] = None,
    model: Optional[Model] = None,
    snap_iterations: int = 7,
) -> Optional[CellMesh]:
    """SurfaceNets surfaces of every labelled cell. *exclude* (bool by uid) is treated as background."""
    import pyvista as pv
    import vtk
    from vtk.util.numpy_support import vtk_to_numpy

    lab = grid.labels.astype(np.int64) + 1  # 0 = background
    if exclude is not None and exclude.size:
        ex = np.concatenate([[True], exclude.astype(bool)])
        lab[ex[lab]] = 0
    # pad with background so that the outside of the model is closed
    lab = np.pad(lab, 1, constant_values=0)
    values = np.unique(lab)
    values = values[values > 0]
    if values.size == 0:
        return None
    img = pv.ImageData(
        dimensions=lab.shape,
        spacing=tuple(grid.spacing),
        origin=tuple(grid.origin - grid.spacing),
    )
    img.point_data["labels"] = lab.ravel(order="F").astype(np.int32)
    sn = vtk.vtkSurfaceNets3D()
    sn.SetInputData(img)
    sn.SetInputArrayToProcess(0, 0, 0, vtk.vtkDataObject.FIELD_ASSOCIATION_POINTS, "labels")
    sn.SetBackgroundLabel(0)
    sn.SetNumberOfLabels(len(values))
    for i, v in enumerate(values):
        sn.SetValue(i, float(v))
    sn.SetOutputMeshTypeToTriangles()
    if smoothing > 0:
        sn.SmoothingOn()
        sn.SetNumberOfIterations(int(smoothing))
    else:
        sn.SmoothingOff()
    sn.Update()
    if progress is not None:
        progress(0.7)
    out = sn.GetOutput()
    if out.GetNumberOfCells() == 0:
        return None
    pts = vtk_to_numpy(out.GetPoints().GetData()).astype(np.float64)
    conn = vtk_to_numpy(out.GetPolys().GetConnectivityArray()).reshape(-1, 3).astype(np.int64)
    bl = vtk_to_numpy(out.GetCellData().GetArray("BoundaryLabels")).astype(np.int64).reshape(-1, 2)

    # one copy of each face per side, oriented outwards from that side's cell
    a_side = bl[:, 0] > 0
    b_side = bl[:, 1] > 0
    faces = np.concatenate([conn[a_side], conn[b_side][:, ::-1]])
    uid = np.concatenate([bl[a_side, 0], bl[b_side, 1]]) - 1
    # duplicate vertices per cell so that each skin is shaded independently
    npts = len(pts)
    keys = uid[:, None] * npts + faces
    uniq, inv = np.unique(keys.ravel(), return_inverse=True)
    new_pts = pts[uniq % npts]
    new_faces = inv.reshape(-1, 3)
    vert_uid = (uniq // npts).astype(np.int64)
    normals = _vertex_normals(new_pts, new_faces)
    if model is not None and snap_iterations > 0:
        new_pts = snap_to_geometry(model, new_pts, normals, vert_uid, float(grid.spacing.max()), snap_iterations, progress)
        normals = _vertex_normals(new_pts, new_faces)
    if progress is not None:
        progress(1.0)
    return CellMesh(new_pts.astype(np.float32), normals.astype(np.float32), new_faces, uid.astype(np.int32), grid)


def snap_to_geometry(model, pts, normals, vert_uid, delta, iterations=7, progress=None, chunk=500_000):
    """Move each vertex along its normal onto the exact boundary of its own cell.

    For a vertex of cell *u* with outward normal *n*, the true surface lies where
    the classification along ``p + t n`` (``-delta <= t <= delta``) stops being *u*;
    it is found by bisection with the exact CSG classifier.
    """
    out = pts.copy()
    n = len(pts)
    for s0 in range(0, n, chunk):
        sl = slice(s0, min(n, s0 + chunk))
        p, nr, u = pts[sl], normals[sl], vert_uid[sl]
        lo = np.full(len(p), -delta)
        hi = np.full(len(p), delta)
        lab_lo, _ = model.classify(p + lo[:, None] * nr)
        lab_hi, _ = model.classify(p + hi[:, None] * nr)
        ok = (lab_lo == u) & (lab_hi != u)
        idx = np.nonzero(ok)[0]
        for _ in range(iterations):
            if idx.size == 0:
                break
            mid = 0.5 * (lo[idx] + hi[idx])
            lab, _ = model.classify(p[idx] + mid[:, None] * nr[idx])
            inside = lab == u[idx]
            lo[idx[inside]] = mid[inside]
            hi[idx[~inside]] = mid[~inside]
        t = 0.5 * (lo + hi)
        t[~ok] = 0.0
        out[sl] = p + t[:, None] * nr
        if progress is not None:
            progress(0.7 + 0.3 * min(1.0, (s0 + chunk) / n))
    return out


def _vertex_normals(pts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    v0, v1, v2 = pts[faces[:, 0]], pts[faces[:, 1]], pts[faces[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)  # area-weighted
    vn = np.zeros_like(pts)
    for k in range(3):
        np.add.at(vn, faces[:, k], fn)
    norm = np.linalg.norm(vn, axis=1, keepdims=True)
    norm[norm == 0] = 1
    return vn / norm


def estimate_voxels_label(n: int) -> str:
    for name, v in QUALITY_PRESETS.items():
        if n <= v:
            return name
    return "Ultra"


def voxel_size(box: BBox, n_voxels: int) -> float:
    return float((np.prod(np.maximum(box.size, 1e-9)) / n_voxels) ** (1 / 3))


__all__ = [
    "QUALITY_PRESETS",
    "LabelGrid",
    "CellMesh",
    "label_grid",
    "build_mesh",
    "grid_shape",
    "voxel_size",
    "math",
]
