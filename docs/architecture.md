# FORGE Architecture Plan

## Mandate
FORGE is not limited to a few kinds of realism. Industries will depend on it completely. Everything Blender, Houdini, Maya and Unreal do, FORGE does perfectly and better, plus capabilities those systems cannot reach, at roughly 1% of their power, on a small laptop, in minutes. Built so any AI that can reason produces the same high quality regardless of model label or size — the engine carries the expertise. Humans can use it directly. The animation bar includes Spider-Man: Into the Spider-Verse level stylised work. Every challenge is an engineering problem to solve with new technology.

Seeds (Bob, Sculta, openSculpt) are reference only (~1%). FORGE is 99% new discovery.

## Core Representation: Compact Reality Recipe (CRR)
A single tiny (KB-scale), executable procedural program that is simultaneously the model, material, rig, animation, simulation, style, light and camera. Evaluation is demand-driven: cost scales with needed resolution, not with scene complexity. This is the primary source of the 1000× power reduction.

## Full Production Stack (parity-and-beyond)
- **Modelling**: constructive solids, hybrid analytic + SDF, watertight by construction, infinite resolution on demand, exact edges/bevels, history that never breaks.
- **Sculpting**: adaptive density brushes that write into the CRR, with pore/wrinkle/cloth-fiber procedural detail consistent under deformation.
- **Rigging**: procedural skeletons and constraints in the recipe; weights and collision volumes derived from the same SDF used for physics.
- **Animation**: keyframe, procedural and physics-driven in one system. Spider-Verse-level stylised animation is first-class — smear frames, stepped holds, graphic silhouette control, multi-style blending generated from compact style recipes.
- **Simulation**: rigid, soft, cloth, fluid, hair, granular under one guaranteed non-interpenetration kernel with adaptive resolution.
- **Rendering**: progressive path tracer + stylised modes (toon, graphic, Spider-Verse ink/outline/halftone) from the same CRR. No separate preview/final pipeline.
- **Compositing and video**: node-based, recipe-native, temporal consistency baked into evaluation.

## Physics: Guaranteed-Contact Universal Solver
Continuous-time, adaptive-resolution constraint kernel (CCD + exact non-penetration projection, event-driven stepping). Handles rigid, cloth, fluid, hair and soft bodies. Same kernel drives both photoreal and stylised motion. Edges/bevels are first-class so contact and lighting respond correctly. No sinking or interpenetration by construction.

## Revolutionary Inventions (the 99%)
1. **CRR as universal production representation** — one executable program for the entire shot; evaluation cost scales with resolution only.
2. **Guaranteed-Contact Universal Solver** — formal non-penetration under continuous time across all simulation types, laptop-minute performance.
3. **Style-as-Recipe** — any visual language (including Spider-Verse) is a compact parametric function applied to any CRR; engine generates smear, hold, graphic silhouette and multi-style blending without external caches.
4. **Engine-Carried Expertise** — CRR grammar, verification primitives, Creative Director loop and Reality Score live in the engine. Model size/label becomes irrelevant; any reasoning model emits valid recipes and receives identical studio output.
5. **Live Reality Score Protocol** — automated multi-axis scoring (geometry, material reflectance, light-transport residual vs photo, physics trajectory vs video, style fidelity, cost) against real reference. This is the production gate and the optimisation objective.

## How the Engine Carries the Expertise
The model’s only job is to reason about intent and emit or edit a CRR. The engine owns watertight geometry, guaranteed contact, procedural microstructure materials, style functions, progressive rendering, temporal consistency and the Reality Score. A 7B model and a 1T model that can both reason produce interchangeable results.

## Industry Dependence
Product visualisation, VFX, games, architecture and animation studios replace multi-tool pipelines with one CRR that is both the asset and the shot. Quality is score-dependent and auditable. Turnaround drops from days/weeks to minutes on existing hardware while fidelity meets or exceeds current offline standards and adds capabilities current tools cannot offer.

## Build Order and Milestones
1. CRR grammar + parser + demand-driven watertight primitive evaluator (box/cylinder/sphere/CSG) + path-tracer stub. Score: watertight product shot, <10 s on reference laptop, basic photo match.
2. Guaranteed-contact rigid-body kernel (drop, stack, no interpenetration). Score against high-speed video.
3. Procedural microstructure materials + full path tracer matching product-shot reference.
4. Cloth, fluid and stylised animation (Spider-Verse style recipe) extensions.
5. Agent skill + live web studio + video export + full Reality Score gate.

Each milestone is scored against real reference captures plus a hard cost budget. The Reality Score is the single source of truth.

## First Actions
- This document and README.md
- Epic issue: FORGE core: CRR language + guaranteed-contact solver + Reality Score Protocol
- First implementation PR: CRR grammar + parser + watertight primitive evaluator
