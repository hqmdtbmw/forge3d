# iBOGin Labs: texture-aware Blender lowering

The static PBR backend consumes the canonical graph's identified triangle
meshes, vertex streams, PBR material slots and content-addressed textures.
It stages hashed arrays/images in a temporary directory and runs a fixed
Blender worker. It does not execute source-provided scripts. The backend
returns a hash-bound render receipt and PNGs; the canonical graph remains
authoritative.

```python
from forge.blender_pbr import render

receipt = render(graph, journal.blobs, "/data/new-render",
                 blender="blender", width=256, height=256, samples=16)
```

The optional reference path is confined to an explicit glTF asset root:

```python
receipt = render(graph, journal.blobs, "/data/pair",
                 reference="/data/model.gltf", reference_root="/data")
```

The worker uses Blender's glTF importer for the reference and builds the
candidate from canonical data. Both use the same camera, lights, Cycles CPU
settings and output transform. The study tests three views, rejects blank
frames, and checks that deliberately broken material and UV controls fail.
It records source, plan and image hashes. It is a render equivalence test for
the named asset, not a physical display capture.

## Scope and loss boundaries

The initial backend supports static triangle meshes with authored normals,
UV0–UV2 and vertex colour 0, PBR factors and base-colour, metallic/roughness, normal, occlusion and
emissive maps. Blender derives shading tangents from UVs; authored tangents
are retained as mesh attributes. Sampler LOD is managed by Blender/Cycles.
Occlusion is retained as the glTF auxiliary output, not multiplied into direct
lighting. Animation, skinning, additional vertex-colour sets, arbitrary sampler filters and
different S/T wrap modes are rejected. No generic glTF equivalence is claimed.

The [pinned study](../benchmarks/results/gltf-seed/scifi-blender-render.json)
uses the [CC0 SciFi Helmet source](gltf-seed.md). Reproduce:

```sh
python -m pip install -e ".[dev,blender]"
python -m forge.measure_blender_pbr --source-root gltf-samples/Models/SciFiHelmet/glTF \
  --blender blender --out study.json
```

The result is restricted to the tested views, renderer and resolution.
Full physical timed-instant, real-world realism, frontier-AI and device
comparisons remain **FAIL** or unmeasured. No synthetic image is offered as a
physical proof.
