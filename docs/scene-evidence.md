# Stable scene evidence and repair handoff

`forge.scene_evidence.bind_scene(graph, root=None, native_only=False)` returns
a scene binding with hit-index → instance ID and material-index → material ID.
It fingerprints the scene snapshot. Mutated bindings cannot be used to map
old defects or reconcile repairs.

`map_defects(binding, defects, related_indices=...)` translates the engine's
structured target by its kind: `impossible_material` targets a material,
whereas interpenetration, floating, unstable and camera-inside target objects.
Global checks remain global. Unknown kinds and out-of-range indices fail.
The current engine's human-readable interpenetration/hidden-object messages
do not carry structured related IDs; these are never parsed or guessed.
Supply the engine's structured related indices by defect ordinal, or the
record is marked `relations_complete=False`. Ground/contact relationships
not represented in v1 remain incomplete.

`reconcile_engine_repair(graph, binding, repaired_scene,
expected_source_hash=...)` translates sphere, plane and box changes into
copy-on-write graph patches, verifies the clean rebuild, and rejects stale
bindings. Added ground round-trips as an actual unbounded plane. Camera and environment
settings round-trip too; box insertion/removal, mesh and unsupported analytic changes fail explicitly.
The adapter verifies rebuilt native geometry, effective material and settings against
the engine output. Engine repairs must preserve order within each primitive type;
structural or identity changes require explicit graph patches.
See semantic-planes.md for structural restrictions.

This adapter does not implement the engine's physics or defect detection.
Native-only consumers must reject analytic-mode scenes until the engine
implements exact support. Tests exercise actual engine detectors when present,
as well as invalid targets, stale/mutated scenes and clean reconstruction.
