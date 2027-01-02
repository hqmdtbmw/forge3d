# iBOGin Labs: optional Cycles persistent render data

Camera-scene sessions can opt into Blender's `use_persistent_data` setting.
This retains Cycles render data for re-renders and may increase memory use.
It does not substitute a prior frame: every camera request calls the renderer
again, and the host verifies the plan, projection and output hash. The flag is
confirmed by the Blender worker and recorded in each receipt and capture log.

    with CameraSceneRenderer(world, blobs, width=128, height=96, samples=4,
                             persistent_data=True) as scene:
        receipt = scene.render_camera(camera, new_output, expected_source_hash=world.source_hash)

For the capture host use `--process camera-scene --cycles-persistent-data`.
Keep runs with different modes in separate directories; the host summary
rejects mixed modes. Preparation and startup are separate from warm triggers.

    python -m forge.measure_cycles_data --source-root /path/to/SciFiHelmet/glTF --out /new/report.json

The paired study compares 20 actual camera renders with the setting off/on,
checks exact decoded RGB and source/plan hashes, alternates run order, and reports peak process RSS
where available. Physical timing, devices, realism and frontier comparison
remain unmeasured. Persistent data is not a guarantee of a faster render.

Two independent 20-pair runs on the pinned 70,074-vertex CC0 helmet
(128×96, 4 samples) matched all source/plan hashes and RGB pixels. The first
persistent-data p95/p99 was 372/592 ms; the repeat was 55/1156 ms. The pooled
40-pair median/p95/p99 was 47/372/1156 ms versus 551/1000/1050 ms without
persistent data. **The pooled 1s host gate fails at p99.** Preparation is separate;
the peak process RSS observations were 366,944,256 and 420,081,664 bytes
respectively, not a device-memory guarantee. Both reports are retained under
`benchmarks/results/cycles-data/`.

    python -m forge.summarize_cycles_data \
      benchmarks/results/cycles-data/scifi-helmet.json \
      benchmarks/results/cycles-data/scifi-helmet-repeat.json --out /new/summary.json
