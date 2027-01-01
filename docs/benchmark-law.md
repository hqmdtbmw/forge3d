# FORGE benchmark law

The target is a frontier AI workflow, not a human artist's time. Compare the
same brief and references, under a preregistered task, quality suite, hardware
profile, output resolution and output format. Select the strongest eligible
frontier model using a dated selection record; pin its exact version and
selection digest. Daniel's Opus 6–10 hour build plus approximately 5 hour
preview is a **reported reference point**, not a reproduced benchmark. Collect
a fresh, independently timed comparator before claiming a win.

## Required declarations

Every PR uses the benchmark-law block in the PR template. Plans may be
`planned` with null measurements; they must name the comparator, explicit
time targets, tier, cost and size fields, editable parts, protected quality
metrics and any proposed contextual enhancement. A `measured` declaration
must include a record and selection digest. Completeness is not certification.
The PR workflow rejects absent, malformed or human-comparator declarations.
It cannot establish the truth of a PR author's evidence.

## Release gate and trust boundary

`python -m forge.benchmark_law --policy P --policy-sha256 SHA --record R
--record-sha256 SHA` evaluates a pinned policy and independently collected
record. The caller must obtain both pins from a trusted coordinator, not from
the candidate. The policy fixes the input, exact frontier model/version and
selection record, profile, model ladder, tolerances and required part kinds.
The collector must independently capture artifact hashes, measured timings,
presented-frame traces, replacement and export/reimport tests, costs, and the
complete transformation inventory. A SHA-256 protects integrity, not truth.
The current evaluator does not authenticate collectors or verify a physical
machine, a model provider bill, or the referenced asset itself. Release use
requires an isolated evaluator, immutable artifacts and signed attestations.

* Build and first-preview times are wall-clock milestones from upload;
  verified time includes validation. Edit latency uses nearest-rank p95 from
  at least 20 edits. Export time is measured for the actual duration, not
  extrapolated from a short clip. The initial target is 1 hour in 30 minutes;
  this is a gate to meet, not an achieved result.
* Record sustained frame intervals, not a single FPS number. The trace must
  cover the declared window, and p95 and p99 must both pass. Real release
  requires a physical profile. Record OS, CPU/GPU, driver, power/thermal mode,
  resolution, scene, and actual frame-presentation method in that profile.
* Compare all tested model tiers, select the lowest tier that passes every
  protected metric and budget, and record input/output/cached tokens, API and
  local costs, pricing revision and energy. A missing tier blocks promotion.
  Include remote inference, cache misses and all retries in the collector's
  accounting. Report cold and warm runs separately in a production suite.
* Count artifact plus dependency bytes on a cold install, alongside warm
  delta bytes. Shared models and runtime dependencies cannot disappear from
  the accounting. The source denominator is the pinned full source closure.
* Require independently replaceable, round-trip-verified semantic parts:
  e.g. body, garment, hair, accessories, materials, rig and motion. The
  current v1 checks distinct IDs and collector results; a real collector
  must perform the replacements and round trips rather than set flags.
* Every apparent downgrade needs a preregistered context and a positive gain
  on a named metric. Other protected metrics cannot regress. Zero regression
  is the default; any nonzero measurement tolerance must be justified as
  measurement uncertainty, not as permission to lower quality. A smaller
  file or faster frame alone cannot excuse an identity or motion defect.

Quality metrics are domain-specific: visual identity, geometry, motion,
materials, interaction, physical accuracy, accessibility and manufacturability
need separate tests. Do not hide failures in a weighted average. The policy
must bind thresholds to the original creative and functional brief. A passing
finite suite is a scoped result, not a universal proof.

## Reproduce the negative control

```sh
python -m examples.benchmark_law_demo --out /tmp/forge-law-demo
python -m forge.benchmark_proposal --proposal benchmarks/law/gate-v1.json
python -m pytest -q tests/test_benchmark_law.py
```

The demo generates **synthetic** policy and evidence. Its release verdict
must be blocked for the simulated device even when all mock numbers pass.
The test suite also checks baked parts, cost leakage, missing model tiers,
quality regression, frame spikes, short exports, unapproved transforms and
false contextual gains. Real frontier, device, and 1-hour export runs are not
yet supplied.

## Next inventions

1. Bind the scene/asset closure, exact model calls, process traces and timing
   events to a separately signed collector receipt; pin a real frontier run.
2. Exercise replacements in the scene graph and reimport target exports;
   check geometry, motion and identity across held-out views.
3. Integrate a physical-device runner with sustained presentation, energy and
   thermal traces. Repeat cold and warm, with no hidden preprocessing.
4. Rebase the gate into the combined compiler/runtime and add real 1-hour
   export and independent blind-model suites. Capture a counterexample and
   schedule the next invention whenever a gate fails.

Ownership: Dot owns the compiler/core and architecture gates, including
former Codex handoffs. Preserve open PRs #8–#11 and existing issue handoffs;
new work goes on separate draft branches until reviewed. The benchmark
contract applies across film, games, XR, science, products, buildings, digital
twins and procedural worlds, with task-specific profiles rather than a single
universal tolerance.

## Attestation extension

The unsigned evaluator is diagnostic and cannot authorize release. Use
[attested benchmark runs](benchmark-attestation.md) for the signed,
challenge-bound release path and real process-capture receipts.
