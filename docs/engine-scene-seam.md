# iBOGin Labs: semantic scene → engine and action patches

This is the compiler-side seam requested in issue #24. It builds on #13.
It does not implement physics, rendering, or a physical-display benchmark.

## Scene contract

`forge.graph_render.to_engine_scene(graph, root=None, native_only=False)`
returns `(scene, object_ids)`. A selected root can be a group or instance.
`object_ids[i]` identifies the semantic instance hit at index i. Native
sphere/plane/box arrays follow the engine's actual order: spheres, planes,
boxes, mesh faces. The graph has no mesh faces. If native boxes are not
available, a cylinder or CSG is present, or reordering could change the
winner of an overlapping sphere/box boundary, the exact analytic graph
adapter is used. `native_only=True` instead rejects the request.

The analytic result is a `Scene`-compatible renderer with exact CSG ray hits
and normals, but it does **not** expose CSG as native primitive arrays.
Physics, export, repair, and any code that reads those arrays must check
`geometry_mode` and require native mode or implement analytic support.
Never rebuild an analytic scene by copying its empty primitive lists.

## Atomic edits

`forge.scenegraph_edits.apply_patches(graph, patches,
expected_source_hash=graph.source_hash)` validates a batch and calls
`compile_graph(previous=graph)`. A failed or stale batch leaves the original
unchanged. Operations use `{op, node, path, value}`: add/remove a whole node,
set an existing parameter or input list, or insert/remove an input by index.
Remove has no value. A batch must leave a valid DAG. Shared geometry and
materials are not mutated in place.

`forge.graph_actions.apply_graph(graph, text, expected_source_hash=...)`
uses the engine lane's `forge.act.apply` and returns a `PatchResult` plus the
message. It records all sphere changes, including movement from the engine's
repair step, using stable IDs and copy-on-write geometry/material nodes.
Structural and environment actions are explicitly rejected by this bridge;
use typed graph patches for structure. The graph schema does not yet encode
all structural scene changes. Camera and environment settings are supported
by $scene patches; see scene-settings.md and semantic-planes.md for ground repair. No inferred IDs are assigned by
array position after a deletion. The engine owner can expose this bridge
through `forge.act` when #13 and the engine lane merge.

## Reproduce

```sh
python -m pytest -q tests/test_engine_scene_seam.py
python -m forge.measure_scene_seam --runs 100 --json typed.json
# Requires the engine lane's forge.act:
python -m forge.measure_scene_seam --legacy --runs 100 --json legacy.json
```

Reports in `benchmarks/results/scene-seam` were collected in an integrated
local checkout of main `e19e4c13952c8ee79f09aba5e3938d23ad366af8` plus
#13 `6561f139fbb502494e1c079280f524284b795ba0` and this seam. The real
legacy action was tested, not a synthetic substitute. Clean recompilation
was checked outside each timed interval. The legacy timing includes scene
lowering and action execution, not a displayed frame or an export. Both
reports contain all 100 samples; nearest-rank p95/p99, no physical-device,
frontier-model, energy or render-quality certification. Model calls and
tokens are zero for this deterministic path only.

Native compilation policy: explicit, reproducible developer/CI build
(#16's `python -m forge.build_native`), no network or implicit compilation
in release. `FORGE_NATIVE=0` disables the optional native path. Any future
opt-in first-use build must be timed as cold work and must not be silently
counted as warm. Reconcile #16 and the renderer's #23 before claiming a
shared intersection kernel.
