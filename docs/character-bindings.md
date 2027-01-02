# iBOGin Labs: separable character bindings

The world DAG remains authoritative. A character owns separately addressable
body, garment, hair and accessory instances; a `skin` binds one instance to a
rig. A garment may additionally own a `pattern` bound to its open `surface`.
The geometry, material, skin weights, joint frames, motion and pattern are
different nodes. Removing a garment does not alter the body. Time-sampled
geometry is a disposable projection, never a replacement for the source.

## Contracts

* `rig_fit.rig_node(id, landmarks)` derives deterministic parent-local joint
  frames from supplied, parent-first world-space landmark positions and optional
  child aims. The fit records the landmarks and their hash; compilation rejects
  stale evidence. It does not detect anatomy or infer landmarks.
* `skin_kernel.auto_bind(graph, instance_id, rig_id, skin_id)` seeds up to four
  normalized influences per stable vertex ID by distance to supplied bone
  segments. `authored` weights can replace the seed. Linear blend skinning
  evaluates the pose against inverse bind transforms. Parts must share the
  character coordinate frame. Missing weights, joints or moving unbound parts
  fail closed.
* A `surface` is an oriented manifold triangle mesh with boundaries, not a
  closed CSG volume. It supports identified vertex moves and the Blender bridge.
  A `pattern` has 2D panel points, triangles, vertex correspondence and paired
  seam edges with declared ease/tolerance in metres. The kernel checks exact
  surface topology coverage and seam endpoints/lengths. This is correspondence
  validation, **not** sewing, drape simulation or fit certification.
* `motion_gate` reports sampled edge strain, triangle-area ratios and maximum
  per-step displacement. It is not continuous collision, self-contact, anatomy,
  foot locking, cloth or skin-volume validation. More samples do not prove
  continuous correctness.
* `evaluate_world` projects bound parts at the canonical world time. The
  projection has distinct geometry per part. Transactions and the dissection
  journal preserve the source and independently replay edits.

## Run

```sh
python -m pip install -e ".[dev,blender]"
python -m pytest -q tests/test_character_bindings.py tests/test_canonical_world.py
python -m forge.measure_character_bindings --source /data/astronaut.png --out /data/skin-study.json
```

The study uses the pinned public-domain NASA photo described in
[image-seed](image-seed.md), with a manually drawn 32×32 silhouette and an
inferred depth prior. It measures structural binding and a replayed motion edit
on that seed, not an anatomically correct human. The independent panel fixture
tests correspondence only. The Blender bridge exports the evaluated surface;
this is **not yet** a rigged GLB with editable skin/animation. Preserve the
canonical graph and journal for editability.

Physical timed-instant and realism remain **FAIL**. Identity, fit, frontier-AI
comparison and hardware energy remain unverified. Next: independently verify
rigged GLB skin/animation export against kernel deformation, then integrate
real garment fitting and contact evidence. No synthetic fixture is a visual
proof.
