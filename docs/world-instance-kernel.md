# iBOGin Labs: editable world instances in the canonical kernel

The imported `forge.world-graph/1` package is an immutable source baseline.
`forge.world_instances` selects tree, grass, fern, young-tree, broadleaf or
rock rows by a metric XY region and assigns addresses bound to that layer's
**original** NPY object hash and row. Addresses survive scale edits. They are
not universal IDs across independently re-imported or reordered datasets.

```python
from forge.world_kernel_bridge import import_world, export_world
from forge.world_instances import select_region, scale_instances
from forge.kernel_transactions import replay

graph = import_world("/data/real-valley-baseline")
ids = select_region(graph, "/data/real-valley-baseline", "world/trees", (0, 0), 200)
change, explanation = scale_instances(
    graph, "/data/real-valley-baseline", "/data/immutable-cas", "world/trees",
    ids, 1.125, expected_source_hash=graph.source_hash)
assert replay(graph, [change.receipt]).source_hash == change.graph.source_hash
export_world(change.graph, "/data/real-valley-baseline", "/data/new-export",
             object_store="/data/immutable-cas")
```

Only the kernel graph is editable. The sidecar contains immutable NPY blobs,
not a second scene or head; the kernel transaction binds the new descriptor.
Keep the baseline, CAS objects and receipt chain together for replay. A stale
head, different source/layer, duplicate address, changed row topology,
non-finite scale, invalid object hash or missing CAS object is rejected. An
interrupted commit can leave an unreferenced immutable blob, not a new head.

V1 changes **scale only**. Reordering, insertion, deletion, arbitrary
transforms and per-instance materials require a versioned identity migration;
they are not silently inferred. A scale change rewrites one layer's NPY
array, so large-population copy cost is not yet bounded by the number of
edited rows. A future chunked/structured object encoding must preserve
addresses and clean-rebuild parity.

## Source-to-kernel check

With #25's world compiler and #40's bridge integrated, compile the four
hash-pinned USGS inputs from `worlds/realvalley/asset-manifest.json` using
`forge.world.compile_world`, then run:

```sh
# Full pinned asset closure (or independently fetch and hash-check the four
# usgs/ inputs before using compile_world(..., verify=False)).
python -m forge.world_assets --root /data/assets
python -m forge.world --assets /data/assets --out /data/real-world
python -m forge.measure_world_instances --source-world /data/real-world \
  --source-assets /data/assets --center -643.0695515874481 -68.55056133673416 --radius 200 \
  --factor 1.125 --out /data/new-check.json
```

With `--source-assets`, the check verifies all four geospatial source hashes
and regenerates the world before comparing. It independently rebuilds from the
original world using #25's
`pack_world(tree_edit=...)`, compares the complete exported graph and verifies
kernel receipt replay and unchanged dependencies. The pinned Real Valley run
is in `benchmarks/results/instance-kernel/real-valley.json`. The four USGS
inputs are real source data; vegetation locations/species are inferred, not
surveyed identities. The full dataset and rendered imagery are not included.

This is a **compiler integrity check**, not physical display capture, realism,
timed-instant, device, or frontier-model proof. Those gates remain unpassed.
