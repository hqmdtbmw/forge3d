# iBOGin Labs: real-scan human diagnostic

**No passing realism or timed-instant proof.** I built a new, editable scan-to-walk
candidate and rendered it at final settings. The actual result is visibly
below 8/10. The source is a real clothed 3D scan, not one photograph, and the
partition is not reconstruction of the body hidden beneath clothes. Host
completion times are not physical display measurements.

## Recorded run

The hash-bound summary is
[`benchmarks/results/human-scan/host-walk-20270102.json`](../benchmarks/results/human-scan/host-walk-20270102.json).
The 49,989-vertex / 99,994-face HSR0042-Body-011 scan was split into body,
jacket, trousers, shoes, headwear and a reversible scan-artifact mask.
The 19-bone candidate uses dual-quaternion deformation, constrained foot
weights, a CMU 07_01 retarget and a smooth root/sole-anchor solve. Source
vertices, face IDs and UV corners remain traceable. This does **not** establish
a complete anatomical body, independent hair, garment interiors or natural
motion.

A fresh 8-thread CPU Blender 4.0.2 process reached the first full 1920×1080,
32-sample Cycles frame in **84.126 s** from the host trigger, and the four-frame
render plus FFV1 encode took **236.584 s** for 4/30 s of video
(**0.000564× realtime**). All four decoded frames were pixel-exact. This is not
an hour export, a physical measurement, or a frontier-model comparison.
The author rates the full image **6/10**: genuine scan texture, but visibly
incorrect leg/garment deformation and contact/floor artifacts.

The independent saved-scene audit found **45.53 mm** maximum sampled sole
penetration; active-contact proxy slip **p95 0.0844 m/s**, **p99 0.1043 m/s**.
It saw 22 left and only 1 right stance samples at 60 Hz. Cross-part triangle
intersections rose from 17 at the first frame to as many as 472 at the sampled
times; these are candidate intersections, not a complete collision
classification. Continuous collision and physical review remain untested.
The camera adapter agreed with Blender within 0.000243 px across 160 probes
and no sampled visible human vertex was outside the frame; this checks
projection, not aesthetics.

## Reproduce

Use Blender 4.0.2, Python 3 + NumPy, Node 20 and FFmpeg. Fetch the pinned
sources outside the checkout. The scan is CC BY 4.0; credit Digital Reality
Lab / Human Scan Repository, HSRD-100, HSR0042-Body-011 and link the dataset
and license. CMU 07_01 permits product/research use but not direct resale
of the motion data, including converted form. Raw source assets are not
bundled here.

```sh
python tools/fetch-human-scan.py --out /tmp/forge-scan
python tools/fetch-cmu-walk.py --out /tmp/forge-cmu
python tools/scan-walk-capture.py --assets /tmp/forge-scan \
  --motion /tmp/forge-cmu/07_01.bvh --blender /path/to/blender \
  --out /tmp/forge-walk-new --frames 4 --threads 8
/path/to/blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/audit-human-walk.py -- --scene /tmp/forge-walk-new/scene.blend \
  --motion-report /tmp/forge-walk-new/motion-report.json --out /tmp/contact.json
/path/to/blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/audit-human-camera.py -- --scene /tmp/forge-walk-new/scene.blend \
  --out /tmp/camera.json
node tools/evaluate-proof-claim.js /tmp/forge-walk-new
```

The capture script snapshots code **before** execution and binds its hashes
to the receipt, records per-stage commands, wall times, logs, frame hashes
and decoded-video equality. A successful pipeline exit means the files were
produced, **not** that the proof passed; the evaluator exits nonzero while
any mandatory gate fails.

For host-only 20-run cohorts, use `tools/run-scan-benchmarks.py` with a fresh
output, the same asset and motion paths, and an ISO-8601 UTC deadline. Warm
edits and camera cuts are freshly rendered, not output-frame cache hits.
Cold means a new process, not an empty OS cache. The load average is recorded
per run; simultaneous work on the host may contend. A partial cohort is not
a 20-run pass. Physical clock/log/full-frame capture, independent 8+/10
review, full anatomical separation and a measured frontier-AI comparison
are still required. No self-score or host timer can override those gates.
