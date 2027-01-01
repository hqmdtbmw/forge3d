# iBOGin Labs: optical capture analysis handoff

`forge.optical_analysis` analyzes **actual independently recorded screen
footage**. It does not create a physical device, certify a run or sign a
proof. The output always says `physical_verified: false`. The independent
collector must verify the hardware, timestamps, calibration, displayed logs,
freshness and raw recording before signing a #41 bundle.

## Hardware inputs

1. Record the complete physical display, including the running clock and log,
   with a calibrated high-speed camera. Preserve the original recording.
   The camera must resolve at least one camera pixel per display pixel across
   the full screen. Do not upscale a lower-resolution capture.
2. Record the input trigger with an external device on the same synchronized
   clock as the camera's exposure-end timestamps. Retain its raw trace and
   synchronization calibration. Container FPS, desktop screenshots and
   `requestAnimationFrame` are not hardware timestamps.
3. Supply a CSV with exactly `frame_index,exposure_end_ns`, one row per decoded
   presentation-order frame, and a trigger JSON with
   `protocol: "forge.optical-trigger/1"`, `run_id`, `clock_id`,
   `trigger_ns` and `sync_uncertainty_ns`. Record at least two pre-trigger
   frames showing a different state, and continue through a stable window.

Calibration JSON has protocol `forge.optical-calibration/1` and fields:

* `screen_size: [width,height]` in physical display pixels;
* `screen_corners`: camera-image coordinates in TL, TR, BR, BL order;
* `scene_rect: [x,y,width,height]`: the entire native-size result on screen,
  with clock and log outside it;
* `exposure_ns`, `max_frame_gap_ns`, `settle_window_ns` (at least 100 ms).

Lens distortion must be calibrated independently; the included planar
homography alone cannot correct arbitrary optical distortion. Use a
calibrated, undistorted input or reject the capture. Pin all calibration and
hardware records. The expected target is the complete rendered PNG, not a
thumbnail or an edited screenshot.

```sh
python -m forge.optical_analysis --video /capture/run.mkv \
  --timestamps /capture/hardware.csv --calibration /capture/calibration.json \
  --trigger /capture/trigger.json --target /capture/expected.png \
  --out /capture/analysis-run
```

The analyzer decodes local video with FFmpeg, rectifies the complete screen,
checks every 64px scene tile against the target, rejects a target already
visible before the trigger, and finds the first correct frame and the end of
the final stable window. It saves the actual rectified full-screen first and
settled frames plus input hashes and conservative timing uncertainty. It
rejects missing/gapped timestamps, insufficient optical resolution, and an
unstable ending. It does not invent clock/log content or certify realism.

## Release handoff

For each cold/warm build, edit and camera run, preserve raw video, hardware
timestamps, trigger, calibration, actual output and run log. The independent
evaluator checks the raw evidence and produces the #41 optical trace and
review in the signed #21/#26 bundle. The analyzer's
`forge.optical-analysis-unattested/1` output is **not** a
`forge.optical-timing/1` attestation. Collect at least 20 unique runs per
cohort. If any quality or timing gate fails, retain the failed evidence,
repair the actual cause and capture fresh runs. Do not sign a self-generated
claim or reuse a recording as a new run.

## Linux acquisition candidate (unverified hardware path)

The recorder can acquire original MJPEG frames from an explicitly selected
single-plane V4L2 camera. It requires exact negotiated dimensions and frame
rate, monotonic driver timestamps, continuous sequence numbers and no corrupt
buffers. It retains raw bytes, per-frame flags/timestamps/offsets and capture
metadata. It refuses to overwrite an existing output directory. Failed or
interrupted captures may leave partial files; absence of valid `capture.json`
means they cannot be packaged.

```sh
make -C tools/capture
# Select the actual camera and a NEW private directory; values are examples,
# not a hardware capability claim.
tools/capture/v4l2_record /dev/video2 /capture/run-001 3840 2160 120 240
python -m forge.capture_ingest --capture /capture/run-001 --out /capture/pack-001
```

The package retains the original MJPEG and driver CSV, checks frame boundaries
and sequence continuity, and stream-copies into Matroska. The remux timestamps
are for playback only. Neither the V4L2 monotonic clock nor its EOF/SOE flags
prove the camera's physical exposure end. Do not substitute driver or container
timestamps for `exposure_end_ns`. Independently measure camera exposure and
clock offset/drift against the external trigger clock; preserve raw calibration,
trigger trace, device identity, exact build and original files. An independent
reviewer must establish that mapping and uncertainty before preparing the CSV
for `forge.optical_analysis`. If the device cannot provide adequate timing,
resolution or an unobscured complete display, reject the run, not the gate.

This recorder is **not** a physical proof. It has not been exercised with a
camera in CI. It does not generate a trigger, calibrate a lens, display the
scene, score realism or sign an attestation. Those remain independent steps.
