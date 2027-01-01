# Semantic scene compiler and loss plans (v0)

This is the first core-lane implementation after the CRR v1 solid grammar. It
adds an executable, typed scene DAG and reference render adapter without
replacing the existing CLI, score protocol, importer, or any pending PR.
The scope is explicit: analytic CSG, diffuse materials, translated instances,
and groups. It is not an anatomical rig, arbitrary mesh importer, production
renderer, device certification, or full interchange standard.

## Try it

```sh
python -m pip install -e '.[dev]'
python -m forge.scenegraph examples/semantic-scene.json
python -m forge.scenegraph examples/semantic-scene-edit.json --previous examples/semantic-scene.json
python -m forge.scenegraph examples/semantic-scene.json --solid plate.drilled
python -m forge.graph_render examples/semantic-scene.json --renderer preview --out preview.png
python -m forge.graph_render examples/semantic-scene.json --renderer path --spp 4 --out path.png
python -m forge.features obj examples/material-loss.obj --target examples/targets/geometry-only.json
python -m forge.measure_graph examples/semantic-scene.json --width 160 --height 120 --repeats 5
python -m pytest -q
```

The material-loss command intentionally exits 1 with a blocked plan. It does
not load the MTL or claim an export succeeded. Preview uses a deterministic
direct-light approximation; path uses the existing diffuse path tracer.
Both use the same compiled geometry, instance transforms and material IDs.
They do not yet share a lighting model or promise pixel equivalence.

## Identity, dependencies and artifacts

Each node has an author-assigned stable `id`, a typed `kind`, `params` and
ordered `inputs`. IDs identify semantic entities across edits; SHA-256 hashes
identify a specific version of an entity and its transitive dependencies.
The canonical graph digest includes sorted node declarations and ordered
outputs. It is a Python v0 canonicalization rule, not yet a language-neutral
canonical JSON standard. OBJ inventory hashes the original bytes instead.

| Kind | Inputs | Parameters | Executable artifact |
|---|---|---|---|
| sphere / box / cylinder | none | CRR v1 fields, metres, Y up | analytic solid |
| union / intersection / difference | two ordered solids | none | composed analytic solid |
| material | none | linear RGB albedo in [0,1] | immutable diffuse material |
| instance | solid, material | translation in metres | world-space ray query + material |
| group | instances or groups | none | ordered collection of artifacts |

The compiler validates types, missing IDs, duplicates, cycles, finite values
and bounds before creating artifacts. A topological pass hashes each node
with its inputs. When given a previous graph it reuses unchanged compiled
artifacts; changed dependencies rebuild their downstream users. A failed
compile leaves the prior graph intact. For example, editing the plate bore
rebuilds the bore, drilled solid, plate instance and assembly; the unrelated
ball and materials are reused. Editing steel changes only steel, its instance
and the assembly.

CSG is bounded to 4,096 expanded nodes and depth 64 in this implementation.
This prevents an exponentially expanding DAG from exhausting the reference
backend. Larger recipes need a bounded native evaluation planner rather than
silent truncation. `as_crr` exports the geometry subtree into the existing
CRR v1 grammar; it does not export materials or animation.

## Rendering and the equivalence gate

`GraphScene` traverses groups by stable ID and exposes the existing path
tracer's intersection, normal and material contract. It uses conservative
world-space AABBs, a vectorized slab broad phase, and the exact same analytic
CSG narrow phase as the brute-force reference. Equal-distance ties use stable
traversal order. Camera fitting uses conservative bounds, including the
horizontal field of view for portrait outputs.

The broad-phase gate compares hit IDs and ray distances against brute force;
tests also compare preview pixels and a single-sphere path trace against the
existing native scene. The test corpus includes parallel and interior rays.
The recorded cloud run in
`benchmarks/results/semantic-graph-cloud-linux.json` is a 2-instance,
160x120, five-repeat CPU ray-query measurement, not a physical phone test,
full-frame FPS, GPU timing, a universal quality certificate, or a 10 GB
asset result. Timing varies by host. Re-run the command above on each named
profile before claiming a performance gate.

## Source inventory and target loss

`forge.features` inventories graph features or scans OBJ bytes **before**
normalization. OBJ scanning is streaming, hashes the original bytes and
reports positions, UVs, normals, material assignments/libraries, relative
indices, polygons, smoothing, lines, points, freeform and unknown directives.
It does not load external files or validate complete OBJ geometry; a scan is
not an import. Missing external-resource evaluation stays blocked.

A target profile declares exact, approximate or unsupported feature support.
Unknown support blocks planning. Approximation or omission needs an explicit
per-feature policy; malformed source and unresolved external resources block
the plan. The plan binds source and profile digests, reports every decision,
and always sets `certified: false`. A declared capability is not evidence
that a backend actually preserved the feature.

```sh
python -m forge.features scene examples/semantic-scene.json
python -m forge.features obj examples/material-loss.obj --target examples/targets/geometry-only.json
# For an explicitly permitted approximation or omission, use repeated flags:
# --allow-approx feature.id or --allow-drop feature.id
```

## Next dependencies

1. Resolve and hash MTL/texture dependencies inside a caller-approved asset
   root; retain per-face material, UV, normal and smoothing assignments.
   Test a material-only change against a separately rendered reference.
2. Connect loss plans to each real export backend, then verify round trips and
   record measured losses rather than relying on declared capabilities.
3. Extend dependency edges to lighting, navigation, acoustics, simulation and
   animation caches. Test incremental output against a clean rebuild.
4. Replace the scalar narrow phase with a measured native/BVH backend, then
   test visual, state and latency equivalence on physical budget devices.
5. Add irregular-mesh residuals, repeated-part and curve recognition,
   manufacturing constraints, material recovery, rigs and temporal gates.
   Keep held-out source references independent of the optimizer.

No item above is a completed production certification.
