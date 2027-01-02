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
