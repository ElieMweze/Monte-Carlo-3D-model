"""Constructive-solid-geometry region trees.

A region is a boolean expression of surface half-spaces.  Evaluation works on
whole arrays of points; each surface is evaluated at most once per call thanks
to a small per-call cache.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from .bbox import BBox
from .transform import Transform


class Node:
    def evaluate(self, pts: np.ndarray, cache: dict) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError

    def bbox(self, negated: bool = False) -> BBox:  # pragma: no cover
        raise NotImplementedError

    def surfaces(self) -> set[int]:
        return set()

    def __str__(self) -> str:  # pragma: no cover
        return self.__class__.__name__


class Everything(Node):
    def evaluate(self, pts, cache):
        return np.ones(len(pts), dtype=bool)

    def bbox(self, negated=False):
        return BBox.empty() if negated else BBox.infinite()

    def __str__(self):
        return "<all space>"


class Halfspace(Node):
    """``-s`` (negative=True) or ``+s``."""

    __slots__ = ("sid", "negative", "surface")

    def __init__(self, sid: int, negative: bool) -> None:
        self.sid = sid
        self.negative = negative
        self.surface = None  # resolved later

    def evaluate(self, pts, cache):
        key = id(self.surface)
        f = cache.get(key)
        if f is None:
            f = self.surface.evaluate(pts)
            cache[key] = f
        return f < 0 if self.negative else f >= 0

    def bbox(self, negated=False):
        neg = self.negative != negated
        return self.surface.bbox(neg)

    def surfaces(self):
        return {self.sid}

    def __str__(self):
        return f"{'-' if self.negative else '+'}{self.sid}"


class And(Node):
    def __init__(self, children: list[Node]) -> None:
        self.children = children

    def evaluate(self, pts, cache):
        out = None
        for c in self.children:
            v = c.evaluate(pts, cache)
            out = v if out is None else (out & v)
        return out if out is not None else np.ones(len(pts), dtype=bool)

    def bbox(self, negated=False):
        if negated:  # De Morgan: ~(a & b) = ~a | ~b
            box = BBox.empty()
            for c in self.children:
                box = box.union(c.bbox(True))
            return box
        box = BBox.infinite()
        for c in self.children:
            box = box.intersect(c.bbox(False))
        return box

    def surfaces(self):
        s = set()
        for c in self.children:
            s |= c.surfaces()
        return s

    def __str__(self):
        return " ".join(_paren(c) for c in self.children)


class Or(Node):
    def __init__(self, children: list[Node]) -> None:
        self.children = children

    def evaluate(self, pts, cache):
        out = None
        for c in self.children:
            v = c.evaluate(pts, cache)
            out = v if out is None else (out | v)
        return out if out is not None else np.zeros(len(pts), dtype=bool)

    def bbox(self, negated=False):
        if negated:
            box = BBox.infinite()
            for c in self.children:
                box = box.intersect(c.bbox(True))
            return box
        box = BBox.empty()
        for c in self.children:
            box = box.union(c.bbox(False))
        return box

    def surfaces(self):
        s = set()
        for c in self.children:
            s |= c.surfaces()
        return s

    def __str__(self):
        return " : ".join(_paren(c) for c in self.children)


class Not(Node):
    def __init__(self, child: Node) -> None:
        self.child = child

    def evaluate(self, pts, cache):
        return ~self.child.evaluate(pts, cache)

    def bbox(self, negated=False):
        return self.child.bbox(not negated)

    def surfaces(self):
        return self.child.surfaces()

    def __str__(self):
        return f"#({self.child})"


class CellRef(Node):
    """Placeholder for MCNP ``#n`` — resolved to the region of cell *n*."""

    def __init__(self, cell_id: int) -> None:
        self.cell_id = cell_id
        self.resolved: Optional[Node] = None

    def evaluate(self, pts, cache):
        return ~self.resolved.evaluate(pts, cache)

    def bbox(self, negated=False):
        return self.resolved.bbox(not negated)

    def surfaces(self):
        return self.resolved.surfaces() if self.resolved is not None else set()

    def __str__(self):
        return f"#{self.cell_id}"


class Transformed(Node):
    """A region expressed in a local frame (MCNP TRCL)."""

    def __init__(self, child: Node, transform: Transform) -> None:
        self.child = child
        self.transform = transform

    def evaluate(self, pts, cache):
        sub = cache.setdefault(("tr", id(self)), {})
        local = sub.get("pts")
        if local is None:
            local = self.transform.to_local(pts)
            sub["pts"] = local
        return self.child.evaluate(local, sub)

    def bbox(self, negated=False):
        b = self.child.bbox(negated)
        return self.transform.bbox_to_parent(b)

    def surfaces(self):
        return self.child.surfaces()

    def __str__(self):
        return f"TRCL[{self.child}]"


def _paren(n: Node) -> str:
    return f"({n})" if isinstance(n, (Or,)) else str(n)


def walk(node: Node):
    yield node
    for attr in ("children",):
        for c in getattr(node, attr, []) or []:
            yield from walk(c)
    if isinstance(node, (Not, Transformed)):
        yield from walk(node.child)
