"""MCNP mesh tally (FMESH ``meshtal``) reader — rectangular meshes, column format."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass
class MeshTally:
    number: int
    particle: str = ""
    x: np.ndarray = field(default_factory=lambda: np.zeros(0))
    y: np.ndarray = field(default_factory=lambda: np.zeros(0))
    z: np.ndarray = field(default_factory=lambda: np.zeros(0))
    values: np.ndarray = field(default_factory=lambda: np.zeros((0, 0, 0)))
    errors: np.ndarray = field(default_factory=lambda: np.zeros((0, 0, 0)))

    @property
    def label(self) -> str:
        return f"FMESH {self.number}" + (f" ({self.particle})" if self.particle else "")

    def sample(self, pts: np.ndarray) -> np.ndarray:
        """Value of the voxel containing each point (NaN outside)."""
        out = np.full(len(pts), np.nan)
        ix = np.searchsorted(self.x, pts[:, 0]) - 1
        iy = np.searchsorted(self.y, pts[:, 1]) - 1
        iz = np.searchsorted(self.z, pts[:, 2]) - 1
        nx, ny, nz = self.values.shape
        ok = (ix >= 0) & (ix < nx) & (iy >= 0) & (iy < ny) & (iz >= 0) & (iz < nz)
        out[ok] = self.values[ix[ok], iy[ok], iz[ok]]
        return out


def _nums(text: str) -> np.ndarray:
    return np.array([float(v) for v in text.split()])


def read_meshtal(path: str | Path) -> list[MeshTally]:
    text = Path(path).read_text(errors="replace")
    chunks = re.split(r"(?im)^\s*Mesh Tally Number\s+", text)[1:]
    tallies: list[MeshTally] = []
    for chunk in chunks:
        lines = chunk.splitlines()
        num = int(lines[0].split()[0])
        t = MeshTally(num)
        m = re.search(r"(?im)^\s*(neutron|photon|electron|proton|\w+)\s+mesh tally", chunk)
        if m:
            t.particle = m.group(1).lower()
        if re.search(r"(?im)^\s*R direction", chunk):
            continue  # cylindrical meshes are not supported
        for axis in "XYZ":
            mm = re.search(rf"(?im)^\s*{axis} direction:\s*(.*?)\n\s*(?=[XYZ] direction|Energy|Time|\n)", chunk + "\n\n", re.S)
            if not mm:
                break
            setattr(t, axis.lower(), _nums(mm.group(1)))
        if t.z.size < 2:
            continue
        hdr = re.search(r"(?im)^(.*\bResult\b.*\bRel Error\b.*)$", chunk)
        if not hdr:
            continue
        cols = re.split(r"\s{2,}", hdr.group(1).strip())
        cols = [c.lower() for c in cols]
        body = chunk[hdr.end():].strip().splitlines()
        rows = []
        for line in body:
            parts = line.split()
            if not parts:
                break
            if parts[0].lower() == "total":
                parts = ["inf"] + parts[1:]
            try:
                rows.append([float(v) for v in parts])
            except ValueError:
                break
        if not rows:
            continue
        data = np.array(rows)
        has_energy = cols[0].startswith("energy")
        xi = 1 if has_energy else 0
        nx, ny, nz = len(t.x) - 1, len(t.y) - 1, len(t.z) - 1
        if has_energy:
            # keep the total over energy if present, else the last energy bin
            e = data[:, 0]
            keep = np.isinf(e) if np.isinf(e).any() else e == e.max()
            data = data[keep]
        res_col = xi + 3
        if data.shape[0] < nx * ny * nz:
            continue
        data = data[-nx * ny * nz:]
        ix = np.clip(np.searchsorted(t.x, data[:, xi]) - 1, 0, nx - 1)
        iy = np.clip(np.searchsorted(t.y, data[:, xi + 1]) - 1, 0, ny - 1)
        iz = np.clip(np.searchsorted(t.z, data[:, xi + 2]) - 1, 0, nz - 1)
        t.values = np.zeros((nx, ny, nz))
        t.errors = np.zeros((nx, ny, nz))
        t.values[ix, iy, iz] = data[:, res_col]
        t.errors[ix, iy, iz] = data[:, res_col + 1]
        tallies.append(t)
    return tallies
