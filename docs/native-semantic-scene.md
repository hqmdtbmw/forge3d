# Native semantic scene adapter

This adapter consumes the explicit C++ query ABI from [PR #16](https://github.com/hqmdtbmw/forge3d/pull/16).
It keeps the semantic graph, stable instance/material IDs, camera and environment
as the source of truth. Finite solids use the native CSG narrow phase; unbounded
planes retain the exact analytic plane path. Both paths preserve graph traversal
order for equal-distance hits. Native errors are surfaced, not silently replaced
with a different renderer.

Build the trusted library explicitly after integrating #16:

```sh
python -m forge.build_native --out /tmp/forge-query.so
python -m forge.measure_native_scene --library /tmp/forge-query.so --runs 20 --json native-preview.json
```

On Windows choose a writable `.dll` path and an installed C++ compiler. There
is no automatic download, build or cached binary load. A caller can construct
`NativeSemanticScene(graph, library)` and pass it to the existing renderer.

The benchmark compares warm CPU direct-light preview against the Python graph
on the same source, camera and resolution. It records all samples, source and
library hashes, hit IDs, depth and linear-pixel differences. It does not measure
screen presentation, physical devices, energy, final realism, or a frontier
model. Native integration tests require #16; the scalar-oracle adapter test
runs independently. Path-traced parity is a separate test, not inferred from
direct-light preview parity.
