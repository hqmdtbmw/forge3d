# Synthetic evidence-envelope example

These files illustrate the proposed contract. They are NOT benchmark results or independently trusted attestations. The tiny artifact and source deliberately contain the three ASCII bytes `abc` with no trailing newline. The profile and suite are synthetic; the manifest's digest fields refer to the exact bytes in this directory. The example metric file is a fabricated fixture, not a measurement from a production evaluator.

The intended structural check uses `schemas/claim-evidence-v0.schema.json`. A future independent verifier must also recompute byte length, verify all hashes, use the pinned suite, and check evaluator trust. In this fixture the mathematical byte-size rule is 3 <= 3. This does not make the fixture evidence of real device performance.

`cases.json` contains JSON Patch-style mutations of `manifest.json` and expected outcomes for the future verifier. Each case starts from a fresh copy of the original manifest. A valid shape alone is not an accepted production claim. The expected outcomes assume a test harness that explicitly trusts its synthetic fixture evaluator; production must not trust these files as attestations.
