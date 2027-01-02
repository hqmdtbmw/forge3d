# iBOGin Labs: vertex streams and surface-to-PBR sampling

An identified mesh or open surface may bind typed `NORMAL`, `TANGENT`,
`TEXCOORD_0` through `TEXCOORD_7`, and `COLOR_0` through `COLOR_7`
streams. Each is an immutable, content-addressed NPY array with explicit
dtype, shape and normalization. Rows correspond to the mesh's stable
`vertex_ids` order. The graph owns the bindings; the journal archives and
restores the referenced arrays. The PBR material's requested UV sets must
exist on a streamed mesh instance.

```python
from forge.gltf_streams import bind
from forge.mesh_streams import sample_surface
from forge.dissection import DissectionJournal

j = DissectionJournal("journal")
graph, evidence = bind("/data/model.gltf", "/data", j.blobs)
revision = j.create(graph)
# Choose the instance ID and a face index from the canonical graph.
sample = sample_surface(graph, instance_id, face_index, [.2, .3, .5], j.blobs)
```

`gltf_streams.bind` builds on the static [glTF seed](gltf-seed.md) and
[PBR bindings](pbr-kernel.md). It copies original attribute values exactly,
including normalized integer UV/color streams. It rejects unsupported
attributes and nonidentity linear transforms instead of silently misaligning
normal/tangent frames. Translation is supported. Interpolation uses
barycentric surface coordinates, normalizes the frame and preserves tangent
handedness. The material evaluator samples the bound UVs and applies vertex
colour if present.

Position/topology edits cannot silently retain stale normals or tangents.
The kernel requires explicit stream rebinds; current wire edits, skinning,
paged migration, legacy rendering and GLB export reject unsupported frame
semantics. A compatible backend must implement them before rendering or
animating these assets.

The [pinned study](../benchmarks/results/gltf-seed/scifi-streams.json)
checks all source stream rows and 32 barycentric surface-to-PBR samples on
the [CC0 SciFi Helmet](gltf-seed.md). Reproduce:

```sh
python -m pip install -e ".[dev,blender]"
python -m forge.measure_gltf_streams --source-root gltf-samples/Models/SciFiHelmet/glTF --out streams.json
python -m pytest -q tests/test_mesh_streams.py
```

The channel check is not a rendered-image comparison. Full fidelity,
physical timed-instant and realism remain **FAIL**. Texture-aware backend
lowering and held-out render parity are next.
