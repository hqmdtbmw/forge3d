# iBOGin Labs: editable lossless video timeline

This is the first executable video profile, not a production-film or realtime
pass. A timeline pins one canonical world and expresses time as a rational
frame rate and start time. Each frame is an atomic, replayable kernel
transaction. Camera cuts are explicit and parts, materials, rigs and motions
remain in the source graph. The renderer projects the world at that time,
then renders a fresh PNG. No frame is substituted from a previous render.

The initial delivery profile is **silent FFV1 in Matroska**, 8-bit RGB
without alpha loss. It is lossless rather than broadly browser-compatible.
FFprobe checks dimensions, codec, stream count, rate and frame timestamps;
FFmpeg independently decodes every frame and compares every RGB pixel to the
original PNG. The verifier replays each source transaction and re-stages the
render plan, checking source/projection/plan/image hashes. Hashes establish
integrity, not an independently signed proof of rendering.

Use `forge_studio_export_video` with a project, revision and timeline:
`fps` and `start` are reduced integer pairs, e.g. [24000,1001] and [0,1].
Cuts contain a zero-based frame and a full Y-up perspective camera. The
studio returns video, manifest and a ZIP bundle as project artifacts. The
bundle includes editable scene JSON, the content-addressed source closure,
all original PNG frames, per-frame render receipts, video and timeline.

The local CLI accepts a complete plan including `protocol` and `source_hash`:

    python -m forge.video_timeline --journal /path/journal --revision REV \
      --plan /path/plan.json --out /new/export
    python -m forge.video_timeline --journal /path/journal --revision REV \
      --plan /path/plan.json --out /existing/export --verify
    python -m forge.video_timeline --restore-bundle /path/bundle.zip --out /new/restore

Restoration checks an exact bounded ZIP inventory, verifies source objects,
replays and checks the video before publishing a new journal/export directory.
It never executes code from the bundle. Verification uses the current compiler
and worker, so an incompatible revision is rejected.

The studio budget is 240 frames and 256 MiB per artifact/bundle. The local
CLI can explicitly increase the frame budget up to 10,000. Hour-long,
high-resolution production requires chunked manifests, distributed scheduling,
audio, larger output storage and a different delivery profile. No such target
is claimed here. The renderer restarts after its bounded job budget.

A pinned CC0 helmet study is reproducible with
`python -m forge.measure_video_timeline --source-root /path/to/SciFiHelmet/glTF --out /new/report.json`.
The checked-in 3-frame, 128×96/4-sample study took 29.92s to export and
22.47s to independently verify. Decoded pixels were exact and the camera cut
changed 1,193 pixels. This is **not** a one-hour export benchmark, a realism
pass, an optical capture or a largest-AI comparison.
