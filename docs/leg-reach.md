# iBOGin Labs: retarget reach and swing candidates

The two-bone IK solution is ill-conditioned near a straight knee. An optional
minimum-flex reach bound uses the cosine law in both the coupled pelvis solve
and the final leg solve. A separate swing ramp eases the existing 20 mm
clearance floor from the nearest support interval instead of introducing it
in one source sample. Forward stride scaling changes the source trajectory
before foot locking; it is a deliberate, explicit retarget choice, not a
claim of exact motion reproduction. All options default to the legacy behavior.

The adapter keeps separate body, garment and rig objects. It does not solve
cloth dynamics or certify the scan's hidden anatomy. The independent joint
audit measures local quaternion angular speed, actual knee flex and a capsule
proxy at 120 Hz. The mesh and foot audits are separate; neither a capsule
clearance nor a low foot-slip proxy proves realistic motion.

```sh
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/retarget-human-walk.py -- \
  --scene /data/body.blend --motion /data/07_01.bvh --pins assets/cmu-walk-pins.json \
  --out /data/candidate.blend --report /data/motion.json --clearance-poles \
  --min-knee-flex-deg 10 --swing-ramp-frames 8 --stride-scale 0.85 --knee-clearance-mm 8
blender -b -t 2 --disable-autoexec --python-exit-code 1 \
  --python tools/audit-leg-reach.py -- \
  --baseline /data/original.blend --candidate /data/candidate.blend --out /data/joints.json
```

Run the existing `audit-pose-skin.py` and `audit-human-walk.py` on the same
scene pair. Then bind the resulting JSONs with `summarize-leg-reach.py`.
Use the pinned body/scan/motion preparation in the human-scan documentation.
The summary rejects mixed scene hashes. These are host-only diagnostics.
Realism, physical timed-instant, frontier comparison, and export remain
unverified or failed until separately measured.

## Pinned-scan candidate, not a release

The checked comparison uses 10° minimum bend, an 8-sample swing ramp, 0.85
forward stride and an 8 mm pole-clearance target. On 145 samples at 120 Hz,
the worst local joint speed fell from 2,229 to 967°/s and the maximum per-joint
p99 from 1,593 to 789°/s. Minimum capsule proxy clearance rose from 4.81 to
10.18 mm. Maximum pelvis correction was 91.70 mm. The source stride is
intentionally changed; this is not an exact retarget.

Across 12 held-out mesh poses, unmasked pair sums fell from 20,151 to 19,166,
but seven part/pose intersection regressions and nine strain regressions
remain. Jacket peak p99 edge ratio rose from 2.855 to 2.862; trousers fell
from 2.846 to 2.778. The 60 Hz sole proxy p99 slip was 1.63 to 0.0465 mm/s;
that proxy does not establish real contact. **The candidate fails the mesh
gate.** Physical capture, visual realism, frontier-AI comparison, export and
end-to-end timing remain unverified. No model was invoked.

The source scene, generated scene and each input audit are hash-bound in
`benchmarks/results/human-scan/leg-reach-v5-20270102.json`. The raw scan and
motion are fetched under their existing terms, not redistributed here.
