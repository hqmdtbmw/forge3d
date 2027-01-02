# iBOGin Labs: persistent dissection

The canonical graph remains the editable source. A dissection wire is an
immutable, revision-bound projection of a node's parameters, ordered construction
inputs and supported analytic features. It is not a second scene or an image
overlay. Editing a wire commits an actual kernel transaction. The old revision,
wire, source specifications, archived assets and receipt remain addressable.

## What this commit implements

* **History:** content-addressed node specs and a persistent radix index share
  unchanged branches between revisions. The locked head is updated by
  compare-and-swap; a stale writer cannot publish. Historical forks have
  separate heads sharing the same immutable objects. Existing kernel receipts
  can be imported only when their hashes, base and parent chain match.
* **Construction:** inspect any node and its ordered inputs, transitive
  fingerprint, optional reverse dependents, and revision history. A dependent
  fingerprint can change even when its own parameters did not. CSG links
  represent operands, not a falsely clipped result surface.
* **Wire edits:** exact box face/edge/corner plane offsets, optionally
  copy-on-write through a selected instance's CSG operand path; typed parameter
  and input edits for all existing node kinds. Sphere great circles are labelled
  guides, cylinder rims are analytic circles, and planes are unbounded.
  Unsupported operations fail rather than becoming display-only changes.
* **Terrain wires:** pin a bounded window of actual heightfield samples and
  grid edges. Edits keep the original height and other samples unchanged and
  replay the exact change. Flat NPY edits stream the whole grid; explicit
  lossless migration to height-tiles/1 copies only touched tile data plus a
  new manifest on later edits. Samples have one owner, and wire edges can
  cross tile boundaries. Wire windows are limited to 4,096 samples.
* **Physics:** inspect the existing supported solver's deterministic projection
  at a chosen historical revision and time. Editing a physics parameter uses
  the same journal. A time query does not alter the head. Unsupported solvers
  or undeformed animation fail explicitly; this is not physical capture.
* **Assets and engines:** referenced arrays, sparse overlays and source
  manifests are hash-checked and streamed to a sharded blob archive. By default
  every pinned external asset must be present in the supplied roots. Explicit
  incomplete mode records missing files and cannot restore a complete closure.
  Source modules and Python/NumPy/platform versions are pinned and archived.
  Replay refuses a different engine/runtime instead of silently reinterpreting
  history. Archived code is never executed automatically.

## Use

Commands below refer to an actual project scene and supplied asset directories:

```sh
python -m forge.dissection --store /data/dissection init /data/scene.json \
  --asset-root /data/world-package --asset-root /data/source-assets
python -m forge.dissection --store /data/dissection wire NODE_ID
python -m forge.dissection --store /data/dissection apply-wire \
  --expected REVISION_HASH --view WIRE_HASH --action /data/action.json
python -m forge.dissection --store /data/dissection inspect NODE_ID --reverse
python -m forge.dissection --store /data/dissection history
python -m forge.dissection --store /data/dissection verify
python -m forge.dissection --store /data/dissection fork historical --revision REVISION_HASH
python -m forge.dissection --store /data/dissection --branch historical history
python -m forge.dissection --store /data/dissection physics --revision REVISION_HASH --seconds 0.1
python -m forge.dissection --store /data/dissection restore-assets /data/new-assets --revision REVISION_HASH
```

A wire action such as
`{"op":"set_parameter","path":["radius"],"value":0.02}`
targets the node in the pinned wire. For an instance-local CSG box edit:
`{"op":"offset_box_instance","instance":"INSTANCE_ID","operand_path":[0],"feature":"face/x+","delta":[0.02,0,0]}`.
The wire must be pinned to the selected box; the operand path must actually
reach it. Offsets are in the primitive's local coordinates. A definition-level
`offset_box` intentionally affects every instance sharing that definition.
Optionally migrate a flat heightfield before editing it:

~~~sh
python -m forge.dissection --store /data/dissection tile-grid NODE_ID \
  --expected REVISION_HASH --tile-shape 64 64
~~~

Then use `grid-wire NODE_ID --window ROW COL ROWS COL`,
then `apply-grid --expected REVISION --view WIRE_HASH --changes FILE`.
The changes file is a JSON array of objects with integer `row`, integer
`col` and finite numeric `value` in metres. Only samples in the pinned
window may change. The original height layer remains immutable.

Use `import-receipt` to adopt an existing kernel transaction with its
original source reference. Supply `--asset-root` when a new operation
introduces content not already archived.

## Evidence and boundaries

`forge.measure_dissection` exercises a real-source package, imports a
sparse tree edit, changes a camera and a height sample through pinned wires,
and verifies the four-revision history. The report at
[benchmarks/results/dissection/real-valley.json](../benchmarks/results/dissection/real-valley.json)
uses four hash-verified USGS/NAIP/NHD inputs. **55 of 59 external assets were
not available**; the run explicitly records an incomplete closure. This is
structural integrity evidence, not a finished scene, an image, a physical
capture or a benchmark win.

The index supports lazy lookup, streamed construction and path-copy updates;
it does not establish billion-node execution. Current graph checkout and
kernel compilation still materialize the scene and enforce the existing
20,000-node limit. Source verification and full history verification scan
archived bytes; full external closure can be large. Streamed index building
creates intermediate objects that need a future reachability garbage collector.
Arbitrary mesh topology editing, anatomical reconstruction, cloth and full
physical event histories need further kernel adapters. No claim is made that
a human or elephant, rendering, or a physical device has passed.

Physical timed-instant and realism remain **FAIL** until independent real
capture passes the existing gates. A structural test, CPU time, or synthetic
scene is not a substitute.

## Height tile storage and measurement

The canonical layer's `height` descriptor references a hash-verified manifest
with shape, dtype, tile shape and a complete ordered list of NPY objects.
Tiles contain non-overlapping sample ranges, including smaller edge tiles.
`TileArray.read_window` reads only intersecting tiles; the cache is bounded.
`materialize` and the #25 legacy world export explicitly flatten the data.
The immutable `original_height` stays independent. Migration is independently
recomputed on replay, and a forged manifest, stale view or corrupt tile fails.

This version reduces **new data writes**, not necessarily total latency:
the manifest is currently a flat list, and journal asset validation still
scans the full closure. A future hierarchical manifest and incremental
verification are needed for very large worlds. The original flat height
is retained in history. No billion-sample, physical-device, rendering,
realism or frontier-AI claim follows from this change.

The reproducible structural study at
[real-valley.json](../benchmarks/results/height-tiles/real-valley.json)
uses the pinned #25 world compiler and four verified USGS/NAIP/NHD inputs.
55 of 59 external assets are absent; the run explicitly records incomplete
closure. It compares an independently edited flat NPY with the tiled result,
checks every sample and legacy export byte-for-byte, and replays history.
New bytes exclude prior tiles, original height, graph, receipts and archive
overhead. Physical timed-instant and realism remain **FAIL**.

With the #25 world modules and manifest available in a separate integration
checkout, build and run:

```sh
python -m forge.world --assets /data/pinned-assets --out /data/world
python -m forge.world_graph pack --source /data/world --out /data/package
python -m forge.measure_height_tiles --package /data/package \
  --asset-root /data/pinned-assets --sample 520 410 --delta 0.25 \
  --tile-shape 64 64 --allow-missing-external --out /data/new-study.json
```

The normal world compiler verifies all 59 assets. To reproduce the partial
study with only the four published source rasters, verify those four hashes
against the pinned manifest first, then call `compile_world(..., verify=False)`
and `pack_world` explicitly. Do not describe this as complete asset closure.

## Hierarchical arrays and incremental closure (v2)

`page-array` performs a one-time, lossless migration of a heightfield or an
instance layer to a 32-way Merkle vector. The manifest binds the original
descriptor, dtype, shape and page shape. A height page owns its samples;
an instance page owns complete seven-column rows. Instance IDs are bound
to the original descriptor and row, not a reorderable array position in a
new source. The migration is recomputed against the archived source on replay.
Only instance scale is editable in this version. Other transforms, topology
and animation need their own typed operations.

A page edit copies its page and ancestor nodes, not a flat manifest. The
same kernel transaction still owns the result. The journal's immutable
history retains old pages; restoring an older value can recover its original
content hash. Legacy world export flattens the current pages explicitly.

```sh
python -m forge.dissection --store /data/journal page-array world/terrain height \
  --expected REV --page-shape 64 64
python -m forge.dissection --store /data/journal page-array world/trees trees \
  --expected REV --page-shape 256 7
python -m forge.dissection --store /data/journal index-closure --revision REV
python -m forge.dissection --store /data/journal grid-wire world/terrain \
  --revision REV --window 520 410 2 2
python -m forge.dissection --store /data/journal apply-grid \
  --expected REV --view GRID_HASH --changes /data/height-changes.json
python -m forge.dissection --store /data/journal instance-wire world/trees trees \
  --revision REV --window 17 1
python -m forge.dissection --store /data/journal apply-instances \
  --expected REV --view INSTANCE_HASH --changes /data/scale-changes.json
python -m forge.dissection --store /data/journal verify-step \
  --trusted-parent PARENT_REV --revision CHILD_REV
```

Use the new revision returned by each operation for the next command. The
instance change file is e.g. `[{"row":17,"scale":1.25}]`; the grid file
contains `row`, `col`, and `value` in metres. A wire is bound to its revision.
A stale wire is rejected. `index-closure` is a **one-time full audit and
index build**, not a free operation. The next edit uses the checkpoint
only if it is bound to that exact revision. Subsequent v2 edits inherit it.
Unsupported operations fall back to a full closure audit and need a new
checkpoint before another incremental sequence.

### Verification and trust

The v2 index is an append-only content-addressed set of all objects retained
by the checkpoint and subsequent revisions. The graph, not the index, defines
the live scene. `asset_catalog` and `restore-assets` explicitly materialize the
current live closure and scan it. Missing external assets retain the
checkpoint's presence record; they are never silently promoted by a fast edit.

The verifier replays the typed edit, checks the kernel receipt, authenticates
the changed Merkle paths and page bytes, and independently derives the new
index and exact additions. Equal subtree hashes skip their descendants.
`verify-step` takes an **already audited, trusted parent revision**; for the
first transition it reconstructs checkpoint metadata from that parent's
catalog, not all asset bytes. Trusting an arbitrary parent hash is not an
audit. `verify` replays from genesis, validating each transition and its
checkpoint. Fast edits do not detect later physical corruption of an untouched
blob; reads or a full history audit do. This is integrity against the trusted
hash chain, not a signed external attestation.

### Measured scope

The [Real Valley study](../benchmarks/results/incremental-closure/real-valley.json)
compares identical paged graphs and edits with and without the checkpoint.
It uses four pinned USGS/NAIP/NHD inputs; 55/59 external assets are missing.
The 1024×1024 heightfield has 256 pages and the 9,724 tree rows have 38 pages.
The full path scanned all 15 scene nodes for closure per edit; the incremental
path performed zero full closure scans. Exact hash bytes, repeated page
validations and Merkle node visits are recorded in the report. Initial
migration and checkpoint costs are separate. These are CAS verification
bytes, not total disk I/O or renderer performance. Kernel checkout/compilation
still materializes the graph and is capped at 20,000 nodes. The vector permits
large logical page counts, but no billion-node or billion-page execution was
measured. Physical timed-instant and realism remain **FAIL**.

Run `python -m forge.measure_incremental_closure --help` after integrating
the pinned #25 world modules and source assets described above. The script
compares the full and incremental canonical results and verifies both histories.
