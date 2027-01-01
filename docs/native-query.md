# Native analytic scene queries (ABI v1)

The optional C++17 kernel executes the same sphere, box, capped-cylinder and
ordered CSG boundary operations as CRR v1. The Python scene graph is the
authority for stable IDs, type validation, transforms and dependency reuse.
The native kernel accepts a topologically ordered typed IR and batches rays
through a C ABI. No GPU, third-party native library, or automatic compiler
download is required.

## Build and run

On Linux or macOS with a C++17 compiler:

```sh
python -m forge.build_native --out /tmp/libforge_query.so
python -m forge.graph_render examples/semantic-scene.json \
  --native-library /tmp/libforge_query.so --out preview.png
python -m forge.measure_native examples/semantic-scene.json \
  --library /tmp/libforge_query.so --width 160 --height 120 --repeats 5
python -m pytest -q tests/test_native_query.py
```

On Windows, open a Visual Studio Developer Command Prompt and use:

```bat
python -m forge.build_native --compiler cl --out "%TEMP%\forge_query.dll"
python -m forge.graph_render examples/semantic-scene.json --native-library "%TEMP%\forge_query.dll" --out preview.png
python -m forge.measure_native examples/semantic-scene.json --library "%TEMP%\forge_query.dll"
```

Only load a library built from trusted source for the matching platform.
Loading a native library executes native code. No binary is bundled.
The default renderer remains the Python reference unless the caller explicitly
selects a library. Build fails rather than overwriting an existing output
unless `--force` is supplied.

## Equivalence and scope

The kernel emits the first boundary above the requested ray parameter, or
the boundary closest to zero for normal recovery. Coincident crossings are
processed together, with deterministic operand ordering. Misses return
infinite distance and a zero normal. The wrapper raises on invalid numeric
ranges, malformed graphs or exceeded event budgets rather than silently
substituting a different answer. Geometry is restricted to finite coordinates
and dimensions within the v1 numeric envelope; this is a reference-scale
kernel, not an arbitrary-precision geometric predicate system.

Tests compare primitive and CSG hit distances and normals with the Python
oracle on seeded rays at several scales, compare preview pixels and a small
path trace, and exercise invalid inputs. CI includes a Windows compiler/build
job and a Linux build. The Windows job must actually run before a Windows
compatibility claim is made.

The benchmark separates warm ray-query and full direct-light-preview CPU
time, reports p50/p95 and checks hit IDs, distance and linear pixel error.
The checked-in cloud result is a 160x120, two-instance, five-repeat sample,
not a sustained frame-rate, energy, physical handset or 10 GB asset result.
Preview and path lighting remain different; the test compares native and
Python versions of the same renderer.

Next: native BVH over large instance sets, SIMD/packet scheduling, bounded
resource-aware execution, device profiles and independent replay gates.
