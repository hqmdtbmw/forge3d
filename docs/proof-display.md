# iBOGin Labs: live capture-host display

This is a **host-side display aid**, not a physical timing certificate. It runs
the real PBR Blender backend for each operation and presents the entire native
PNG beside a live UTC clock and the run log. No prerecorded frame is used as a
live result. An independent calibrated optical capture and review are still
required by [the optical collector](optical-collector.md).

Create a plan with a real journal revision and a valid atomic patch:

```json
{
  "revision": "<64-hex journal revision>",
  "width": 512,
  "height": 512,
  "samples": 16,
  "view_a": [1.4, -2, 1.1],
  "view_b": [-1.5, -1, 0.8],
  "edit_patches": [
    {"op":"set","node":"material.id","path":["params","base_color"],"value":[0.2,0.4,0.8,1]}
  ]
}
```

```sh
python -m forge.proof_display --journal /data/journal \
  --plan /data/plan.json --out /data/new-host-runs --blender blender
python -m forge.proof_display --plan /data/plan.json \
  --summarize /data/new-host-runs
```

Use Build, Edit or View, or Space/E/V. **Fresh graph** recompiles without a
previous graph; **Reuse graph** requires a prior successful graph. Both start a
fresh Blender process and leave OS caches uncontrolled. View is a backend
view-direction probe, not a canonical camera-cut certificate. The display
refuses to crop or resize the result to fit the screen and marks clipped logs
as unsuitable for capture.

Each run saves the actual PNG, backend receipt and a hash-bound local log with
entry point, source/result hashes, configuration, count and UTC timestamps.
The host's render-complete and UI-submission timestamps are **not** photon or
exposure timestamps. `summarize` reports min/median/p95/p99/max only for
these host measurements and always leaves physical timing FAIL. Failed runs
are listed separately, not silently discarded. Do not substitute this summary
for 20+ independently captured runs in each physical cohort.
