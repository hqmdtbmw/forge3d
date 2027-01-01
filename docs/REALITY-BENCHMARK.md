# FORGE Reality Benchmark — real-life simulation tests

Daniel's law (v0.2): **testing must be REAL-LIFE SIMULATION tests —
simulating reality at 100% realism, cheap. Not stylised scenes.**

This suite is the measuring instrument for that law. Every FORGE render
that claims progress is scored against a real photo/video frame of the
same class of scene, in a blind side-by-side, on a 0–10 scale where
**10 = indistinguishable from reality**. Cost is measured on the same
row, because the claim is not just "real" but "real, cheap".

Harness: `src/reality.js` (zero-dep CommonJS). Tests: `tests/reality.test.js`
(`node tests/reality.test.js`). This document is the protocol; the code
enforces what it can (validation, anti-inflation, gate arithmetic) and
the rest is scorer discipline.

## Why the old scores do not count here

`docs/BENCHMARKS.md` scored v0.1 rain-drain **6.5/10** — as a stylised
scene, against other stylised scenes. Daniel scored the same image
**"2%"** — as reality. Both numbers are honest; they measure different
things. This benchmark only ever reports the second kind. A scene can
be a beautiful diagram of rain and still score 2/10 here, because
nobody would mistake it for a photograph of a street. Internal engine
scores (`forge check`, director rubric) are diagnostics, never
benchmark results.

## The rubric: 5 categories × 0–2 = /10

Each test is scored in five categories, quarter steps allowed
(0, 0.25, … 2). Anchors are the same for every test; the per-test cues
below say what to look at.

| Category | Question | 0 | 1 | 2 |
|---|---|---|---|---|
| **Geometry truth** | Shapes, proportions, scale, edge wear, micro-detail match the real object? | Wrong/absent shapes; toy proportions | Recognisable, clearly modelled | Indistinguishable at 1080p |
| **Material truth** | Surface response matches the real substance? | Flat colour / plastic | Right family, wrong response | Correct roughness, metalness, translucency, wetness, dirt |
| **Light truth** | Direction, falloff, bounce, shadow, reflection, exposure match a real camera there? | Flat or fake lighting | Plausible, visibly CG | Photographic |
| **Physics truth** | Contact, gravity, flow, deformation, motion obey the real world? | Floats, sinks, interpenetrates, wrong flow | Right direction, wrong behaviour | Nothing to catch |
| **Camera truth** | Lens, DOF, motion blur, noise, framing match a real frame? | Game/toy camera | Plausible framing, CG sharpness | Reads as a phone/photo frame |

**Anti-inflation rule (enforced in code):** any category scored below 2
must carry a written defect list naming what is fake; a category scored
2 must have an empty defect list. No defect list, no score. The defect
list is the work queue for the next version — a score without defects
is marketing.

## The 8 tests

Each test recreates a class of real-life frame. The reference is a
*class*, not one specific photo, so hidden variants (below) can swap
the exact scene without changing what is measured. Every test is a
short motion clip (4–5 s), scored on the clip plus three extracted
frames (start / middle / end); a still-only pass is not a pass, because
physics truth lives in motion. Render at native 1920×1080 (or
1080×1920 vertical) — 720p is rejected by the harness.

### 1. Rain-drain street (`rain-drain-street`)
- **Reference frame:** phone photo/video, eye level (~1.6 m), along a
  wet city street in steady rain at dusk: kerb and gutter foreground, a
  storm drain grate taking a visible stream, one pedestrian with an
  umbrella, lit windows and a street lamp behind.
- **Truth cues:** asphalt darkened by wetness with aggregate texture and
  worn markings; puddles irregular, mirroring sky/lamp at grazing
  angles, carrying expanding rain rings; gutter water a connected
  stream flowing downhill into the grate with foam/debris at the bars;
  rain streaks varying with depth, splash crowns, drips off the
  umbrella edge; buildings grounded with human-scale shopfronts.
- **Motion:** rain falls, stream runs to grate, pedestrian takes two steps.

### 2. Mechanism macro (`mechanism-macro`)
- **Reference frame:** macro product video (Infinite Desk class): steel
  bolt, hex nut and wrench filling the frame on a workbench, shallow
  DOF, nut mid-tighten, wrench engaged on the flats.
- **Truth cues:** true helical V-thread with crest/root flats (not a
  coil); chamfered hex edges, stamped markings, machining lines, edge
  wear; anisotropic brushed steel, oil sheen in thread roots; wrench
  jaws contacting flats exactly — no interpenetration, no gap; macro
  focus plane on the nut with fore/aft falloff.
- **Motion:** wrench strains → nut breaks free → nut seats and stops;
  nut advances along the thread pitch as it turns.

### 3. Human portrait / action (`human-portrait-action`)
- **Reference frame:** real photo/video of a person mid-action outdoors
  (walking, lifting, gripping a tool), face and hands visible, ordinary
  clothes, daylight.
- **Truth cues:** anatomy and balance; skin subsurface warmth, eyes with
  wet speculars and catchlights; hair/cloth folding and following the
  body, seams and thickness; hands actually gripping (fingers wrap,
  knuckles flex, contact shadow); feet planted, no floating or skating.
- **Motion:** walk/grip/lift with cloth and hair follow-through.
- This is the hardest test in the suite and is expected to lag the
  others for many versions. That is information, not failure.

### 4. Water pouring (`water-pouring`)
- **Reference frame:** slow-motion phone video: water poured from a jug
  into a glass on a kitchen counter, stream mid-air, glass half full,
  splash and bubbles at the surface.
- **Truth cues:** stream narrowing as it accelerates, held by surface
  tension, then breaking into droplets; refraction bending the
  background, caustics on the counter; impact splash, rising bubbles,
  meniscus, swirling surface; droplets on the glass, wet ring on the
  counter; glass with real thickness and a heavy base.
- **Motion:** pour starts → splash and bubbles → pour stops, surface settles.

### 5. Fire (`fire`)
- **Reference frame:** night photo/video of a small campfire or candle
  cluster: flames over logs/wick, embers, smoke into dark air,
  surroundings lit by firelight.
- **Truth cues:** teardrop flame tongues detaching and vanishing, blue
  root at the fuel, yellow-white core; flickering orange falloff on
  ground/logs; embers glowing and pulsing, sparks on ballistic paths
  cooling as they rise; smoke soft, self-shadowed, lit from below,
  curling with air; fuel charred and cracked with glowing cracks.
- **Motion:** flames flicker/detach, sparks rise, smoke curls away.

### 6. Cloth drape (`cloth-drape`)
- **Reference frame:** cloth in the real world — flag/garment in wind or
  fabric draped over a chair/table edge, daylight.
- **Truth cues:** multi-scale folds (large drape curves + small wrinkles
  at contact points); thickness, seams/hems, weave, slight translucency
  against light; free edges fluttering with travelling waves, pinned
  edges still, no rubber-sheet stretch; cloth resting on surfaces,
  never sinking through; fold self-shadowing.
- **Motion:** cloth settles / gust hits, edges flutter, folds shift.

### 7. City street (`city-street`)
- **Reference frame:** street-level photo/video in a real city: road
  with markings, parked/moving cars, pavements, shopfronts with signs,
  street furniture, people, varied facades, daylight or dusk.
- **Truth cues:** facade grammar (recessed windows with frames/sills,
  AC units, signs, awnings, grime streaks); dense street level (kerbs,
  drains, bins, lamps, reflective cars, worn markings); atmospheric
  haze with distance; building shadows with soft edges and bounce;
  people/cars for scale, nothing a repeated identical box.
- **Motion:** traffic/pedestrians move; camera holds with micro-movement.

### 8. Interior light (`interior-light`)
- **Reference frame:** real-estate/phone photo of a lived-in room:
  window daylight raking across a floor, sofa/table/lamp, art, plants;
  bright window, readable shadows.
- **Truth cues:** window light falloff with a bright floor patch and
  soft mullion shadows; colour bounce tinting walls, corners darkening
  (AO); materials separating (matte wall, woven sofa, wood grain with
  plank gaps, glass/metal); exposure compromise with window near
  clipping; lived-in imperfection (cables, books, cushion creases).
- **Motion:** light holds/shifts slowly; curtain/plant micro-motion.

## Blind-comparison protocol

1. **Prepare the pair.** For each test, pick a real reference frame of
   the class above (photo or video still, 1080p-class, ordinary camera —
   not a studio render, not AI-generated). Render the FORGE clip at
   1080p and extract start/middle/end frames. Strip filenames/metadata;
   label the pair A/B with the order randomised per test.
2. **Score blind first.** The scorer (human, or a vision model that did
   not build the scene) views A and B side by side at full size and
   answers, per category: *which one is real, and what gives the other
   away?* Every giveaway becomes a defect entry. Only then is the
   identity revealed and the 0–2 category scores assigned against the
   anchors. A category where the scorer cannot tell which is real, and
   can name no defect, is a 2. A category identified as fake at a glance
   is 0–0.5 no matter how pretty it is.
3. **Scorer rules.** The scorer never scores their own scene build in
   the same session; the builder's self-score is recorded separately
   and never enters the version table. Two scorers minimum for a
   version gate; if category scores differ by more than 0.5, a third
   scorer breaks it and all three defect lists are kept. Scores are
   quarter steps; "feels like a 7" is not a score — the five category
   numbers are the score.
4. **Record everything.** Result objects (`scoreRender` output) are
   committed with the version table: test, variant, seed, scorer,
   category scores, defects, full cost block. A number without its
   defect list and cost block does not exist.

### Anti-gaming

- **Hidden variants.** Each test has held-out variants the builder does
  not see in advance (different street, different mechanism, different
  room, different seed/weather/time). Version gates are scored on a mix:
  at least half the tests on hidden variants (`variant: 'hidden'` in the
  harness). Tuning a scene until one known frame looks real is
  overfitting; the variant is the exam.
- **No cherry-pick.** One scored render per test per version — the
  harness rejects duplicate results for a test. The scored render is
  the first complete render from the committed recipe+seed, not the
  best of N. Failed/crashed renders are recorded as the result (score
  what exists, defects name the failure).
- **No reference copying.** The render recreates the *class* of frame,
  never traces the specific reference photo, and never composites real
  photo textures of the reference scene itself. Procedural/generic
  material detail is the engine's job; pasting reality in is fraud
  against the benchmark.
- **No cost hiding.** Recipe bytes are the committed recipe file
  (`measureRecipe`), build and render seconds are wall time on a named
  machine class, normalised to the reference machine (below). Pre-baked
  caches, downloaded assets and GPU time all count: if it ships or it
  computed, it is in the cost block.
- **No silent re-scoring.** Baseline rows are never edited after the
  fact. If the rubric itself changes, that is a new benchmark version
  and every row is re-scored or marked incomparable.

## Cost metrics

Every scored render carries a cost block:

| Metric | Meaning |
|---|---|
| `recipeBytes` | Committed recipe file size (`measureRecipe`). The "ship the recipe" number. |
| `buildSeconds` | Wall time, recipe → evaluated scene (generation + checks). |
| `renderSeconds` | Wall time for one 1080p frame (clip cost = frame × frames, stated when quoting clips). |
| `machineClass` | `shared-vm-cpu`, `phone`, `laptop-cpu` (reference), `laptop-gpu`, `desktop-gpu`, `cloud-gpu`. |
| normalised render s | Raw seconds × machine speed factor — what the frame would cost on the reference laptop CPU. Stops a big GPU hiding cost. |
| **Cost score /10** | 10 = effectively free. Log-scale penalties: −1 per 10× recipe over 1 KB (cap −3), −1 per 10× normalised render over 1 s (cap −4), −1 per 10× (build+1) s (cap −2). |
| **Cost-efficiency** | Reality × cost score / 10 — reality bought per unit of cost. The headline number. |

Budgets (flagged by the harness when exceeded, never silently waived):
recipe ≤ 16 KB for scene tests, ≤ 8 KB for single-subject tests;
normalised render ≤ 60 s/frame. Budgets can be raised only by Daniel,
in writing, in this file.

## The change rule (version gate)

**Every engine change must move a reality score or cut cost.**
`compareVersions` enforces the arithmetic; the rule for a version to
pass its gate:

- no test regresses by more than 0.25, **and**
- mean reality rises **or** mean cost score rises.

Anything else is churn and does not ship as a version. A change that
raises one test by breaking another is a regression, not progress.
Stylised-scene scores, engine check scores and triangle counts never
satisfy this gate — only blind reality scores and measured cost do.

## Version table: v0.1 baseline vs v0.2 targets

v0.1 rows were scored by inspecting the shipped proofs full-size
against the reference classes above (2027-01-01). Cost figures are the
measured v0.1 numbers from `docs/BENCHMARKS.md` (shared VM CPU;
render seconds as reported there, normalised ×0.5). v0.2 targets are
the gate for the hyperreal lane: a large jump, deliberately not a
fantasy — 10/10 is the direction, ~5/10 is the next honest milestone,
and the human test is allowed to lag because faces/hands/skin are the
hardest problem in the suite.

| Test | G | M | L | P | C | **v0.1 reality** | v0.1 cost (recipe / render norm. / cost score) | **v0.2 target** |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| Rain-drain street | 0.5 | 0 | 0.5 | 0.5 | 0.5 | **2.0** | 5,589 B / ~5.5 s / 8.06 | **5.0** |
| Mechanism macro | 0.5 | 0.5 | 0.5 | 0 | 0.5 | **2.0** | 2,372 B / 13.6 s / 8.30 | **6.0** |
| Human portrait/action | 0.5 | 0 | 0.5 | 0 | 0.5 | **1.5** | 2,267 B / 10.2 s / 8.44 | **3.5** |
| Water pouring | 0.25 | 0 | 0.25 | 0.25 | 0.25 | **1.0** | elements scene 3,107 B / 5.4 s / 8.44 | **4.5** |
| Fire | 0.25 | 0.25 | 0.25 | 0.5 | 0.25 | **1.5** | elements scene (shared) | **4.5** |
| Cloth drape | 0.25 | 0 | 0.25 | 0.25 | 0.25 | **1.0** | elements scene (shared) | **5.0** |
| City street | 0.5 | 0.25 | 0.5 | 0.25 | 0.5 | **2.0** | 1,359 B / 9.9 s / 8.54 | **5.0** |
| Interior light | 0 | 0 | 0 | 0 | 0 | **0** | no scene exists | **5.5** |
| **Mean** | | | | | | **1.38** | cost already strong (~8.4) | **4.88** |

### Why each v0.1 score is what it is (from the proofs)

- **Rain-drain 2.0** (`proofs/rain-drain.png`) — Daniel's "2%". Flat
  untextured slabs; buildings hover above the pavement with a visible
  gap; puddles are perfect blue ellipses with no reflection or rain
  rings; gutter flow is a pile of glass bubbles; rain is uniform white
  dashes with no splashes; umbrella is a solid cone; figure is a yellow
  mannequin. A diagram of rain, not rain. Material truth is 0: nothing
  is wet.
- **Mechanism 2.0** (`proofs/mechanism.png`) — thread is a smooth coil
  (a spring), not a V-thread; wrench is a torus plus slab
  interpenetrating the nut (physics 0); gear is a flat gold cut-out;
  steel is uniform grey with no anisotropy, oil or wear; void gradient
  background, no bench, no macro DOF. The story reads, the object does not.
- **Human 1.5** (`proofs/character.png`) — stick mannequin: capsule
  limbs, no face, no hands or fingers, flat black "cloth", ball head
  with a visor stripe; arms pass beside the bolt instead of gripping;
  bolt floats; lollipop tree, blob rock. A pictogram of a person.
- **Water 1.0** — no pouring scene exists. Nearest element is the
  `elements.png` fountain: a flat disc of blue-white bubbles over a
  vase shape — no stream, refraction, splash or glass. Effectively
  unattempted; scored from that element, not imagined.
- **Fire 1.5** (`proofs/elements.png`) — cone of yellow bubbles over
  clean log cylinders; smoke is faceted translucent balloons; no flame
  tongues, blue root, flickering light on the ground, embers or char.
  Rise direction is right; nothing else is fire.
- **Cloth 1.0** (`proofs/elements.png`) — flag is a flat yellow
  rectangle with a gentle sine wave: no folds, wrinkles, hem, weave,
  translucency or flutter, untouched by the fire beside it. A coloured
  plane, not cloth.
- **City 2.0** (`proofs/city.png`) — identical beige boxes, sticker
  windows, flat roofs, ball trees; no street, road, cars, people,
  shopfronts or signs; facades wash pale; aerial toy-city camera, not a
  street frame. Density sells scale from far away only.
- **Interior 0** — unattempted: no interior scene, window light or
  bounce/GI proof exists in v0.1. Scored 0 honestly rather than
  extrapolated from outdoor scenes.

The pattern matters more than any single row: **cost is already won
(~8.4/10 — kilobyte recipes, seconds per frame) and reality is not
(1.38/10).** v0.2 therefore spends cost headroom on truth — real
materials, real light transport, real physics/contact — and the gate
above makes sure every spend shows up as reality points.

### Recording a new version (template)

```markdown
## vX.Y reality run — YYYY-MM-DD, scorer(s): <names>, variants: public/hidden mix
<formatReport output>
Defects (per test, per category): <the lists from the result objects>
Gate vs vX.(Y-1): <compareVersions overall.gate.reason>
```

## Using the harness

```js
const R = require('./src/reality.js');

// Score one blind-judged render (defects required below 2/2 per category):
const result = R.scoreRender({
  testId: 'rain-drain-street',
  categoryScores: { geometry: 0.5, material: 0, light: 0.5, physics: 0.5, camera: 0.5 },
  defects: {
    geometry: ['buildings hover above pavement'],
    material: ['no wet darkening; puddles are blue discs'],
    light: ['no lamp reflection in puddles'],
    physics: ['gutter flow is a bubble pile'],
    camera: ['uniform rain dashes at all depths'],
  },
  cost: {
    recipeBytes: R.measureRecipe('scenes/rain-drain.json').bytes, // 5589
    buildSeconds: 1.9, renderSeconds: 11, machineClass: 'shared-vm-cpu',
  },
  scorer: 'daniel', variant: 'public', seed: 7,
});
// result.total 2 · result.costScore 8.06 · result.costEfficiency 1.61

console.log(R.formatReport([result], { title: 'v0.1 reality run' }));

const cmp = R.compareVersions({ 'v0.1': R.BASELINE_V01, 'v0.2 target': R.TARGET_V02 });
cmp.overall.meanDelta;   // +3.5
cmp.overall.gate.pass;   // true — no regressions, mean reality rises
```

`R.TESTS` is the registry (reference frames, truth cues, per-category
rubric cues, budgets, v0.1 baseline + justification, v0.2 target per
test). `R.BASELINE_V01` / `R.TARGET_V02` are the table above as data.

## Style lane (Daniel expansion)

Beside the 8 reality tests, FORGE is benchmarked on STYLE truth:
Spider-Verse-class stylised animation — halftone dots, offset-print colour,
ink line, stepped/on-twos timing, graphic silhouettes, comic panel language
in 3D. Scored with the same discipline: geometry/material/light/physics/
camera truth translated to style truth (line, colour, timing, graphic read),
blind A/B vs reference frames, cost measured identically. Hyperreal and
stylised are two summits of the same engine; neither is a filter on the other.
