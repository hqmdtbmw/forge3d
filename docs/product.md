# Automatic CRR inspection preview

Run from the repository root with Python 3.10+.

```python
from pathlib import Path
from forge.product import preview

shot = preview(Path("examples/drilled.crr.json").read_text())
if shot.passed:
    Path("inspection.ppm").write_bytes(shot.ppm)
else:
    print(shot.defects)
print(shot.history, shot.seconds)
```

Pass one or more CRR strings in display order. Source solids remain unchanged.
Conservative bounds separate parts along X and align lower bounds on Y.
Cut-away bottoms can still float. This is an inspection layout, with no
dynamic stability claim. A front or overhead orthographic camera, neutral
diffuse finish, fill and camera-relative key provide a repeatable preview.
The renderer uses the original ray intersections and cut normals.

The local gate requires at least nine pixels per part, a clear border,
65–90% frame fill, mean linear foreground intensity 0.25–0.55, no clipped
foreground and completion within the budget (checked after work).
For a single centered through-cylinder cut in a box, the central ray must
see through. Exposure can be corrected once per view. Unresolved defects
trigger the overhead retry and then block acceptance. A failed result
retains diagnostic pixels. Only publish previews that pass.

Run `python -B -m unittest discover -s tests`. The test independently
checks every pixel of a drilled part against a dimensioned planar drawing.
This fixture is public. It is not a held-out reference. The binary preview
gate cannot award a production Reality Score. That requires independent
measurements, a real capture, intent checks and the shared cost gate.
