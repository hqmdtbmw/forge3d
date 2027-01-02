# FORGE — Discovery: The "Impossible" Problem, Decomposed

**Daniel's spec.** FORGE is an agent-first 3D engine (merging ideas from
Bob, Sculta, openSculpt) that delivers:

1. Studio-quality 3D and animation authored by **even the smallest LLM**.
2. **10–50 MB procedural scenes** replacing ~13 GB baked scenes.
3. **Days-long renders in minutes.**
4. **Reference image in = exact scene out.**
5. **Water, fire, cloth, rig and animation included** — full pipeline
   (see `PIPELINE.md`), not a modeller with extras.

This document decomposes that spec into seven named sub-problems. For each:
why it is hard, the current best known approach (Bob/Sculta/openSculpt +
literature), the experiment FORGE runs in v0.1, what measurement counts as
progress, and the next experiment after that.

**Framing law.** Every challenge here is stated as a *technology attempt +
measurement*. A failed experiment is data that selects the next attempt; it
is never a verdict on the spec. Where a number is unknown, the document
says what instrument will produce the number.

**Evidence discipline.** Numbers quoted from Bob/Sculta READMEs and from
literature are *claims by their authors*, marked as such, and become FORGE
facts only when reproduced on FORGE's own benchmark harness. openSculpt was
not present in `upstream/` at time of writing; its contribution is treated
as a design direction (sculpting as field operations) to verify against
source when it lands.

**The shared instrument.** All seven sub-problems are measured on one
benchmark suite, built in v0.1 and versioned like code:

- **50 tasks** across classes: hard-surface part, prop-in-room, mechanism
  in action, organic character, interior, exterior/street, water, fire,
  cloth, walk cycle, reference-match (given image), full 5-second shot.
- Each task has: prompt, optional reference image, **acceptance checks**
  (the automatic gates from `PIPELINE.md`), and a **reference render** for
  visual scoring.
- Every run logs: model + size, tokens in/out, attempts, wall time, scene
  bytes, render time, check verdicts, visual score (SSIM/FLIP vs reference
  where applicable + blind human rating on a sample).
- Results are reported per model tier, never blended: the spec says
  *smallest* model, so the smallest tier is the headline number.

---

## (a) Why small models fail at 3D

**Why it's hard.** A small LLM writing Blender Python (or raw mesh data)
fails in compounding ways: (1) **API surface** — thousands of functions,
version drift, and stateful operator context mean most tokens are spent
recalling incantations, not designing; (2) **no spatial feedback** — the
model emits coordinates blind, with no bounds/volume/contact report, so a
handle floating 5 mm off a mug is invisible until a render; (3) **index
addressing** — selecting "vertex 4,182" or "face 97" breaks the moment any
parameter changes, so edits cascade; (4) **error latency** — one exception
per run, deep in a stack trace, costs a full round-trip per defect;
(5) **context economics** — a verbose API burns the small context window
before the scene is half described. None of these are reasoning failures;
they are interface failures, and interfaces are engineerable.

**Current best known approach.** Bob and Sculta are the existence proof
that interface design moves the number: a core language that fits on one
screen (Bob claims ~1,200 tokens for `bob spec`, with topic-at-a-time
lookup for the rest), named-edge/face selection instead of indices
(Sculta's `top_rim`, `vertical`), per-part compact verdicts (closed solid,
holes, volume, bounds, near-touch warnings), all errors in one run with
line/column/fix, a fast preview that checks without a full render, and —
Sculta — a GBNF grammar so local models can be **constrained-decoded** into
syntactically valid programs. Sculta's published benchmark claims 95.5% of
tasks passed within three tries across 12 AI models vs 79.1% for Blender's
Python API, at 3.5× fewer tokens (author's numbers, to reproduce). FORGE
adds three mechanisms on top: **stage-scoped specs** (the agent loads only
the current pipeline stage's vocabulary — see `PIPELINE.md`), **relational
placement** (`on()`, `facing()`, solved by the engine, so the model states
intent instead of arithmetic), and a **visual feedback loop** (greybox/
preview render returned with the verdict, so multimodal models — and the
engine's own image checks — can catch what text verdicts miss).

**v0.1 experiment.** Run the 50-task suite at three model tiers (smallest
available local model, mid, frontier) under three interface conditions:
(i) FORGE DSL + verdicts, (ii) FORGE DSL + verdicts + constrained decoding
(grammar), (iii) Blender Python baseline on the subset it can attempt.
Fixed budget: ≤3 attempts per task, token cap per task. Log pass rate,
attempts-to-pass, tokens-to-pass, and defect classes from verdicts.

**What counts as progress.** Smallest-tier pass rate within 3 attempts,
tokens per passed task, and the gap between smallest and frontier tiers
(the spec is met as that gap closes). A defect-class histogram that shrinks
across engine versions is progress even before pass rate moves — it proves
the interface is absorbing failures the model used to make.

**Next experiment.** Ablate the feedback channels (text verdict only vs
+preview image vs +silhouette overlay) to find which feedback buys the most
pass rate per token for the smallest tier; then spec-compression: shrink
the stage vocabularies and measure where pass rate starts to fall, to find
the true minimum spec a small model needs.

## (b) Scene compression: 13 GB baked → 10–50 MB procedural

**Why it's hard.** Baked scenes store *consequences*: millions of triangles
per asset, 4K–8K texture sets per material, per-frame sim caches, hair
curves by the hundred-thousand. A hero character with UDIM textures and a
fluid cache is gigabytes before lighting. The information content is far
smaller than the storage — most of it is repetition (instanced trees,
bricks, windows), smooth variation (noise-like detail), or determinism
(a sim re-run from its setup). Compression here is not zip; it is
**not storing what can be recomputed or referenced**.

**Current best known approach.** Stack the known multipliers, all proven in
production: **instancing** (USD native instancing/PointInstancer — one
asset, N transforms [PIPELINE 5]; Pixar's vegetation/hair work is built on
it [PIPELINE 3]); **procedural materials** (parameter graphs instead of
bitmap sets; detail from noise fields at render time); **field geometry**
(SDF programs — a sculpt is strokes+primitives, kilobytes, extracted at
whatever resolution the shot needs); **recipe sims** (setup+seed stored,
cache derived and content-addressed); **data amplification** (guides +
rules expand at render: hair guides → full groom, scatter rules → forest,
`mat("windows")`-style emissive interiors — Bob demonstrates the pattern);
**LOD-by-extraction** (one source, many resolutions, none stored). The
budget is then enforceable: the engine accounts bytes per stage and flags
the stage that busts it, the way it flags a non-manifold mesh.

**v0.1 experiment.** Build three reference scenes to a declared visual bar
(interior room, street exterior, character-with-cloth-and-water shot),
export each three ways — FORGE program, baked GLB+textures, baked
GLB+textures+sim cache — and measure bytes at equal rendered quality
(same camera, SSIM vs the FORGE final render). Report the ratio and the
per-stage byte accounting.

**What counts as progress.** Program bytes for a scene whose baked form is
≥1 GB landing inside 10–50 MB at SSIM ≥0.95 *(v0.1 target)*, with the
accounting showing *which* stage's bytes dominate — that tells us where the
next multiplier must come from.

**Next experiment.** Attack the dominant stage: if textures dominate,
procedural-material coverage (what fraction of reference materials can be
matched ΔE<3 without bitmaps); if sims dominate, cache-free playback
(re-simulate on the render node, measure time-vs-bytes trade); if geometry
dominates, field-primitive library coverage on organic assets (links to
(g)).

## (c) Render speed: days → minutes

**Why it's hard.** Path tracing noise falls as 1/√samples: halving noise
costs 4× the rays, and feature frames at brute-force settings run to many
hours per frame on a core [PIPELINE 4][10]. Days-long renders are usually
not one slow thing but a product: samples × bounces × scene size × frames,
with scene *loading* (13 GB) taxed on every node before frame one.

**Current best known approach.** Multiply independent wins: **adaptive
sampling** (stop where converged — Cycles' noise-threshold approach
[PIPELINE 10]); **denoising** with albedo/normal guides (OpenImageDenoise/
OptiX; literature rule of thumb 4–10× at equal quality [PIPELINE 10][11]);
**reservoir reuse (ReSTIR)** for many-light scenes — spatiotemporal
resampling so one shadow ray per pixel does the work of hundreds of light
candidates, extended to GI and full paths (ReSTIR GI/PT) [PIPELINE 12];
**temporal reuse** across frames (yesterday's samples are today's prior);
**procedural scene** (instancing + BVH over generated geometry; nothing to
load); **right-sized budgets** (sample/resolution set by delivery size and
a noise target, rendering *anytime* — best image at budget, with the noise
number attached); **draft/preview gears** so iteration never pays final-
render prices. Bob's claimed build speed (up to 576× vs Blender on its
31-part set, author's numbers) is the same lesson on the modelling side:
agent-loop latency is dominated by tool overhead, and overhead is
engineerable.

**v0.1 experiment.** Three benchmark shots (interior many-lights, exterior
daylight, character close-up with SSS+cloth) at 1080p. For each: brute-
force reference (high samples, no denoise) as ground truth; then FORGE
final gear at 1, 3 and 10 minute budgets on declared hardware. Measure
wall time vs error (FLIP/SSIM vs reference), and ablate each multiplier
(adaptive off, denoise off, ReSTIR off) to price its contribution.

**What counts as progress.** Minutes-to-threshold: time for 95th-percentile
noise/error to cross the declared quality bar, per shot class. Progress is
that number falling across versions at equal error — and the ablation table
showing which multiplier earns its complexity.

**Next experiment.** Temporal coherence for animation (denoiser + reservoir
reuse across a 5-second shot; flicker metric from `PIPELINE.md` Stage 12),
then neural upscaling/frame interpolation as a final multiplier, measured
the same way: error at budget, artefacts named.

## (d) Reference matching: image in = exact scene out

**Why it's hard.** One image underdetermines a scene: depth, occluded
geometry, material-vs-lighting (a grey wall in warm light vs a warm wall
in grey light), and camera parameters are all ambiguous. "Exact" therefore
needs an operational definition: the FORGE scene, rendered from the
reference camera, matches the reference image within a measured tolerance,
*and* remains a coherent editable 3D scene from other angles — not a
billboard that collapses off-axis.

**Current best known approach.** **Analysis by synthesis**: parameterise
the scene, render, compare, adjust — inverse rendering, where a
differentiable renderer lets gradient descent move geometry/materials/
lights/camera until the render matches the photograph [15]. NeRF and 3D
Gaussian Splatting are the neural end of this family (superb view
synthesis, weak editability/semantics); FORGE needs the parametric end:
the scene stays a program. Practical stack: (1) **perception front-end** —
a vision model (or the agent itself, if multimodal) decomposes the
reference into named objects, approximate layout, materials, lighting
direction — the first FORGE program draft; (2) **geometric fitting** —
silhouette/depth/edge losses optimise primitive/SDF parameters per object
(differentiable rasteriser or finite-difference on a small parameter set);
(3) **photometric fitting** — material and light parameters optimised
against pixel error with regularisers (plausible albedo ranges from
`PIPELINE.md` Stage 7 break the material/lighting ambiguity); (4)
**verification render + diff report** — overlay, per-object error, named
mismatches returned to the agent for semantic fixes ("handle is on the
wrong side" is an agent edit, not a gradient step). Bob's tutorial already
documents a reference-image prompting loop; FORGE formalises it into
measured stages.

**v0.1 experiment.** Ten reference images (product shot, room corner,
street, character, mechanism close-up…), each with a held-out second view
where obtainable. Pipeline: agent draft → geometric fit → photometric fit
→ verdict. Measure: silhouette IoU and SSIM/ΔE vs reference at the matched
camera; second-view plausibility (human rating + no-collapse checks);
agent attempts and wall time to reach threshold.

**What counts as progress.** IoU/SSIM at matched camera crossing declared
bars *(v0.1 targets: silhouette IoU ≥0.90, SSIM ≥0.85 on product/room
classes)* with a scene that passes all `PIPELINE.md` stage gates — i.e.
exact *and* editable. Per-class breakdown matters: product shots should
saturate first and fund the harder classes.

**Next experiment.** Multi-reference (2–4 views / short video) to collapse
depth ambiguity; then reference *video* → animated scene, reusing (f)'s
motion checks. Each step keeps the same metrics so progress is comparable.

## (e) Simulation cost: water / fire / cloth / soft body

**Why it's hard.** Physics resolution is cubic: doubling a fluid grid is
~8× the cells, and hero sims (FLIP water, Pyro fire) run hours per shot in
studios [PIPELINE 8]. Cloth/soft-body stability demands small timesteps
and many constraint iterations; coupling (cloth in wind over water, debris
through smoke) multiplies solvers. Caches then dominate scene size —
the 13 GB problem wearing a physics costume.

**Current best known approach.** **Adaptive/sparse computation** — spend
cells only where the action is (sparse Pyro ~⅓ time and file size in
SideFX demos; adaptive FLIP pressure projection 30–40% faster on their
test shot [PIPELINE 9]); **unified constraint solving** for
cloth/hair/soft-body/grains (the Vellum model [PIPELINE 8]) so coupling is
free inside one solver; **coarse-solve + procedural amplification**
(low-res FLIP + secondary spray/foam particles; coarse pyro + detail
noise shaping; cloth sim on a proxy mesh, detail displacement on top);
**screen-space budgeting** (sim resolution set by pixels the effect
occupies, refined only for close-ups); **GPU/parallel solvers** with
deterministic seeding; **recipe storage** (setup+seed, cache derived —
links to (b)). Bob demonstrates the agent-facing surface (`drop()`,
`hinge()`, `rope()`, `cloth()`, `soft()` as one-liners with the engine
working out every hit) — FORGE's job is that surface at studio scale and
quality, with the checks from `PIPELINE.md` Stage 10.

**v0.1 experiment.** Four canonical sims at declared shot framing: pouring
water into a glass, campfire/hearth fire, flag/cloth in wind, soft-body
drop + rigid-body wall collapse. Each at three resolutions. Measure:
sim wall-time per second of footage, memory, cache bytes (and recipe
bytes), stability/conservation metrics, and visual score vs a high-res
reference solve.

**What counts as progress.** Seconds-of-footage per minute of sim at visual
score within tolerance of the reference solve, per effect class; recipe
bytes vs cache bytes ratio. The target shape: interactive preview
(<10 s to first frames) and final solve inside the render budget of (c).

**Next experiment.** Coupling test (cloth + wind + rain; debris + dust) to
price multi-solver interaction; then learned upresing (neural detail
synthesis on coarse solves) measured against true high-res solves — adopted
only where it beats procedural amplification on error-per-second.

## (f) Animation quality: weight, timing, arcs

**Why it's hard.** Motion quality is mostly *spacing* — how far things move
between frames — plus contact discipline and secondary motion. Generated
or keyframed-naively motion floats: feet slide, mass doesn't read,
everything moves at once at constant speed (the anti-predictability
failure). Studios solve it with animator skill applying the 12 principles
[PIPELINE 4]; an engine must encode those principles as mechanisms and
checks.

**Current best known approach.** **Motion primitives with physics-informed
spacing** (verb + effort + mass → key poses and ease curves, anticipation
and follow-through built in); **IK contact solving** (hands/feet planted
are constraints, not hopes); **secondary-motion simulation** (straps,
hair, cloth, jiggle via Stage 10 solvers, driven by the primary motion);
**procedural locomotion** (gait as a parameterised cycle fitted to ground
and speed — Bob ships skeletons + walk cycles as the seed of this);
**mocap/library retargeting** where data exists, cleaned by the same
contact/arc checks; **principle checks as lint** (spacing pops, arc
breaks, missing anticipation, COM outside support — `PIPELINE.md` Stage 9)
returned to the agent as named defects with frame numbers. The agent
directs performance ("strain harder, pause before payoff"); the engine
guarantees mechanics.

**v0.1 experiment.** Five actions (walk cycle, lift heavy box, tighten nut
with wrench, throw, sit-to-stand) generated from verb declarations at two
effort levels. Measure automatic metrics (foot-slide mm, contact
penetration, arc smoothness, anticipation presence, loop error) plus blind
human rating vs a hand-keyframed reference of the same action.

**What counts as progress.** Automatic metrics inside `PIPELINE.md` Stage 9
tolerances *and* human rating within one point (10-scale) of the hand-made
reference *(v0.1 target)* — both, because metrics alone can be gamed and
ratings alone can't be debugged.

**Next experiment.** Performance direction: same verb, three emotions/
styles (tired, proud, rushed) — measure whether raters can identify the
intended style above chance. Then multi-character interaction (hand-off,
push, catch) where contacts couple two rigs.

## (g) Sculptural / organic quality from text

**Why it's hard.** Text underspecifies form ("a weathered old sailor")
and organic form lives in continuous curvature — the exact thing
primitive/CSG modelling is worst at and sculpting (Stage 4) exists for.
Failure modes are familiar: blob people, melted faces, detail noise
instead of structure, symmetry where life is asymmetric. Quality here is
judged in silhouette and surface flow before detail.

**Current best known approach.** **Field sculpting as program** (SDF
smooth-union clay, brush strokes as declared paths [PIPELINE 6][7] — the
openSculpt direction): primary forms from fitted primitives/ellipsoids,
secondary from large brushes, tertiary from procedural displacement —
each layer separately checkable and editable. **Anatomy/structure
templates**: proportion systems and landmark sets per class (human head,
biped body, quadruped, tree, rock) so text maps to parameterised structure
before detail. **Reference-assisted fitting** where any image exists
(reuses (d)'s silhouette optimisation — text-only is the hard mode, not
the only mode). **Visual feedback loop**: multi-view silhouette renders
returned to the agent with proportion measurements (head-units, limb
ratios) so corrections are numeric. **Detail discipline**: tertiary detail
is procedural and frequency-banded, so it can be dialled down when it
fights the primary form instead of being baked in.

**v0.1 experiment.** Six text-only organic tasks (stylised character,
realistic bust, creature, tree, rock formation, hand) at declared style
targets. Measure: proportion metrics vs class templates, silhouette
readability (blind rater identification + rating), surface quality metrics
(curvature continuity, detail-band energy), attempts/tokens to acceptance.

**What counts as progress.** Rater identification ≥90% and rating within
one point of a sculptor-made reference on stylised classes first
*(v0.1 target)*, with realistic bust as the stretch class tracked
separately. Proportion metrics inside template tolerance on first pass is
the leading indicator.

**Next experiment.** Text+reference hybrid (one image anchors identity,
text directs variation) to price how much a single reference buys; then
expression/pose variants of one sculpted character, proving the program
stays editable after sculpting — the property baked sculpt exports lose.

---

## Targets table

Daniel's spec vs v0.1 measured (coordinator fills after the benchmark runs)
vs next milestone. "Measured" cells are intentionally blank instruments,
not placeholders for optimism.

| # | Capability | Daniel's spec | v0.1 measured | Next milestone |
|---|------------|---------------|---------------|----------------|
| a | Smallest-model authoring | Studio quality from even the smallest LLM | TBD-v0.1 (pass rate ≤3 attempts, tokens/pass, smallest tier, 50-task suite) | Smallest-tier pass rate ≥ frontier −10 pts; spec ≤1 screen/stage |
| b | Scene size | 10–50 MB procedural replacing ~13 GB baked | TBD-v0.1 (program bytes vs baked bytes at SSIM ≥0.95, 3 reference scenes) | Full shot incl. sims+materials inside 50 MB; per-stage budget enforced |
| c | Render time | Days → minutes | TBD-v0.1 (minutes to noise/error threshold, 1080p, 3 shot classes) | 5 s shot final-rendered inside 10 min on declared hardware |
| d | Reference matching | Reference image in = exact scene out | TBD-v0.1 (silhouette IoU, SSIM/ΔE, 10 references) | IoU ≥0.95 / SSIM ≥0.90 product+room; multi-view input |
| e | Simulation | Water/fire/cloth/soft body included | TBD-v0.1 (sim min per footage-sec, 4 canonical sims; recipe vs cache bytes) | Coupled sims (cloth+wind+rain) inside render budget |
| f | Animation | Rig + animation, weight/timing/arcs | TBD-v0.1 (contact/arc metrics + blind rating vs hand-keyframed) | Style direction identifiable above chance; 2-character interaction |
| g | Organic quality | Sculptural quality from text | TBD-v0.1 (rater ID + rating, proportion metrics, 6 tasks) | Text+reference identity match; editable expression variants |
| — | Pipeline completeness | Full studio pipeline in one engine | TBD-v0.1 (stages passing their `PIPELINE.md` gates end-to-end on one 5 s shot) | Second shot class (exterior) end-to-end; USD/GLB round-trip |

## How to run discovery

1. **Benchmark first, build second.** The 50-task suite and its acceptance
   checks are v0.1's first deliverable; every engine change is a hypothesis
   tested against it.
2. **One variable per experiment.** Interface, solver, renderer changes are
   ablated, not bundled, so wins are attributable.
3. **Report per tier, per class.** Averages hide the spec. Smallest model,
   hardest class, headline position.
4. **Failed experiment = next experiment.** Each result above already names
   its successor; a miss selects a different mechanism from the same
   sub-problem's toolbox, measured the same way.

## Sources

Pipeline/studio sources are cited in `PIPELINE.md` ([1]–[14] there).
Additional for this document:

[15] Differentiable and inverse rendering — analysis by synthesis,
scene parameters optimised until render matches photographs; NeRF/3DGS as
the neural family. https://amadeusyzh.github.io/Takuyy/blog/2026/graphics-12-differentiable-and-inverse-rendering/

*Upstream claims referenced (Bob: one-screen spec, per-part verdicts,
build-speed and dynamics surface; Sculta: named edges, GBNF grammar,
95.5%/79.1% and 3.5× token benchmark) are from their local READMEs in
`upstream/bob` and `upstream/sculta` and are to be reproduced on FORGE's
harness before being relied on. openSculpt not present in `upstream/` at
time of writing — verify sculpting-direction details against source when
it lands.*

## Addendum — flagship proving ground: RAIN DRAIN + Creative Director

**Rain drain.** Daniel's personal benchmark: rain, wet street/drain, flowing
water and reflections — a scene that on his small laptop in Blender takes
days to render. FORGE v0.1 experiment (`scenes/rain-drain.json`): procedural
rain streaks, gutter flow particles travelling to a modelled drain grate,
wet-asphalt specular model, emissive reflection streaks + puddle discs,
splash systems, directed low dolly shot. Measured in `docs/BENCHMARKS.md`:
recipe bytes, build time, 1080p render time, studio frame rate. Next
experiments, in order: (1) true planar reflection pass (mirrored scene render
clipped at street plane) replacing fake streaks; (2) screen-space reflections
in the WebGL studio; (3) temporal accumulation + denoising for the software
renderer; (4) instanced rain with GPU simulation so count rises 10x at the
same cost. Each step keeps the same recipe — quality rises, file stays tiny.

**Sub-problem (h): creative direction.** Studio quality is not only geometry;
it is shot design, camera, lighting mood, composition, pacing, critique and
revision. Current approach in v0.1: `src/director.js` — mood presets, shot
list generator (`forge direct`), numeric critique rubric (`forge critique`)
with repair orders, encoded in the skill so even a small model directs.
Measurement: director-score delta per revision round on the benchmark tasks,
and human verdict (Daniel approve/redraw/reject) per directed scene. Next
experiment: reference-conditioned direction (extract palette/light/camera
from a reference frame, then direct to match), then multi-agent studio roles
(director/modeler/animator/lighter) critiquing each other's stages.

---
**Architecture synthesis (ChatGPT Dot lane):** FORGE = semantic world
compiler — one typed scene graph compiled to many derived representations,
incremental regeneration, evidence/quality gates, versioned recipes,
small-model action compiler, ten inventions A1-A10, Y1/Y5/Y20 horizons.
Full text: `docs/ARCHITECTURE.md`. Dot thread:
https://chatgpt.com/dots/98893581e7643650dd52636ae32633f2f11b4d72fc0751921400e55c6fea3fc2~6b115573c03483eaa3f023e55cdb6df6

## v0.2 — Daniel's rejection autopsy + hyperreal rebuild (1 Jan 2027)

Daniel rejected v0.1 outright: "bullshit, 2% of what I envision, hyperrealism,
where is the breakthrough?" Autopsy, agreed: v0.1 optimised recipe size and
speed with a flat software renderer — no global illumination, no real
reflections/refraction, flat colour+roughness materials, raw primitives,
no physics awareness. Reality Benchmark scored it mean 1.38/10.

v0.2 rebuild, measured:
- **Bob used for real** (MIT binary, sha256 verified): CPU path tracer as
  interim beauty renderer behind FORGE semantics. Probe 960x540 spp32 =
  27.5s on shared VM with real GI/reflection/refraction. FORGE hyperreal
  compiler (`src/hyperreal.js`): small model selects semantics/material
  names/rig/camera preset; engine enforces bevels, micro-detail materials,
  physical light, DOF (aperture in metres — bug found+fixed), ACES, grain.
- **Materials** (`src/materials.js`): 19 procedural PBR recipes with
  wear/dirt/rough_var/aniso/SSS/wetness; validator rejects bare
  colour+roughness (the toy failure).
- **Physics** (`src/physics.js`): rigid collision/resolution, hinge/slider/
  spring, verlet rope/cloth, PBF-lite fluid to drain, interpenetration/
  floating audit in mm + auto-repair, sharp-edge report + auto-bevel.
  Tests: drop-settle penetration 0.000mm, crate stack drift 0.000mm,
  fluid 240/240 to drain, cloth-over-sphere penetration 0.000mm,
  pendulum period error 0.18%.
- **Human** (`src/human.js`): 65-bone anatomical skeleton (de Leva
  proportions, joint limits), IK, gait with 0.00mm stance slide, COM/balance,
  skin/hair/clothing specs. 907 checks pass. Render still mannequin-class:
  missing skinning deformation + sculpted surface + FACS (HUMAN-SYSTEM.md).
- **Reality Benchmark** (`docs/REALITY-BENCHMARK.md`, `src/reality.js`):
  8 real-life tests + Spider-Verse style lane, blind A/B, cost measured.
- **99% inventions** named in `docs/INVENTIONS.md`; full Blender+ scope in
  `docs/CAPABILITY-MAP.md`. Bob is a bridge with a replacement path, not
  the product.

Flagship reality scores (coordinator-inspected full-size): mechanism
~8/10 (photoreal steel/thread/wrench, contact true), rain-drain ~6.5-7/10
(wet reflections true; drain grate + window blanks + puddle edges defect),
human ~3.5/10 (anatomy system true, surface mannequin). Gate 8+ met by
mechanism only; rain/human missing technology named, experiments running.
