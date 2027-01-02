# iBOGin Labs: resumable chunked video

A long timeline is split into independently rendered, lossless FFV1 chunks.
Every chunk is a normal verified video export, with per-frame canonical
transactions, source/plan/image hashes and original PNGs. A workspace is bound
to an externally retained hash. Different workers can render different chunks;
an exclusive per-chunk directory lock prevents duplicate writes. An existing
chunk is reused only after full verification and is reported as
`verified-reuse`, never as a new render.

The joiner verifies each chunk, concatenates the lossless streams without
re-encoding, then decodes every joined frame against the original PNGs and
checks timestamps. `verify-join` repeats source, chunk and joined-video checks.
The output is silent Matroska. A crashed worker's lock is **not** automatically
stolen; confirm the worker has stopped before removing that lock.

    python -m forge.video_chunks --journal /path/journal --revision REV \
      --workspace /new/work init --plan /path/chunk-plan.json
    python -m forge.video_chunks --journal /path/journal --revision REV \
      --workspace /work --workspace-hash HASH render --index 0
    python -m forge.video_chunks --journal /path/journal --revision REV \
      --workspace /work --workspace-hash HASH join --out /new/join
    python -m forge.video_chunks --journal /path/journal --revision REV \
      --workspace /work --workspace-hash HASH verify-join --out /join

The plan has protocol `forge.chunked-video/1`, source_hash, fps and start
(reduced rational pairs), frames, chunk_frames, width, height, samples and cuts.
Each cut contains a global frame index and a complete canonical camera.
Retain the returned workspace hash outside the workspace. The 108,000-frame
hour example can be indexed, but an hour of footage has not been rendered or
timed. The implementation supports at most 100,000 chunks and 10 million
frames per workspace; output storage and full verification still scale with
the actual frames.

    python -m forge.measure_video_chunks --source-root /path/to/SciFiHelmet/glTF --out /new/report.json

The real-asset study renders only four frames and explicitly reports the
one-hour case as index-only. No optical, realism, audio, or 30-minute export
claim follows from that study.

The [pinned Khronos SciFiHelmet study](../benchmarks/results/video-chunks/scifi-helmet.json)
rendered four 128×96 frames at 2 fps, using two chunks, and independently
verified every joined RGB pixel and timestamp. Rendering and initial
verification took 71.90 s, verified reuse 12.16 s, join 25.28 s and a separate
verification 24.20 s on the local CPU environment. These are not throughput
or physical-device proof. The 108,000-frame entry is index-only.
Short Matroska streams can report a 1000 Hz nominal `r_frame_rate` even at
2 fps. Verification uses `avg_frame_rate` plus every frame timestamp instead.
