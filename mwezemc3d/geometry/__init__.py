"""Geometry engine: MCNP / OpenMC readers and an exact point classifier."""
from .bbox import BBox
from .loader import detect_code, load_model
from .model import Cell, Material, Model, UNDEFINED
from .surfaces import GeometryError

__all__ = ["BBox", "Cell", "Material", "Model", "UNDEFINED", "GeometryError", "load_model", "detect_code"]
