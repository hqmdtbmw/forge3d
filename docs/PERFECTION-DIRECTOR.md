# FORGE Perfection Director v0.3 — the engine puts it together itself

Daniel's law: **absolute realism, and the engine knows how to put things
together itself.** The user / small model does NOT need arranging, lighting,
camera or material skill. They supply semantic intent; the director supplies
the craft, proves it with defect detection, and repairs until the gate passes.

```
intent ──► detect defects ──► arrange ──► materials ──► camera ──► lighting
              ▲                                                    │
              └──────── re-detect after every stage ◄──────────────┘
                        gate: score ≥ 92, zero critical, zero major
```

Code: `src/perfection.js` (zero deps beyond FORGE `physics.js`,
`materials.js`, `hyperreal.js`). Tests: `node tests/perfection.test.js`.
Proof: `node src/perfection.js proof scenes/naive-bad.json proofs/v03`.

## What the small model writes (all of it)

```json
{ "intent": "a big steel bolt with a nut threaded on it and a wrench gripping
             the nut, loose washers and a gear on a metal plate, dramatic
             studio product photo, machined hardware macro",
  "mood": "dramatic studio", "hero": "bolt",
  "parts": [ {"id":"bolt","kind":"bolt","role":"hero","at":[-0.05,0.16,0.02],
              "length":0.22,"r":0.02,"rot":[0,10,25],"color":"#aaaaaa","material":"metal"},
             {"id":"nut","kind":"nut","at":[0.03,0.10,-0.03],"r":0.018,
              "relation":"threadedOn:bolt"}, … ],
  "camera": {"at":[0.9,0.15,0.25],"look":[0.3,0.3,0],"fov":70},
  "lights": [{"type":"point","at":[0,2,0],"power":5}] }
```

That is `scenes/naive-bad.json` — deliberately the way a small model writes
it: floating tilted bolt, nut 2× too small and missing the bolt axis, wrench
sunk into the plate far from the nut, a giant washer overlapping a sunk loose
nut and the gear, flat greys everywhere, 70° off-centre camera, one dim point
light. The director's job is to make *that* into a flagship frame without
asking the model (or Daniel) for any craft decisions.

## The five solvers

**1. Defect detection** (`detectDefects`) — one detector, run identically
before and after, so the before/after numbers cannot be gamed. Categories
mirror the reality rubric: contact (via `physics.analyze` — floating, sunk,
interpenetration; joined assemblies are transitively exempt, a wrench ring
around a nut legitimately surrounds the shank), scale (vs canonical hardware
ratios + joined-alignment: nut coaxial, ring centred), material (bare colour,
naive word, un-bevelled, solid nut, smooth shank), camera (crop, fill,
thirds, lens, aperture), lighting (light-story count, softbox presence,
exposure estimate), composition (prop occlusion of the hero). Severity:
critical breaks reality, major reads as CG, minor is polish. Category scores
0–100, weighted overall.

**2. Auto-arrangement** (`arrange`) — the composition solver. Support surface
re-datumed (plate top = y=0, sized to subject); every part rescaled to
canonical real proportions keyed to hero length L (hex across-corners
≈1.85× nominal diameter, nut height, washer OD, spanner length — corrections
logged); hero built as a mechanism: bolt yaw candidate-scored for the screen
diagonal, axis parallel to the plate at nut-apothem height so hex flats are
in exact contact, nut coaxial at 68% of bolt length on the threaded section,
wrench ring centred on the nut with handle angle chosen from scored
candidates (rise + diagonal + in-frame); loose props slotted by grid
candidate search (hero-segment clearance, mutual separation, plate edge
margin, alternating foreground/background depth layers, left/right balance,
thirds), washers stack; then `physics.autoRepair` as safety net and
`physics.analyze` as proof — score 100, nothing floating or interpenetrating,
before the scene may proceed. Joined parts ride rigidly if physics nudges
the assembly.

**3. Auto camera** (`solveCamera`) — hero-angle search over azimuth ×
elevation × focal (30–46°) × distance × look-offset (~13,500 candidates on
the proof scene). Cropped-hero candidates are hard-rejected; the rest are
scored on measured projection: hero frame fill (target ~74% of height),
frame margins, rule-of-thirds, prop occlusion of the hero box, bolt-axis
screen length (a foreshortened hero loses), elevation sanity; prop cropping
is a mild penalty (foreground crop can be intentional). Aperture is solved
from subject scale + measured depth spread, focus on the hero — macro DOF,
not infinite CG sharpness. Report carries the winner's score breakdown and
the runner-up, so the choice is inspectable, never vibes.

**4. Auto lighting** (`solveLighting`) — one light story per scene, selected
by mood keywords (`dramaticStudio`, `brightProduct`, `goldenWorkshop`,
`studioHero`), built *around the solved camera* so modelling always works:
softbox key, strip rim (the long reflection that makes metal read as metal),
top fill, warm practical. Absolute power is solved from subject radius to a
photographic exposure target; key/fill contrast is a mood decision recorded
in the report. Backdrop (cyclorama) and world light come with the rig.

**5. Auto material/detail escalation** (`escalateMaterials`) — bare colour or
naive word ("grey", "shiny", "gold") maps to a `materials.js` PBR material
with micro-detail (anisotropic brushing, wear, dirt, rough_var), bevels from
`physics.autoBevelParams`, and engine-added detail the model cannot author:
real helical V-thread + washer face + chamfered tip, through-bore with
countersink chamfers on every nut, counterbored plate holes, oil sheen,
curled shavings, engraved wrench marking, cyclorama instead of void. Two
library-pattern materials (`brassGear`, `scarredPlate`) live in
`perfection.js` because lane A may not edit `materials.js`; same
micro-detail validation rule applies.

**Repair loop** (`direct`) — stages run in dependency order only while their
defect categories are open; re-detect after each; verify/repair rounds if
anything remains; stop at the gate (overall ≥ 92, zero critical, zero major)
or max rounds, reporting honestly either way. Structured report: before/after
defect lists + counts + category scores, per-round defect/score trajectory,
arrangement log + scale corrections + slots, camera winner + breakdown,
lighting rig + story + exposure + contrast, material escalations, directed
parts. Deterministic: same intent in = same directed scene out (tested).

**Compile** — `compileAfter` emits the Bob `.pipe` from arranged transforms
(detailed per-kind generators; generic parts via `hyperreal.compilePart`),
`compileBefore` compiles the naive spec literally (flat colour, solid nut,
smooth shank, naive camera/light) so the proof comparison hides nothing.
Director-internal coordinates are Y-up metres (physics convention); Bob is
Z-up, `bob = (x, −z, y)`.

## Proof: naive-bad → directed flagship

`scenes/naive-bad.json` (1,678 B) → `proofs/v03/director-before.png`
(as-is, 1920×1080, spp 4, 24.3 s) vs
`proofs/v03/director-after.png` (directed, 1920×1080, spp 28, 562.2 s,
Bob path tracer, shared-VM CPU). Director compute: 2.4 s. Render wall times
were measured while every v0.3 lane rendered concurrently (load average
peaked at 21.6; total proof CPU user time 3m55s vs 9m51s wall), so they are
contention-inflated upper bounds, not clean-machine costs. Directed recipe
JSON: 4,068 B.

| | Before (naive) | After (directed) |
|---|---|---|
| Defects | 42 (13 critical / 21 major / 8 minor) | 0 (0 / 0 / 0) |
| Detector score | 21/100 | 100/100 |
| Repair rounds | — | 4 (arrangement → materials → camera → lighting) |
| Camera | fov 70, off-centre, no aperture | az 28° el 34° fov 46, fill 67% of frame height, aperture 0.0114 m |
| Lighting | 1 dim point | dramaticStudio rig, exposure 44 (target hit), key/fill 2.63 |

Honest reality scores (inspected full-size, 5 categories × 0–2, reality
rubric — internal detector scores above are diagnostics, never reality):

| Frame | Geometry | Material | Light | Physics | Camera | **Total** |
|---|---:|---:|---:|---:|---:|---:|
| Before | 0.5 | 0 | 0.25 | 0 | 0.25 | **1.0/10** |
| After | 1.5 | 1.25 | 1.5 | 1.75 | 1.25 | **7.25/10** |

Defects that remain in the after frame (the work queue, not marketing):
plate foreground (bottom-right) still emptier than a real product
frame would allow; wrench handle reads as a flat chrome slab with a blown
softbox strip and the engraved "24" sits sideways/small; bolt tip face is a
flat disc and the shank is mirror-smooth between thread runs; shavings still
read slightly as bright wire hooks; brass gear is a touch saturated; washers
go near-black; DOF is weaker than true macro (foreground gear too sharp);
oil sheen edge is still a clean ellipse. Contact, coaxial assembly, thread,
bores, whole-wrench framing and softbox reflections are the wins — no
floating, sinking, interpenetration or cropping anywhere in frame.

## Next challenges to solve (no limits — every limit is a challenge to debunk)

Daniel's law, locked 2027-01-01: **no limits.** Anything that looks like a
limit is an engineering challenge to solve and debunk, never a roadblock.
The items below are the current work queue with their solving technology,
not boundaries.

- **Hardware-macro is the proven lane.** Canonical ratios, detail generators
  and slot composition are tuned for machined hardware/product macro — the
  subject class that can honestly reach high quality today. Generic
  box/sphere/cylinder product intent directs correctly (arranged, framed,
  lit, escalated — tested), but there is no canonical-ratio or detail
  knowledge for arbitrary subjects yet, and no human/organic/room-scale
  composition solver. That is the next lane, not a claim made here.
- **Arrangement is 2.5D composition on one support surface** with a hero
  assembly + loose props. No stacking towers, no leaning/rolling dynamics,
  no multi-surface rooms; physics bodies are AABB approximations (hex-flat
  resting height is modelled, yawed footprints are approximated).
- **Camera/light scoring is geometric, not perceptual.** Fill/thirds/
  occlusion/exposure are measured; whether the frame *sings* is still judged
  by inspecting the render. The detector cannot see denoiser smear, blown
  highlights or a marking that reads wrong — the proof scores above come
  from human inspection of the actual pixels.
- **Exposure model is an order-of-magnitude solver** (Σ power/d²), calibrated
  against the v0.2 mechanism proof, not a radiometric simulation.
- The before frame is the naive spec compiled literally at spp 4; the after
  frame at spp 28 — the comparison is craft + detail + light transport, and
  the spp difference is stated rather than hidden.
