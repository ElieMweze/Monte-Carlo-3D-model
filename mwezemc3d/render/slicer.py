"""Exact 2D slices: every pixel is classified against the real CSG geometry."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np

from ..geometry.model import Model

AXIS_NAMES = ("x", "y", "z")
# for a slice normal to axis k: (horizontal axis, vertical axis)
PLANE_AXES = {0: (1, 2), 1: (0, 2), 2: (0, 1)}


@dataclass
class SliceResult:
    axis: int
    position: float
    extent: tuple[float, float, float, float]  # umin, umax, vmin, vmax
    labels: np.ndarray  # (h, w) uid, -1 undefined; row 0 = top (vmax)
    materials: np.ndarray

    @property
    def shape(self):
        return self.labels.shape

    def pixel_to_world(self, col: float, row: float) -> np.ndarray:
        h, w = self.labels.shape
        umin, umax, vmin, vmax = self.extent
        u = umin + (col + 0.5) / w * (umax - umin)
        v = vmax - (row + 0.5) / h * (vmax - vmin)
        p = np.zeros(3)
        a, b = PLANE_AXES[self.axis]
        p[a], p[b], p[self.axis] = u, v, self.position
        return p


def slice_points(axis: int, position: float, extent, width: int, height: int) -> np.ndarray:
    umin, umax, vmin, vmax = extent
    us = umin + (np.arange(width) + 0.5) / width * (umax - umin)
    vs = vmax - (np.arange(height) + 0.5) / height * (vmax - vmin)
    U, V = np.meshgrid(us, vs)
    pts = np.empty((height * width, 3))
    a, b = PLANE_AXES[axis]
    pts[:, a] = U.ravel()
    pts[:, b] = V.ravel()
    pts[:, axis] = position
    return pts


def compute_slice(
    model: Model,
    axis: int,
    position: float,
    extent,
    width: int,
    height: int,
    cancel: Optional[Callable[[], bool]] = None,
    chunk: int = 400_000,
) -> Optional[SliceResult]:
    pts = slice_points(axis, position, extent, width, height)
    labels = np.empty(len(pts), dtype=np.int64)
    mats = np.empty(len(pts), dtype=np.int64)
    for s in range(0, len(pts), chunk):
        if cancel is not None and cancel():
            return None
        lab, mat = model.classify(pts[s : s + chunk])
        labels[s : s + chunk] = lab
        mats[s : s + chunk] = mat
    return SliceResult(axis, position, tuple(extent), labels.reshape(height, width), mats.reshape(height, width))


def boundaries(labels: np.ndarray) -> np.ndarray:
    """Boolean mask of pixels lying on a cell boundary."""
    edge = np.zeros(labels.shape, dtype=bool)
    d = labels[:, 1:] != labels[:, :-1]
    edge[:, 1:] |= d
    d = labels[1:, :] != labels[:-1, :]
    edge[1:, :] |= d
    return edge


def colorize(
    res: SliceResult,
    colors: np.ndarray,
    visible: Optional[np.ndarray] = None,
    edges: bool = True,
    edge_rgb=(25, 30, 40),
    background=(0, 0, 0, 0),
    highlight: Optional[int] = None,
) -> np.ndarray:
    """RGBA uint8 image for a slice. Hidden / undefined pixels get *background*."""
    lab = res.labels
    h, w = lab.shape
    img = np.zeros((h, w, 4), dtype=np.uint8)
    img[...] = background
    ok = lab >= 0
    if visible is not None:
        ok &= visible[np.clip(lab, 0, None)]
    img[ok, :3] = colors[lab[ok]]
    img[ok, 3] = 255
    if highlight is not None and highlight >= 0:
        hm = lab == highlight
        img[hm, :3] = (0.55 * img[hm, :3] + 0.45 * np.array([255, 235, 80])).astype(np.uint8)
    if edges:
        e = boundaries(lab) & (ok | np.roll(ok, 1, 0) | np.roll(ok, 1, 1))
        img[e, :3] = edge_rgb
        img[e, 3] = 255
    return img


def label_positions(res: SliceResult, min_pixels: int = 80, max_labels: int = 600) -> list[tuple[int, float, float]]:
    """(uid, col, row) of a good label position for each sizeable region in the slice."""
    from scipy import ndimage

    lab = res.labels
    out: list[tuple[int, float, float]] = []
    for uid in np.unique(lab):
        if uid < 0:
            continue
        mask = lab == uid
        comps, n = ndimage.label(mask)
        if n == 0:
            continue
        for k, sl in enumerate(ndimage.find_objects(comps)):
            if sl is None:
                continue
            comp = np.pad(comps[sl] == (k + 1), 1)
            if comp.sum() < min_pixels:
                continue
            dist = ndimage.distance_transform_edt(comp)
            r, c = np.unravel_index(np.argmax(dist), dist.shape)
            if dist[r, c] >= 5:
                out.append((int(uid), float(c - 1 + sl[1].start), float(r - 1 + sl[0].start)))
            if len(out) >= max_labels:
                return out
    return out
