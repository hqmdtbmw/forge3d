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
  grid edges. Editing a selected sample writes a new canonical NPY, keeps
  the original height and other samples unchanged, and replays the exact
  change. The v1 write streams the full grid; tile-local storage is not yet
  implemented. Windows are limited to 4,096 samples.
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
For a heightfield, use `grid-wire NODE_ID --window ROW COL ROWS COL`,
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
