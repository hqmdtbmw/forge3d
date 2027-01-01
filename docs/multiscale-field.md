# iBOGin Labs: semantic multiscale field

The canonical graph can attach a `detail_layer` to one existing heightfield
in a composed world. It references a `field` node rather than copying terrain.
The operation is additive height in metres. A target must implement the
original layer, field, continuous filter and detail operation; the feature
inventory exposes all four. Duplicate overlays or overlays targeting a layer
outside the base set are rejected.

`forge.multiscale.sample_field` evaluates seeded 2D value-noise fBm in
world-space decimal coordinates. Each octave is a deterministic lattice
interpolation with quintic fade and analytic spatial derivatives. The
sample-footprint filter fades an octave from zero at two pixels per cell to
full weight at four; it does not switch a whole object at a camera threshold.
Thus the *field* is continuous across tile and octave boundaries, provided
neighbors use the same global coordinates, seed, footprint and algorithm.
The returned gradient can drive a compatible displacement normal. The first
octave amplitude is in metres; subsequent amplitudes use the Hurst exponent.

```python
from forge.scenegraph import compile_graph
from forge.multiscale import sample_field
graph = compile_graph(open("examples/semantic-multiscale.json").read())
sample = sample_field(graph, "field", "100000000000000000000.125",
                      "-2.75", "0.001", max_octaves=128)
print(sample.height_m, sample.gradient, sample.octaves)
```

Decimal strings preserve coordinate detail that binary64 would lose at a
large origin. The footprint determines the required octave count. A budget
overflow is an error, not a silent low-detail fallback. Current safety
budgets and decimal precision are finite; a distributed hierarchical evaluator
is needed beyond them. The same sample is independent of the allowed octave
budget when both budgets suffice. This does not by itself implement a
universe-scale renderer, crack-free tessellation, camera-relative GPU
arithmetic, seamless texture residency or actual physical display.

```sh
python -m pytest -q tests/test_multiscale_field.py
python -m forge.measure_multiscale --runs 100 --json field-cpu.json
```

The checked-in report is a synthetic CPU field diagnostic at 3, 12 and 32
octaves. It does not measure rendered images, end-to-end camera latency,
hardware energy or frontier models. The next backend must consume this field
without replacing the base layer, synchronize edge samples/LOD transitions,
and independently test rendered held-out zoom paths and physical timing.
