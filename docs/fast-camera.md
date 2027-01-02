# iBOGin Labs: checked camera transactions

`CameraCheckpoint` performs a full clean compile and verifies the base graph
and node hashes once. It records a canonical JSON SHA-256 prefix and immutable
suffix and the camera's transitive dependent IDs. A cut can change only the
parameters of the same camera representation; it cannot change topology,
geometry, or camera type. The new camera is validated, affected node hashes
are rebuilt, and the original v1 canonical source hash is reproduced exactly.
The suffix is still hashed on every cut. This is not a constant-time Merkle
root or a substitute for auditing an untrusted checkpoint.

`audit(base, result)` independently replays the ordinary full kernel
transaction and compares every node hash. A checkpoint is an in-memory
optimization bound to its verified base, not a portable signed attestation.
The caller must pass the expected base hash. New base revisions require a new
checkpoint. The full compile and full audit remain available.

The capture host's reuse/view path uses the checkpoint; fresh/view still uses
the ordinary full cut. `--prepare-camera` explicitly builds the checkpoint before
triggers and logs its preparation wall time. Without it the first reuse/view
builds it inside the timed operation. The cut receipt and work counts are
logged; optical timing remains unverified.

Reproduce the paired real-asset study:

    python -m forge.measure_fast_camera --source-root /path/to/SciFiHelmet/glTF --out /new/report.json

The study compares at least 20 full versus checkpoint cuts and checks every
node hash and the source hash for every pair. This is compiler-only evidence,
not a physical visible-frame, render, realism or largest-model pass.

The pinned 70,074-vertex CC0 helmet study had 11 semantic nodes and a
5,646,423-byte canonical source. Across 20 paired cuts, full compilation
median/p95/p99 was 4031/4852/6494 ms; checkpoint cuts were
0.438/1.275/1.875 ms. The full checkpoint preparation took 3286 ms.
All 20 source and node hashes matched full compilation, with a separate
clean-replay audit. In this ID ordering, each cut hashed 1,430 source bytes
plus 623 node-hash bytes, rebuilt two nodes, and reused nine. Other ID
orderings can require hashing a much larger suffix. These are **compiler
only** host timings; world projection, rendering and physical display are
not included, and the complete timed-instant gate remains FAIL.
