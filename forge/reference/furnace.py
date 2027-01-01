"""White-furnace test.

Inside a uniform environment of radiance L, a diffuse object of albedo a that
cannot see itself (a single convex object, here a sphere) reflects exactly
a * L at every visible point. With a = 1 the object vanishes into the background
for *any* geometry, including interreflections, because energy is conserved.
A path tracer that loses or gains energy (bad sampling pdf, truncated paths,
biased termination) fails this test, so it is the first gate for the renderer.
"""

from __future__ import annotations

import numpy as np

from ..render.camera import primary_rays
from ..render.scene import Scene


def furnace_reference(scene: Scene) -> np.ndarray:
    """Exact linear-radiance image for a furnace scene.

    Valid when every surface has albedo 1 (any geometry), or the scene has one
    convex diffuse object (any albedo). Evaluated at pixel centres, which is how
    the harness asks candidates to render analytic scenes.
    """
    if not scene.is_furnace_exact():
        raise ValueError("furnace reference is only exact for albedo-1 scenes or one convex object")
    origins, dirs = primary_rays(scene.camera, jitter=None)
    t, idx = scene.intersect(origins, dirs)
    env = np.asarray(scene.environment, dtype=np.float64)
    img = np.broadcast_to(env, dirs.shape).copy()
    hit = idx >= 0
    albedo = np.array([m.albedo for m in scene.materials], dtype=np.float64)
    img[hit] = albedo[scene.object_material[idx[hit]]] * env
    h, w = scene.camera.height, scene.camera.width
    return img.reshape(h, w, 3)
