"""Unbiased Monte Carlo path tracer: the Lambertian baseline, plus the
energy-conserving metallic-roughness model (forge.render.pbr) for PBR materials.

Cosine-weighted hemisphere sampling makes the Lambertian BRDF * cos / pdf equal
the albedo exactly, so each bounce multiplies throughput by the albedo. Paths end
by Russian roulette (unbiased), with a high hard cap only as a safety stop.
Rendering is progressive: samples accumulate, so any budget yields an image.
"""

from __future__ import annotations

import numpy as np

from .camera import primary_rays
from .scene import Scene


def _onb(n: np.ndarray):
    """Orthonormal basis around each normal (Duff et al. 2017)."""
    s = np.where(n[:, 2] >= 0, 1.0, -1.0)
    a = -1.0 / (s + n[:, 2])
    b = n[:, 0] * n[:, 1] * a
    t = np.stack([1 + s * n[:, 0] ** 2 * a, s * b, -s * n[:, 0]], axis=1)
    bt = np.stack([b, s + n[:, 1] ** 2 * a, -n[:, 1]], axis=1)
    return t, bt


def _cosine_sample(n: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    u1, u2 = rng.random(len(n)), rng.random(len(n))
    r, phi = np.sqrt(u1), 2 * np.pi * u2
    x, y, z = r * np.cos(phi), r * np.sin(phi), np.sqrt(np.maximum(0.0, 1 - u1))
    t, b = _onb(n)
    return x[:, None] * t + y[:, None] * b + z[:, None] * n


def _trace(scene: Scene, o: np.ndarray, d: np.ndarray, rng: np.random.Generator,
           rr_start: int, max_depth: int) -> np.ndarray:
    n = o.shape[0]
    radiance = np.zeros((n, 3))
    throughput = np.ones((n, 3))
    alive = np.arange(n)
    env = np.asarray(scene.environment, dtype=np.float64)
    albedo = np.array([m.albedo for m in scene.materials], dtype=np.float64)
    is_pbr = np.array([m.is_pbr for m in scene.materials])
    any_pbr = bool(is_pbr.any())
    if any_pbr:
        from . import pbr
        metal = np.array([m.metallic or 0.0 for m in scene.materials], dtype=np.float64)
        rough = np.array([1.0 if m.roughness is None else m.roughness for m in scene.materials], dtype=np.float64)
    for depth in range(max_depth):
        if alive.size == 0:
            break
        t, idx = scene.intersect(o, d)
        miss = idx < 0
        radiance[alive[miss]] += throughput[miss] * env
        keep = ~miss
        alive, o, d, t, idx, throughput = alive[keep], o[keep], d[keep], t[keep], idx[keep], throughput[keep]
        if alive.size == 0:
            break
        x = o + t[:, None] * d
        nrm = scene.normal(x, idx, d)
        mat = scene.object_material[idx]
        d_new = None
        if any_pbr:
            sel = is_pbr[mat]
            d_new = np.empty_like(d)
            w = np.empty_like(throughput)
            if sel.any():
                d_new[sel], w[sel] = pbr.sample(nrm[sel], -d[sel], albedo[mat[sel]], metal[mat[sel]],
                                                rough[mat[sel]], rng)
            lam = ~sel
            if lam.any():
                d_new[lam], w[lam] = _cosine_sample(nrm[lam], rng), albedo[mat[lam]]
            throughput = throughput * w
        else:
            throughput = throughput * albedo[mat]
        if depth >= rr_start:
            p = np.clip(throughput.max(axis=1), 0.05, 0.95)
            survive = rng.random(alive.size) < p
            throughput = throughput[survive] / p[survive, None]
            alive, x, nrm = alive[survive], x[survive], nrm[survive]
            if d_new is not None:
                d_new = d_new[survive]
        d = _cosine_sample(nrm, rng) if d_new is None else d_new
        o = x + nrm * 1e-5
    return radiance


def render(scene: Scene, spp: int = 64, seed: int = 0, pixel_centres: bool = False,
           rr_start: int = 3, max_depth: int = 256) -> np.ndarray:
    """Render linear radiance (H, W, 3). pixel_centres=True disables sub-pixel
    jitter so edges match analytic references exactly."""
    rng = np.random.default_rng(seed)
    h, w = scene.camera.height, scene.camera.width
    acc = np.zeros((h * w, 3))
    for _ in range(spp):
        o, d = primary_rays(scene.camera, jitter=None if pixel_centres else rng)
        acc += _trace(scene, o, d, rng, rr_start, max_depth)
    return (acc / spp).reshape(h, w, 3)
