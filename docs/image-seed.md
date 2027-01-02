# iBOGin Labs: evidence-typed image-to-3D seed

This implements the first compiler stage of the video character mission:
calibrated silhouettes become an editable, closed, identified CRR v2 mesh.
It is **not** a learned Trellis replacement or a recovered anatomical model.
A single view is extruded using an explicit depth prior. Additional orthographic
side/top masks carve the visual hull. Concavities invisible in all views,
physical materials, facial identity, clothing, rigging and motion remain
unverified or unimplemented.

## Input contract

Each view is an sRGB PNG, optionally paired with a same-size mask PNG.
`alpha` requires actual alpha; `luma` uses a thresholded mask. Opaque photos
must supply a mask in alpha mode. Views must be mutually registered orthographic
axes with square pixels: front is +Z looking toward -Z, side is +X looking
toward -X (image right is -Z), top is +Y looking toward -Y (image down is +Z).
Front image dimensions are [Y, X], side [Y, Z], top [Z, X]. No hidden resize
or perspective calibration is performed. `cell_m` declares metres per pixel.
With no side/top, `depth_cells` is required and is an inferred prior.

```sh
python -m pip install -e ".[dev,blender]"
python -m forge.image_seed --front /data/front.png --front-mask /data/front-mask.png \
  --side /data/side.png --side-mask /data/side-mask.png \
  --mask-mode luma --cell-m 0.01 --out /data/new-seed
```

The output contains a canonical `scene.json`, `evidence.json`, and content-
addressed copies of the supplied PNGs. The mesh's provenance binds the input
bundle hash. `forge.image_seed.verify_bundle(path)` replays from the pinned
sources and checks the scene and evidence. Keep the bundle with the journal:
the journal records the provenance hash but does not automatically archive
these image files. The manifest distinguishes observed masks from inferred
surfaces, depth and albedo. A silhouette gate failure returns exit code 2
while keeping diagnostic output.

## Mesh and dissection

CRR v2 accepts `mesh` with vertices, oriented triangles and stable
vertex/face IDs. The kernel rejects open, degenerate, duplicate, non-manifold
or inward-oriented components. It does not certify self-intersection,
anatomical topology, physically meaningful interiors or manufacturability.
CRR v1 remains supported. Meshes can participate in CSG and the analytic
reference renderer; the native-only primitive backend rejects them explicitly.

Pin a list of semantic vertex IDs and apply a bounded edit through the journal:

```sh
python -m forge.dissection --store /data/journal mesh-wire MESH_ID \
  --revision REV --vertices /data/ids.json
python -m forge.dissection --store /data/journal apply-mesh \
  --expected REV --view WIRE_HASH --changes /data/moves.json
python -m forge.dissection --store /data/journal verify --revision NEW_REV
```

`ids.json` is an array of vertex IDs. `moves.json` is an array such as
`[{"id":"v.10.20","point":[0.1,0.2,0.3]}]` using IDs and local metre
coordinates from the wire. The edit changes the canonical vertex positions,
preserves face/vertex IDs and is replayed from history. A stale wire or
invalid topology is rejected. Topology-changing operations need separate
lineage contracts; this release does not infer them.

The Blender bridge can export the resulting closed mesh. `mesh.move` is a
typed canonical edit action with `params.vertices` containing the same
{id, point} pairs. The GLB contains evaluated geometry, not construction
history; retain the canonical scene and bundle.

## Evidence and limits

The [study](../benchmarks/results/image-seed/nasa-outline.json) uses a pinned
[public-domain NASA photograph](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.astronaut)
from the [scikit-image v0.25.2 data file](https://raw.githubusercontent.com/scikit-image/scikit-image/v0.25.2/skimage/data/astronaut.png).
It converts the embedded colour profile to sRGB, crops and resamples the
photo to 32×32, and uses an explicitly hand-drawn coarse silhouette.
The 8-cell depth is a prior, not measured anatomy. The study replays the
bundle, edits a vertex in the journal, and checks a real Blender/GLB export.
Its front silhouette IoU is not an independent identity or 3D-quality score.
Physical timed-instant and realism remain **FAIL**.

```sh
python -m forge.measure_image_seed --source /data/astronaut.png \
  --blender blender --out /data/new-study.json
```

The bounded reference implementation stores mesh arrays inline: at most
100,000 vertices and 200,000 triangles, with a 1,000,000-cell visual-hull
budget. It does not claim billion-scale mesh edits or fast full graph
compilation. Next work: source-to-target mesh paging, BVH queries, richer
camera calibration and uncertainty, learned image completion with licence and
cost accounting, then independently editable garments and rigs.
