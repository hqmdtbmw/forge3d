# iBOGin Labs: canonical semantic world kernel

This is the next compiler increment, **not** a universal production proof.
The existing `CompiledGraph` is the one authoritative source. There is no second
character, camera, simulation, or intelligence scene database. Stable node IDs
refer to shared geometry/materials; dependency hashes identify versions. The
world root binds the stage, camera, environment, characters, physics and agent
intent. A world cannot also carry legacy camera/environment settings. Legacy v1
geometry-only graphs remain readable.

## What is executable here

* Separately addressable body, garment, hair and accessory instances share a
  rig definition without baking the parts together. Cross-rig, duplicate or
  missing stage bindings are rejected. This is **not** a skinning or cloth
  solver.
* Joint tracks validate joint IDs, time order and unit quaternions.
  `sample_motion` returns local poses using linear translation and shortest-arc
  quaternion interpolation. Rendering with motion fails closed until a
  skin-deformation backend exists; `evaluate_world(strict=False)` is an
  explicitly incomplete diagnostic.
* The time on the world node is canonical. `evaluate_world` calls the existing
  event-driven sphere/plane solver for supported bindings. It projects the
  body and its rigid attachments at that time without changing the source
  graph. One sphere and one horizontal plane per binding are supported; other
  solvers, gravity directions and skinning are rejected. Attachments move
  rigidly, not as simulated cloth. No collision between independent bindings
  is certified.
* Camera cuts and zoom change the canonical camera in one transaction.
  Ordinary edits do not refit it. Zoom changes the field of view; it does
  **not** establish infinite geometric detail, world-coordinate precision,
  seamless LOD or physical camera presentation.
* The intelligence node records role/objectives and references the same IDs;
  it does not itself execute an LLM or certify creative judgment.

## Transaction and capture

`forge.kernel_transactions.commit` applies a complete patch batch against an
expected source hash, checks the incremental result against a clean compile,
and returns a hash-bound receipt. `replay` checks the chain, result and optional
external head. The receipt is integrity evidence, not a signature; durable
storage must use compare-and-swap and an independently held head. Runtime
projections are disposable outputs, not editable sources.

```sh
python -m pytest -q tests/test_canonical_world.py
python -m forge.measure_world_kernel --runs 20 --json cpu-diagnostic.json
```

The example is a **synthetic unit fixture**, not a visual or realism proof.
The benchmark measures 20 process-cold and 20 in-process CPU previews for each
of build, edit and camera. Process-cold includes interpreter/import overhead;
OS caches are not flushed. In-process timings include a new preview, not a
replayed frame. Raw samples, graph/image hashes and resolution are recorded.
The report explicitly sets physical proof to false. It is not TFCV/TTFS,
edit-to-visible, or a 20-run physical display test.

## Release gate and remaining integration

Require 20+ independently captured physical-display runs in each cold/warm
build, edit and camera cohort. Measure trigger to first correct and settled
**presented** frame, p95/p99 <= 1,000 ms for each; include sustained physical
frame pacing, full-resolution uncropped scene and independent clock/log,
source/output hashes, unique run evidence, part swap and unchanged-part checks.
Use #26's proof envelope and #21's independent signed collector, extending the
envelope to bind camera cohorts. A compositor callback or CPU timer is not
physical presentation evidence. The candidate must never hold the collector's
private key. Paired frontier-model, smallest-model cost, full-quality realism,
energy and export comparisons remain unverified.

The #25 real-world package and #26 capture are separate draft interfaces until
a verified import/export adapter maps their content-addressed layers into this
kernel. Do not treat the synthetic example as that integration. The next work is
that adapter and a physical capture bridge. Existing renderer/physics ownership
stays with Duet; this change consumes the existing solver.
