# iBOGin Labs: semantic mesh spatial queries

The BVH is a **derived** compiler index, not a second editable scene. It binds
the exact paged-mesh descriptor and an implementation/runtime fingerprint.
The canonical graph and dissection journal retain authority over geometry.
An index from another mesh revision or implementation is rejected.

```python
from forge import mesh_spatial as spatial
from forge.mesh_spatial_verify import compare

index = spatial.build(descriptor, blobs, leaf_size=32)
spatial.verify_index(index, descriptor, blobs)  # full rebuild and audit
tree = spatial.Index.for_node(index, graph, "shape", blobs)
hit = tree.ray([0, 1, 3], [0, 0, -1])  # face ID, index, metres, barycentrics
updated = spatial.refit(index, descriptor, edited_descriptor, blobs)
spatial.verify_refit(index, descriptor, edited_descriptor, updated, blobs)
spatial.audit_index(updated, edited_descriptor, blobs)  # full bounds/coverage audit
```

Initial construction sorts face centroids into a deterministic binary tree.
A persistent face-to-leaf path map locates affected leaves after a verified
vertex edit. Refit copies only changed leaf bounds and ancestor paths; it does
not change leaf membership or mesh identity. Refit requires a previously
verified index and a valid mesh transition. Full audit verifies all faces,
exact bounds and paths. `verify_index` additionally checks the initial
deterministic split; use `audit_index` on a refitted tree.

`mesh_spatial_verify.compare` checks actual ray hits, face IDs, distance and
barycentrics against a separate vectorized plane/barycentric brute-force
implementation. The [pinned study](../benchmarks/results/mesh-pages/nasa-spatial.json)
uses the [NASA photo-derived seed](image-seed.md), before and after a vertex
edit.

`mesh_spatial_wire.pick_wire(journal, revision, node, index, origin,
direction)` converts a mesh-local ray hit into a pinned face-vertex wire.
Pass its wire hash to `journal.apply_paged_mesh` to persist an edit. A stale
wire cannot mutate the new head. Transform world/camera rays into mesh-local
space explicitly; this helper does not infer camera transforms.

Run:

```sh
python -m forge.measure_mesh_spatial --source /data/astronaut.png --out /data/spatial.json
python -m pytest -q tests/test_mesh_spatial.py
```

This is a CPU query and refit contract, not a renderer, collision solver,
physical device test, or visual realism proof. The seed has inferred depth;
the index is not proof of identity or billion-scale support. Physical
timed-instant and realism remain **FAIL**. Preserve or rebuild derived indexes
from the canonical mesh; a third-party index must be audited before use.
