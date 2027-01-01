# Attested benchmark runs

A policy pass alone is not release evidence. The unsigned
`python -m forge.benchmark_law` command is diagnostic and always exits
nonzero. The release gate verifies an Ed25519 signature, a coordinator-pinned
policy and public-key fingerprint, a fresh challenge, content-addressed process
receipts, and the benchmark-law rules. A successful verdict is scoped to the
signed record and policy, not a claim that the entire engine is perfect.

## Capture and sign

Run the candidate in a sandbox controlled by a separate evaluator. Issue a
unique, unpredictable challenge for each evaluation; consume it once at the
coordinator. The candidate must not have the signing key, policy authority,
receipt store write access, or access to held-out references.

```sh
python -m forge.capture_run --cwd /isolated/run --artifact result.glb \
  --run-id small-001 --challenge "$CHALLENGE" --receipts /collector/receipts \
  --timeout-seconds 86400 -- <candidate-command> <arguments>

# The collector separately measures stage timestamps, physical device,
# frame presentation, quality, replacements, model calls, tokens and energy.
# It assembles the record and a JSON map from every run ID to receipt SHA-256.
python -m forge.release_gate sign --policy policy.json --record record.json \
  --capture-index capture-index.json --captures-dir /collector/receipts \
  --challenge "$CHALLENGE" --private-key /collector/key.pem --out signed.json

python -m forge.release_gate verify --policy policy.json --record record.json \
  --attestation signed.json --captures-dir /collector/receipts \
  --challenge "$CHALLENGE" --public-key collector-public.pem --artifact result.glb \
  --trusted-key-sha256 "$PINNED_RAW_PUBLIC_KEY_SHA256" \
  --policy-sha256 "$PINNED_POLICY_SHA256"
```

The public-key pin is SHA-256 of the raw 32-byte Ed25519 public key, not
the PEM file. Obtain it and the policy pin independently from the coordinator.
Private keys are never checked into the repository. The sign command signs
failures as well as passes; the verify command returns 0 only for an attested
policy pass, 1 for a failed policy and 2 for invalid evidence.

The capture runner executes an argv without a shell, records monotonic
end-to-end wall time, process exit status, a command digest, and the fresh
artifact's size and SHA-256. It rejects stale output and missing artifacts.
Its OS metadata does not prove device identity. Receipts must match every
run's artifact and challenge. The verifier hashes the actual selected
release artifact before passing; recorded stage durations cannot exceed the
captured wall time. The capture does not measure model billing, quality,
energy, stage timestamps or presentation; the trusted collector must measure
those independently. Process timeouts kill the direct child, not necessarily
all descendants. Use OS-level sandboxing and resource controls for production.

## Smoke evidence

`benchmarks/results/capture-smoke/` contains actual local Linux process
receipts and the successful sphere-drop report. The sphere-drop command took
316.8 ms end to end; the report includes both a passing event-driven solver
and a failing naive solver. Process success is not a physics pass. The
`perfect-local-smoke` process returned 1 on the noisy scene after its
2-second budget, and its receipt is marked failed. Neither run is a frontier
AI, a physical budget-device test, a one-hour export or a signed release.

Reproduce with a fresh output directory and challenge:

```sh
mkdir -p /tmp/forge-capture-run /tmp/forge-capture-receipts
python -m forge.capture_run --cwd /tmp/forge-capture-run \
  --artifact drop-report.json --run-id drop-local-smoke \
  --challenge local-smoke-20270101-001 --receipts /tmp/forge-capture-receipts \
  -- python -m forge.bench run --scene sphere-drop --json drop-report.json
```

A digest binds bytes, not truth. Signed evidence is only as trustworthy as the
collector and its isolation, source/target access, model billing integration,
hardware attestation, and measurement methods. The next gate is an independent
physical-device and frontier-model collector, not a self-signed candidate.
