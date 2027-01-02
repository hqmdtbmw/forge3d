# iBOGin Labs: posed-character render comparison

```python
from forge.character_render_verify import compare_pose
report = compare_pose(graph, journal.blobs, "character", "motion", 0.5,
                      "/data/new-proof", width=192, height=192, samples=32)
```

The comparison exports and independently verifies the skinned PBR GLB, samples
the canonical world at the requested time, then renders both the canonical
projection and the actual Blender glTF import with the same fitted camera and
studio lights. A second imported render at the wrong time must fail the same
image gate. Output includes the GLB, full-size PNGs and a hash-bound receipt.
The local studio tool `forge_studio_verify_pose` exposes the same operation
and returns chunk-readable artifact IDs.

The [pinned study](../benchmarks/results/gltf-seed/scifi-posed-render.json)
uses the CC0 SciFi Helmet with synthetic one-joint motion, at 0.5 s, 192×192,
32 samples. Reproduce with:

```sh
python -m forge.measure_character_render \
  --source-root gltf-samples/Models/SciFiHelmet/glTF --out posed-study.json
```

This is a single aligned view and time under fixed studio lighting. It does not
prove anatomical motion, source identity from a photograph, continuous
animation, real-world realism, a physical display capture or the timed-instant
gate. A static or visually indistinguishable motion fails the wrong-time
control rather than receiving a vacuous pass.
