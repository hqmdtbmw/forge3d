# iBOGin Labs: static glTF seed ingestion

The adapter converts a static triangle glTF/GLB into editable FORGE surface,
material and instance nodes. It reads only the caller-selected asset root,
checks the complete core resource inventory, and copies the original source
and resources verbatim into a replayable bundle. It does not fetch URLs.
The [inventory](https://github.com/hqmdtbmw/forge3d/pull/17) and confined
asset reader are reused from the earlier compiler work.

```sh
python -m forge.gltf_seed /data/model.gltf --asset-root /data --out /data/seed
python -m forge.gltf_seed /data/model.gltf --asset-root /data --out /data/diagnostic \
  --allow-source-only
```

The first command rejects any unrepresented feature. The second explicitly
permits a **geometry diagnostic** while preserving the original bytes and
recording each protected source-only feature in `evidence.json`. It is not a
full-fidelity conversion. The output directory contains `source/`, `scene.json`
and `evidence.json`; `verify_bundle` reimports and checks the graph and evidence
against the source. Pin the evidence hash separately if integrity against an
untrusted bundle matters; it is not a signature.

The importer handles static indexed/nonindexed triangle primitives, interleaved
position/index accessors, shared meshes and affine node transforms. Linear
transforms and source hierarchy are baked/flattened only with an explicit loss
record. An independent world-space check verifies positions, winding and
instance bindings. Sparse accessors, extensions, skins, animation, morphs and
non-triangle primitives are rejected rather than silently flattened.

Normals, tangents, UVs, texture maps, non-default PBR properties and other
unsupported appearance data remain **only in the original source bundle**.
They are not connected to the renderer by this adapter. The output does not
certify identity, visual fidelity, production readiness or a learned
image-to-3D model. Full PBR/vertex-stream binding and held-out render parity
are the next gates.

## Reproduce the pinned study

The [SciFi Helmet model](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/SciFiHelmet)
is [CC0-1.0](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/SciFiHelmet/LICENSE.md).
The source and texture hashes are pinned in `forge.measure_gltf_seed`. The
[study](../benchmarks/results/gltf-seed/scifi-helmet.json) contains measured
geometry parity and the explicit loss list. Model files are not bundled in
the repository.

```sh
git init gltf-samples
git -C gltf-samples remote add origin https://github.com/KhronosGroup/glTF-Sample-Assets.git
git -C gltf-samples sparse-checkout init --cone
git -C gltf-samples sparse-checkout set Models/SciFiHelmet
git -C gltf-samples fetch --depth 1 --filter=blob:none origin 6927e3f720516e33929f0361d564a2c075f4b3d2
git -C gltf-samples checkout --detach FETCH_HEAD
python -m forge.measure_gltf_seed --source-root gltf-samples/Models/SciFiHelmet/glTF --out study.json
```

Physical timed-instant, realism and full appearance remain **FAIL**.
