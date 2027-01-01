"""Deterministic one-bounce-free preview shading.

Used where two versions of the same scene must be compared fast and without
Monte Carlo noise (e.g. a foreign mesh vs its distilled FORGE recipe): primary
visibility, smooth normals, a fixed key light from upper left and a sky/ground
ambient term. It is not the final renderer; it is a fair, noise-free ruler.
"""

from __future__ import annotations

import numpy as np

from .camera import primary_rays
from .scene import Scene

KEY = np.array([-0.5, 0.8, 0.6]) / np.linalg.norm([-0.5, 0.8, 0.6])


def shade(scene: Scene) -> np.ndarray:
    o, d = primary_rays(scene.camera, jitter=None)
    t, idx = scene.intersect(o, d)
    img = np.broadcast_to(np.array([0.55, 0.6, 0.7]), d.shape).copy()   # sky
    hit = idx >= 0
    if hit.any():
        x = o[hit] + t[hit, None] * d[hit]
        n = scene.normal(x, idx[hit], d[hit])
        albedo = np.array([m.albedo for m in scene.materials])[scene.object_material[idx[hit]]]
        key = np.clip(n @ KEY, 0, None)[:, None]
        amb = (0.35 + 0.25 * n[:, 1])[:, None]
        img[hit] = albedo * (0.9 * key + amb)
    return img.reshape(scene.camera.height, scene.camera.width, 3)
