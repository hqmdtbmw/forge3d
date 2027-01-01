# iBOGin Labs: physical kernel proof gate

`forge.kernel_proof` is a **verifier**, not a renderer or a physical capture
device. It consumes the existing #26 world proof and #21 signed-collector
contracts. It cannot turn a CPU timer, virtual compositor, screenshot or
synthetic test into physical display evidence. No physical run has passed
this gate in this PR.

## Evidence bundle

The #26 bundle retains its four `cold_build`, `warm_build`, `cold_edit`,
`warm_edit` cohorts, physical profile, 19-gate/benchmark-law evidence and
frame-pacing trace. The bundle and its `files` inventory must additionally bind:

* `kernel_capture`: path to a `forge.kernel-visible/1` manifest.
* The exact canonical world source file (its byte SHA must equal the pinned
  `input_sha256`), plus every log, output, raw optical recording, first and
  settled rectified full-frame image and timing trace.

The kernel manifest names `source_file`, `source_hash`, `edited_part`,
`edit_patches`, `camera`, `camera_cohorts` and `observations`. The part
edit must actually change that part without modifying other parts, instances,
camera or unrelated source state. The camera must change viewpoint. The
`cold_camera` and `warm_camera` runs use the same run schema as #26.
All six cohorts require at least 20 unique runs.

Each observation maps a run ID to `source_hash`, `settled_capture`, `trace`
and `raw_capture` paths. Each trace is `forge.optical-timing/1`, with method
`optical-display/1`, a clock ID, nonnegative `uncertainty_ns`, run and source
identity, profile and output hashes, hashes of the two captured frames, raw
recording and log, trigger/first/settled timestamps in one synchronized clock,
and `scene_rect: [x,y,width,height]`. A named independent reviewer records
physical-display, visible-clock, visible-log, complete-scene and no-replay
checks in `independent_review`. The signed bundle binds all these files.
The run log includes timezone-aware start/end, command, gate results, cache
mode, source/output hashes and the same timestamps.

The independent evaluator must actually observe a physical display and
synchronize input and optical presentation (e.g. instrumented input plus
calibrated high-speed optical capture). Preserve raw recordings, calibration,
uncertainty, and device identity in the signed evidence. Rectification must
preserve every output pixel; the verifier checks exact scene dimensions and
64px tile differences. A reviewer assertion or Ed25519 signature alone does
not prove a physical event. The evaluator must independently validate the raw
recordings, clock/log legibility and freshness before signing. Do not give the
candidate the evaluator's private key. Keep the sealed evidence bundle
read-only during verification.

## Gate

For each cohort, measure trigger to first correct and settled correct visible
frames, report min/median/p95/p99/max and add measurement uncertainty to
the conservative timing bounds. Both p95 and p99 must be at most 1,000 ms.
The #26 world gate and #21 independently pinned signature, challenge, model
comparison and artifact checks must also pass. A missing dependency or
unverified gate fails closed. At 20 runs nearest-rank p99 is the maximum.

```sh
python -m forge.kernel_proof --bundle /sealed/bundle.json \
  --policy /sealed/policy.json --record /sealed/record.json \
  --attestation /sealed/attestation.json --public-key /trusted/collector.pem \
  --captures-dir /sealed/process-receipts --policy-pin "$POLICY_SHA256" \
  --key-pin "$COLLECTOR_KEY_SHA256" --challenge "$FRESH_CHALLENGE"
```

The command requires integrated #21 and #26 plus their dependencies, including
Pillow and cryptography. Pins and challenge come from the independent
coordinator, not the candidate. Unit fixtures in `tests/test_kernel_proof.py`
are deliberately synthetic and cannot authorize a release. Physical device,
full visual quality, real-time video export and paired frontier measurements
remain separate mandatory evidence, not inferred from CPU diagnostics.
