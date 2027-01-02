# iBOGin Labs: camera-only PBR plan checkpoint

The checkpoint audits a fixed world and projection, then stages and hashes
the complete PBR assets once. A camera-only cut produces the exact same plan as
a full clean lowering. Static assets are hardlinked into each private job
directory; if the filesystem does not support links, they are copied and the
bytes are reported. The Blender worker still verifies the asset hashes,
rebuilds its scene and renders a new full-resolution frame for every job.
There is no cached image or in-memory scene reuse.

The checkpoint accepts only the pinned base source and canonical perspective
camera with uniform radiance. Source changes, camera type/aspect mismatches,
modified plan metadata or worker revisions fail closed. The host verifies the
worker receipt, image hash and camera projection. Asset hardlinks are private
to the temporary checkpoint, and worker verification catches corruption.

For a capture host, start with `--process persistent --prepare-render-plan`.
Preparation runs before triggers and its wall time is displayed and logged.
Fresh graph runs still use the full path; only reuse/view uses the checkpoint.
This is host instrumentation, not physical display evidence.

    from forge.camera_plan_checkpoint import CameraPlanCheckpoint
    from forge.persistent_pbr import PersistentRenderer

    with CameraPlanCheckpoint(world, blobs, width=128, height=96, samples=4) as plan:
        with PersistentRenderer() as renderer:
            receipt = plan.render_cut(renderer, camera, new_output_directory,
                                      expected_source_hash=world.source_hash)

Reproduce the paired real-asset study:

    python -m forge.measure_camera_plan --source-root /path/to/SciFiHelmet/glTF --out /new/report.json

The study includes full camera transaction + projection + staging + render
publication vs the prepared path, with one prestarted Blender process and
fresh scene reconstruction for each job. It checks plan hashes and decoded
RGB pixels for every pair. Preparation and process startup are separate.
The worker re-hashes the linked assets and rebuilds the Blender scene; linking
avoids repeated host writes, not asset verification or rendering. The prepared
host gate is not a cold-start gate. No optical timing, physical device,
frontier model or realism pass is implied.

On the pinned 70,074-vertex CC0 helmet, 20 paired 128×96/4-sample host
camera-cut-to-render calls matched every plan and RGB pixel. Full median /
p95 / p99 was 7259 / 8548 / 8671 ms; prepared was 1124 / 1444 / 1458 ms.
Checkpoint preparation took 4459 ms and Blender startup 3293 ms separately.
The prepared host 1s p95/p99 gate **fails**. Each cut linked 33,647,334
logical asset bytes and copied zero on this host; the worker still read and
verified those assets. This is not a physical display or realism pass.
