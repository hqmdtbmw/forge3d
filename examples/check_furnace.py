"""Optional integration check. Requires the renderer and fixtures from PR #3."""

import json
from pathlib import Path

import numpy as np

from forge.crr import compile_recipe
from forge.reference import furnace_reference
from forge.render import Scene, render


def main():
    path = Path(__file__).resolve().parents[1] / "forge/scenes/furnace-grey-sphere.json"
    fixture = json.loads(path.read_text())
    scene = fixture["scene"]
    sphere, = scene["spheres"]
    recipe = {"version": 1, "solid": {"op": "sphere", **sphere}}
    solid = compile_recipe(json.dumps(recipe))

    class Candidate(Scene):
        # Keep the harness's sphere normals, materials and camera unchanged.
        def intersect(self, o, d):
            hits = [solid.hit(a.tolist(), b.tolist()) for a, b in zip(o, d)]
            t = np.array([hit.t if hit else np.inf for hit in hits])
            return t, np.where(np.isfinite(t), 0, -1)

    ref = furnace_reference(Scene.from_dict(scene))
    image = render(Candidate.from_dict(scene), pixel_centres=True, **fixture["baseline"])
    np.testing.assert_allclose(image, ref, rtol=0, atol=1e-12, equal_nan=False)
    print("Maximum absolute radiance error:", np.max(np.abs(image - ref)))


if __name__ == "__main__":
    main()
