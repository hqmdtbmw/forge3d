# iBOGin Labs: sparse semantic closure verification

The canonical dissection journal already stores semantic ID → spec in a
content-addressed radix tree. Paged mesh, height and instance edits have
independently replayable bounded wire operations and an incremental asset
index. The older step verifier nevertheless checks out and recompiles the
entire scene on both sides. `forge.sparse_closure.verify_sparse_step` checks
the same supported edits using the selected spec, its revision-bound wire,
changed array/Merkle paths and the trusted parent roots. It computes the
expected semantic and asset-index roots in a **read-only in-memory overlay**;
the published child must match exactly. No child can introduce an unrelated
node, change scene context or substitute a different edit.

An external caller must independently audit and retain the checkpoint hash
and trust the parent revision. For the first child the checkpoint binds the
parent catalog; later children bind the original checkpoint and a previously
trusted parent. A hash obtained from an untrusted candidate alone is not a
trust anchor. Changed blobs are read and checked. Untouched physical files
are not rehashed. The flat legacy `source_hash` is linked to the transaction
but **not independently recomputed**; the semantic radix root is the exact
checked identity. Run `verify_history` for full graph, engine, physical asset
and historical auditing. This verifier does not publish revisions or make the
existing journal commit path sublinear. It supports one typed persistent
operation per revision, not arbitrary topology or dependency changes.

```sh
python -m pytest -q tests/test_sparse_closure.py tests/test_incremental_closure.py tests/test_mesh_pages.py
python -m forge.measure_sparse_closure --source /data/astronaut.png --out /data/sparse.json
```

The study counts actual object reads, bytes and full-scene checkouts. It uses
a pinned photo-derived inferred mesh plus explicitly synthetic disconnected
material nodes to stress the semantic index. It does not measure billion-node
execution, production realism, physical timing or frontier-AI equivalence.

The [measured study](../benchmarks/results/sparse-closure/nasa-index.json)
uses a 7,366-vertex photo-derived mesh and 0/128/1,024/4,096 synthetic
disconnected material nodes. At 4,099 scene nodes, the full step performed
two checkouts (8,198 nodes), 8,881 journal reads and 2,243,402 journal bytes
including repeats; the sparse verifier performed no checkout, 160 journal
reads and 543,537 bytes. See the report for exact counters, CAS bytes,
and wall time. Both checked the same changed closure; the sparse path does
not recompute the legacy flat scene hash or physically audit untouched
objects. This is a verification study, not a fast commit or visual proof.
