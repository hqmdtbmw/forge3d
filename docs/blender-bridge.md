# iBOGin Labs: typed Blender bridge and reference verification

This is an independent implementation of a typed Blender control path. It does
not copy a third-party Blender MCP server. The user-installed Blender executable
runs a fixed worker; the client cannot submit Python, shell commands or output
paths. Blender is an external application, not bundled with FORGE.

## What runs

1. Compile a canonical FORGE scene and lower its supported nodes to ordered
   `solid.define`, `material.define`, `instance.place` and `group.define` actions.
   Each action has an executable applicability contract in
   `forge.blender_contracts`: preconditions, effects, protected identity,
   dependencies, provenance, failure and acceptance.
2. Validate the action plan against the canonical source hash. Convert legacy
   Y-up coordinates to Blender Z-up. Build meshes and Boolean modifiers in
   Blender, retaining semantic IDs and hidden construction operands in the
   editable `.blend`. Instances and materials remain separately identified.
3. Inspect evaluated geometry with analytic CRR ray probes. Export GLB and
   independently parse its positions, indices, material IDs and transforms;
   intersect its actual triangles against the same analytic rays. Verify camera
   field of view. Strip volatile PNG metadata and hash the resulting artifacts.
4. Compare an aligned reference PNG at full resolution using linear RMSE,
   display-luma SSIM, mean CIEDE2000 and optional alpha IoU. Reject mismatched
   dimensions, unsupported colour profiles and unavailable required masks.
   Thresholds are all-or-nothing. A bounded loop evaluates supplied independent
   kernel patch proposals against the same pinned image, selecting a passing
   candidate before a nonpassing candidate. No model is called by the loop.

The GLB contains evaluated, tessellated meshes; it cannot preserve Blender
Boolean history. The plan and `.blend` retain that construction. The receipt
records this loss. Sampled rays do not establish watertightness, all-view
fidelity, identity, materials under relighting or physical realism.

## Run locally

Install Python dependencies with `python -m pip install -e ".[dev,blender]"`
and install Blender separately. The tested local version is Blender 4.3.2.
The worker needs Blender with Cycles and the glTF exporter.

```sh
python -m forge.blender_adapter examples/semantic-scene.json \
  --out /data/new-run --blender blender --width 128 --height 96 --samples 8
python -m forge.reference_verifier /data/new-run/render.png /data/reference.png
python -m forge.blender_mcp --workspace /data/forge-runs --blender blender
```

The output directory must not exist. The CLI exits 2 if a structural gate
fails; artifacts are then diagnostic, not accepted. `receipt.json` contains
source/plan/worker hashes, actual wall times, FOV, analytic and GLB probe
results, artifact hashes and explicit losses. The MCP stdio server advertises
capabilities, build, canonical edit and reference verification tools. It only
writes to server-chosen directories. The `forge_blender_edit` tool returns a
new canonical scene and a kernel receipt; import that receipt into the
persistent dissection journal rather than treating the Blender file as a
second authoritative scene.

Example edit envelope:

```json
{"protocol":"forge.blender-edit/1","source_hash":"SOURCE_HASH",
 "actions":[{"op":"solid.set","id":"ball","params":{"radius":0.02}}]}
```

The reference loop accepts at most eight independent `{source_hash, patches}`
proposals, all based on the original graph. It does not infer missing geometry,
generate repairs itself or make a reference image into a factual history.
References must be aligned, sRGB PNGs. Image metrics can be gamed and do not
certify identity, anatomy, animation or unseen surfaces. A required alpha
gate fails for an opaque reference rather than inventing a mask.

## Video mission and architecture handoff

The named video functions are tracked as an ongoing compiler workstream:
Blender typed control and OpenCV-like deterministic comparison are implemented
here. See [image-seed.md](image-seed.md) for the subsequent visual-hull seed
and CRR v2 mesh work. Separable garment and rig nodes are next. Trellis-class reconstruction, GarmentCode-style pattern construction,
UniRig-class rigging and animated identity verification are **not** implemented
by this bridge. The remaining seven video repositories were not identified in
the supplied caption; do not invent their identities.

The reusable contracts implement the issue #1 principle that applicability,
preconditions, effects, protected state, dependencies, provenance, failure and
acceptance must be explicit. The individual GRK-197–224 source definitions were
not available in the accessible repository or research dispatch, so no exact
ID-by-ID compliance is claimed. Reconcile the source when available; the
canonical graph remains the authority.

Sources: [Blender Python API](https://docs.blender.org/api/main/info_overview.html),
[Blender 4.3 command line](https://docs.blender.org/manual/en/4.3/advanced/command_line/arguments.html),
[glTF export](https://docs.blender.org/manual/en/4.3/addons/import_export/scene_gltf2.html),
[Blender MCP upstream](https://github.com/ahujasid/mcp-for-blender),
[TRELLIS](https://github.com/microsoft/TRELLIS),
[GarmentCode](https://github.com/maria-korosteleva/GarmentCode),
[UniRig](https://github.com/VAST-AI-Research/UniRig),
[TRELLIS.2](https://github.com/microsoft/TRELLIS.2),
[OpenCV licence](https://opencv.org/license/).
Upstream code, model weights, datasets and submodules may have different
licences. Review each exact version before redistribution.

## Evidence

The [diagnostic report](../benchmarks/results/blender-bridge/diagnostic.json)
runs a real local Blender process on the repository's analytic CSG regression
fixture. It verifies 54 sampled intersections in Blender and independently in
the exported GLB, then rejects a perturbed scene and accepts the supplied
corrective patch against the fixture render. This is a deterministic regression
test, **not** an independent real-world reference, production character,
frontier comparison, physical timing or realism proof. No synthetic footage
is presented. Physical timed-instant and realism remain **FAIL**.

```sh
python -m forge.measure_blender_bridge --scene examples/semantic-scene.json \
  --out /data/new-diagnostic.json
```
