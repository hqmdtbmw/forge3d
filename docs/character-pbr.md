# iBOGin Labs: skinned PBR character interchange

```python
from forge.character_pbr import encode
from forge.character_pbr_verify import verify
raw = encode(graph, journal.blobs, "character", "motion")
report = verify(graph, journal.blobs, "character", "motion", raw)
assert report["passed"]
```

The profile keeps body, garment, hair and accessory instances separately
identified. It preserves PBR texture bytes, samplers, vertex streams, skin
weights, joints and animation channels. Skinned mesh nodes are independent
glTF scene roots; the rig hierarchy carries the shared placement. This avoids
the glTF warning that parent transforms do not affect skinned meshes.

The verifier reads the actual binary through two independent profile readers:
static PBR/streams and sampled rig/animation geometry. Source identity is bound
to the original graph. Texture/stream and animation tampering fail. Khronos
validation and actual Blender import tests are separate gates. A sampled
geometry pass is not animated-render, anatomical or continuous-motion proof.

```sh
NODE_PATH=/tmp/gltf-validator/node_modules python -m forge.measure_character_pbr \
  --source-root gltf-samples/Models/SciFiHelmet/glTF --validator --out study.json
```

The study uses a real CC0 helmet mesh with a synthetic one-joint motion as a
stress test, not a human character. Full visual realism, physical timing and
frontier-AI comparison remain unpassed/unmeasured.
