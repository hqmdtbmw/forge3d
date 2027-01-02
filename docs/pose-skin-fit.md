# iBOGin Labs: pose-aware garment skin fitting

This is an optional offline candidate pass for a scene with a preserve-volume
armature, not a cloth simulation. It adjusts up to four existing bone weights
per vertex; it does not merge garments, change rest geometry, or edit the
body. Shared source vertices are fixed so the original seam weights remain
intact. A model is not called.

The solver differentiates dual-quaternion skinning, minimises sampled edge
strain, and projects updates against local unmasked-body contact halfspaces.
It also limits the **actual nonlinear displacement** on the training poses
relative to the original weights. That limit does not apply to unseen poses.
The Blender adapter first checks its skinner against Blender's evaluated
vertices and refuses a mismatch. Unsupported transforms, modifiers, weights
or topology fail explicitly. Contact normals are local approximations, not
continuous triangle collision detection.

```sh
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/fit-pose-skin.py -- \
  --scene /data/source.blend --out /data/candidate.blend \
  --report /data/fit.json --frames 1,10,19,28,37 --steps 32 \
  --max-pose-delta-mm 8

# Optionally roll back newly intersecting faces on additional guard poses.
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/guard-pose-skin.py -- \
  --baseline /data/source.blend --candidate /data/candidate.blend \
  --fit-report /data/fit.json --out /data/guarded.blend --report /data/guard.json

# Use frames that were NOT used for fitting or guarding. Exit 2 means a sampled gate failed.
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/audit-pose-skin.py -- \
  --baseline /data/source.blend --candidate /data/guarded.blend \
  --frames 3,6,9,12,15,18,21,24,27,30,33,36 --out /data/holdout.json
```

The independent audit checks source rest topology, per-pose edge strain,
unmasked body/garment intersection pairs and position displacement. An
intersection or a sampled regression fails the audit. Even a clean sampled
audit cannot establish physical capture, continuous contact, identity,
frontier comparison or visual realism. The original scene remains intact.


The optional contact guard compares face/body-triangle pairs against the
original on its declared poses. It restores affected vertex weights and
rechecks neighbouring faces. It reverts the whole part if the bounded repair
does not converge or if sampled p99 strain regresses. Report how many vertices
were reverted: a no-op is not an improvement. The guard is a local DQ/BVH
prediction, so independently audit the saved Blender scene on separate poses.
It does not establish physical display timing or continuous contact.

## Measured candidate, still failed

On the pinned scan and motion, the Blender DQ adapter matched the original
evaluated jacket/trouser vertices within 0.64/2.83 micrometres. The unguarded
fit reduced five-pose maximum p99 edge ratios from 2.899/2.849 to
2.706/2.779 with an 8 mm training-pose displacement budget, but produced
held-out collision and strain regressions. It is not a quality pass.

The guard restored 5,773 jacket and 4,753 trouser vertex weights on its
16 declared poses. It found no further *predicted* new intersections on those
poses, but the independent 12-pose holdout still failed: three per-part
collision regressions and two p99 strain regressions. The worst held-out
p99 ratios changed from 2.9224/2.7714 to 2.9169/2.7714. The result remains
physically unverified and unsuitable as a realism proof. Full numeric evidence
and hash bindings are in the corresponding `pose-skin-fit-20270102.json`
report. The source scan and motion are not redistributed here.
