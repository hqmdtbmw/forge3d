# glTF/GLB source inventory and real-asset gate

`forge.gltf_inventory` inventories a source before any conversion. It hashes
the source and each unique external core resource, counts geometry, material,
rig, animation and scene features, records embedded resources, and reports
unknown extensions/chunks. It does not render or reconstruct the asset.

```sh
python -m forge.gltf_inventory path/to/scene.gltf --asset-root path/to/project --out inventory.json
python -m pytest -q tests/test_gltf_inventory.py
```

Relative URIs are resolved under the selected asset root, not fetched over
the network. Data URIs, GLB BIN chunks and buffer-view images are counted
without double-counting embedded bytes. External resources are streamed and
hashed once per canonical path. Unsafe paths, malformed containers, invalid
buffer ranges and unsupported URI schemes fail explicitly. Missing files
produce an incomplete inventory and exit 1. Malformed input exits 2.

This is not a full Khronos validator: accessors, geometry, image decoding,
animation semantics and extension-specific resources need separate validation.
An extension may introduce additional resources, so
`extension_resources_verified` is false whenever extensions or unknown GLB
chunks are present. `full_asset_fidelity_verified` is always false.
JSON and embedded data have explicit memory budgets; external bytes stream.
Use a read-only isolated root when processing untrusted files concurrently.

## Reproduce the real-source check

The pinned [Flight Helmet asset](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/FlightHelmet)
is listed as CC0-1.0 in its [license file](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/FlightHelmet/LICENSE.md).
Its metadata is CC-BY-4.0. The repository does not bundle its model or textures.

```sh
git init flighthelmet-source
git -C flighthelmet-source remote add origin https://github.com/KhronosGroup/glTF-Sample-Assets.git
git -C flighthelmet-source sparse-checkout init --cone
git -C flighthelmet-source sparse-checkout set Models/FlightHelmet/glTF
git -C flighthelmet-source fetch --depth 1 --filter=blob:none origin 6927e3f720516e33929f0361d564a2c075f4b3d2
git -C flighthelmet-source checkout --detach FETCH_HEAD
python -m examples.check_flighthelmet flighthelmet-source/Models/FlightHelmet/glTF/FlightHelmet.gltf
```

The recorded run in `benchmarks/results/flighthelmet-inventory.json` saw
48,392,569 unique delivered bytes: 18,698 source JSON bytes and 48,373,871
external bytes, including 15 images and one geometry buffer. The checker
compares the full inventory digest to the pinned source manifest
`benchmarks/flighthelmet-source.json`. The asset declares
`KHR_materials_transmission`, which remains an extension-specific verification
gate. This is a real PBR source baseline, not a 10 GB test or a compression win.

Next: decode and reconstruct material channels and geometry, retain a residual
when needed, and compare held-out views and editable export against the
original. Add animated/rigged, larger licensed assets and actual device runs.
The inventory is the input to those experiments, not a substitute for them.
