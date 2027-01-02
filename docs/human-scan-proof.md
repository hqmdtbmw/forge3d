# iBOGin Labs: scan-to-editable-human evidence

This is a **diagnostic candidate**, not a beauty, real-time, physical-capture,
or autonomous image-to-human pass. It starts from a real 3D scan, not a single
photo. The original scan is a clothed outer surface; partitioning it does not
reconstruct hidden anatomy, hair or garment interiors. The rig is a
scan-specific approximation. Do not substitute a director score, a preview,
a render-complete timestamp, or a signed assertion for optical evidence.

## Reproduce

Use Blender 4.0.2, Python 3 and NumPy. Download the pinned sources **outside**
the checkout. The scan archive is CC BY 4.0; credit Digital Reality Lab /
Human Scan Repository, HSRD-100, HSR0042-Body-011 and link the dataset and
license. The generated attribution records the modifications. The CMU clip is
free for use in products and research, but must not be resold directly,
including in converted form. The raw BVH is not bundled.

```sh
python tools/fetch-human-scan.py --out /tmp/forge-scan
python tools/fetch-cmu-walk.py --out /tmp/forge-cmu
node tools/human-scan-capture.js --assets /tmp/forge-scan --blender /path/to/blender --out /tmp/forge-scan-build
/path/to/blender -b -t 2 --disable-autoexec --python-exit-code 1 --python tools/audit-human-scan.py -- --scene /tmp/forge-scan-build/scene.blend --assets /tmp/forge-scan --pins assets/human-scan-pins.json --report /tmp/scan-audit.json
/path/to/blender -b -t 2 --disable-autoexec --python-exit-code 1 --python tools/retarget-human-walk.py -- --scene /tmp/forge-scan-build/scene.blend --motion /tmp/forge-cmu/07_01.bvh --pins assets/cmu-walk-pins.json --out /tmp/scan-walk.blend --report /tmp/scan-walk.json
/path/to/blender -b -t 2 --disable-autoexec --python-exit-code 1 --python tools/audit-human-walk.py -- --scene /tmp/scan-walk.blend --motion-report /tmp/scan-walk.json --out /tmp/scan-walk-contact.json
python tools/measure-human-session.py --blender /path/to/blender --scene /tmp/forge-scan-build/scene.blend --out /tmp/scan-warm-edit --cohort warm_edit --runs 20
node tools/evaluate-proof-claim.js /tmp/forge-scan-build
```

A fresh Blender process is not a cold machine or an optical measurement.
The warm session actually renders each frame at 1920×1080, 32 Cycles samples,
6 bounces, denoising, with persistent scene data, not cached output frames.
It reports host completion only. The capture host displays a clock and log,
but its browser RAF events are not proof of physical presentation. Its
full-resolution layout requires a display large enough for the entire frame
and log; clipped viewports are marked FAIL.

## What is independently checkable

* Every input archive and named member is SHA-256 pinned. Each original face
  appears once in a separately editable body, jacket, trousers, shoes or
  headwear surface. Source vertex and face IDs and UV corners survive the split.
* Shared skeleton weights are normalized and semantically constrained. The
  audit opens the saved Blender scene, checks source geometry/UVs, probes a
  joint and measures cross-part intersections and split seams.
* The motion candidate uses a pinned CMU walking reference, relative rotations,
  two-bone IK and candidate sole anchors. A separate scene audit samples world
  soles at 60 Hz and cross-part intersections at selected times. This is not
  continuous collision certification or a validated human gait.
* The proof evaluator rejects preview/director scores, incomplete artifacts,
  missing independent signature, unverified physical clock/log capture,
  incomplete editable body/hair/motion, missing human-contact evidence, and
  unmeasured frontier/cost/export comparisons. A trusted reviewer key and
  challenge must be supplied out of band; a self-signed report is insufficient.

## Evidence and limits

The initial fresh scan build took 106.3 s on the cloud CPU at 1920×1080.
The source contains 49,989 vertices and 99,994 faces. This is not a one-second
result. A first unconstrained rig moved trouser geometry by 49 mm on an 8°
forearm probe; a semantic mask was added to prevent that cross-limb binding.
The initial FK walk had up to 26.8 mm ground penetration and 5.21 m/s p95
proxy stance slip. The first IK candidates also failed, including excessive
pelvis lowering. These failures motivate the next constrained retargeting
iteration; no walk or physical realism pass is claimed.

The public scan is a source asset, not a generated identity. Hidden geometry,
hair under the hat, garment interiors, contact, self-collision, independent
realism review, physical timings, frontier comparison and a one-hour export
remain open. No private keys, external source meshes, or diagnostic renders
are committed here.
