# Shared-source edge certificate

The certificate only considers two triangles with exactly two shared source
vertex IDs. It bounds their endpoint join error and the distance of any
within-epsilon proximity to the shared edge over a linear interval. It uses
Bernstein bounds on the moving tetrahedron volume to exclude coplanarity,
then bounds the dihedral angle and segment overhang. Uncertain, near-coplanar,
nonmatching and nonadjacent pairs are not certified.

This is a diagnostic, not permission to drop collision evidence. The real
scan audit classified 546 of 1,525 shared-edge pair-intervals across five
sampled quarter-frame intervals; 977 had an unbounded/wide proximity estimate
and two could not exclude coplanarity. No contacts were suppressed. Physical
and realism gates remain FAIL.

```sh
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/audit-shared-seams.py -- \
  --scene /data/scene.blend --out /data/shared-seams.json
```
