# Claim-evidence verifier v0

This implements the proposed envelope in
[claim-evidence-v0](specs/claim-evidence-v0.md) and addresses issue #12.
It recomputes a small set of metrics. It does not infer realism, device speed,
legal rights or identity from a candidate's assertion.

## Run

```sh
python -m forge.evidence verify examples/evidence-contract/manifest.json \
  --suite examples/evidence-contract/suite.json \
  --profile examples/evidence-contract/profile.json \
  --source examples/evidence-contract/source.txt \
  --artifact examples/evidence-contract/artifact.txt \
  --evidence-root examples/evidence-contract \
  --suite-sha256 44652855084ff2baab22b65e64ebbdc8f4df6d13221b0ee7efa7040b7cd6e92a \
  --profile-sha256 ff6483c72ad0cca9c07717000cd8b2674434b2f186a43c397a8f84749f72206a \
  --engine-revision synthetic-example-only
python -m examples.verify_analytic --out /tmp/forge-analytic-demo
python -m pytest -q tests/test_evidence.py
```

The first command uses the explicitly synthetic #11 fixture. For a production
run, obtain suite and profile pins and the engine revision from a trusted
coordinator, not from the candidate's manifest. The analytic demo writes
separate source, reference, artifact, suite, profile and verification files
for a furnace, event-driven contact and deliberately failing Euler contact.
Use a new or empty output directory.

Exit codes: 0 = all required claims pass; 1 = required gate failed or is
blocked; 2 = malformed, inconsistent, tampered or unsupported protocol input.
An optional claim can fail without changing the required-gate verdict; it
remains visible in the report. Missing required claims and attempted waivers
are blocked. An unrecognized evaluator or metric is blocked, never passed.

## Trust boundary

The caller supplies the trusted suite/profile digests and expected engine
revision. The verifier hashes the actual source and artifact, checks the
manifest's identities, validates evidence file hashes, and recomputes the
supported metric from the files. The candidate's status, metric, evidence
origin and legacy Reality Score cannot certify themselves. A false status or
measurement is rejected even if the declared artifact hash is correct.

The evaluator must run separately from the candidate, with read-only pinned
suite, references, source and outputs. File hashes establish integrity, not
authorship. This v0 does not sign reports or verify evaluator attestations,
physical device identity, hardware counters, or process timings. A report can
be forged after export; rerun in the trusted environment or add signed
attestation before using it as release evidence. An engine revision string is
checked against the caller's expected value; the build system must independently
bind that revision to the source and artifact.

Evidence paths are relative, regular files under the selected root. POSIX
uses no-follow directory descriptors; other platforms reject symlinks and
check the opened file. Use an isolated read-only root for hostile concurrent
writers, especially on platforms without no-follow directory descriptors.
External references are resolved relative to the pinned suite's directory.
Only bounded numeric NPY v1/v2 arrays are loaded, never pickle or NPZ.

## Suite rules

A suite has `id`, `required` claim IDs, `evaluator_revision`, and either
one `rule` for a single required claim or a `rules` map keyed by claim ID.
Each rule has `metric`, `unit`, `operator` (<=, >=, ==), `threshold`, and
optionally a pinned `reference: {path, sha256}` or `allow_na` for an
optional claim. A required claim cannot be waived. Use explicit metric units.

| Revision | Recomputed metrics |
|---|---|
| `forge.artifact-metrics/1` | `artifact.bytes`, `source.bytes`, `artifact.sha256` |
| `forge.array-metrics/1` | `image.ssim`, `image.delta_e2000`, `physics.trajectory_rmse_m`, `physics.rest_error_m` |
| `synthetic-byte-counter/1` | Byte metrics for #11 fixture IDs only |

Ordered thresholds are exact comparisons. Float equality and reported
measurement comparison use relative tolerance 1e-9 and absolute tolerance
1e-12; integer counts compare exactly. A trajectory must have matching body
counts and cover the reference timeline; final-position comparison also
requires matching final timestamps. Array metrics use the existing FORGE
metric implementations against the pinned reference. This is not an
independent implementation of those mathematical metrics.

The existing `adapt_reality_report` exposes legacy scores as unverified
observations only. It never converts a self-reported score or time into a pass.
Next extensions: independent cross-implementation checks, signed evaluator
attestations, timed process isolation, multi-file package manifests, and
physical-device evidence.
