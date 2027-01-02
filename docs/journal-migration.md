# iBOGin Labs: explicit cross-engine journal migration

A FORGE journal pins the engine source and runtime that created it. Opening a
revision with a different engine is rejected. Do not bypass that check: a
matching scene hash alone does not prove the same execution semantics.

To create a **new snapshot** under the current compiler:

```sh
python -m forge.journal_migrate migrate \
  --source /data/old-journal --revision <64-hex-revision> \
  --destination /data/new-journal
python -m forge.journal_migrate verify \
  --source /data/old-journal --destination /data/new-journal
```

The migration reads and hashes the selected revision, archived engine source
and asset closure without executing archived code. It recompiles the scene
with the current engine, requires the same canonical scene hash, copies
verified blobs and writes a hash-bound `migration.json` receipt. It refuses
an existing destination or a destination inside the source. Source files are
not modified. Save the receipt hash and original revision separately if an
external authenticity anchor is required.

The new journal starts at a new root. **Historical execution is not replayed
or certified.** Keep the original journal, engine/runtime and its receipts
for historical verification. If the current schema cannot validate the source,
the operation fails without publishing a destination. This is not a guarantee
of visual or physical equivalence between engine versions.

The [pinned study](../benchmarks/results/gltf-seed/scifi-journal-migration.json)
uses the real CC0 SciFi Helmet asset closure and a **simulated incompatible
runtime marker**, not a historical engine run. Reproduce:

```sh
python -m forge.measure_journal_migration \
  --source-root gltf-samples/Models/SciFiHelmet/glTF --out migration-study.json
```
