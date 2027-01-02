# iBOGin Labs: physical scan-proof station

**No physical pass is included.** This station starts real Blender work on a
local trigger and displays the complete freshly rendered 1920×1080 image beside
a running UTC clock and run log. A browser callback and a renderer timestamp
are host diagnostics only. The optical measurement must come from a real
screen, independently synchronized exposure-end timestamps and an external
trigger. No image is cropped, scaled, or reused as a cold result.

## Prepare the station

Use a machine with Blender 4.0.2, Node 20, Python 3, NumPy, FFmpeg and a
display large enough for the 1920×1080 image plus the clock/log panel at
device-pixel ratio 1. The browser must be full-screen with no clipping.
The source scan and motion are pinned; fetch them outside the checkout.

```sh
python tools/fetch-human-scan.py --out /data/forge-scan
python tools/fetch-cmu-walk.py --out /data/forge-cmu
python tools/fetch-makehuman-core.py --out /data/forge-makehuman
python tools/scan-physical-preflight.py --out /data/preflight.json
OPENBLAS_NUM_THREADS=1 python tools/scan-walk-capture.py \
  --assets /data/forge-scan --motion /data/forge-cmu/07_01.bvh \
  --blender /opt/blender/blender --body-assets /data/forge-makehuman \
  --out /data/reference-run --frames 1 --threads 4
export FORGE_BLENDER=/opt/blender/blender
export FORGE_HUMAN_ASSETS=/data/forge-scan
export FORGE_MOTION=/data/forge-cmu/07_01.bvh
export FORGE_BODY_ASSETS=/data/forge-makehuman
export FORGE_REFERENCE_SCENE=/data/reference-run/scene.blend
export FORGE_STATION_ROOT=/data/forge-station
export FORGE_THREADS=4
node tools/scan-proof-station.js
```

Open the printed 127.0.0.1 URL on that physical display. The reference run is
preparation, not a timed result. Warm edit/camera runs reuse a preloaded
scene, not a rendered frame; warm build runs recompile the scan and retarget
inside the persistent Blender process. Cold runs start a new Blender process;
OS caches are uncontrolled. Startup preparation is reported. Each run writes a
new PNG, receipt and process/event logs. The worker enforces the full Cycles
profile. Build/edit/camera × cold/warm are six distinct cohorts.

Select a cohort and **Arm next**. The display is blanked before the physical
trigger, so the camera can record at least two pre-trigger frames. Only then
use the external, timestamped hardware input to activate **Trigger armed run**.
The UI cannot create an exposure timestamp. Collect at least 20 unique runs in
each cohort, with the full image, clock, log, input/output identities and run
count visible. Do not reuse footage. A failed viewport check is a failed run.

## Physical acquisition and analysis

Use a calibrated high-speed camera viewing the whole display at at least one
camera pixel per display pixel throughout the scene. Record exposure duration,
screen corners, scene rectangle, maximum frame gap, and the hardware clock
relationship. The trigger and exposure-end timestamps must use the same
externally synchronized clock. V4L2 driver timestamps alone do **not** establish
exposure end. The original camera data, driver records, calibration, trigger
record and the unedited video must be retained.

On a compatible Linux V4L2 host, the existing recorder can preserve the camera
stream. Its requested dimensions and rate must actually be supported:

```sh
make -C tools/capture
tools/capture/v4l2_record /dev/video0 /data/raw-run 3840 2160 120 1500
python -m forge.capture_ingest --capture /data/raw-run --out /data/packaged-run
```

These dimensions/rate are illustrative, not a hardware guarantee. Packaging
keeps original JPEGs and driver CSV. Generate a separate
`frame_index,exposure_end_ns` CSV using the independently calibrated hardware
clock, plus a `forge.optical-trigger/1` record with the actual run ID, trigger
nanoseconds, clock ID and synchronization uncertainty. Use
`forge.optical-calibration/1` with the measured screen size, scene rectangle,
four camera-space screen corners, exposure, maximum gap and settle window.

```sh
python -m forge.optical_analysis \
  --video /data/packaged-run/camera.mkv --timestamps /data/exposure.csv \
  --calibration /data/calibration.json --trigger /data/trigger.json \
  --target /data/forge-station/RUN_ID/render.png --out /data/optical/RUN_ID
```

Put the exact raw inputs under each run directory, and add an `evidence.json`
with relative filenames for `video`, `timestamps`, `calibration`, and
`trigger`. The assembler checks their hashes against the analysis and binds
the target to the station receipt. It rejects reused video/trigger hashes.
It reports min/median/p95/p99/max with uncertainty, for first and settled
frames, separately for all six cohorts:

```sh
python tools/scan-physical-cohorts.py --station /data/forge-station \
  --evidence /data/optical --out /data/optical-candidate.json
```

The output is **unattested**. A trusted independent reviewer must verify the
raw footage, clock/log visibility, no replay, calibration, timing, entire
scene, realism and editable-part/physics gates. The signed #21/#26/#41 evidence
chain and frontier/cost/export comparison are still required. The current
scan workflow is not the canonical world graph required by #41, so it cannot
be passed off as a #41 world proof. This tool never sets
`physical_verified` or `proof_passed` to true.


The current station also requires the pinned source scan, motion and CC0 body
manifest. It checks the actual PNG checksum, CRC, decoded scanlines and native
dimensions rather than trusting a receipt's declared resolution. The panel
keeps the start/end UTC, command, input/output hashes, run count and gate state
visible; a clipped evidence panel fails the viewport check. These browser
checks are still not a physical measurement.

## Resource admission

The capture pipeline, warm-session runner and station worker take the same
nonblocking OS-level host render slot. A competing FORGE process exits with
code 75 and a BUSY record instead of silently contending or waiting outside
the measured interval. The persistent station holds the slot for each operation, not while idle; a
cold operation can therefore acquire it too. A busy warm operation returns
BUSY and leaves the preloaded scene available.
FORGE_RENDER_SLOT can name a shared local lock file for the same user; do not
use separate paths for competing processes. The OS releases the lock on
process death. This does not exclude unrelated workloads or establish a
physical timing pass.
