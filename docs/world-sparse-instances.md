# iBOGin Labs: sparse instance-scale storage

The canonical world graph may point an instance layer at an
`instance-scale-overlay/1` object. The object is canonical JSON addressed by
SHA-256, not an NPY file. It binds the original immutable NPY descriptor and
a sorted list of row indices and exact dtype bytes for changed scales. Other
columns and row order are inherited from the original. This is an encoding of
the same scene, not another editable world.

```python
from forge.world_kernel_bridge import import_world, export_world
from forge.world_instances import select_region, scale_instances
from forge.kernel_transactions import replay

graph = import_world("/data/baseline")
ids = select_region(graph, "/data/baseline", "world/trees", (0, 0), 200)
edit, details = scale_instances(graph, "/data/baseline", "/data/cas",
    "world/trees", ids, 1.125, expected_source_hash=graph.source_hash, sparse=True)
assert replay(graph, [edit.receipt]).source_hash == edit.graph.source_hash
export_world(edit.graph, "/data/baseline", "/data/export", object_store="/data/cas")
```

Subsequent scale edits recognize the overlay and reuse the same baseline-bound
addresses. Undoing all scale changes returns to the original descriptor. The
legacy export materializes the full NPY and validates its bytes; consumers that
do not understand this storage must explicitly lower it or reject it. The
feature inventory reports `storage.instance_scale_overlay`.
`forge.world_overlay.read_instance_rows` reads requested rows with their
overrides for a compatible backend without materializing the full array.

The manifest stores only scale changes, not topology, position, rotation or
material edits. Those need a separately versioned representation. An already
edited flat layer requires explicit migration rather than silently changing
identity. Dense edits can make a sparse manifest large; the format has a
1,000,000-change / 64 MiB budget and rejects overflow. Full source validation
still scans source objects, and export materializes the complete array. No
latency or total-world compression claim follows from the edit byte counts.

For the pinned Real Valley check, first follow #49's source setup, then:

```sh
python -m forge.measure_world_overlay --source-world /data/real-world \
  --source-assets /data/assets --center -643.0695515874481 -68.55056133673416 \
  --radius 200 --factor 1.125 --out /data/new-overlay-check.json
```

The check verifies the four original USGS inputs and regenerates the source.
It compares sparse and flat exports; the region also matches a full source
rebuild. The report counts **new edit-object bytes only**, excluding the
baseline, kernel receipts, filesystem overhead and all other assets. No
physical display, realism, frontier-AI, or device proof is implied.
