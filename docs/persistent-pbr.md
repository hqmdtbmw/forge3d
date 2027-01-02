# iBOGin Labs: persistent Blender PBR process

The default renderer starts a fresh Blender process per request. The opt-in
persistent server starts Blender once and serially executes host-created,
UUID-confined, hash-bound PBR plans. Each job resets the Blender scene and
renders again. There is **no scene or frame cache**. The host checks the plan,
image hashes and canonical projection independently before publishing output.
Invalid commands, failed jobs and timeouts do not publish a result. A failed
session must be restarted. The default session budget is 64 jobs.

Use the studio render tool with config.process = "persistent", or:

    from forge.persistent_pbr import PersistentRenderer
    with PersistentRenderer(blender="blender") as renderer:
        receipt = renderer.render(graph, blobs, new_output_directory,
                                  width=128, height=96, samples=4)

The studio defaults to "fresh" and closes the persistent worker at shutdown.
The process is not a GPU, a physical device, an incremental scene cache or a
real-time guarantee. Startup is measured separately; stage and round-trip
times exclude final publication. For the capture host, launch with
--process persistent to start the worker before triggering a run. The capture
host allows 256 jobs per process for multi-cohort studies. Keep fresh
and persistent capture logs in separate directories: the summary rejects mixed
modes. The capture host never certifies physical time.

Run the paired, pinned CC0 helmet study with:

    python -m forge.measure_persistent_pbr --source-root /path/to/SciFiHelmet/glTF --out /new/path/report.json

The study measures 20 or more paired host render calls, including output
publication, on two alternating precompiled camera projections. Process
startup is separate; OS caches are uncontrolled, and the first persistent
job has no earlier rendered scene. No output is reused. Input reconstruction
and camera transaction times are excluded. Exact pixel parity is checked for
each pair, not just a selected frame. A passing parity result does not imply
the 1s gate, realism, physical timing, or frontier-AI comparison passed.

The checked-in 20-pair study used the 70,074-vertex CC0 helmet at
128×96 / 4 Cycles samples. Fresh-process min/median/p95/p99/max were
4087/5003/6097/6324/6324 ms; prestarted-process values were
1279/1715/2752/3364/3364 ms. Startup was 3461 ms separately. All 20 pairs
matched exactly in decoded RGB pixels, and the two views differed. Median
host-call speedup was 2.92×. The 1s gate **failed**. These numbers exclude
world compilation and physical display and do not measure an AI comparator.
