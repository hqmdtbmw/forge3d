from __future__ import annotations

import numpy as np


def _normalize(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def primary_rays(camera, jitter: np.random.Generator | None = None):
    """Pinhole camera rays, one per pixel, row-major from the top-left.

    jitter=None samples pixel centres (used for analytic references); pass a
    generator for anti-aliased sub-pixel jitter.
    """
    w, h = camera.width, camera.height
    eye = np.asarray(camera.position, dtype=np.float64)
    fwd = _normalize(np.asarray(camera.look_at, dtype=np.float64) - eye)
    right = _normalize(np.cross(fwd, np.asarray(camera.up, dtype=np.float64)))
    up = np.cross(right, fwd)
    half = np.tan(np.radians(camera.fov_deg) / 2)
    aspect = w / h
    jj, ii = np.meshgrid(np.arange(w), np.arange(h))
    if jitter is None:
        du = dv = 0.5
    else:
        du = jitter.random((h, w))
        dv = jitter.random((h, w))
    u = ((jj + du) / w * 2 - 1) * half * aspect
    v = (1 - (ii + dv) / h * 2) * half
    d = fwd[None, None] + u[..., None] * right + v[..., None] * up
    d = _normalize(d.reshape(-1, 3))
    o = np.broadcast_to(eye, d.shape).copy()
    return o, d
