# iBOGin Labs: observed phone-arm motion and portable GLB

This adds a **candidate** to the observed visit shot. The photographed hand
and phone move together about a source-specific elbow pivot, with a
geodesic transition into the sleeve. The original source and previous shot
remain untouched. This is not a general anatomical rig, hidden-body
reconstruction, cloth simulation or a validated performance.

The source core is selected as a connected component in front of the torso.
A bounded mesh-distance falloff, rather than a straight spatial mask, keeps
nearby disconnected torso surfaces fixed. Each part receives an editable
shape key driven by the same authored timing. Boundary source vertices share
the same displacement field. The original source scan is CC BY 4.0; its
credit and licence are also embedded in the exported glTF asset metadata.

## Reproduce

After generating the full shot as described in [observed-visit.md](observed-visit.md):

```sh
B=/path/to/blender
S=/data/visit-assets/scan/HSR0015-Body-009_LOD1.obj
"$B" -b -t 4 --disable-autoexec --python-exit-code 1 \
  --python tools/add-observed-arm-motion.py -- \
  --scene /data/visit-new/scene.blend --scan-obj "$S" \
  --out /data/visit-arm.blend --report /data/arm-candidate.json
"$B" -b -t 4 --disable-autoexec --python-exit-code 1 \
  --python tools/audit-observed-arm.py -- \
  --scene /data/visit-arm.blend --scan-obj "$S" --out /data/arm-contact.json
"$B" -b -t 4 --disable-autoexec --python-exit-code 1 \
  --python tools/export-observed-visit.py -- \
  --scene /data/visit-arm.blend --out /data/visit-arm.glb --report /data/export.json
"$B" -b -t 4 --disable-autoexec --python-exit-code 1 \
  --python tools/audit-observed-glb.py -- \
  --scene /data/visit-arm.blend --glb /data/visit-arm.glb --out /data/glb-audit.json
```

The [measured reports](../benchmarks/results/observed-arm-20270102/) record
the actual input/output hashes and timings. On this scan, 1,814 vertices form
the rigid core, the blend radius is 75 mm, and the maximum lift displacement
is 34.71 mm. At five sampled frames there were zero new core-versus-fixed
triangle intersections; 1,228 transition triangles are excluded from that
check. It is not continuous collision certification. The motion audit checks
seams and framing at eight frames. The exported 77.35 MB GLB has eight
independently addressable surface parts and eight morph channels. Six sampled
frames across all eight reimported parts matched the source geometry; muting
the phone-arm morph was a required failing negative control. This is Blender
reimport parity, not an independent viewer, material or performance guarantee.

**Still FAIL:** physical timed-visible proof, independent realism, complete
anatomical separability, cloth/contact validation and continuous motion.
There is no model-tier or energy comparison. The scene and GLB are generated
locally from pinned assets, not bundled as large binary source files.
