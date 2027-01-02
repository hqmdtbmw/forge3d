# iBOGin Labs: calibrated RGB-D reconstruction

The RGB-D path reconstructs an editable **observed surface** from registered
colour/depth PNGs and calibrated camera poses. It is not a single-image
completion model. Optical camera axes are +X right, +Y down, +Z forward;
`camera_to_world` is a proper rigid transform into the FORGE world frame.
`intrinsics` is [fx, fy, cx, cy] in pixels. Depth is unsigned 16-bit PNG;
`depth_units_per_m` converts it to metres and zero means missing.

The source manifest binds every PNG by SHA-256 and byte length, the camera
poses, timestamps, attribution, voxel bounds and thresholds. The journal
archives the manifest and all input images along with the derived normal and
colour streams. `forge_studio_rgbd` accepts bounded base64 data, not paths;
`forge_studio_rgbd_verify` reconstructs and compares the selected source node.
A later edit can differ from that original reconstruction.

The bounded implementation projects lattice samples into each depth frame,
averages signed distances within the truncation band, and extracts only
zero-crossing cells whose corners meet the observation count. It splits
disconnected face fans, keeps stable edge-derived IDs, and records the small
edge snap and float32 rounding errors. Colours are sampled in linear space
with a depth-consistency check. Unobserved colours are explicitly neutral;
normals and roughness are inferred, not measured. The mesh is an open surface,
not a watertight solid or a segmented object. The current volume and mesh
budgets are enforced; no billion-voxel performance claim is made.

## Reproduce the real-data study

The selection file pins the individual PNGs and metadata from the
[TUM RGB-D Freiburg 1 xyz sequence](https://cvg.cit.tum.de/data/datasets/rgbd-dataset/download).
The TUM data is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/);
attribute J. Sturm, N. Engelhard, F. Endres, W. Burgard and D. Cremers,
*A Benchmark for the Evaluation of RGB-D SLAM Systems*, IROS 2012.
The [format documentation](https://cvg.cit.tum.de/data/datasets/rgbd-dataset/file_formats)
defines the registered PNGs, pose convention, and ROS-default calibration.
The study uses the recommended ROS-default intrinsics and nearest recorded
ground-truth poses, anchored to the first camera. The selection records the
archive hash, individual file hashes, timestamps and source pose rows.

Download the original archive from the URL in
`benchmarks/sources/tum-freiburg1-xyz-selection.json`, verify its pinned
SHA-256, and extract the named PNGs and three metadata files. Then:

```sh
python -m forge.measure_rgbd_fusion \
  --source /data/rgbd_dataset_freiburg1_xyz \
  --blender blender --out rgbd-study.json
```

The [pinned report](../benchmarks/results/rgbd/tum-freiburg1-rgbd.json)
uses six training frames and one held-out depth frame. It tests
nearest projected vertices against held-out depth, rejects a deliberately
wrong pose, audits the journal closure and verifies the exported GLB. With
`--blender`, it also compares the canonical render with the real GLB import
and rejects a black-material control. These are bounded consistency tests,
not proof of full-scene reconstruction, physical display timing, or realism.
