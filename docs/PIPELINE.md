# FORGE — Studio Production Pipeline, Automated

**What this document is.** The map from how studios actually make a finished
3D shot to how FORGE — Daniel's agent-first 3D engine, merging ideas from
Bob, Sculta and openSculpt — automates each stage inside one procedural/DSL
engine, and the automatic check that proves each stage is right before the
next stage consumes it.

**The spec this pipeline serves.** Studio-quality 3D/animation authored by
even the smallest LLM; 10–50 MB procedural scenes replacing ~13 GB baked
scenes; days-long renders in minutes; reference image in = exact scene out;
water, fire, cloth, rig and animation included, not bolted on.

**The core idea.** A studio pipeline is a relay of departments, each adding
a layer and handing a package with an agreed shape to the next: story,
layout, modelling, rigging, animation, effects, lighting, rendering,
compositing, editorial [1]. FORGE keeps that relay — it is the proven
decomposition of the problem — but replaces each department with a
**compiler pass** and each handoff package with a **typed, checked scene
layer**. The agent (any size of model) writes a short FORGE program; the
engine runs the passes in dependency order; every pass emits both its layer
*and* a machine-readable verdict. A stage that fails its check does not hand
off — it returns a named defect, its location, and the smallest edit that
fixes it, in the same run. That feedback loop, not model size, is where
quality comes from.

Three design rules run through every stage below:

1. **Procedural is the source of truth.** The saved scene is the program
   (primitives, SDF/CSG ops, scatter rules, material graphs, rig definitions,
   sim setups, seeds) — kilobytes to megabytes. Meshes, textures, sim caches
   and renders are *derived* and can be regenerated, so they are never the
   thing we store or ship by default. This is the same data-amplification
   principle Pixar uses when a ~100 MB rest-pose hair description expands to
   hundreds of GB of posed hair at render time instead of being cached [3].
2. **Every stage is checkable without eyes.** Each pass defines a geometric,
   numeric or visual metric with a pass threshold. The agent reads numbers,
   not vibes; a human (Daniel) approves look, the engine proves correctness.
3. **Layers compose non-destructively.** Like USD — the core of Pixar's
   pipeline, where departments author overrides into layers that compose
   into one stage [2] — a FORGE scene is a stack of layers (layout, asset,
   anim, fx, light, grade). Editing lighting never rewrites modelling.
   FORGE exports USD/GLB so the result opens in Blender, Unreal, or a
   browser; internally the program *is* the layer stack.

**Reading guide.** Each stage below has three parts: **Studio** (what
professionals actually do, tools, why, quality bar), **FORGE automates**
(the concrete mechanism in a procedural/DSL engine), **Automatic check**
(the proof, with thresholds). Thresholds marked *(v0.1 target)* are starting
gates to be tuned by measurement, not claims of current performance — see
`DISCOVERY.md` for the experiments that set them.

| # | Stage | Studio output | FORGE pass | Gate in one line |
|---|-------|---------------|------------|------------------|
| 1 | Previs / storyboard | Boards, animatic, shot list | `shot()` plan + greybox render | Every beat has a camera, a duration, a subject in frame |
| 2 | Layout / blocking | Cameras, staging, set dressing | Scene graph + constraint solver | No interpenetration; sightlines clear; scale sane |
| 3 | Modelling | Clean meshes, props, sets | CSG/SDF primitives + named-edge ops | Watertight, manifold, volume/bounds as declared |
| 4 | Sculpting | Organic high-res form | SDF field sculpting (smooth-union clay) | Silhouette match vs reference; no field artefacts |
| 5 | Retopology | Animation-ready topology | Field→mesh extraction + quad remesh | Quad ratio, edge-flow, deformation test pass |
| 6 | UV | Unwrapped, packed UVs | Automatic unwrap + packing | Stretch and texel-density within tolerance |
| 7 | Surfacing / materials | PBR lookdev, textures | Procedural material graphs | Energy conservation; reference colour match ΔE |
| 8 | Rigging | Skeleton, controls, skinning | Template rigs + auto-skin | Range-of-motion sweep, no candy-wrapper collapse |
| 9 | Animation | Keyframed performance | Pose/beat DSL + motion primitives + IK | Arcs, spacing, foot-slide and contact checks |
| 10 | FX simulation | Water, fire, cloth, destruction | Built-in solvers, seeded, cached as recipe | Stability, volume/mass conservation, no tunnelling |
| 11 | Lighting | Shot lighting, mood | Named lighting rigs + physical units | Exposure, contrast ratio, no clipped hero detail |
| 12 | Rendering | Final frames + AOVs | Progressive path tracer + denoiser | Noise estimate below threshold at time budget |
| 13 | Compositing | Assembled final frame | Node graph over AOVs, cryptomatte | Passes recombine to beauty within epsilon |
| 14 | Colour grade | Show look, LUT | ACES/OCIO grade nodes | Gamut, skin-tone line, no banding/clipping |
| 15 | Delivery | Masters, platform files | One-command export matrix | Spec validator: codec, fps, loudness, size |

---

## 1. Previs / storyboard

**Studio.** Story artists draw boards; editorial cuts them with temporary
sound into a story reel/animatic so the film is "cut" before expensive work
begins. Previs then builds rough 3D versions of shots — grey characters,
proxy sets, real cameras — to lock staging, lens and timing while changes
are still cheap. Pixar's published process puts story, art and layout ahead
of asset creation for exactly this reason: a model must exist before it can
be rigged, a rig before it can be animated, so decisions are sequenced by
cost of change [1][4]. Quality bar: the shot reads in silhouette, the beat
lands at the intended frame, and nobody discovers a staging problem in
lighting.

**FORGE automates.** The agent declares intent, not geometry:
`shot(duration=4s, beat="nut breaks free", camera=push_in, subject="engineer")`.
FORGE expands each beat into a greybox: proxy volumes for every named
subject (bounding SDFs from the asset declarations, or capsules if the asset
doesn't exist yet), a solved camera path (framing rule: subject occupies a
declared fraction of frame height, headroom, rule-of-thirds anchor), and a
fast rasterised preview (the Bob lesson: a `--fast` draft path separate from
the path tracer, so iteration is seconds, not minutes). The storyboard is
*generated from the same program* that will produce the final shot — boards,
animatic and final render can never drift apart, because they are three
quality settings of one scene.

**Automatic check.**
- Every beat has ≥1 camera, a duration, and its subject inside the frustum
  for ≥95% of the beat's frames *(v0.1 target)*.
- Subject screen-height within declared band (e.g. 40–80% for a hero shot);
  no subject centre within 5% of frame edge unless declared as composition.
- Animatic timing: total duration = sum of beats ±1 frame; no beat shorter
  than its declared action minimum (e.g. a "break free" beat ≥12 frames).
- Greybox render exists for first/middle/last frame of every shot — the
  contact sheet Daniel approves before any detail work starts.

## 2. Layout / blocking

**Studio.** Layout artists place the real cameras, stage characters and
props, dress the set, and set scale — the shot's geography. In USD-based
pipelines (Houdini Solaris, Katana, Presto) layout authors a layer of
transforms and overrides over referenced assets, non-destructively [2][5].
Quality bar: correct scale relationships, no intersections, eyelines that
cut together, sets that hold up from the chosen lens.

**FORGE automates.** Layout is a constraint problem the engine solves, not
coordinates the model guesses. The DSL offers relational placement —
`on(nut, bench)`, `facing(engineer, nut)`, `left_of(lamp, door, gap=0.4m)`,
`scatter(trees, area=hill, count=400, seed=7)` — and a solver resolves them
to transforms, using each asset's checked bounds and support surfaces from
Stage 3. Instancing is the default: 400 trees are one asset + 400 transforms
(USD native instancing / PointInstancer is the studio version of the same
idea [5]), which is a load-bearing part of the 10–50 MB scene budget.
Cameras are placed by framing constraints (Stage 1) and refined by
`camera(look_at=..., lens=35mm, height=eye_level)`.

**Automatic check.**
- Zero unintended interpenetration: pairwise SDF/mesh overlap volume = 0
  (declared contacts like "sitting on" are whitelisted with contact area > 0).
- Support check: every `on()` object has a support surface under its centre
  of mass projection; nothing floats or sinks by more than 1 mm *(v0.1 target)*.
- Scale sanity: declared real-world sizes enforced (door 2.1 m, human
  1.7 m class) unless the scene declares a stylised scale system.
- Sightline check: hero subject occluded <10% of its screen area at beat
  keyframes; camera near-plane never inside geometry.

## 3. Modelling

**Studio.** Modellers build characters, props and environments in Maya,
Blender or Houdini — polygon/subdivision modelling for hero assets, CAD-like
precision for hard-surface, procedural node graphs (Houdini SOPs) where
variation is needed. Quality bar: clean topology, correct proportions
against reference, watertight where it must deform or simulate, bevels that
catch light (a razor-sharp CG edge is the classic amateur tell).

**FORGE automates.** Modelling is a pipe of named operations over solids,
the Bob/Sculta model: `box(...) | bevel(vertical, r=3mm) | cut(cyl(...),
at=[...]) | mat("steel")`. Three choices make this work for small models:
(1) **edges and faces are picked by name** (`top_rim`, `vertical`) not by
index, so the program survives parameter changes; (2) **units are real**
(millimetres/metres declared once), so proportions are arithmetic, not
eyeballing; (3) **every part reports back** — closed solid?, holes, volume,
bounds, near-touch warnings between parts that almost meet — so the agent
fixes its own mistakes from text. A parametric library (`gear(teeth=24)`,
`thread(...)`, `bracket(...)`, `bolt(...)`) encodes the shapes agents
otherwise approximate badly; each library part is itself a FORGE program,
so the library grows by composition, not by engine releases.

**Automatic check.**
- Watertight + manifold + consistent normals for every solid (Euler
  characteristic matches declared genus — a mug with a handle loop is g=1).
- Measured bounds/volume within 1% of declared intent where declared.
- Near-touch report: any two parts with gap <1% of scene scale that are not
  joined or declared separate are flagged with the gap distance.
- Minimum feature size vs render/sim resolution; bevel presence on hero
  hard-surface edges (edge angle + radius report), no zero-thickness walls.

## 4. Sculpting

**Studio.** Sculptors push millions of polygons in ZBrush/Mudbox/Blender
Sculpt to get organic form — faces, creatures, rock, cloth folds — that
polygon modelling can't reach. Quality bar: primary forms read at distance,
secondary forms support them, tertiary detail (pores, wrinkles) survives
close-up; likeness against reference is judged in silhouette first.

**FORGE automates.** Sculpting as **field operations**, the openSculpt
direction: the form is a signed distance field (SDF) — a function answering
"distance to surface" at any point, negative inside [6]. Clay is
`smooth_union` (the smooth-minimum that melts two fields into one surface
with blend radius k [6][7]); carving is smooth subtraction; brushes are
local field displacements (`inflate`, `crease`, `pinch`, `flatten`) applied
along strokes the agent declares as paths with pressure curves. Because a
field has no topology, strokes never tear, stretch or need remeshing
mid-sculpt, and the whole sculpture is a list of strokes + primitives —
kilobytes. Detail is layered by frequency: primary = primitives,
secondary = large brushes, tertiary = procedural displacement (noise,
wrinkle fields) evaluated at render/extraction time, never stored.
Reference-driven sculpting is an optimisation loop (see DISCOVERY (d)/(g)):
render silhouette, compare to reference, adjust stroke/primitive parameters.

**Automatic check.**
- Field validity: Lipschitz/gradient bound sampled on a grid — displacement
  that breaks the distance property is flagged with the required step factor
  [7], so sphere-tracing/extraction stays correct.
- Silhouette IoU vs reference (when a reference exists) from ≥3 declared
  viewpoints, reported per view; progress is a number, not an opinion.
- Symmetry check where declared (mirror error in mm); volume change per
  stroke reported so "inflate" can't silently balloon a form.
- No self-intersection is possible by construction (single-valued field) —
  the check that remains is minimum wall thickness for print/sim use.

## 5. Retopology

**Studio.** A sculpt is too dense and topologically random to animate, so
artists rebuild it as clean quad topology following muscle/edge flow —
manually in Maya/Blender, or assisted (ZRemesher, QuadriFlow, Instant
Meshes) then hand-corrected. Quality bar: quads, loops around eyes/mouth/
joints, even density, deformation without pinching.

**FORGE automates.** Retopology is a *derived view*, not a destructive step:
the SDF/ sculpt program stays the source; FORGE extracts a mesh at a
declared resolution (marching cubes / dual contouring for sharp features),
then quad-remeshes with field-aligned flow (cross-field guided, the
QuadriFlow family), with density painted by rule: `density(high, around=[eyes,
mouth, joints])` from rig landmarks. Because extraction is cheap and
deterministic, LODs are free: the same program emits hero, game and proxy
meshes, each checked. Hard-surface parts skip retopo entirely — their CSG
mesh already has exact topology.

**Automatic check.**
- Quad ratio ≥95% on deforming assets *(v0.1 target)*; triangle/ngon count
  reported with locations.
- Surface deviation: extracted mesh vs source field, max/Hausdorff distance
  <0.1% of asset size *(v0.1 target)* — retopo must not lose the sculpt.
- Deformation smoke test: bend each joint through its range (Stage 8) and
  measure volume loss / edge stretch; pinching shows up as a number.
- Density gradient: adjacent edge-length ratio bounded, so shading and
  skinning stay smooth.

## 6. UV

**Studio.** Artists unwrap meshes into 2D islands so textures can be
painted (Mari, Substance Painter) without stretching; UDIM tiles for hero
assets. Quality bar: minimal stretch, seams hidden, texel density even
across the asset and consistent across a set.

**FORGE automates.** UVs are generated, not authored: seam placement by
curvature/visibility cost (seams prefer concave, low-visibility edges),
parameterisation minimising stretch (LSCM/ABF family), island packing into
the declared tile budget. For procedural materials (Stage 7) UVs matter
less — triplanar/object-space shading is the default, and UVs become an
export concern for game engines and paint-over, generated on demand at the
resolution the target needs.

**Automatic check.**
- Stretch: per-face area distortion and angle distortion histograms; 95th
  percentile within declared tolerance *(v0.1 target: area ratio 0.8–1.25)*.
- Texel density: px/cm variance across islands and across assets in a set
  <±20% *(v0.1 target)*.
- Packing efficiency and overlap = 0 (except declared mirrored islands);
  seam length reported so a human can judge placement at a glance.

## 7. Surfacing / materials

**Studio.** Lookdev/surfacing artists build shaders — at Pixar, surface
shader programs per material aspect (base, rust, eye gleam) [4] — and paint
texture maps in Substance/Mari, working to reference under a neutral HDRI
in a lookdev turntable. Modern standard is physically based: base colour,
metalness, roughness, normal, with measured values (a metal's reflectance
is physics, not taste). Quality bar: reads correctly under *any* lighting,
not just the shot's; no texture stretching, no tiling repeats visible.

**FORGE automates.** Materials are procedural graphs in the DSL:
`mat("walnut", grain=0.6, roughness=0.45)` expands to a node graph
(noise fields, wear masks from curvature/occlusion, edge wear from the
SDF's distance-to-edge) evaluated in object space — resolution-independent,
tile-free, and stored as parameters. A measured material library (steel,
brass, ceramic, skin, cloth weaves, wood species…) gives the agent correct
starting values by name; variation is seeded noise, so 400 instanced trees
don't look cloned. Photo textures are supported as *inputs* (projected or
UV-mapped) but are an exception path, since bitmaps are what blow the scene
budget. Subsurface scattering, clearcoat, sheen and anisotropy are
parameters of one principled BSDF, matching the studio model.

**Automatic check.**
- Energy conservation: BSDF integral ≤1 across sampled directions — no
  material creates light.
- Physical range lint: metalness/roughness/albedo within measured bounds
  for the named material class (e.g. albedo of real surfaces rarely
  >0.9 or <0.02); out-of-range values flagged with the plausible band.
- Reference match: render material swatch under the standard HDRI, ΔE2000
  vs reference swatch reported *(v0.1 target: ΔE < 3 for hero materials)*.
- Tiling/repeat detection on procedural patterns (autocorrelation peak
  check); texture memory accounting against the scene budget.

## 8. Rigging

**Studio.** Riggers (character TDs at Disney) build the skeleton, controls
and deformation — hundreds of control points on a hero character [4] —
including facial rigs, corrective shapes, cloth/hair hooks. Too few
controls limit poses; too many slow animators down. Quality bar: the rig
reaches every pose in the model packet/storyboards, deforms without
collapse, and animators never fight it.

**FORGE automates.** Rigs are **templates fitted by landmarks**, not built
per character: `rig("biped", landmarks=auto)` places joints from the
asset's proportions (or declared landmark points), generates IK/FK chains,
twist bones, and control handles with named, agent-friendly controls
(`hand_r`, `look_at`, `hip_height`). Skinning weights are computed from
geodesic distance through the mesh/field (heat-diffusion weights), then
correctives are generated by posing to extremes and solving for volume
preservation. Non-biped templates (quadruped, bird, vehicle, mechanism —
hinges, sliders, pistons as rig joints) share the same joint/constraint
vocabulary, so a door and an elbow are the same kind of object to the
animation system. The agent animates *controls and goals*, never raw joint
angles, unless it asks to.

**Automatic check.**
- Range-of-motion sweep: every joint through its declared limits; mesh
  self-intersection volume and volume loss reported per joint
  *(v0.1 target: <5% volume loss at extremes with correctives on)*.
- Skinning sanity: weights sum to 1, max influences respected, no vertex
  unbound or bound across the body (geodesic distance cap).
- Reach test: IK targets at storyboard pose positions solve with residual
  <1 cm *(v0.1 target)*; pole-vector flips counted across a test path = 0.
- Control audit: every control moves something, every joint is reachable
  from some control — no dead rigging.

## 9. Animation

**Studio.** Animators perform the shot keyframe by keyframe (Maya, Blender,
Pixar's Presto), applying Disney's 12 principles — timing, spacing, arcs,
anticipation, follow-through, squash and stretch, appeal [4]. Blocking
first (key poses), then spline, then polish; mocap is cleaned and
re-performed, not used raw. Quality bar: weight reads, contacts stick,
nothing floats, the performance matches the beat.

**FORGE automates.** Animation is declared at the level of **beats and
verbs**, then solved: `act(engineer, "tighten", target=nut, effort=high,
duration=3s)` expands a motion primitive (grip → strain → break-free →
seat → payoff) into key poses on the rig controls, with IK solving contacts
(hands stay on the wrench), physics-informed spacing (ease curves derived
from effort and mass), and secondary motion (straps, hair, cloth hooks)
handed to Stage 10. A primitive library (walk, run, lift, throw, sit,
type, wave…) is parameterised by emotion/effort/speed, so the agent
directs performance instead of placing keys. Where the agent *does* place
keys, the engine interpolates with arc-preserving, spacing-aware curves and
reports principle violations (below) instead of silently accepting them.
Camera animation shares the same system (push, orbit, handheld as seeded
noise with declared amplitude).

**Automatic check.**
- Contact integrity: planted feet/hands slide <5 mm during contact
  *(v0.1 target)*; penetration into ground/props = 0.
- Spacing/arc analysis: velocity curves reported; unintended pops
  (acceleration spikes) flagged by frame; motion paths checked for
  arc smoothness (curvature sign flips) on hero limbs.
- Weight cues: centre-of-mass vs support polygon during balance poses;
  anticipation present before high-effort actions (counter-move ≥ declared
  frames) or flagged as a style choice.
- Loop check where declared: first/last frame pose delta and velocity
  continuity within tolerance; beat timing vs Stage 1 plan ±2 frames.

## 10. FX simulation

**Studio.** FX artists simulate what can't be keyframed: Houdini is the
studio default — FLIP for liquids, Pyro for fire/smoke, Vellum for
cloth/hair/soft bodies/grains, RBD/Bullet for destruction, MPM for
snow/mud [8][9]. Sims are art-directed (sources, forces, shaping fields),
cached to disk (VDB volumes, Alembic), and handed to lighting. Cost is the
known pain: doubling FLIP resolution multiplies memory/time ~8× [8];
adaptive/sparse solvers (sparse Pyro cut sim time and file size to ~⅓ in
SideFX's demos [9]) exist precisely to fight that. Quality bar: believable
scale and behaviour, art-directable, stable across the shot's frames.

**FORGE automates.** Solvers are built into the engine and declared like
everything else: `water(fill=tank, splash=high)`, `fire(source=hearth,
height=0.6m)`, `cloth(flag, wind=6m/s)`, `soft(cushion)`, `drop(bricks)`.
The saved scene stores the **setup + seed**, never the cache; caches are
derived, content-addressed, and regenerated on demand — a 13 GB sim cache
becomes a paragraph. Resolution is adaptive by screen size: the solver
refines where the camera looks (the sparse/adaptive principle [9]) and
upres detail (secondary particles, foam, spray, ember fields) is procedural
amplification on top of a coarse solve. Coupling is uniform: cloth, soft
body, rope and rigid body share one constraint solver (the Vellum lesson
[8]); fluids and fire share a grid solver with different physics terms.
Every sim is deterministic for a given seed, so a render farm, a laptop and
a browser produce the same frames.

**Automatic check.**
- Stability: no NaN/blow-up; max velocity and energy reported per frame,
  spikes flagged with frame number.
- Conservation: fluid volume/mass drift <2% over the shot *(v0.1 target)*;
  cloth area strain within material limits; no particle tunnelling through
  colliders (penetration depth report = 0 beyond tolerance).
- Scale plausibility: feature sizes vs declared real-world scale (droplet,
  flame lick, fold wavelength) within physical bands for the material.
- Determinism: re-run hash matches; cache size and sim wall-time reported
  against budget before the render starts, not after.

## 11. Lighting

**Studio.** Lighting artists place lights and tune materials for the shot's
mood (Katana/Solaris + RenderMan/Arnold/Karma), working in scene-linear
ACES colour, often with per-light AOVs so compositing can rebalance without
re-rendering. Quality bar: motivated sources, readable silhouettes,
controlled contrast, skin that stays skin.

**FORGE automates.** Lighting rigs by name and intent, in physical units:
`light("window_morning", direction=NE, warmth=3200K)`,
`rig("three_point", key=..., fill_ratio=0.35)`, HDRI/sky models with sun
position from time+place. The agent directs *ratios and motivation* ("soft
window left, practical lamp right, hero brightest in frame"); the engine
solves intensities to hit declared exposure/contrast targets on the actual
geometry, and auto-places fill/bounce cards where the check (below) finds
crushed detail. Emissive geometry is a light (windows, screens, fire from
Stage 10) with importance sampling, so "a street of lit windows" is a
material flag, not 400 lights.

**Automatic check.**
- Exposure histogram in scene-linear: hero subject mean within declared
  band; clipped highlight/shadow pixel fraction reported, hero detail
  clipping = 0 unless declared as style.
- Contrast ratio key:fill measured on the subject vs declared ratio ±10%
  *(v0.1 target)*; brightest-region check (the eye goes where intended).
- Light leak / shadow acne scan (bias validation on test rays); every
  declared practical has a visible source or is flagged unmotivated.
- Colour temperature consistency: mixed sources listed with Kelvin values,
  accidental clashes flagged.

## 12. Rendering

**Studio.** Render farms compute final frames with path tracers (RenderMan,
Arnold, Karma, Cycles). A feature frame can take many hours on one core;
farms parallelise across thousands [4]. Noise falls as 1/√samples, so
brute force has brutal diminishing returns — halving noise costs 4× samples
— which is why modern pipelines render moderate samples and denoise
(OpenImageDenoise, OptiX), gaining roughly 4–10× at equal quality [10][11].
Quality bar: no visible noise/flicker at delivery size, correct motion
blur/DOF, AOVs for comp.

**FORGE automates.** One progressive renderer with three gears sharing the
same scene: **draft** (rasterised, seconds — previs/layout/animation
feedback), **preview** (low-sample path trace + denoiser — lookdev/light),
**final** (adaptive-sampled path trace to a noise target, not a sample
count). Speed comes from stacking known multipliers, each measured in
DISCOVERY (c): adaptive sampling (spend rays only where noise remains),
denoising with albedo/normal guides [10], ReSTIR-style reservoir reuse for
many-light scenes (one shadow ray per pixel instead of hundreds of light
candidates [12]), instancing + BVH over procedural geometry (no 13 GB scene
to load before frame one), temporal reuse across frames, and resolution/
sample budgets set by delivery size. Rendering is *anytime*: it returns the
best image at the time budget with a noise estimate, so "minutes, not days"
is a dial with a measured quality readout, not a hope.

**Automatic check.**
- Per-pixel noise/variance estimate; render stops when 95th-percentile
  noise < threshold *(v0.1 target set by DISCOVERY (c) experiments)* or
  budget expires — either way the number is reported.
- Firefly/clamp audit; AOV completeness (beauty, diffuse, specular,
  emission, depth, normal, motion, cryptomatte) present and finite.
- Temporal stability: frame-to-frame difference in static regions below
  flicker threshold; denoiser artefact check vs a high-sample reference
  tile (SSIM/FLIP-style error on sampled tiles).
- Determinism: same seed + settings → identical frame hash on re-render.

## 13. Compositing

**Studio.** Compositors (Nuke, node-based, 32-bit float, multi-channel
OpenEXR) assemble render passes, plates and FX into the finished frame —
AOV rebalancing, depth-of-field/motion-blur in post, grain matching,
cryptomatte selections [13][14]. Quality bar: seamless integration, edges
clean, nothing screams "rendered separately".

**FORGE automates.** The comp is a node graph in the same program:
`comp(beauty + glow(emission) + dof(depth) + grain(match=plate))`. Because
FORGE rendered the AOVs, it knows their semantics — relighting from
per-light AOVs, defocus from depth, and object selection from cryptomatte
are typed operations with correct math by construction (premultiplied
alpha, scene-linear throughout). For a fully CG shot, comp is where
lens character (vignette, halation, chromatic aberration) and atmosphere
are finished; for plate work, the same graph ingests footage.

**Automatic check.**
- Recombination identity: sum of beauty AOVs = beauty within epsilon
  (proves passes are consistent before anyone "fixes" them in comp).
- Alpha/edge audit: no fringing (edge colour vs background statistics),
  premultiplication validated, NaN/negative pixel count = 0.
- Grain/noise match vs plate or declared target (power spectrum compare)
  where applicable; DOF/motion-blur magnitude vs camera settings.

## 14. Colour grade

**Studio.** Colourists grade in ACES via OpenColorIO — scene-linear ACEScg
working space, display transform (RRT+ODT) applied only for viewing,
masters archived wide-gamut [13][14]. The same OCIO config across every
tool is what keeps "the look" identical from lookdev to delivery [14].
Quality bar: intentional palette, skin tones on the line, highlights roll
off, deliverables match across screens.

**FORGE automates.** Grade is declared intent over an ACES pipeline:
`grade(look="warm_editorial", contrast=..., protect_skin=true)` expands to
OCIO transforms + node operations (lift/gamma/gain, hue-vs-hue curves,
split toning) in the comp graph. Show looks are versioned presets in the
program, so every shot of a series grades identically by construction.
Texture inputs are tagged with their colour space on load and converted —
the classic silent-error source is checked, not trusted.

**Automatic check.**
- Gamut audit per delivery target (sRGB/Rec.709/P3/Rec.2020): out-of-gamut
  pixel fraction reported before export, not discovered on a phone.
- Skin-tone vector check where faces are detected/declared; highlight/
  shadow clipping fractions vs declared intent.
- Banding scan on gradients at delivery bit depth; LUT/transform chain
  recorded in the file metadata for reproducibility.

## 15. Delivery

**Studio.** Editorial cuts approved shots; finishing produces masters and
platform versions to distributor specs (codec, resolution, frame rate,
loudness, captions, textless elements), with QC — automated and human —
before anything ships [1]. Quality bar: the file that arrives is the film
that was approved, on every screen.

**FORGE automates.** Delivery is a matrix declared once:
`deliver(master=exr_seq, web=[1080p_h264, 1080x1920], thumb=beat("payoff"))`.
FORGE renders/encodes every cell from the same scene program, generates
thumbnails/poster frames from declared beats, embeds provenance (program
hash, seed, engine version) so any frame can be regenerated exactly, and
ships the **scene program itself** (10–50 MB budget) alongside masters —
the editable source is a deliverable, not an archive afterthought.

**Automatic check.**
- Spec validator per target: resolution, fps, codec/profile, bitrate,
  audio loudness (LUFS) and true-peak, caption presence, file size —
  pass/fail per cell, no silent partial deliveries.
- Visual QC: black/freeze frame detection, dropped-frame count, first/last
  frame matches approved contact sheet (perceptual hash distance).
- Regeneration test: re-render one sampled frame from the shipped program
  and compare hash/perceptual distance — the source really is the film.

---

## How the stages compose in FORGE

The studio relay becomes a build graph. Each stage is a pass with typed
inputs (the layer below), typed outputs, and a gate (its automatic check).
Three consequences matter for Daniel's spec:

1. **Small models can drive it.** The agent never holds the whole film in
   context. It writes one stage's declarations, reads that stage's verdict
   (compact text: counts, bounds, named defects with fixes), and iterates.
   The spec the agent needs at any moment is one stage's vocabulary — the
   Bob/Sculta lesson that a core language fitting on one screen (~1,200
   tokens in Bob's case) plus topic-at-a-time lookup beats a giant API.
   Whether that holds down to the smallest models is measured, not assumed:
   DISCOVERY (a).
2. **The scene stays small.** Every stage stores declarations, parameters
   and seeds — never baked geometry, textures or caches. Instancing,
   procedural materials, field sculpting and recipe-based sims are what
   make 10–50 MB a budget the engine can enforce and report against,
   stage by stage: DISCOVERY (b).
3. **Speed is a quality dial, not a cliff.** Draft/preview/final gears,
   adaptive sampling, denoising and reservoir reuse mean every stage can
   be *seen* in seconds and *finished* in minutes, with the noise/quality
   number attached: DISCOVERY (c).

Failure handling is uniform: a failed gate returns **all** defects found in
that pass in one run (not one error per round-trip), each with location and
suggested fix, and the pass leaves the scene in its last good state. The
agent's loop is therefore: declare → read verdict → patch the named lines →
re-run. That loop, run by a small model with a tight spec and honest
checks, is the engine's central bet.

## Sources

[1] The Production Pipeline — department relay, handoffs, ordering.
https://interactiveprimer.com/concepts/computer-science/computer-animation/rendering/the-production-pipeline
[2] OpenUSD introduction — USD as core of Pixar's pipeline, composition,
non-destructive overrides. https://openusd.org/dev/intro.html
[3] Pixar USD pipeline case studies (SIGGRAPH 2019) — procedural data
amplification, hair rest pose → posed data, instancing/proxies.
https://openusd.org/files/Siggraph2019_Pipeline%20Case%20Studies.pdf
[4] Animation Pipeline Explained — Pixar/Disney stages, surfacing, rigging
controls, 12 principles. https://vinc.ai/blog/animation-pipeline-explained
[5] Houdini Solaris Jumpstart — USD in LOPs, native instancing,
PointInstancer. https://www.sidefx.com/docs/houdini/solaris/jumpstart.html
[6] Sculpting with fields / SDF basics — signed distance, smooth minimum.
https://ollin.art/guide/33-sculptingwithfields.html
[7] Modelling with Signed Distance Fields — CSG ops, Lipschitz/step-factor
validity. https://calculator-toolbox.com/apps/learn/render-procedural-sim/sdf-modelling/
[8] Houdini solver overview — FLIP/Pyro/Vellum/RBD roles, resolution cost.
https://www.artivoxa.com/houdini-vs-houdini-fx-what-are-you-actually-getting-for-the-higher-price/
[9] Houdini 18 solver advances — sparse Pyro, adaptive FLIP projection,
measured sim-time reductions. https://www.cgchannel.com/2019/11/sneak-peek-houdini-18/
[10] Sampling & denoising — 1/√N noise law, OIDN/OptiX, adaptive sampling.
https://www.varsitytutors.com/learner/subjects/blender/slides/adjust-sampling-denoising-and-noise-reduction-strategies-intro/deck
[11] Render-time optimisation — denoiser sample reduction, bounce budgets.
https://www.varsitytutors.com/learner/subjects/blender/slides/optimize-render-time-using-sampling-limits-and-light-bounces-intro/deck
[12] ReSTIR explained — reservoir resampling, one shadow ray per pixel for
many lights. http://deepraster.com/articles/restir-explained/
[13] OpenEXR & OpenColorIO in Nuke/Katana — multi-channel EXR, OCIO/ACES
consistency. https://www.aswf.io/blog/openexr_opencolorio_nuke_katana/
[14] ACES pipeline practice — ACEScg working space, display transform,
texture tagging. https://gihanmaddumage.com/articles/aces-pipeline-blender/

*Upstream design inputs (local checkouts, claims to be re-measured by FORGE
benchmarks, not taken on faith): Bob (`upstream/bob`) — agent-first DSL,
one-screen spec, per-part checks, path tracer + fast draft, cloth/soft/
rigid dynamics, skeletons/walk cycles; Sculta (`upstream/sculta`) —
named-edge selection, lint/inspect verdicts, grammar for local models,
agent benchmark methodology. openSculpt was not present in `upstream/` at
time of writing; its sculpting-as-field-operations direction is treated
here as a design input to verify against the source when it lands.*

---
**Architecture synthesis (ChatGPT Dot lane):** FORGE = semantic world
compiler — one typed scene graph compiled to many derived representations,
incremental regeneration, evidence/quality gates, versioned recipes,
small-model action compiler, ten inventions A1-A10, Y1/Y5/Y20 horizons.
Full text: `docs/ARCHITECTURE.md`. Dot thread:
https://chatgpt.com/dots/98893581e7643650dd52636ae32633f2f11b4d72fc0751921400e55c6fea3fc2~6b115573c03483eaa3f023e55cdb6df6
