# iBOGin Labs: typed PBR material bindings

The canonical graph now supports `texture` and `pbr_material` nodes.
Texture nodes reference immutable PNG/JPEG bytes by SHA-256 and byte count.
Material slots bind texture nodes in a fixed role order, with independent
UV-set and sampler settings. Changing a texture invalidates its material and
dependent instances, without changing geometry. The dissection journal
archives, verifies and restores the texture closure.

The CPU channel evaluator implements base colour/emissive sRGB decoding,
linear metallic/roughness G/B, tangent-space normal scaling, occlusion
strength, alpha modes, wrap modes and explicit level/mipmap filtering. It
returns material channels, **not a rendered image**. Mips use a deterministic
box filter; an unspecified filter uses the evaluator's linear default. The
evaluator needs explicit UV coordinates, and is not a GPU equivalence claim.

```python
from forge.gltf_pbr import bind
from forge.pbr_kernel import evaluate_many
from forge.dissection import DissectionJournal

j = DissectionJournal("journal")
graph, report = bind("/data/model.gltf", "/data", j.blobs)
revision = j.create(graph)
# Use the material ID from report["materials"].
channels = evaluate_many(graph, material_id, [{0: [.25, .75]}], j.blobs)
```

`gltf_pbr.bind` maps static glTF material factors, image bytes, texture roles,
UV set numbers and sampler settings. It reuses the geometry seed from
[static glTF ingestion](gltf-seed.md). Original mesh UVs, normals and tangents
are **not yet attached to canonical geometry**, so callers must supply UVs
for channel evaluation. The original source remains necessary for those
streams. No renderer supports this material yet: legacy CPU and Blender
adapters reject it rather than silently dropping maps.

The [pinned SciFi Helmet study](../benchmarks/results/gltf-seed/scifi-pbr.json)
compares 32 explicit texel-centre samples against independent source image
reads and verifies the journal's texture closure. Reproduce with the
[source checkout steps](gltf-seed.md#reproduce-the-pinned-study):

```sh
python -m pip install -e ".[dev,blender]"
python -m forge.measure_gltf_pbr --source-root gltf-samples/Models/SciFiHelmet/glTF --out pbr-study.json
python -m pytest -q tests/test_pbr_kernel.py tests/test_gltf_pbr.py
```

Full fidelity, held-out render parity, physical timing and realism remain
**FAIL**. Next: bind the original per-vertex UV/normal/tangent streams and
lower the canonical PBR graph into a texture-aware backend with measured
render parity. Paged mesh migration and the existing character GLB exporter
must reject unsupported stream/material semantics until that path exists.
