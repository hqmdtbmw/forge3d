"""Compile CRR v1 solids into analytic line queries. Dimensions in metres."""

import json
import math
import sys
from dataclasses import dataclass
from itertools import groupby
from typing import Callable


def _number(x):
    if type(x) not in (int, float) or not abs(x) <= sys.float_info.max:
        raise ValueError("expected finite number")
    return float(x)


def _vector(v):
    if not isinstance(v, (list, tuple)) or len(v) != 3:
        raise ValueError("expected three coordinates")
    return tuple(map(_number, v))


def _positive(x):
    if _number(x) <= 0:
        raise ValueError("dimensions must be positive")
    return float(x)


@dataclass(frozen=True)
class Boundary:
    t: float
    normal: tuple[float, float, float]


@dataclass(frozen=True)
class Solid:
    _query: Callable[[tuple, tuple], tuple[Boundary, ...]]

    def boundaries(self, origin, direction):
        """Sorted alternating entries/exits on the whole line, including negative t."""
        o, d = _vector(origin), _vector(direction)
        if not any(d):
            raise ValueError("zero direction")
        return self._query(o, d)

    def hit(self, origin, direction, minimum=1e-6):
        return next((b for b in self.boundaries(origin, direction) if b.t > minimum), None)


def _slab(x, dx, half, axis):
    if dx == 0:
        return None if abs(x) <= half else ()
    faces = [Boundary((s * half - x) / dx, tuple(s if j == axis else 0 for j in range(3)))
             for s in (-1, 1)]
    return faces if dx > 0 else faces[::-1]


def _round(x, d, radius, axes):
    # Project onto the line first to avoid subtracting squared distances at range.
    speed = math.hypot(*(d[j] for j in axes))
    if not speed:
        return None if math.hypot(*(x[j] for j in axes)) <= radius else ()
    u = tuple(d[j] / speed if j in axes else 0 for j in range(3))
    along = -sum(x[j] * u[j] for j in axes)
    near = tuple(x[j] + along * u[j] if j in axes else 0 for j in range(3))
    distance = math.hypot(*near)
    if distance >= radius:
        return ()
    span = math.sqrt((radius - distance) * (radius + distance))
    return [Boundary((along + offset) / speed,
                     tuple((p + offset * v) / radius for p, v in zip(near, u)))
            for offset in (-span, span)]


def _clip(parts):
    # None means the line lies inside this constraint for all t.
    lo = hi = None
    for pair in parts:
        if pair is None:
            continue
        if not pair:
            return ()
        if lo is None or pair[0].t > lo.t:
            lo = pair[0]
        if hi is None or pair[1].t < hi.t:
            hi = pair[1]
        if lo.t >= hi.t:
            return ()
    return lo, hi


def _combine(op, left, right):
    def query(o, d):
        a = left(o, d)
        if not a and op != "union":
            return ()
        b = right(o, d)
        events = [(edge, side) for side, edges in enumerate((a, b)) for edge in edges]
        events.sort(key=lambda item: item[0].t)
        inside = [False, False]
        occupied = False
        result = []
        # Apply simultaneous crossings together so shared faces disappear.
        for _, group in groupby(events, key=lambda item: item[0].t):
            for edge, side in group:
                inside[side] = not inside[side]
            if op == "union":
                now = any(inside)
            elif op == "intersection":
                now = all(inside)
            else:
                now = inside[0] and not inside[1]
            if occupied != now:
                if side and op == "difference":
                    edge = Boundary(edge.t, tuple(-v for v in edge.normal))
                result.append(edge)
                occupied = now
        return tuple(result)
    return query


def _fields(obj, names):
    if not isinstance(obj, dict) or set(obj) != set(names.split()):
        raise ValueError(f"expected fields {names}")


def _compile(node, depth=0, version=1):
    if depth > 64 or not isinstance(node, dict):
        raise ValueError("invalid solid or nesting beyond 64")
    op = node.get("op")
    if op in ("union", "intersection", "difference"):
        _fields(node, "op left right")
        return _combine(op, _compile(node["left"], depth + 1, version),
                        _compile(node["right"], depth + 1, version))
    if op == "mesh" and version == 2:
        _fields(node, "op vertices triangles vertex_ids face_ids" +
                (" provenance" if "provenance" in node else ""))
        from .mesh_solid import compile_mesh
        return compile_mesh({k:v for k,v in node.items() if k!="op"}).boundaries
    if op == "box":
        _fields(node, "op center size")
        half = tuple(_positive(v) / 2 for v in _vector(node["size"]))
    elif op in ("sphere", "cylinder"):
        _fields(node, "op center radius" + (" height" if op == "cylinder" else ""))
        radius = _positive(node["radius"])
        if op == "cylinder":
            height = _positive(node["height"])
    else:
        raise ValueError(f"unknown solid {op!r}")
    center = _vector(node["center"])

    def query(o, d):
        x = tuple(p - c for p, c in zip(o, center))
        if op == "box":
            return _clip(_slab(x[i], d[i], half[i], i) for i in range(3))
        if op == "sphere":
            return tuple(_round(x, d, radius, (0, 1, 2)))
        return _clip((_slab(x[1], d[1], height / 2, 1), _round(x, d, radius, (0, 2))))
    return query


def _unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate recipe field")
    return obj


def compile_recipe(source: str) -> Solid:
    recipe = json.loads(source, object_pairs_hook=_unique)
    _fields(recipe, "version solid")
    if type(recipe["version"]) is not int or recipe["version"] not in (1,2):
        raise ValueError("expected CRR version 1 or 2")
    return Solid(_compile(recipe["solid"],version=recipe["version"]))


def combine_solids(op: str, left: Solid, right: Solid) -> Solid:
    """Compose already compiled solids without expanding or reparsing a tree.

    The caller retains the semantic identity of each operand. The same analytic
    boundary implementation is used by the CRR v1 JSON compiler.
    """
    if op not in ("union", "intersection", "difference"):
        raise ValueError(f"unknown solid operation {op!r}")
    if not isinstance(left, Solid) or not isinstance(right, Solid):
        raise TypeError("expected compiled solids")
    return Solid(_combine(op, left._query, right._query))
