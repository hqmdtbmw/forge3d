"""Automatic orthographic inspection previews for CRR solids, in metres."""

import json
import math
from dataclasses import dataclass
from statistics import mean
from time import perf_counter

from .crr import compile_recipe


@dataclass(frozen=True)
class Preview:
    ppm: bytes
    axis: int
    offsets: tuple
    exposure: float
    defects: tuple
    history: tuple
    seconds: float

    @property
    def passed(self):
        return not self.defects


def _bounds(node):
    """Conservative intervals used for packing, never as substitute geometry."""
    op = node["op"]
    if "left" in node:
        a = _bounds(node["left"])
        if op == "difference":
            return a
        b = _bounds(node["right"])
        low, high = (min, max) if op == "union" else (max, min)
        return [(low(x, u), high(y, v)) for (x, y), (u, v) in zip(a, b)]
    if op == "box":
        half = [v / 2 for v in node["size"]]
    else:
        half = [node["radius"]] * 3
        if op == "cylinder":
            half[1] = node["height"] / 2
    return [(c - r, c + r) for c, r in zip(node["center"], half)]


def _layout(bounds):
    widths = [b[0][1] - b[0][0] for b in bounds]
    gap = max(widths) * .12
    span = sum(widths) + gap * (len(bounds) - 1)
    cursor = -span / 2
    offsets = []
    for b, width in zip(bounds, widths):
        offsets.append((cursor - b[0][0], -b[1][0], -sum(b[2]) / 2))
        cursor += width + gap
    return tuple(offsets), span


def _sample(parts, offsets, bounds, span, axis, size):
    # Front (+Z) or overhead (+Y). Both keep the packing axis horizontal.
    vertical = 3 - axis
    height = max(b[vertical][1] - b[vertical][0] for b in bounds)
    extent = max(span, height) / .78
    eye = max(b[axis][1] + shift[axis] for b, shift in zip(bounds, offsets)) + extent
    direction = (0, 0, -1) if axis == 2 else (0, -1, 0)
    pixels = {}
    for i, (solid, shift, b) in enumerate(zip(parts, offsets, bounds)):
        for col in range(size):
            x = ((col + .5) / size - .5) * extent - shift[0]
            if not b[0][0] <= x <= b[0][1]:
                continue
            for row in range(size):
                v = (.5 - (row + .5) / size) * extent
                world = (x, height / 2 + v, eye) if axis == 2 else (x, eye, -v)
                origin = (x, world[1] - shift[1], world[2] - shift[2])
                hit = solid.hit(origin, direction, minimum=0)
                if hit:
                    # Diffuse inspection finish, camera-relative key and fill.
                    nx, ny, nz = hit.normal
                    up = ny if axis == 2 else -nz
                    key = max(0, -.48 * nx + .36 * up + .8 * hit.normal[axis])
                    pixels[row * size + col] = (i, .55 * (.18 + .82 * key))
    return pixels


def _evaluate(pixels, count, size, exposure, bore):
    defects = []
    for i in range(count):
        mask = {k for k, (owner, _) in pixels.items() if owner == i}
        if len(mask) < 9:
            defects.append(f"part {i} unresolved")
    if pixels:
        xs = [k % size for k in pixels]
        ys = [k // size for k in pixels]
        fill = (1 + max(max(xs) - min(xs), max(ys) - min(ys))) / size
        if not .65 <= fill <= .9 or min(xs + ys) < 1 or max(xs + ys) >= size - 1:
            defects.append("framing")
        values = [v * exposure for _, v in pixels.values()]
        if not .25 <= mean(values) <= .55 or max(values) >= 1:
            defects.append("exposure")
    if bore and size // 2 * size + size // 2 in pixels:
        defects.append("bore hidden")
    return tuple(defects)


def _central_bore(nodes):
    if len(nodes) != 1:
        return False
    node = nodes[0]
    if node["op"] != "difference":
        return False
    a, b = node["left"], node["right"]
    if a["op"] != "box" or b["op"] != "cylinder":
        return False
    return (a["center"] == b["center"] and b["height"] > a["size"][1]
            and 2 * b["radius"] < min(a["size"][0], a["size"][2]))


def preview(*recipes, size=96, budget=10.0):
    """Take raw CRR JSON strings. Refuse acceptance on unresolved defects."""
    start = perf_counter()
    if not recipes or type(size) is not int or not 24 <= size <= 1024:
        raise ValueError("provide solids and a resolution of 24..1024")
    if not math.isfinite(budget) or budget <= 0:
        raise ValueError("expected a positive time budget")
    parts = [compile_recipe(r) for r in recipes]
    nodes = [json.loads(r)["solid"] for r in recipes]
    bounds = [_bounds(n) for n in nodes]
    if any(hi <= lo for b in bounds for lo, hi in b):
        raise ValueError("empty solid bounds")
    offsets, span = _layout(bounds)
    history = []
    bore = _central_bore(nodes)
    for axis in (2, 1):
        pixels = _sample(parts, offsets, bounds, span, axis, size)
        exposure = 1.0
        defects = _evaluate(pixels, len(parts), size, exposure, bore)
        if "exposure" in defects:
            history.append((axis, defects))
            levels = [v for _, v in pixels.values()]
            exposure = min(.4 / mean(levels), .95 / max(levels))
            defects = _evaluate(pixels, len(parts), size, exposure, bore)
        history.append((axis, defects))
        if not defects or perf_counter() - start > budget:
            break
    rgb = bytearray([245] * (size * size * 3))
    for k, (_, level) in pixels.items():
        value = round(255 * min(1, level * exposure) ** (1 / 2.2))
        rgb[3*k:3*k+3] = bytes([value] * 3)
    seconds = perf_counter() - start
    if seconds > budget:
        defects += ("cost",)
    return Preview(f"P6\n{size} {size}\n255\n".encode() + rgb, axis, offsets,
                   exposure, defects, tuple(history), seconds)
