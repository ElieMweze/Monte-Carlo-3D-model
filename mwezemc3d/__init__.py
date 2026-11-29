"""MwezeMC3D — Mweze Monte Carlo 3D: a 3D viewer for MCNP and OpenMC models."""
__version__ = "1.0.0"
APP_NAME = "MwezeMC3D"
APP_LONG_NAME = "Mweze Monte Carlo 3D"

from .geometry import load_model  # noqa: E402

__all__ = ["load_model", "__version__", "APP_NAME", "APP_LONG_NAME"]
