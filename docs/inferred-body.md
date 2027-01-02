# iBOGin Labs: inferred body beneath an observed scan

The optional `--body-assets` path creates a separately editable CC0-template
body and retains the observed scan for its visible face and hands. It is not
a reconstruction of the person's hidden anatomy or a one-photo identity
solution. Source mesh, rig, weights and asset license are pinned to a specific
MakeHuman commit. No MakeHuman program code is imported. See
[MakeHuman's asset license](https://github.com/makehumancommunity/makehuman/blob/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/LICENSE.ASSETS.md)
and its [core asset guidance](https://www.makehumancommunity.org/mpfb/faq/build_other_chargen.html).
The scan and CMU motion retain their separate terms.

```sh
python tools/fetch-makehuman-core.py --out /data/makehuman-core
OPENBLAS_NUM_THREADS=1 python tools/scan-walk-capture.py \
  --assets /data/forge-scan --motion /data/forge-cmu/07_01.bvh \
  --body-assets /data/makehuman-core --blender /opt/blender/blender \
  --out /data/body-candidate --frames 1 --threads 4
/opt/blender/blender -b -t 1 --disable-autoexec --python-exit-code 1 \
  --python tools/audit-inferred-body.py -- --scene /data/body-candidate/scene.blend \
  --out /data/body-collision.json --require-no-intersections
```

The source skeleton is mapped to the scan's editable rig; the original body
and an unconstrained fit remain available as a shape key. A reversible mask
avoids duplicate observed head/hands, and a second mask covers feet inside
shoes. Disable the corresponding mask when removing the observed surface or
shoes. The mesh retains source vertex and face IDs and UVs. The optional
pipeline binds the body input, output, retarget and scene hashes. A successful
process or correct hash chain is not a quality pass.

**Current failure:** the first integrated full-resolution render showed skin
through the trousers. The saved-scene audit found hundreds to over 1,500
body/trouser triangle pairs at sampled frames, plus jacket and shoe contacts.
The inferred body must be fitted to a validated collision volume and retargeted
before it can be promoted. A hidden-surface mask must not be used to claim
collision freedom. The independent audit, full visual review, physical timing,
and frontier comparison remain mandatory.

## Reversible wardrobe visibility, not collision clearance

The inferred body is retained as a separately editable skinned mesh. A
conservative source-specific policy masks confidently covered body vertices
only away from open garment boundaries, with one ring of boundary erosion.
The jacket, trousers and shoe masks follow their respective explicit
render/viewport visibility; the shod-foot mask follows the shoes as well.
Hiding a garment reveals its underlying body region. Uncertain regions and
observed head/hands are not automatically hidden. This is a visibility
optimization, not evidence of correct anatomy or cloth simulation.

tools/audit-wardrobe-bindings.py verifies the three reversible controls on a
saved scene. tools/audit-inferred-body.py uses a separate copy with all
wardrobe masks disabled for the physical intersection check. The proof gate
requires an independently reviewed, scene-bound continuous collision result;
the current sampled audit always reports continuous collision as FAIL.

On the fixed local scene, hiding the jacket/trousers/shoes increased evaluated
body vertices from 1,059 to 2,834/2,143/3,241 respectively. Source geometry
was unchanged. Five sampled poses still contain unmasked collisions; the
rendered scene remains below the realism target. See the hash-bound reports in
benchmarks/results/human-scan/wardrobe-*.json. No physical display, frontier
comparison or hour-long export was verified.

## Gait anatomy proxy

The optional tools/audit-human-anatomy.py samples 120 Hz hip, knee, ankle and
toe rig positions. It measures finite-segment capsule clearance, lateral
ordering, knee flexion and shortest-arc angular velocity. Fixed capsule radii
are conservative approximations, not measured skin or clothing surfaces.
The proof gate checks the scene and implementation hashes, all sampled rows and
an independent anatomy review. Continuous collision clearance is still required.

On the saved wardrobe candidate, 145 samples found 37.77 mm maximum proxy
overlap at 1.1833 s, exceeding the 5 mm proxy allowance. The gait proxy FAILS.
The complete hash-bound rows are in the wardrobe-gait-proxy report. This is
not physical capture or an anatomical certification.
