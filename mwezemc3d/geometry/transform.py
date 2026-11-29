"""Rigid transforms (rotation + translation) used by surfaces, cells and fills.

A :class:`Transform` maps *local* coordinates to *parent* coordinates::

    x_parent = R @ x_local + t

Geometry queries go the other way (a point in the parent frame is brought into
the local frame) with :meth:`Transform.to_local`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .bbox import BBox


@dataclass
class Transform:
    rotation: np.ndarray = field(default_factory=lambda: np.eye(3))
    translation: np.ndarray = field(default_factory=lambda: np.zeros(3))

    def __post_init__(self) -> None:
        self.rotation = np.asarray(self.rotation, dtype=float).reshape(3, 3)
        self.translation = np.asarray(self.translation, dtype=float).reshape(3)

    # ------------------------------------------------------------------
    @property
    def is_identity(self) -> bool:
        return bool(
            np.allclose(self.rotation, np.eye(3)) and np.allclose(self.translation, 0)
        )

    @property
    def has_rotation(self) -> bool:
        return not np.allclose(self.rotation, np.eye(3))

    def to_local(self, pts: np.ndarray) -> np.ndarray:
        """Parent -> local:  x_local = R^T (x_parent - t)."""
        return (pts - self.translation) @ self.rotation

    def to_parent(self, pts: np.ndarray) -> np.ndarray:
        """Local -> parent:  x_parent = R x_local + t."""
        return pts @ self.rotation.T + self.translation

    def compose(self, inner: "Transform") -> "Transform":
        """Return ``self ∘ inner`` (apply *inner* first, then *self*)."""
        return Transform(
            self.rotation @ inner.rotation,
            self.rotation @ inner.translation + self.translation,
        )

    def bbox_to_parent(self, box: BBox) -> BBox:
        """Bounding box, in the parent frame, of a local-frame box."""
        if self.is_identity:
            return box
        R = self.rotation
        lo, hi = box.lo, box.hi
        if box.is_finite:
            corners = np.array(
                [[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
            )
            pc = self.to_parent(corners)
            return BBox(pc.min(axis=0), pc.max(axis=0))
        # Infinite extent: exact only for (signed) axis permutations.
        if np.allclose(np.abs(R), np.round(np.abs(R))) and np.allclose(
            np.abs(R).sum(axis=0), 1
        ):
            nlo = np.empty(3)
            nhi = np.empty(3)
            for i in range(3):
                j = int(np.argmax(np.abs(R[i])))
                s = np.sign(R[i, j])
                a, b = (lo[j], hi[j]) if s > 0 else (-hi[j], -lo[j])
                nlo[i] = a + self.translation[i]
                nhi[i] = b + self.translation[i]
            return BBox(nlo, nhi)
        return BBox.infinite()

    # ------------------------------------------------------------------
    @classmethod
    def from_mcnp(cls, values: list[float], degrees: bool = False) -> "Transform":
        """Build from an MCNP TR card: ``o1 o2 o3 [xx' yx' zx' xy' yy' zy' xz' yz' zz'] [m]``."""
        vals = list(values)
        t = np.array((vals + [0.0, 0.0, 0.0])[:3], dtype=float)
        rot_vals = vals[3:]
        m = 1
        if len(rot_vals) in (1, 4, 7, 10):
            m = int(rot_vals[-1])
            rot_vals = rot_vals[:-1]
        if degrees and rot_vals:
            rot_vals = [math.cos(math.radians(v)) for v in rot_vals]
        R = np.eye(3)
        if len(rot_vals) == 9:
            # b1..b3 are the components of x' in the main system, etc.
            R = np.array(rot_vals, dtype=float).reshape(3, 3).T
        elif len(rot_vals) == 6:
            a = np.array(rot_vals[:3], dtype=float)
            b = np.array(rot_vals[3:6], dtype=float)
            R = np.column_stack([a, b, np.cross(a, b)])
        elif len(rot_vals) == 3:
            # Only x' given: build an orthonormal frame around it.
            a = np.array(rot_vals, dtype=float)
            a /= np.linalg.norm(a)
            helper = np.array([0.0, 0.0, 1.0]) if abs(a[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
            b = np.cross(helper, a)
            b /= np.linalg.norm(b)
            R = np.column_stack([a, b, np.cross(a, b)])
        R = _orthonormalize(R)
        if m == -1:
            # o is the main origin expressed in the auxiliary system:
            #   x_aux = R^T x_main + o   =>   x_main = R (x_aux - o)
            return cls(R, -R @ t)
        return cls(R, t)

    @classmethod
    def from_openmc(cls, translation=None, rotation=None) -> "Transform":
        """OpenMC cell fill transform.

        OpenMC evaluates the filling universe at ``R (x - t)`` where ``R`` is built
        from the (phi, theta, psi) angles in degrees, or given as a 3x3 matrix.
        """
        t = np.zeros(3) if translation is None else np.asarray(translation, float)
        if rotation is None:
            R_fwd = np.eye(3)
        else:
            rot = np.asarray(rotation, float).ravel()
            if rot.size == 9:
                R_fwd = rot.reshape(3, 3)
            else:
                phi, theta, psi = np.radians(rot[:3])
                cf, sf = math.cos(phi), math.sin(phi)
                ct, st = math.cos(theta), math.sin(theta)
                cp, sp = math.cos(psi), math.sin(psi)
                R_fwd = np.array(
                    [
                        [ct * cp, -cf * sp + sf * st * cp, sf * sp + cf * st * cp],
                        [ct * sp, cf * cp + sf * st * sp, -sf * cp + cf * st * sp],
                        [-st, sf * ct, cf * ct],
                    ]
                )
        # x_local = R_fwd (x - t)  =>  rotation of our Transform is R_fwd^T
        return cls(R_fwd.T, t)


def _orthonormalize(R: np.ndarray) -> np.ndarray:
    """Clean up rounding in hand-typed rotation matrices."""
    try:
        u, _, vt = np.linalg.svd(R)
        Q = u @ vt
        if np.linalg.det(Q) < 0:
            u[:, -1] *= -1
            Q = u @ vt
        return Q
    except np.linalg.LinAlgError:  # pragma: no cover
        return np.eye(3)
