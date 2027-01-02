# iBOGin Labs: in-memory camera-only Blender scene

A prepared session loads one verified, fixed-time PBR world into a private
Blender process. Geometry, materials and packed texture images stay in memory.
Each request changes only the camera and renders a new image. Static plan
fingerprints include geometry, materials, lighting, config and worker version.
The worker rejects a changed static fingerprint. The host verifies the new
plan, image hash and camera projection. There is no rendered-frame cache.
Cycles may still rebuild its internal acceleration structures.

Preparation includes a clean camera/world checkpoint, PBR staging, process
startup and scene load. These costs are reported separately. The API accepts
only camera cuts against the pinned base; changed geometry, time, materials,
simulation, or a different source requires a new session.

    from forge.camera_scene_renderer import CameraSceneRenderer
    with CameraSceneRenderer(world, blobs, width=128, height=96, samples=4) as scene:
        receipt = scene.render_camera(camera, new_output_directory,
                                      expected_source_hash=world.source_hash)

The capture host can use `--process camera-scene` with a canonical
`camera_b` plan. This mode supports **reuse/view only**; use fresh or
persistent mode for build/edit and cold cohorts. It does not claim optical
timing. Do not add --prepare-camera or --prepare-render-plan in this mode,
because the scene is already prepared before the trigger.

Reproduce the paired real-asset study:

    python -m forge.measure_camera_scene --source-root /path/to/SciFiHelmet/glTF --out /new/report.json

The comparison uses a separate prestarted Blender process that rebuilds the
scene on each cut. Every pair is rendered and decoded; the study compares
source/plan hashes and RGB pixels. Host latency is not a physical visible-frame
measurement, and no physical-device, realism or frontier-model pass is implied.

On the pinned 70,074-vertex CC0 helmet, 20 paired 128×96/4-sample
camera-cut-to-render calls matched in every source/plan hash and RGB pixel.
The fresh-scene rebuild path measured median/p95/p99
1383/1969/2118 ms; the in-memory scene path measured 798/1249/1477 ms.
Scene preparation was 7504 ms total, including 2326 ms process startup and
913 ms scene load. The prepared host p95/p99 one-second gate **fails**.
These are host measurements, not camera-to-photon or physical-device results.

A second independent run is retained rather than selecting the faster result:
20 pairs had rebuild median/p95/p99 1121/1644/1744 ms and in-memory
531/883/1039 ms, with 9878 ms total preparation. Both runs fail the p99
one-second gate. The pooled 40-pair descriptive summary is in
`benchmarks/results/camera-scene/repeat-summary.json`; individual reports remain
available. The summary rejects mismatched configurations and duplicate reports.
