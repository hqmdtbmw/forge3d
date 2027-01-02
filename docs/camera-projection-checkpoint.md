# iBOGin Labs: camera-only world projection checkpoint

A full verified camera checkpoint plus one full world evaluation seals a
projection at a fixed world time. For camera-only cuts, the canonical world
transaction changes the camera node and its dependents; the executable
projection retains the same stage, simulation, poses, geometry and environment.
Only the projection's camera setting changes. A cached SHA-256 prefix preserves
the exact v1 canonical projection hash. This path cannot accept time, geometry,
physics, rig, material or environment changes.

The independent audit performs a full kernel replay and world evaluation and
compares every projected node and source hash. This is a local trusted
checkpoint, not a signed portable proof. A new world revision or time requires
a new checkpoint. Unsupported world evaluation fails before the checkpoint is
published.

The capture host's reuse/view path uses this projection checkpoint. With
`--prepare-camera`, the full preparation runs before triggers and its wall
time is logged. Otherwise the first reuse/view pays that preparation inside
the trigger. Fresh operations still take the full path. Rendering and optical
timing are separate; neither is implied by this compiler optimization.

Run the paired study:

    python -m forge.measure_camera_projection --source-root /path/to/SciFiHelmet/glTF --out /new/report.json

The study compares at least 20 full camera-cut + world-evaluation calls against
checkpoint calls, checks exact source and projection node hashes, and performs
a full independent audit and one real Blender render-pixel parity check.
Camera-only edits must retain the same world time.

The pinned 70,074-vertex CC0 helmet study compared 20 camera cuts plus world
projections. All source and projection hashes matched; the independent full
audit passed. Full median/p95/p99 was 5279/6060/6115 ms versus
0.468/1.774/1.880 ms for the prepared checkpoint. Preparation took 3349 ms.
The study separately rendered one pair at 128×96/4 samples in Blender 4.3.2:
RGB pixels and plan hashes were identical, with 4703/4201 ms render calls.
Those render calls **do not** pass one second. Neither cohort measures an
optical display, physical device, realism or a frontier model.
