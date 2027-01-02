# iBOGin Labs: sampled portable deformation

A Blender preserve-volume rig is not core glTF linear skinning. This optional
compiler pass keeps the original mesh and rig, and fits pre-skin corrective
morphs for one authored clip. At each sample it solves the weighted linear
skin matrix for the rest-space displacement to the actual DQ surface. A
temporal Gram eigensolve compresses the displacements to a bounded number of
modes. Singular directions and residual errors are reported, not hidden.

Signed mode coefficients are re-encoded as nonnegative weights plus one
constant offset target. This avoids importers clamping negative morph weights.
The exporter retains explicit source vertex IDs, oversamples scene time in
memory and joins disjoint rig/morph channels from this **single scene** into
one glTF animation. The original file is not modified. Do not join unrelated
clips. The result requires a client that supports the emitted morph count,
all skin sets and animation channels; core format support is not universal
viewer capability.

```sh
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/fit-portable-morphs.py -- \
  --scene /data/walk.blend --mesh Human_trousers --rank 32 --step .25 \
  --out /data/portable.blend --report /data/fit.json
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/export-portable-morphs.py -- \
  --scene /data/portable.blend --mesh Human_trousers --time-oversample 4 \
  --out /data/portable.glb --report /data/export.json
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/audit-glb-pose.py -- \
  --scene /data/walk.blend --glb /data/portable.glb --mesh Human_trousers \
  --export-mesh "trousers surface" --require-source-ids \
  --frames 1,1.125,1.25,10,19,28,37 --out /data/parity.json
```

For a dense independent check, enumerate every 1/8 frame from 1 to 37.
The source and output must be fresh paths. The Blender-only sampled audit
`audit-morph-samples.py` separates training and intervening holdouts.
The GLB audit is a separate reimport of standard linear skinning; DQ diagnostic
results never control its gate.

This is a clip-specific approximation, not a general DQ implementation. It
does not certify hidden anatomy, cloth collision, camera quality, arbitrary
poses, a third-party viewer, or physical timing. A large morph count can be
unsupported or expensive on low-end viewers. No frontier model was invoked.

## Measured pinned-scan result

The real trousers mesh used 32 residual modes plus one constant target.
The fit used 145 samples at 120 Hz. A separate Blender comparison evaluated
144 intervening half-steps; max error was 0.1543 mm. An actual exported GLB
was reimported using standard linear skinning at 289 samples (240 Hz):
max error 0.1562 mm, zero ambiguous vertices with source IDs. The 1 mm sampled
gate passed for this one clip. The original four-influence export in #111
reached 127.89 mm; that earlier test had different retarget/source settings,
so it is not an apples-to-apples speed or quality benchmark.

The size-only, uncorrected LBS export was 66,096,204 bytes; corrected export
72,510,692 bytes (+6,414,488). The uncorrected file is **not** quality
equivalent. One host run took 17.18 s to fit, 5.20 s to export versus 4.29 s
for baseline export. These are not cold/warm 20-run or physical timings.
No model was called; energy and frontier comparison are unmeasured. The
physical timed-visible and realism gates remain FAIL. Full reports are bound
by hash in `benchmarks/results/human-scan/portable-morphs-20270102.json`.
