# iBOGin Labs: operation-scoped engine verification

The dissection journal pins executable source hashes and runtime versions.
Nested calls in one journal operation previously re-read and rehashed the
same pinned engine repeatedly. A private, context-local scope now verifies
each engine hash once during that operation. A separate edit, checkout,
history verification or incremental verification always starts fresh.
There is no persistent cache of trusted engine results.

This assumes the executing runtime does not change during one synchronous
operation. It does not trust arbitrary archived code or execute it. Archived
source corruption or a changed runtime is rejected on the next independent
operation. Full history verification shares the check only for identical engine
hashes within that history operation.

The [measurement](../benchmarks/results/mesh-pages/nasa-outline-scoped.json)
repeats the [paged mesh study](persistent-mesh-pages.md) on the same pinned
photo-derived source. It reports engine-manifest rebuilds, journal metadata
reads and CAS verification separately. It is a CPU diagnostic, not physical
display or visual evidence. Run:

```sh
python -m forge.measure_mesh_pages --source /data/astronaut.png --out /data/scoped.json
python -m pytest -q tests/test_engine_scope.py tests/test_mesh_pages.py tests/test_incremental_closure.py
```
