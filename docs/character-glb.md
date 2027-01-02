# iBOGin Labs: editable character GLB

`forge.character_glb` exports one explicit character and one of its motions
from the canonical kernel. Body, clothing, hair and accessory meshes remain
separate glTF nodes with a shared skeleton, per-vertex skin weights and
independent material assignments. Semantic part, geometry, vertex/face and
pattern identities are stored in extras. The source graph and dissection journal
remain authoritative: GLB is not a replacement for construction history.

```python
from forge.character_glb import write
from forge.character_glb_verify import verify

write(graph, "character", "walk", "character.glb")  # refuses overwrite
report = verify(graph, "character", "walk", open("character.glb", "rb").read(),
                times=[0, .25, .5, .75, 1])
assert report["passed"]
```

The independent reader decodes binary accessors, checks topology, source IDs,
material, weights, joint hierarchy, inverse binds and every animation key,
then evaluates glTF skin deformation against the kernel at requested times.
Position conversion is separately gated at 5 μm absolute error, 0.01% edge
length error and 0.1° face-normal deviation. Collapsed triangles or edges are
rejected rather than silently exported. The independent reader recomputes these
metrics from the binary.
It does not call the exporter. The Blender CI also imports an exported GLB
and compares evaluated world-space vertices at a nonzero animation frame.
The sampled parity tolerance defaults to 5 micrometres; the Blender import test
uses 20 micrometres. The output is a strict, bounded glTF profile, not a
general-purpose glTF validator.

## Evidence and limits

The [photo study](../benchmarks/results/character-bindings/nasa-glb.json)
uses the same pinned NASA image and manually outlined 32×32 crop as the
[skin study](character-bindings.md). It checks an inferred surface with
two supplied joints, not a reconstructed anatomical human. Run:

```sh
python -m forge.measure_character_glb --source /data/astronaut.png --out /data/glb-study.json
python -m pytest -q tests/test_character_glb.py
```

Only triangle mesh/surface parts, linear-blend skinning and translation/
quaternion animation are supported. Material albedo uses fixed metallic=0,
roughness=0.5 and double-sided shading; no texture, cloth dynamics, morph
targets, collision or full world lighting is exported. Pattern metadata is
retained in extras, but third-party editors need a FORGE importer to interpret
it. Retain the canonical graph for full fidelity and history.

This is structural interoperability, not a visual realism, physical-device
timing, continuous-motion, identity or largest-AI comparison. Those release
gates remain FAIL or unmeasured. No preview or cached output is offered as
physical proof.
