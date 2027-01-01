# CRR v1 solid subset

From the repository root, run `python -B -m unittest discover -s tests`.
The compiler uses Python 3.10+ and the standard library.

```python
from pathlib import Path
from forge.crr import compile_recipe

part = compile_recipe(Path("examples/drilled.crr.json").read_text())
assert part.hit((0, 1, 0), (0, -1, 0)) is None  # through the bore
print(part.boundaries((0, 0, 0), (1, 0, 0)))
```

Each JSON document has integer `version` 1 and a single `solid`.
Every node has an `op` and exactly the listed fields.

| op | fields |
|---|---|
| sphere | center, radius |
| box | center, size (full axis lengths) |
| cylinder | center, radius, height (capped along Y) |
| union, intersection, difference | left, right (solid nodes, difference removes right from left) |

Coordinates are XYZ triples in metres. Dimensions must be positive.
Compilation validates the tree and captures each shape's parameters.
Queries evaluate only the requested line and skip right subtrees where
an empty left operand determines the answer.

Boundaries alternate entry and exit with outward unit normals at
`origin + t * direction`. Unit directions give distances in metres.
The default hit threshold is strictly above 1e-6 in parameter space.
Zero-length tangent intervals are omitted. Lines lying on planar faces
include the face. Exactly equal crossings are combined. Nearly coincident
surfaces can leave floating-point slivers. Use ordinary product scales.
These closed primitives do not establish manifold topology for arbitrary
Boolean combinations or provide continuous collision detection.

With PR #3 present, run `python -m examples.check_furnace` to substitute
CRR ray hits in its grey-sphere tracer and compare all channels with the
original analytic reference. This isolates intersections. It retains the
baseline sphere normals and does not measure real-photo fidelity.
