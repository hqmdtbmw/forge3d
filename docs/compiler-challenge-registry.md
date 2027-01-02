# iBOGin Labs: compiler/kernel challenge registry

The canonical machine-readable file is
[registries/compiler-kernel-challenges.json](../registries/compiler-kernel-challenges.json).
It contains distinct, stable `CMP-` IDs grouped by domain. Each record states
the challenge, why it is hard, a proposed mechanism, a measurable gate
(metric, operator, threshold, unit, scope), required evidence, status and
implementation references where relevant.

```sh
python -m forge.challenge_registry
python -m forge.challenge_registry --review-similarity
python -m unittest discover -s tests -p test_challenge_registry.py -v
```

The validator rejects 100 or fewer entries, duplicate IDs, normalized duplicate
titles/rationales/solutions, malformed gates, missing evidence, and missing
required domains. The optional similarity report is a lexical review aid, not
a substitute for human semantic deduplication. Review new entries against
existing entries by mechanism and failure mode, not just wording. Keep IDs
stable when wording changes; never recycle a retired ID.

## Interpreting status and gates

* `planned`: proposed, not evaluated against the stated gate.
* `partial`: relevant implementation exists, but the full gate is not proven.
  References identify the partial work, not a pass.
* `blocked`: a named missing input or evidence prevents evaluation.

All numeric thresholds are **proposed acceptance targets**, not measurements.
This registry's CI validates records only. It does not run the experiments,
certify a scene, or make a physical proof. The physical timed-instant and
realism states remain **FAIL** in this schema until a reviewed revision can
consume independently verified real capture evidence. Do not substitute CPU
timings, synthetic footage, paper gates, or toy images.

For a physical pass, use the independent evidence chain described in
[docs/kernel-physical-proof.md](kernel-physical-proof.md): full uncropped
scene with clock and log visible; synchronized trigger/exposure timestamps;
20 or more fresh runs per cold/warm build, edit and camera cohort; first and
settled visible p95/p99 within 1,000 ms including uncertainty; all quality,
separability, realism and paired frontier gates. Any failed or missing gate
fails the proof. A registry status is not an attestation.

## Adding an entry

Choose a three-letter domain and a new permanent ID, articulate the specific
failure mode and mechanism, and provide at least two concrete evidence
artifacts. Use a numeric gate with an explicit scope and units. Record
implementation references only for real partial work; do not mark a proposal
as a result. Update domain definitions and the validator through a reviewed
schema change. This registry covers the compiler/kernel lane; it does not
replace Duet's rendering/physics or Grok's architecture work.
