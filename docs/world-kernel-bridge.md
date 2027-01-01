# iBOGin Labs: #25 world package bridge

The canonical semantic kernel from #38 can import the existing
`forge.world-graph/1` package after #25 is integrated:

```python
from forge.world_kernel_bridge import import_world, export_world
from forge.kernel_transactions import zoom

world = import_world("/path/to/verified/world-package")
edit = zoom(world, 1.25)  # canonical Z-up lens camera, not a copied camera
export_world(edit.graph, "/path/to/verified/world-package", "/path/to/new-package")
```

Import verifies the legacy graph and content-addressed NPY bytes. It preserves
source, terrain, water, cover, vegetation, rocks, material, physical-sky and
camera identity and dependency order. NPY payloads remain immutable references
to the existing asset store, not a second editable scene. Edits are made on
the canonical graph. Export materializes a new compatibility view, validates
its objects, checks array domains, and refuses unknown nodes, changed dependency
topology, unsupported attribute changes or nonzero time (the old format has no
timeline). It never overwrites the source.

The old package uses local XY, Z-up coordinates and a lens in millimetres.
Those are retained without guessing a sensor size or converting to the
Y-up analytic renderer. The analytic renderer rejects this stage; it does not
silently show a substitute. A compatible #25 backend must consume the exported
view and verify its own features and losses. This is a data round trip, not
native terrain rendering, physical capture, or a realism pass.

Tests use a tiny synthetic #25 package to compare unchanged and edited exports
with independently executed #25 attribute edits. Real USGS data, physical
presentation, held-out visual quality and performance still require separate
evidence.

## Composition

A `composition` stage can reference the imported layer set and separately
addressable character geometry groups under the same world root. It requires
an explicit `z-up-metres` declaration and the matching physical camera/sky;
no implicit axis conversion is performed. The #25 exporter rejects composed
worlds instead of silently dropping the extra parts. The analytic renderer
also rejects the composed stage until a compatible multi-layer backend
implements it. The composition is a semantic handoff, not a rendered proof.
