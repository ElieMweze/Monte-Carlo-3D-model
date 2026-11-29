"""Axis-aligned bounding boxes, possibly unbounded on some sides."""
from __future__ import annotations

import numpy as np

INF = float("inf")


class BBox:
    __slots__ = ("lo", "hi")

    def __init__(self, lo, hi) -> None:
        self.lo = np.asarray(lo, dtype=float).copy()
        self.hi = np.asarray(hi, dtype=float).copy()

    @classmethod
    def infinite(cls) -> "BBox":
        return cls([-INF] * 3, [INF] * 3)

    @classmethod
    def empty(cls) -> "BBox":
        return cls([INF] * 3, [-INF] * 3)

    @classmethod
    def axis(cls, axis: int, lo: float = -INF, hi: float = INF) -> "BBox":
        b = cls.infinite()
        b.lo[axis] = lo
        b.hi[axis] = hi
        return b

    # ------------------------------------------------------------------
    @property
    def is_empty(self) -> bool:
        return bool(np.any(self.lo > self.hi))

    @property
    def is_finite(self) -> bool:
        return bool(np.all(np.isfinite(self.lo)) and np.all(np.isfinite(self.hi)))

    @property
    def size(self) -> np.ndarray:
        return self.hi - self.lo

    @property
    def center(self) -> np.ndarray:
        return 0.5 * (self.lo + self.hi)

    def intersect(self, other: "BBox") -> "BBox":
        return BBox(np.maximum(self.lo, other.lo), np.minimum(self.hi, other.hi))

    def union(self, other: "BBox") -> "BBox":
        if self.is_empty:
            return other.copy()
        if other.is_empty:
            return self.copy()
        return BBox(np.minimum(self.lo, other.lo), np.maximum(self.hi, other.hi))

    def overlaps(self, lo: np.ndarray, hi: np.ndarray) -> bool:
        return bool(np.all(self.lo <= hi) and np.all(self.hi >= lo))

    def contains_mask(self, pts: np.ndarray) -> np.ndarray:
        m = np.ones(len(pts), dtype=bool)
        for i in range(3):
            if np.isfinite(self.lo[i]):
                m &= pts[:, i] >= self.lo[i]
            if np.isfinite(self.hi[i]):
                m &= pts[:, i] <= self.hi[i]
        return m

    def padded(self, frac: float = 0.02) -> "BBox":
        pad = np.where(np.isfinite(self.size), self.size * frac, 0.0)
        pad = np.maximum(pad, 1e-6)
        return BBox(self.lo - pad, self.hi + pad)

    def copy(self) -> "BBox":
        return BBox(self.lo, self.hi)

    def as_list(self) -> list[float]:
        return [self.lo[0], self.hi[0], self.lo[1], self.hi[1], self.lo[2], self.hi[2]]

    def __repr__(self) -> str:
        return "BBox(" + ", ".join(f"[{a:g}, {b:g}]" for a, b in zip(self.lo, self.hi)) + ")"
