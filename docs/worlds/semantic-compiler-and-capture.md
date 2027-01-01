# iBOGin Labs / FORGE: semantic world compiler and capture

**Status: experimental, not a release proof.** This is the compiler/capture
lane, not the native renderer. It creates an editable world from pinned USGS
and CC0 sources, records what was inferred, and rejects a backend that cannot
represent it. The external Blender/OIDN path is a reference adapter, not a
native FORGE renderer. Neither a screenshot nor a compiler timing certifies
realism, physical-device performance, or a frontier-AI win.

## What the compiler preserves

`forge.world_graph` produces `forge.world-graph/1`: stable semantic IDs,
content-addressed immutable NPY objects, source manifest, typed attributes,
and dependency revisions. Separate nodes represent terrain and original
height, water, cover, trees, young trees, broadleaf, grass, ferns, rocks,
materials, light and camera. Instance columns are metres in local XY/Z-up,
yaw radians, scale, variant and camera distance. A changed node invalidates
its descendants, not unrelated geometry.

* Tree-scale edits verify the actual selected transforms, unchanged nodes,
  and a fresh source-to-graph rebuild.
* Typed camera, light and selected material edits validate their domains and
  support a fresh source rebuild check. Arbitrary code is not an edit.
* `WorldView` provides read-only arrays. `compile_for_backend` requires
  capabilities and explicit transformation declarations. Unsupported features
  and unverified enhancements fail before invoking the backend. A declared
  capability is not evidence that a renderer reproduces it.
* The source-to-target manifest discloses the limitations of the source:
  heightfields cannot encode overhangs, vegetation is inferred, river heights
  are estimated, and PBR materials are assigned rather than recovered.
* `world_camera` proposes bank-side views by coarse terrain/water visibility.
  It cannot verify visual quality or the true sky outside the tile.
  `world_detail` explicitly recompiles near-field instances from fixed
  world-space cell seeds. A camera edit alone does not move physical objects;
  reframe-and-refine is a separate, reproducible operation.

## Reproduce

Run from a checkout. Python 3.10+, NumPy, Pillow, Shapely 2.1+, and for
capture Playwright plus Chromium are needed. Blender and the OIDN command-line
tool are optional external reference-backend dependencies. Record their versions
and the OS. Downloads are approximately 386 MB; every source is pinned by SHA-256
and size in `worlds/realvalley/asset-manifest.json`. A changed upstream response
fails verification rather than being silently accepted.

```sh
python -m pip install -e '.[world,capture,dev]'
export W="$(mktemp -d)"
python -m forge.world_assets --root "$W/assets"
python -m forge.world_assets --root "$W/assets" --check
python -m forge.world --assets "$W/assets" --out "$W/world"
python -m forge.world_graph pack --source "$W/world" --out "$W/graph"
python -m forge.world_graph edit --source "$W/graph" --out "$W/edited" \
  --factor 1.2 --center -643 -68 --radius 120
python -m forge.world_graph verify-edit --source "$W/graph" --edited "$W/edited" \
  --factor 1.2 --center -643 -68 --radius 120 --source-world "$W/world"
python -m forge.world_bench run --assets "$W/assets" --out "$W/bench" --runs 20
```

For a new bank-side view and explicit near-field refinement:

```sh
python -m forge.world_camera --graph "$W/graph" --out "$W/views.json"
python -c 'import json,sys; json.dump(json.load(open(sys.argv[1]))["candidates"][0]["camera"],open(sys.argv[2],"w"))' "$W/views.json" "$W/camera.json"
python -m forge.world_detail --source "$W/world" --camera-json "$W/camera.json" --out "$W/detail"
python -m forge.world_graph pack --source "$W/detail" --out "$W/detail-graph"
```

The camera score is a geometric proposal only. Use actual full-resolution
render comparisons and independent review; never show an internal diagnostic
as an approved proof.

## Asset closure and candidate reduction

`world_closure` follows glTF image/buffer dependencies and conservatively
retains the pinned sibling files of Blender libraries. It counts cold assets,
not just the graph. `world_prune` copies this closure and writes only the
actually used tree object datablocks into compressed editable .blend libraries.
It checks source vs derived mesh/UV/material fingerprints in separate Blender
processes and records source/derived identities and scope. It does not certify
all possible Blender properties or pixel equivalence. No source is overwritten.

```sh
python -m forge.world_prune --graph "$W/graph" --assets "$W/assets" --out "$W/pruned" --blender blender
python -m forge.world_reference --graph "$W/graph" --assets "$W/assets" \
  --out "$W/original.png" --blender blender --oidn /path/to/oidnDenoise \
  --width 1920 --height 1080 --samples 64
python -m forge.world_reference --graph "$W/graph" --assets "$W/pruned" \
  --derived-manifest "$W/pruned/derivations.json" --out "$W/test.png" \
  --blender blender --oidn /path/to/oidnDenoise --width 1920 --height 1080 --samples 64
python -m forge.world_compare --pair "$W/original.png" "$W/test.png" --out "$W/diff.json"
```

Derived manifests are tied to the source graph and asset inventory. New graphs
require a new derivation. A fingerprint match is not an independent attestation.
The strict image comparator exits nonzero on any changed pixel; compare repeat
renders of the original to quantify nondeterminism, then test held-out views
and lighting. Do not infer a quality win from a low global average.

## Clock and evidence

`world_capture` launches configured, fresh backend commands without a shell,
accepts only newly produced full-size PNGs and matching receipts, and captures
a local Chromium compositor with an elapsed clock, UTC start/end, command,
run, input/output hashes, log and gate states beside the complete image.
No output image is preloaded. CDP sampled frames are retained with hashes.
The first matching frame is a **virtual-compositor observation upper bound**,
not physical screen latency. `--encode-video` preserves recorded elapsed time
in a 30 fps container by repeating sampled frames; it does not create new
rendered frames. Supply an absolute executable and paths in the configuration.
Do not put credentials in arguments or logs.

Example configuration (replace the paths):

```json
{
  "graph": "/absolute/path/to/graph",
  "width": 1920,
  "height": 1080,
  "build_command": ["python", "-m", "forge.world_reference", "--graph", "{graph}", "--assets", "/absolute/path/to/assets", "--out", "{out}", "--oidn", "/path/to/oidnDenoise"],
  "edit_command": ["python", "-m", "forge.world_reference", "--graph", "{graph}", "--assets", "/absolute/path/to/assets", "--out", "{out}", "--oidn", "/path/to/oidnDenoise", "--scale", "1.2", "--radius", "120", "--source-world", "/absolute/path/to/world"]
}
```

```sh
python -m forge.world_capture --config "$W/capture.json" --out "$W/capture" \
  --chromium /path/to/chromium --runs 20 --encode-video
```

The adapter above starts a fresh external process for each phase. A resident
native backend is needed for genuinely warm visual cohorts. The optional
`collector_challenge` configuration uses the #21 `forge.capture_run`
process-receipt interface when that draft is integrated. It fails if unavailable;
there is no silent unsigned fallback. Independent policy, key, device, cost,
quality and artifact verification through #21 remain mandatory. A signature
binds data, not truth. Never give a candidate a collector private key.

## Acceptance

The four compiler cohorts are **not** visual TFCV/TTFS/ETV/ETS cohorts.
Process-cold includes a fresh interpreter and pinned-file verification, with
OS page cache uncontrolled; warm runs retain the interpreter and verified
inputs but do not reuse the scene output. Percentiles use nearest rank, with
p99 equal to the maximum at n=20. Input downloads are not included in these
timings. The full gate additionally needs 20+ cold and warm visual builds and
edits, p95/p99 <= 1,000 ms, sustained frame intervals on physical devices,
real-reference realism and held-out quality review, separate part replacement
and round trips, measured same-brief frontier AI and smallest qualifying model
cost, export quality/time, and signed independent evidence. Unknown is not pass.
The billion-fold ambition remains a target, not a measured result.

The reports under `benchmarks/results/real-valley-*` are diagnostic only.
No approved visual proof is included.

### Signed world proof

`forge.world_proof` is the additional fail-closed gate. It requires #21's
`release_gate` and a fresh, independently pinned collector signature over
the selected **bundle file**. The bundle names and hashes its evidence files,
pins the input and physical profile, declares 1920×1080 or larger output,
and contains all 19 named gates and four ≥20-run cohorts. Each run references
a full-size PNG, an uncropped capture and a structured log binding the output
hash, input, cache mode and monotonic trigger/first/settled timestamps. A
sustained physical frame trace is checked against the pinned policy's p95/p99
and duration. The verifier rejects repeated capture bytes, missing evidence,
slow samples, invalid timestamps, and nonphysical profiles. It does not
independently establish that a screenshot shows a real display, that a model
was billed, or that a scene is realistic: the isolated, trusted collector
must verify those claims before signing the bundle. The policy also verifies
the paired frontier/model/quality/parts/cost and export evidence via #21.

The bundle's `files` map is keyed by safe relative path and stores
`sha256` and `bytes`; `runtime_files` lists the complete cold dependency
closure, bound to the signed model record's dependency byte count.
`backend_kind` must be `native_forge`; `device_kind` must be `physical`.
`gates` is keyed by the constants in
`world_proof.GATES`, each with `passed` and a list of evidence paths.
`cohorts` is keyed by `cold_build`, `warm_build`, `cold_edit`, and
`warm_edit`; each run has `run_id`, `input_sha256`, `profile_sha256`,
`output`, `capture`, `log`, and integer `trigger_ns`, `first_ns`,
`settled_ns`. `frame_trace` references a JSON file with
`profile_sha256` and `monotonic_ns`. Use the collector's independently
verified evidence, not candidate-generated claims.

```sh
python -m forge.world_proof --bundle "$BUNDLE" --policy "$POLICY" \
  --record "$RECORD" --attestation "$ATTESTATION" --public-key "$PUBLIC_KEY" \
  --captures-dir "$CAPTURES" --policy-pin "$POLICY_SHA256" \
  --key-pin "$TRUSTED_KEY_SHA256" --challenge "$CHALLENGE"
```

The example diagnostic capture does not satisfy these requirements. Its
signed physical, paired-model, independent realism and export gates are
unverified. The verifier is not an assertion that those gates have passed.
