# iBOGin Labs: editable static PBR GLB interchange

The canonical scene graph and dissection journal remain authoritative. This
adapter exports static triangle groups/instances into glTF 2.0 GLB. Geometry,
materials, textures and instance placement stay separately identified.
Vertex/face IDs and otherwise inactive material factors are retained in
`extras`; embedded images are content-addressed and shared without merging
distinct semantic texture IDs. Original normalized integer vertex streams are
preserved with glTF-compliant four-byte vertex alignment.

```python
from forge.pbr_glb import encode
from forge.pbr_glb_verify import verify
raw = encode(graph, journal.blobs)
report = verify(graph, journal.blobs, raw)
assert report["passed"]
```

The independent reader checks the actual GLB chunks, accessor strides,
positions and bounds, topology, vertex streams, semantic hierarchy, PBR
factors, samplers and embedded image hashes. It does not call the exporter.
The optional Khronos validator is a separate format check:

```sh
npm install --prefix /tmp/gltf-validator --ignore-scripts gltf-validator@2.0.0-dev.3.10
NODE_PATH=/tmp/gltf-validator/node_modules node tools/validate-pbr-glb.cjs scene.glb
```

The pinned study compares actual Blender glTF imports of the exported GLB to
the canonical PBR lowering at three aligned views. Reproduce with the CC0
source described in [glTF seed](gltf-seed.md):

```sh
NODE_PATH=/tmp/gltf-validator/node_modules python -m forge.measure_pbr_glb \
  --source-root gltf-samples/Models/SciFiHelmet/glTF --validator --out study.json
```

This profile rejects non-triangle, animated, skinned, non-PBR and unsupported
scene nodes rather than silently flattening them. A GLB is not the full
history/journal; edit history requires the FORGE journal. Render parity covers
only the tested views and settings. Physical timed-instant, real-world
realism, model cost and frontier comparison remain unpassed or unmeasured.

## Cross-version render test note

A 48×48, 2-spp synthetic fixture on Blender 4.0.2 produced linear RMSE
0.02087 (gate 0.02), while Blender 4.3.2 matched exactly. The test now uses
128×128 at 16 spp and retains the same gate plus a deliberately black-material
negative control. On 4.0.2 the measured 16-spp RMSE was 0.01281; 64 spp
gave 0.00612. This demonstrates sample sensitivity, not exact cross-version
equivalence. Host Python paths are removed from the Blender subprocess
environment so its bundled Python/NumPy ABI is used.
