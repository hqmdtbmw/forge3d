# Rigid primitive repair seam

The compiler reconciles native engine sphere, plane and axis-aligned box edits
into semantic graph patches, retaining the instance IDs. Shared geometry and
materials are copy-on-write. Moving an object does not silently refit the
camera: if the source had an implicit camera, the adapter pins its actual
pre-existing camera when needed. The resulting scene is re-lowered and checked
against the engine's ordered primitives, effective materials and settings.

The engine must preserve order within each primitive type. Insertion/removal
of boxes and mesh edits need explicit identity-aware structural patches; they
are not inferred from positional indices. This is a compiler contract, not a
new physics solver or a visual-quality certificate.

Run against the integrated engine branch:

```sh
python -m forge.measure_rigid_seam --runs 100 --json box-repair.json
```

The timer includes native settle, semantic reconciliation and verification;
input binding and the additional outer verification are outside the timer.
The report has all samples and hashes. It does not measure screen presentation,
physical devices, rendering quality, model tier equivalence or frontier speed.
