"""Pick the right reader for a file or folder."""
from __future__ import annotations

from pathlib import Path

from .model import Model


def detect_code(path: str | Path) -> str:
    p = Path(path)
    if p.is_dir():
        return "openmc"
    if p.suffix.lower() == ".xml":
        return "openmc"
    try:
        head = p.read_text(errors="replace")[:4096].lstrip()
    except OSError:
        return "mcnp"
    if head.startswith("<?xml") or head.startswith("<geometry") or head.startswith("<model"):
        return "openmc"
    return "mcnp"


def load_model(path: str | Path, code: str | None = None) -> Model:
    """Read an MCNP input or an OpenMC XML model (file or folder)."""
    code = (code or detect_code(path)).lower()
    if code == "openmc":
        from .openmc_xml import read_openmc

        return read_openmc(path)
    from .mcnp import read_mcnp

    return read_mcnp(path)
