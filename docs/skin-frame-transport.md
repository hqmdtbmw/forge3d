# iBOGin Labs: skinned surface-frame transport

Canonical skin bindings can use identified meshes with authored normals and
tangents. `evaluate_world(graph, blobs=journal.blobs)` projects posed positions
and derived shading streams. Source geometry, UVs, colours, material nodes,
rigs and motion remain separate. A changing frame requires an explicit
verified blob store; it never silently reuses stale normals. Pure translation
shares the original streams.

For each triangle, the backend constructs the local deformation differential
from its two edges and oriented unit normal. It averages differentials at
vertices with rest-area weights. Normals transform by inverse-transpose;
tangents by the differential. Both are normalized. The authored angle between
normal and tangent is preserved under rigid motion, rather than silently
"repairing" source attributes. Surface sampling orthogonalizes its shading
basis separately. Collapsed triangles, singular frames and missing blobs fail.

This is a discrete approximation. It does not solve cloth dynamics,
self-intersection, anatomical inference or contact, and does not certify
continuous motion. Existing journals pin their engine source and must be
opened with that version; never silently reinterpret history.

The pinned [SciFi Helmet study](../benchmarks/results/gltf-seed/scifi-skin-frames.json)
uses a synthetic rigid axis-angle pose on the real CC0 mesh. It checks vector
transport, handedness, UV identity and collapse rejection. The source itself
has nonorthogonal normal/tangent pairs (maximum absolute dot ~0.999); the
study independently unpacks the original glTF accessors, records that fact
and tests drift rather than hiding it.

```sh
python -m forge.measure_skin_frames \
  --source-root gltf-samples/Models/SciFiHelmet/glTF --out skin-study.json
```

Physical timed-instant and realism remain FAIL. The local transport time is
not a display timing or a frontier-model comparison.
