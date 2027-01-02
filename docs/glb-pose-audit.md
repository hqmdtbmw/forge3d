# iBOGin Labs: portable posed-GLB audit

Skin-stream presence does not prove the exported animation matches its source.
This Blender adapter imports the actual GLB and compares evaluated vertices at
selected frames against the source mesh. It maps rest positions with a KD tree,
checks the mapping tolerance, and fails on ambiguous source vertices whose
sampled poses disagree. The standard linear-skinning result controls the exit
code. A separately labelled Blender dual-quaternion diagnostic is **not**
portable core glTF behavior and cannot turn the gate green.

```sh
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/audit-glb-pose.py -- \
  --scene /data/source.blend --glb /data/export.glb --mesh Human_trousers \
  --frames 1,10,19,28,37 --tolerance-mm 1 --out /data/parity.json
```

Exit 2 means portable sampled parity failed. The report records median, p95
and maximum position error per frame; only the maximum controls the gate.
This is not a complete glTF validator or proof of continuous animation,
identity, rendering or physical display timing. Rest-position correspondence
can be ambiguous at duplicated seams; use explicit source IDs for stronger
parity. The imported object name must match the source mesh.

## Pinned-scan measurement

The experimental trousers source was reimported with Blender 4.3.2. At five
frames, the all-influences GLB's standard linear result reached 33.28 mm
p95 and 127.89 mm maximum position error. The Blender-only DQ diagnostic
reduced the worst p95 to 0.028 mm, but its maximum was still 1.083 mm.
The default four-influence export's DQ diagnostic reached 4.256 mm maximum.
Nine nearest-rest correspondences were ambiguous, so neither export passes
the 1 mm portable gate. These are sampled measurements, not a visual proof.
Full values and input hashes are in
`benchmarks/results/human-scan/glb-pose-parity-20270102.json`.
