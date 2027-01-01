# FORGE Architecture Plan

## Mandate
FORGE is not limited to a few kinds of realism. Industries will depend on it completely. Everything Blender, Houdini, Maya and Unreal do, FORGE does perfectly and better, plus capabilities those systems cannot reach, at roughly 1% of their power, on a small laptop, in minutes. Built so any AI that can reason produces the same high quality regardless of model label or size — the engine carries the expertise. Humans can use it directly. The animation bar includes Spider-Man: Into the Spider-Verse level stylised work. Every challenge is an engineering problem to solve with new technology.

Seeds (Bob, Sculta, openSculpt) are reference only (~1%). FORGE is 99% new discovery.

## FORGE Law: Absolute Realism, Engine Handles Everything (always the law)
Absolute realism, no limits. Engine optimised for 100% perfection at every shot, whatever you want to build, even rubbish if you desire — perfection is the optimisation. It already knows how to put things together on its own. In Blender you must be good at arranging/checking/lighting/camera; in FORGE you don't have to be good at anything, the engine handles it all.

**Correction:** This perfection / no-skill-needed law is not new. It was always the law, alongside everything else. Narrowing was a failure of expansion. The law applies to every dimension. Blind spots are hunted across all dimensions and sorted into inventions, gates and PRs. Do not narrow.

**Breakthrough (added):** FORGE is for EVERYTHING: gaming, movies, videos, short films, all of it. When you compile a game in FORGE it retains 100% quality/realism and is playable at that same quality on ANY cheap device — no Nvidia GPU, no expensive phone, no expensive setup needed. Existing games/models from other engines: with a few commands they are rebuilt entirely in FORGE, free, decluttered — a 10GB model becomes 2–5MB at the same exact quality. This is a real discovery to make and measure, not delusion: prove it with numbers or find where it breaks and invent past it.

Consequences:
- One CRR source compiles to every target (film, video, short film, playable game, XR, web, low-end device) at the same perceived quality.
- Semantic distillation importers rebuild foreign assets natively in FORGE at MB scale.
- Device-invariant runtime delivers the same perceived 100% quality on any cheap device.
- Quality-preserving degradation: weaker device never looks visibly worse.
- Reality Score includes measured size, quality and fps gates that are published and reproducible.

## Core Representation: Compact Reality Recipe (CRR)
A single tiny (KB-scale), executable procedural program that is simultaneously the model, material, rig, animation, simulation, style, light, camera, sound, touch, timing, manufacturing constraints, accessibility metadata, rights, distribution intent and target profile. Evaluation is demand-driven: cost scales with needed resolution, not with scene complexity. This is the primary source of the 1000× power reduction and the size collapse (GB → MB).

The CRR is emitted or edited by any reasoning model, or produced by a semantic distillation importer. The engine then completes, repairs and evaluates every dimension until the perfection gate passes, then compiles to any target.

## Universal Compile Targets
One FORGE scene or game (one CRR) compiles to:
- Film render / offline path-traced frames
- Video / short film (temporal consistency baked in)
- Playable game (interactive, real-time)
- XR (comfort, latency, presence gates)
- Web
- Low-end device (CPU-only, integrated graphics, cheap phones)
All from the same source, with measured quality and fps gates per target.

## Semantic Distillation Importers
Architecture for ingesting existing games and models from other engines:
- Parse foreign formats (meshes, materials, scenes, game logic where available).
- Understand them semantically (intent, materials, physics, style).
- Rebuild natively as CRR (procedural, decluttered).
- Few commands, free. Target: 10GB foreign model → 2–5MB native CRR at the same exact measured quality.
This is a discovery to prove with numbers or invent past the breaking point.

## Device-Invariant Runtime
The same perceived 100% quality/realism on any cheap device. No Nvidia GPU, no expensive phone, no expensive setup required. Runtime adapts evaluation (resolution, samples, LOD, procedural detail) so the output meets the quality gate on the named hardware.

## Quality-Preserving Degradation
Weaker device = invisible degradation. Never visibly worse. The engine chooses which details to evaluate procedurally or at lower cost so that the Reality Score image/physics/composition axes still pass; the degradation is not perceptible against the reference.

## Measured Size / Quality / FPS Gates (Reality Score extensions)
Added to the Reality Score Protocol as hard gates (failure zeros the score):
- **Size gate**: bytes in vs bytes out. Example target: 10GB foreign asset → 2–5MB native CRR while quality axes remain ≥ 99.
- **Quality gate**: quality before vs after (PSNR/SSIM/ΔE, physics RMSE, composition) must not drop below threshold; perceived quality identical.
- **FPS gate**: frames per second on named cheap hardware (reference low-end laptop, integrated GPU, cheap Android) must meet the interactive or playback target while quality gates pass.
All measurements published, reproducible, and part of the perfection gate.

## Full Production Stack (parity-and-beyond)
Modelling, sculpting, rigging, animation (including Spider-Verse-level stylised), simulation, rendering, compositing, video, universal targets, distillation importers, device-invariant runtime, quality-preserving degradation, plus auto-completion and repair across all dimensions.

## Physics: Guaranteed-Contact Universal Solver
Continuous-time, adaptive-resolution constraint kernel (CCD + exact non-penetration projection, event-driven stepping). Handles rigid, cloth, fluid, hair and soft bodies. Same kernel drives both photoreal and stylised motion and is used by both offline and real-time targets. No sinking or interpenetration by construction.

## Revolutionary Inventions (the 99%)
1. CRR as universal production representation (one source, every target).
2. Guaranteed-Contact Universal Solver.
3. Style-as-Recipe (including Spider-Verse).
4. Engine-Carried Expertise.
5. Live Reality Score Protocol + Perfection Gate (now including size, quality-before/after, fps).
6. Zero-Skill Shot Completion across every dimension.
7. Semantic Distillation Importers (GB → MB at identical quality).
8. Device-Invariant Runtime + Quality-Preserving Degradation.

## Blind-Spot Hunt: Dimensions, Demands, Inventions, Gates, Ownership
(Previous table retained; new rows for the breakthrough)

| Dimension | What the law demands | Blind spot / missing invention | Gate that proves it | Lane / PR owner |
|---|---|---|---|---|
| Universal targets | One CRR → film, video, game, XR, web, low-end | Target-adaptive compiler and runtime | Per-target Reality Score → 100 within cost/fps | Architecture (this lane) |
| Distillation | 10GB foreign model → 2–5MB native at same quality | Semantic importer + native rebuild | Size ratio + quality-before/after both pass | Architecture + Codex |
| Device-invariant | Same perceived quality on any cheap device | Adaptive evaluation that preserves score | FPS + quality gates on named low-end hardware | Reality Score lane (this) |
| Quality-preserving degradation | Weaker device never looks visibly worse | Invisible degradation policy | Side-by-side perceptual score vs reference on low-end | Reality Score lane (this) |
| Size / quality / fps measurement | Published, reproducible numbers | Hard gates in protocol | Bytes, quality delta, fps all published and gated | Reality Score lane (this) |

(Full prior dimension table remains; do not narrow.)

## How the Engine Carries the Expertise
The model or importer supplies intent or a foreign asset. The engine owns every dimension, completes, repairs, distills and evaluates until the perfection gate (including size, quality and fps) passes, then compiles to any target. Model size and label are irrelevant. The user needs no skill and no expensive hardware.

## Industry Dependence
Games, films, short films, product visualisation, XR, manufacturing and education all run from one CRR. Existing assets are distilled for free. Everything runs at 100% perceived quality on cheap devices. Quality is score-dependent and auditable.

## Build Order and Milestones
1. CRR grammar + parser + watertight primitives (PR #4).
2. Reality Score harness + guaranteed-contact seed (PR #3).
3. Perfection loop (PR #6) + auto-arrange (PR #7).
4. Measured size/quality/fps gates added to Reality Score (next PR in this lane).
5. Universal compile targets (film / video / game / low-end) from one CRR.
6. Semantic distillation importer prototype (prove or break the 10GB→2–5MB claim).
7. Device-invariant runtime + quality-preserving degradation.
8. Remaining dimensions (sound, touch, manufacturing, accessibility, XR, etc.).

## First Actions (updated)
- This document (breakthrough baked in)
- Coordinate with Duet (PR #3, #6) and Codex (PR #4, #7, issue #5)
- Next PR in architecture/Reality Score lane: measured size/quality/fps gates + universal target stub that scores a simple CRR on a named low-end profile
