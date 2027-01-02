# FORGE — Capability Map: surpass everything, at 1% of the power

Daniel's spec, 1 Jan 2027: *everything Blender does, perfectly, better — plus
what Blender, Houdini, Maya and Unreal can never do. Surpass the biggest 3D
software a thousand times, using one percent of the power it uses. Industries
depend on it completely. Built for AI models first, usable by humans 100%.
Any reasoning model, big or small, gets the same high-quality result — the
model's label does not matter. Spider-Man: Into the Spider-Verse animation
level included.*

This document is the map. For every capability the incumbent stack has, it
states: what the incumbent does, the FORGE equivalent, **how FORGE beats it
1000× at ~1% power**, current status, and build order.

## The 1000× / 1% mechanism (why this is engineering, not slogans)

Every incumbent stores **baked results** and rents **human expertise by the
hour**. FORGE stores **recipes** and embeds **expertise in the engine**. Five
multipliers compound:

1. **Recipe, not bake.** A scene is kilobytes of intent (procedural rules,
   seeds, constraints), expanded on demand. City: 1,359 B recipe → 85k tris
   today; target districts in MB, not 13 GB. Storage/transfer/versioning cost
   drops ~1000×. This is the "1% power" base: you never move, load, or
   re-render what a rule can regenerate.
2. **Checks, not eyeballs.** Every operation returns compact evidence
   (watertight? interpenetration mm? contact error? frame-fill? defect codes).
   A small model repairs itself in a loop instead of a senior artist
   reviewing screenshots. Expertise moves from the model's weights into the
   engine's validators — which is why **model size stops mattering**: any
   model that can reason can select recipes, read checks, and iterate.
3. **Semantic actions, not vertex pushing.** The model issues typed intent
   (`place`, `sculpt`, `relight`, `perform beat`) through a constrained
   action compiler; the engine expands via verified recipes and enforces
   units, scale, contact, budgets. Malformed output is impossible by
   construction, not discouraged by prompting.
4. **One world, many truths.** One typed scene graph compiles to render mesh,
   collision, navigation, BIM, simulation, game runtime, XR, plans. Edit a
   door once; every representation updates. Incumbents rebuild per domain.
5. **Realtime + selective fidelity.** Preview and final share one contract;
   path tracing is spent only where it pays (adaptive sampling, denoising,
   caching unchanged dependencies). Minutes, not days; small laptop, not
   render farm.

1000× = recipe compression × check-driven iteration × model-agnostic quality
× single-source multi-domain × realtime selective fidelity. 1% power =
kilobyte recipes, on-demand expansion, no baked data movement, no idle
full-scene re-renders, small-model tokens instead of frontier-model tokens.

**Status legend:** ✅ exists in FORGE today · 🔨 in build (v0.2 lane) ·
📋 designed (doc exists) · 🔭 invention required (named, not yet designed in
detail). Honest statuses only; Daniel's gate is reality tests at 8+/10.

---

## 1. Blender — the everything tool, surpassed line by line

| Blender capability | FORGE equivalent | How FORGE beats it 1000× @ 1% | Status |
|---|---|---|---|
| Mesh modelling (edit mode, modifiers) | Parametric part language + semantic ops; watertight booleans via Sculta-class kernel | Model writes 10 lines, not 10,000 mouse ops; every part checked closed/manifold automatically; recipe KB vs .blend GB | ✅ core, 🔨 kernel |
| Sculpt mode | Brush/sculpt operators as typed actions + reference-fit sculpting (openSculpt-class) | Agent sculpts toward a reference with silhouette/depth evidence scoring each stroke batch; no tablet, no hand skill needed | 📋 |
| Retopology | Automatic quad retopo with topology checks (pole placement, edge flow scores) | Seconds, measured, repeatable; Blender retopo is hours of manual labour per asset | 📋 |
| UV unwrapping | Auto-UV with stretch/seam evidence; triplanar/procedural materials make UVs optional | Most FORGE materials are procedural (seeded micro-detail) — no texture files, no UV labour at all | 🔨 |
| Texture paint | Material recipe painting: paint *properties* (wetness, wear, dirt) as masks over PBR library | Painted result is a few mask parameters, resolution-independent, relightable; not baked pixels | 🔨 |
| Shader nodes | Typed material graph with physical validation (energy conservation, Fresnel correctness) | Impossible to build a physically wrong material; small model selects from proven library + parameters | 🔨 |
| Geometry Nodes | Recipe language itself: typed operators, seeded streams, dependency hashes, bounded evaluation | GN is a GUI for humans; FORGE recipes are text any model writes, versionable, diffable, checkable, reusable across projects | ✅ seed |
| Rigging (bones, constraints, IK) | Anatomy-registered auto-rig: 206-bone skeleton fitted to identity, joint limits, muscle deformation | Rig in seconds from body recipe; Blender rigging is days of specialist work; FORGE rig knows anatomy | 📋 (HUMAN-SYSTEM) |
| Animation (keyframes, graph editor, NLA) | Editable performance representation: beats + contacts + constraints + curves; procedural locomotion/acting | Animate intent ("walk to drain, crouch, look up"), engine solves body; retargets across proportions preserving acting | 📋 |
| Shape keys / facial | FACS acting engine: AUs, gaze, blink, breath, Duchenne rule | Face is never dead; expressions are semantic, scored against reference | 📋 |
| Physics: rigid body | Unified XPBD solver: rigid+joints+rope+cloth+soft+fluid in one loop | No silos (Blender sims ignore each other); interpenetration audit + auto-repair; nothing sinks, ever | 🔨 |
| Physics: cloth | Verlet cloth over flesh, self-collision, wind; garment patterns (Marvelous-class, §7) | Cloth knows the body under it; defect codes for clipping/stretch | 📋 |
| Physics: fluid (Mantaflow) | PBF particle fluid + drain sinks, flow-rate reporting; rain/splash cheap layers | Fluid reports litres/sec to the agent; preview in realtime; Mantaflow bakes for hours then can't be directed | 📋 |
| Physics: fire/smoke | Volumetric fire/smoke recipes with temperature/fuel semantics | Directable after the fact (change wind, re-sim only affected chunk); cached as recipe+seed | 📋 |
| Particles / hair | Groom guides→strands+sim; instanced scatter systems | Hair as recipe (density, curl, clump parameters), not stored strands | 📋 |
| Grease Pencil 2D | 2D-in-3D graphic layer: strokes, halftone, comic shading (Spider-Verse system, §9) | 2D and 3D share one scene graph, one camera, one light story | 📋 |
| Camera tracking / matchmove | Reference fusion: camera/scale calibration, feature tracking, uncertainty per region | Track + rebuild the real set as editable world, not just a camera solve | 🔭 |
| Compositor | Evidence-driven comp: AOVs (depth/normal/ID) generated by default, grade recipes | Comp decisions are checkable data; style looks are versioned recipes, not node spaghetti | 🔨 |
| Video Sequencer (edit) | Editorial layer: shots as recipes, sound-aware pacing, director role | Edit by intent ("tighten to the beat"), re-render only changed shots | 📋 |
| Cycles path tracing | Hyperreal core: path tracing + denoising + adaptive sampling (Bob delegation interim, own core next) | Same look at 32–64 spp + denoise vs 512+; realtime preview shares contract; minutes on small laptop | 🔨 |
| EEVEE realtime | WebGPU hybrid preview: raster G-buffer + RT reflections/GI + temporal denoise | Runs in browser/phone/Vercel; Blender needs install + GPU workstation | 📋 |
| Scripting (bpy/Python) | The recipe/action language IS the API: ~1–2k-token spec a small model holds whole | bpy is a huge GUI-shaped API models hallucinate; FORGE spec fits one screen, schema-validated | ✅ seed |
| Add-ons ecosystem | Recipe registry: versioned packages, licensing, provenance, conformance tests | Add-ons break per version; recipes are data with tests, portable forever | 📋 |
| Asset browser / libraries | Recipe corpus with reuse measurement; reference-to-asset fitting | Assets are parametric (resize/re-material/re-rig free), not frozen meshes | 📋 |
| Rendering farm / queue | Incremental regeneration: only changed dependencies re-render; recipe-hash cache | Farm renders everything; FORGE renders the diff | 📋 |

**What Blender can never do** (architecture, not effort): be driven reliably
by a small model (GUI-shaped state), guarantee physical correctness (no
checks), store a city in kilobytes (baked data model), update film+game+BIM
from one edit (single-domain files), or improve itself from failures (no
learning loop). FORGE is built on those five impossibilities.

## 2. Houdini — procedural/FX king

| Houdini capability | FORGE equivalent | 1000× @ 1% | Status |
|---|---|---|---|
| SOP procedural networks | Recipe language with typed operators + bounded evaluation | Text, model-writable, checkable; Houdini networks need a TD | ✅ seed |
| VEX / wrangles | Typed action compiler; no freehand code needed for 99% | Small model can't write VEX; it can select+parameterise | 📋 |
| FLIP fluids, Pyro, RBD destruction | Simulation compiler: typed quantities, solver capability declarations, fidelity profiles | Preview/cinematic/engineering tiers from one recipe; conservation reported | 📋 |
| Crowds | Agent crowds with behaviour recipes + performance representation | Crowd members are full FORGE characters at LOD, not baked agents | 🔭 |
| Karma rendering | Hyperreal core (above) | Denoise+adaptive vs brute samples | 🔨 |
| PDG/TOPs pipeline | Multi-agent transactions: per-object ownership, revisioned edits, no full rebuilds | Pipeline is the engine, not a separate graph | 📋 |

Houdini's moat is depth; its wall is that only specialists can drive it and
sims bake to disk. FORGE: same procedural soul, agent-native surface,
recipe-cached sims, realtime tiers.

## 3. Maya — character/animation standard

| Maya capability | FORGE equivalent | 1000× @ 1% | Status |
|---|---|---|---|
| Rigging/character TD | Anatomy auto-rig + muscle/flesh deformation (HUMAN-SYSTEM H1–H8) | Seconds vs weeks; anatomy-true | 📋 |
| Animation curves/layers | Performance representation + procedural acting/locomotion | Intent-level animation, retarget-safe | 📋 |
| Bifrost FX | Simulation compiler (above) | One solver family, coupled | 📋 |
| Arnold rendering | Hyperreal core | Low-spp+denoise operating point | 🔨 |
| Pipeline (USD, referencing) | Open format + USD/glTF adapters, stable IDs across regeneration | Referencing that survives edits with semantic identity | 📋 |

## 4. Unreal Engine — realtime/game standard

| Unreal capability | FORGE equivalent | 1000× @ 1% | Status |
|---|---|---|---|
| Realtime rendering (Lumen/Nanite) | WebGPU hybrid tier + instancing/LOD streaming from recipe | Browser/phone, no 100 GB install, no GPU workstation | 📋 |
| Level building / World Partition | Procedural worlds: grammars, ecosystems, cities, interiors from rules+direction | World is a recipe; stream what a rule generates | 📋 |
| Blueprints / gameplay | Behaviour recipes + multi-agent roles; playable from recipe | Game logic as checkable data a small model writes | 🔭 |
| MetaHuman | FORGE human system (own anatomy stack, CC0/MIT stock + built layers) | Ownable, shippable, any identity, no licence wall | 📋 |
| Sequencer cinematics | Director role + editorial layer | Directed by intent, re-render diffs only | 📋 |
| Physics (Chaos) | Unified XPBD + audit/repair | Physics that reports its own defects to the agent | 🔨 |

Unreal's wall: baked assets, specialist editors, hardware hunger. FORGE:
recipe worlds, agent surface, realtime anywhere.

## 5. ZBrush — sculpting standard

| ZBrush capability | FORGE equivalent | 1000× @ 1% | Status |
|---|---|---|---|
| Dynamesh/sculpt brushes | Sculpt operators + reference-fit loop with evidence scoring | Agent sculpts to reference measurably; no hand/tablet | 📋 |
| Polypaint | Property-mask painting over PBR library | Resolution-independent, relightable | 🔨 |
| ZRemesher | Auto quad retopo with flow scores | Seconds, checked | 📋 |
| Fibermesh | Groom recipe system | Parametric hair | 📋 |
| Detail scale (100M polys) | Procedural micro-detail + displacement from recipe | Detail generated at render, stored as parameters | 🔨 |

## 6. Substance — materials standard

| Substance capability | FORGE equivalent | 1000× @ 1% | Status |
|---|---|---|---|
| Designer procedural materials | Procedural PBR library: seeded noise/voronoi, curvature wear, crevice dirt, wet model | Materials are parameters+seeds (bytes), validated physically, infinite resolution | 🔨 |
| Painter layer painting | Property-mask painting (above) | Masks are data, re-usable across assets | 🔨 |
| Sampler photo-to-material | Reference fusion for materials: photo → PBR recipe + uncertainty | Editable recipe out, not baked maps | 🔭 |

## 7. Marvelous Designer — cloth standard

| Marvelous capability | FORGE equivalent | 1000× @ 1% | Status |
|---|---|---|---|
| Pattern drafting/sewing | Garment pattern recipes fitted to parametric body | Pattern auto-fits any identity; sew by semantics | 📋 |
| Cloth sim/fitting | XPBD cloth over flesh, self-collision, defect codes | Cloth+bodily motion coupled in one solver | 📋 |

## 8. The rest of the stack industries depend on

| Incumbent | Domain | FORGE answer | Status |
|---|---|---|---|
| Cinema 4D | Motion graphics | Director + kinetic type + style engine; recipe motion systems | 📋 |
| After Effects / Nuke | Comp/mograph | Evidence comp + editorial layer, AOV-native | 🔨 |
| 3ds Max / Revit / Archicad | Arch-viz/BIM | Semantic buildings: structure, light, circulation, cost, code; plans/sections derived | 📋 |
| SolidWorks / Fusion (CAD) | Product/manufacturing | Watertight kernel + STEP-class export + tolerance checks | 🔨 |
| Unity | Games/XR | Recipe runtime, WebGPU/XR tiers | 📋 |
| TouchDesigner | Realtime interactive | Live recipe evaluation, sensor/input streams | 🔭 |
| SpeedTree / Gaea | Vegetation/terrain | Ecosystem/terrain grammars in recipe language | 📋 |
| Character Creator / iClone | Characters | Human system (own stack) | 📋 |
| Render farms (whole industry) | Compute | Incremental diff rendering + denoise; farm becomes optional | 📋 |

## 9. Spider-Verse style engine — stylisation as first-class, beside hyperreal

Daniel: *Spider-Man: Into the Spider-Verse level animation.* That look is not
a filter; it is a designed graphic system. FORGE treats **style as a recipe
layer over the same world** — hyperreal and Spider-Verse are two style
contracts on one scene graph, switchable per shot, per character, per frame.

Components to build (all 📋 designed here, build order §11):

1. **Comic shading model:** stepped diffuse (2–4 tone bands) with artist
   terminator control, rim/edge light as graphic shapes, halftone dot
   screening in shadow/midtone (screen-space, angle per character), Ben-Day
   colour offsets, print misregistration (CMYK channel shift) as a parameter.
2. **Graphic line system:** ink outlines from geometry+normal+depth evidence
   (the AOVs FORGE already emits), variable line weight by importance,
   hatching/cross-hatch fills driven by light direction, motion lines and
   impact frames as directed elements.
3. **Frame-rate stepping:** characters animated on twos/threes/sixes against
   smooth camera (the Spider-Verse signature), per-character step rates,
   pose-hold emphasis, smear frames and stretched in-betweens as performance
   parameters — the animation system must support stepped timing natively,
   with checks so contacts still plant.
4. **Graphic compositing:** panel borders, split frames, thought/caption
   boxes, onomatopoeia as 3D-anchored type, colour-script palettes per
   universe/character, chromatic aberration and print grain.
5. **Style checks:** the evidence engine scores style too — halftone
   regularity, line stability (no boiling), stepping consistency, palette
   discipline — so a small model can direct Spider-Verse quality and repair
   defects from codes, exactly like hyperreal.
6. **Mixed-style worlds:** hyperreal street + comic character + painterly sky
   in one frame, each element carrying its style contract; light story stays
   unified (one of the 10 realism laws, applied graphically).

Why FORGE wins here: incumbents fake this with shader hacks per project.
FORGE makes style a versioned, checkable, model-directable recipe — any
reasoning model can request "Spider-Verse, Miles palette, on twos" and the
engine enforces the graphic system.

## 10. What no incumbent can do — the 99% discovery layer

These are FORGE inventions, not features copied from anyone:

1. **Semantic world compiler** — one graph, many truths (film/game/BIM/sim/XR).
2. **Small-model action compiler** — model-agnostic studio quality; label
   doesn't matter, reasoning does.
3. **Evidence/defect-attribution engine** — render → localise cause → repair
   → regression test. Every fix permanent.
4. **Reality benchmark** — public, reproducible, hidden tests; "studio
   quality" made measurable; competitors grade themselves by it.
5. **Unified coupled physics with audit/repair** — nothing sinks, ever, and
   the engine proves it in millimetres.
6. **Procedural micro-detail materials** — hyperreal surfaces from seeds.
7. **Human system** — anatomy-registered, FACS-acting, procedural locomotion.
8. **Style engine** — hyperreal ↔ Spider-Verse as switchable contracts.
9. **Self-improving skill** — failure/repair traces become regression fixtures
   and recipe updates, proven on held-out tasks.
10. **Creative director role** — shot design, pacing, critique inside engine.
11. **Reference fusion with uncertainty** — any input (photo/video/sketch/
    voice/scan) → editable world that knows what it doesn't know.
12. **Multi-agent studio transactions** — director/modeller/animator/lighter
    agents editing one world without overwriting each other.

## 11. Build order (dependency-ordered, reality-gated)

1. **Hyperreal core + checks** (v0.2 running): path tracing/denoise, PBR
   library + wet model, physics audit/repair, reality benchmark harness.
2. **Recipe/action compiler hardening:** schema, constrained actions, recipe
   retrieval; small-vs-large held-out measurement.
3. **Human system H1–H4:** body+face fusion, surface, acting, locomotion.
4. **Style engine v1:** comic shading + halftone + lines + stepping on the
   mechanism/character flagships; Spider-Verse reality test vs film frames.
5. **Simulation compiler:** fluid/fire/cloth fidelity tiers, coupled XPBD.
6. **Studio + director:** live interface, editorial layer, BYO-key generation.
7. **Worlds:** city/architecture grammars, BIM derivation, game runtime tier.
8. **Ecosystem:** open format/protocol, registry, benchmark authority,
   self-improving loop.

Each phase gates on reality tests (8+/10, no category <6, cost on the same
row). A capability counts as "surpassed" only when its reality test beats
the incumbent's output at a fraction of the cost — measured, never claimed.

## 12. Industry dependence — why they stop here

Film, games, architecture, product, science, XR, robotics, education: each
industry today rents a different baked-data silo and specialist labour.
FORGE gives all of them one editable world format, one check system, one
benchmark, realtime on small machines, and quality that does not depend on
which model or how many specialists they can afford. Dependence follows
from the format+protocol+benchmark+skill+ecosystem compounding — to
outbuild FORGE, a competitor must outbuild all five at once.

*Companion docs: VISION.md · ARCHITECTURE.md · PIPELINE.md · DISCOVERY.md ·
REALITY-BENCHMARK.md · REALITY-REFERENCE.md · RENDERING-RESEARCH.md ·
PHYSICS-RESEARCH.md · HUMAN-SYSTEM.md · UPSTREAM-STUDY.md*
