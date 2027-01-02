# iBOGin Labs: persistent mesh dissection

The canonical graph can contain a `paged_mesh` node with one
`params.descriptor` produced by `mesh_pages.create`. Its CAS manifest binds
an immutable source, stable vertex and face identities, adjacency, vertex
pages and a face-page Merkle tree. There is no second editable mesh database:
the descriptor in the graph determines the revision. Closed imports must
have one connected component. An open surface uses `closed=False`.

```python
from forge import mesh_pages
from forge.dissection import DissectionJournal
from forge.closure_delta import audit_checkpoint, verify_step

j = DissectionJournal("journal")
desc = mesh_pages.create(inline_mesh_params, j.blobs, page_size=128)
# Build a graph whose geometry node is:
# {"id":"shape","kind":"paged_mesh","params":{"descriptor":desc},"inputs":[]}
base = j.create(graph)
checkpoint = j.index_closure(base)    # one full audit, once per checkpoint
trusted = audit_checkpoint(j, base, checkpoint["checkpoint"])  # independent audit
wire = j.pin_paged_mesh(base, "shape", [vertex_index])
selection = j.read_paged_mesh(wire)["vertices"][0]
head = j.apply_paged_mesh(base, wire, [
    {"index":selection["index"], "id":selection["id"], "point":new_local_xyz}
])
assert verify_step(j, base, head, trusted_checkpoint=trusted["checkpoint"])["verified"]
assert j.verify_history(head)["verified"]  # full historical audit
```

The wire is a revision-bound selection of vertices and incident faces.
Editing checks stable IDs, bounds, incident triangle area/orientation and,
for a closed connected mesh, the signed-volume summary. Only changed vertex
pages, their Merkle paths and the manifest are written. The closure verifier
replays the edit and verifies changed objects; untouched subtrees are
authenticated by the previously audited root, **not** rehashed. Keep the
`audit_checkpoint` hash in a separate trusted store and pass it to
`verify_step`; without it, the verifier rebuilds the checkpoint's full
metadata index. Never trust a checkpoint hash supplied only by the candidate.
Full
`verify_history` or `audit` is needed to detect corruption in unrelated
physical files. A failed edit never advances the journal head.

## Evidence and limits

The [pinned study](../benchmarks/results/mesh-pages/nasa-outline.json) uses
the [NASA photo silhouette](image-seed.md), not a visual realism proof.
Its full-audit and incremental numbers count instrumented CAS verification
and journal-object reads separately, including repeats. They exclude internal
write/stat I/O, initial migration and checkpoint construction. The operations
are not interchangeable; incremental journal metadata reads can exceed a
full scan's metadata reads. Run:

```sh
python -m forge.measure_mesh_pages --source /data/astronaut.png --out /data/mesh-pages.json
python -m pytest -q tests/test_mesh_pages.py tests/test_incremental_closure.py
```

Current import and full audit are bounded by the inline mesh limits
(100,000 vertices, 200,000 triangles). Page size is at most 256 rows;
valence at most 256. This does **not** establish billion-scale behavior.
Local face orientation and signed volume do not detect all
self-intersections or physical problems. Topology edits, global collision
and streamed source ingestion remain open.

The current renderer, CSG, skinning and Blender bridge do not stream this
representation. Use `mesh_pages.project_graph(graph, blobs)` to explicitly
audit and materialize a disposable inline projection. This is a full
scan, not an instant render or a new canonical source. Physical
timed-instant and realism remain **FAIL**.
