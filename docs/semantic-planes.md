# iBOGin Labs: unbounded plane and ground-repair round trip

A `plane` node represents a two-sided infinite surface, with `point` and a
finite nonzero `normal`. It can be instanced and material-bound like other
geometry. It is **not** a solid or a CSG operand. CRR v1 export rejects it
rather than replacing it with a large box. Its finite AABB is absent; camera
fitting uses bounded subjects, and the graph renderer intersects the actual
plane separately. A plane-only scene requires an explicit camera.

Native lowering emits real engine `Plane` objects. If reordering a plane and
a finite object could change a coincident hit ID, the adapter conservatively
uses exact analytic mode or rejects `native_only=True`. Infinite geometry is
not silently dropped.

The engine can now add its real ground plane and settle spheres. Call
`forge.scene_evidence.reconcile_engine_repair` on the bound original and
repaired Scene. The bridge emits plane, material and instance nodes plus
sphere changes as one atomic patch, then checks a clean rebuild. It supports
one output group for adding ground. Plane removal, camera/environment changes,
boxes/meshes and unsupported analytic repairs still fail explicitly.
`reconcile_sphere_repair` remains an alias for existing callers.

```sh
python -m pytest -q tests/test_semantic_planes.py tests/test_scene_evidence.py
# Requires the engine lane's forge.perfect.repair and defects:
python -m forge.measure_repair_seam --runs 100 --json ground-repair.json
```

The committed report is an integrated local measurement of actual
`add_ground`, `settle`, semantic reconciliation and clean verification on
the two-ball example. It is not display latency, a physical-device benchmark,
a frontier-AI comparison, or proof of general scene physics.
