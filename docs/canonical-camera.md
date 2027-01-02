# iBOGin Labs: canonical camera to PBR

The PBR bridge now lowers a scene's authored Y-up, vertical-FOV camera to a
perspective Blender camera. It preserves eye, target, up/roll and aspect. A
render at a different resolution must preserve the authored aspect. The
uniform RGB environment is also lowered without adding studio lights. The
legacy fit/orthographic mode remains available only as a diagnostic
when explicitly selected for an authored camera. Z-up lens cameras and
physical skies require a separate adapter and are rejected, not reinterpreted.

The host independently projects deterministic camera-basis and sampled
source-vertex probes in normalized image coordinates (top-left origin).
Blender reports world_to_camera_view measurements. The verifier rejects
XY errors above 2e-5 and depth errors above max(1e-5 m, 2e-5 × depth).
This checks sampled camera geometry, not full image fidelity or physical
display latency. All receipts keep those gates FAIL.

forge.camera_pbr.render_world evaluates the world at its canonical time,
renders the projection, and binds the world revision, camera and environment
hashes to the render receipt. A camera_cut transaction leaves other
semantic parts untouched. The capture host accepts either a diagnostic
view_a/view_b plan or a canonical-world camera_b plan; its View action
applies the latter as a persistent kernel transaction before rendering.
Camera plans contain the full position, look_at, up, fov_deg, width,
and height fields. Use a matching aspect in the capture plan.

Run python -m pytest -q tests/test_camera_pbr.py with Blender on PATH.
Real optical capture, physical device performance, production lighting and
largest-model comparisons are separate, unpassed gates.

The camera clip range is explicit in the plan; its far plane includes the
source vertex depth or rejects scenes beyond the backend's supported range.
Near-plane clipping is counted. A pinned CC0 real-asset study is reproducible:

    python -m forge.measure_canonical_camera --source-root /path/to/SciFiHelmet/glTF --out /new/path/report.json

The report records separate compile and render wall times, image differences,
source and worker hashes, and sampled projection errors. Pixel differences
are not a realism score, and this CPU study is not a physical timed-instant
or largest-model comparison.

The checked-in study used the pinned 30,286,979-byte Khronos CC0 helmet
(70,074 vertices) at 192×144, 8 Cycles samples. It measured a 3.65 s camera
transaction and 3.73 s material transaction; individual render walls were
6.01, 6.40 and 5.83 s. These are local CPU measurements, **not** one-second
passes. Sampled normalized XY error was at most 2.39e-7; 12 source vertex
samples were in frame per view. The material edit preserved geometry and
instance specifications, and the camera hash remained unchanged. Differences
are pixel differences, not proof of realism or full fidelity.
