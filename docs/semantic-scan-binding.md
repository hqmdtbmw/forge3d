# iBOGin Labs: semantic scan binding and contact reconstruction

This candidate addresses observed skinning failure in a real clothed scan.
It does **not** claim a natural gait, a complete person beneath clothing,
physical timing, or 8/10 realism. The source-specific seeds are not a
general-purpose human segmentation model.

## Mechanism

1. Segment the pinned HSRD-100 scan using geodesic distances on its actual
   face adjacency graph, with explicit source-specific body, jacket, trouser,
   shoe and headwear seeds. Nonmanifold bridges are not traversed. Retain every
   original face, vertex and UV identity; uncertain labels remain reported.
2. Bind each part to legal bone sets before computing surface-distance fields.
   A nearby hand must not pull trousers or the torso of a jacket. Shared source
   boundaries get identical four-weight vectors. A screened graph diffusion
   extends their corrections into each part. The reversible hidden floor
   artifact is not a physical seam. The shoe sole remains rigid away from
   genuine shared boundaries.
3. Retarget the pinned CMU 07_01 motion at its 120 Hz source rate. Infer support
   from toe/foot positions and velocities, lock a sole orientation and world
   anchor during support, blend into swing, and solve coupled pelvis reach
   constraints with temporally regularized two-bone IK. The scene exports at
   30 fps, with quarter-frame keys. Locked-flat support is a candidate
   approximation, not a validated human heel/toe roll.
4. Independently open the saved scene to audit 60 Hz sole samples, sampled
   cross-part intersections, camera projection and edge strain. Never promote
   these host diagnostics to physical or independent visual evidence.

## Reproduction

```sh
python tools/fetch-human-scan.py --out /tmp/forge-scan
python tools/fetch-cmu-walk.py --out /tmp/forge-cmu
OPENBLAS_NUM_THREADS=1 python tools/bench-scan-binding.py \
  --assets /tmp/forge-scan --out /tmp/binding-comparison.json
OPENBLAS_NUM_THREADS=1 python tools/scan-walk-capture.py \
  --assets /tmp/forge-scan --motion /tmp/forge-cmu/07_01.bvh \
  --blender /path/to/blender --out /tmp/new-walk --frames 2 --threads 4
/path/to/blender -b -t 1 --disable-autoexec --python-exit-code 1 \
  --python tools/audit-scan-strain.py -- --scene /tmp/new-walk/scene.blend \
  --out /tmp/strain.json
```

The benchmark compares the original scatter solver with the histogram solver
on the same real source and checks every pruned weight. Its timing is only the
binding function, not an end-to-end or physical speedup. The capture snapshots
source before execution; inspect the snapshot hashes and actual process
receipts. A successful process exit is not a proof pass.

## Gates still failed

The 120 Hz candidate has a small sampled sole slip but requires a material
pelvis correction, has unverified garment collision and identity, and does not
reconstruct hidden anatomy. The source is a 3D scan, not a one-shot photo.
Independent quality, physical optical timings, a paired frontier-AI run and
one-hour export remain unmeasured. A separate inferred-body experiment is
not an observed identity. Do not use the scan or CMU clip outside their
respective license terms; see the pinned source attribution in the outputs.
