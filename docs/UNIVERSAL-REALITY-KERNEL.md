# Universal Reality Kernel — anti-fragmentation law

Daniel's correction (1 Jan 2027): examples are probes, never scope. A cloth
video does not mean "build cloth theory"; zooming into a character does not
mean "build mountains". If a surprise noun — skyscraper, anything — needs
retraining or new per-thing code, the engine has failed and the work is
fragmented. Every lesson (cloth tearing/wicking, alive-by-default,
infinite zoom, instant render, semantic parts) must live in shared
primitives that apply to everything.

## One pipeline for any noun (`src/reality-kernel.js`)

1. **Feature inference** — medium, agency, topology, scale, energy,
   material family, support, viewpoint, inferred from morphology
   (sky-scraper, sub-marine, bake-ery, wrist-watch), modifiers (interior,
   floating, underwater, ancient, tiny) and broad semantic fields
   (living beings, structures, vehicles, instruments, landforms…).
   Fields are dictionary knowledge: they contribute features, never
   select construction code. There are no builder branches keyed to
   individual nouns; the test suite asserts this in source.
2. **Universal part grammar** — every entity always gets every role:
   support, body, skin, interior, opening, circulation, energy,
   sensing/control, articulation, surface, contents, environment,
   microstructure. A glacier has circulation (meltwater) and failure
   modes (calve); a watch has contents (jewels) and sensing (hands).
3. **Shared topologies** — vertical-stack, hull, room, organism,
   branching, layered-field, network-place, radial-mechanism, resonator,
   articulated, solid-object. Topology only arranges the roles in space
   from shared primitives; composition rules resolve modifiers
   (underwater + bakery = a room in the sea, not a submarine;
   clockwork + lighthouse = a structure with a mechanism, not a watch).
4. **Material truth → physics** — one matter table (density, stiffness,
   wetness mode, thermal expansion, ageing, failure modes) drives mass
   (shape × fill, hollow things are not solid), weight, support reaction,
   buoyancy, wind load, joint limits, collision proxy.
5. **Alive by default** — `src/alive.js` enlivens everything; articulation,
   energy, skin and surface carry visible life tracks (gears turn, fingers
   curl, branches sway). Dead output fails the gate.
6. **Scale ladder** — context → whole → part → surface → microstructure →
   molecular → atomic, sizes derived from the entity, detail regenerating
   sharp and alive at every rung (9.5–14.5 orders of magnitude measured).
7. **Whole + instant** — semantic whole (all sides + interior, never
   modelled per view), orbit/front/back/top renders are distinct,
   edit and animation change the frame live, first frame exists at
   creation. Camera anywhere, nobody waits.

## Surprise proof (measured, shared VM under parallel-lane load)

`forge surprise` / `tests/reality-kernel.test.js` /
`proofs/reality-kernel/report.json`:

- **18/18 pass**: skyscraper, submarine, bakery interior, elephant,
  wristwatch interior, coral reef, airport, violin, glacier, robot hand,
  plus unseen compositions — floating glass library, underwater bakery,
  zorblax (invented noun), ancient clockwork lighthouse, tiny desert
  observatory, singing crystal cave, quantum teapot, haunted elevator.
- 11 shared topologies cover all 18; zero boxes; full 13-role grammar,
  alive coverage 1.0, physics, zoom, orbit, live edit/animate on every row.
- Median build **~75ms**, median first frame **~114–182ms** across runs
  (192×108 preview tier, contended shared VM).
- **Lexicon-disabled proof**: with semantic fields off, the same surprise
  nouns still pass the full structural audit as unknown solid objects.
  Knowledge refines; grammar carries. That is the anti-fragmentation
  guarantee — a new noun never needs new code to be a complete, alive,
  physical, zoomable, orbitable, instantly rendered thing.

## Honest state

Preview renders (`proofs/reality-kernel/*.png`, inspected full-size) are
schematic low-poly, roughly 3–4/10 visually: elephant, watch interior,
coral, submarine and robot hand are recognisable, none is photoreal.
This kernel proves general understanding and the shared-grammar
architecture; hyperreal beauty remains the beauty lanes' gate, and the
kernel's entities are the semantic substrate those lanes must render —
for any noun, not per-example scenes.

## Next challenges

- Learned vision/semantics to refine inference beyond morphology+fields
  (identity, exact proportions from reference) without per-thing code.
- Beauty-tier rendering exists generically (`src/kernel-beauty.js`,
  docs/KERNEL-BEAUTY.md): any entity, instant/draft/final, 12/12 surprise
  gate. Next: sub-second instant + draft honestly at 8+.
- Richer topology composition (nested entities: airport containing
  aircraft containing passengers) via recursive grammar.
- Real-device timing calibration (Daniel's laptop, budget phone).
