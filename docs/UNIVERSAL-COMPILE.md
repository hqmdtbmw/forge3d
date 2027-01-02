# Universal Compile — one engine, everything, any device

Daniel, 1 Jan 2027: FORGE is for gaming, movies, videos, short films,
everything. Compile a game and it retains 100% quality/realism, playable at
the same quality on any device — cheap budget device, no Nvidia GPU, no
expensive phone, no setup, no streaming stress. Existing games/models from
other engines rebuild into FORGE with a few commands, free, decluttered:
a 10GB model becomes a 2–5MB FORGE model, same exact quality, everything
stays. Not delusion: a discovery that has to be made, measured.

## The mechanism (why this is engineering, not magic)

Baked assets store every vertex, texel and keyframe. A FORGE recipe stores
*meaning*: semantics, parameters, materials, physics, logic, provenance.
Three compilers do the work:

1. **Distiller** (`src/distill.js`) — existing asset → semantic recipe.
   Declutter (weld, dedupe materials/parts, drop dead data), quantize with
   a reported error bound, delta-varint streams, animation key reduction,
   textures → procedural material recipes. Next invention: **semantic
   refit** — recognise "this 40MB mesh is a city block / bolt / tree /
   human" and replace baked data with the generator + parameters that
   reproduce it. That is where 10GB → 2–5MB lives: our own city proves the
   ceiling, 1,359-byte recipe ↔ 2.81MB baked GLB (2,068×), same scene.
2. **Device-invariant runtime** (`src/runtime.js`) — one recipe compiles
   to film / video / short / game / XR across five device tiers (potato
   CPU → cinema). Degradation ladder degrades *cost* — samples, background
   detail, resolution scale, effect density — never hero geometry,
   material or story. Same hero on a ₦40k phone and a desktop GPU;
   deterministic plans, frame budget estimated before a frame is drawn.
3. **Game compile** (`game/`) — flagship scene → playable slice:
   fixed-step deterministic physics, input, camera, collectibles, canvas
   render, zero dependencies, runs in any browser.

## Measured proof (1 Jan 2027, shared VM, `tests/universal.test.js`)

| Asset | Before | Distilled recipe | Gzipped | Quality delta |
|---|---|---|---|---|
| Daniel's figure.glb (65 joints, 28,106 tris) | 3,276,888 B | 1,452,579 B (2.26×) | 591,679 B (**5.54×**) | geometry error bound **0.013mm**, tris 100% retained, anim keys 106,665→22,938, 4 images (718,619 B) → procedural material recipes |
| City GLB (85,110 tris) | 2,813,932 B | 1,144,206 B (2.46×) | — | error bound 1.38mm over ~180m span, tris 100% |
| Synthetic large city (338,586 tris) | 11,228,284 B | 4,491,444 B (2.5×) | 679,726 B (**16.5×**) | error bound 2.69mm at city scale |
| City as native FORGE recipe | 2,813,932 B baked | **1,359 B** | — | **2,068×**, identical scene by construction |

Honest state: compression+declutter alone gives 5–16×. The 10GB→2–5MB
claim (2,000–5,000×) requires semantic refit, proven possible by the
native-recipe row, not yet built for arbitrary imports. That is the
discovery to make, below — measured at every step, never faked.

Runtime plan, 500k-tri game recipe: potato tier est. 10.97ms/frame (60fps
cap) with hero 200k tris identical to desktop (2.49ms); only background
detail/samples/resolution scale degrade. Cost model is order-of-magnitude
until calibrated against real devices in the Reality Benchmark.

Game slice: headless step+project **2,741 fps** on VM CPU, deterministic
(same inputs → identical state), package **5,122 bytes** total. Playable:
`game/index.html`, WASD + Space + Q/E.

## Importers

Working slices: GLB (full distill), OBJ (geometry/materials), Unity YAML
scene + script hooks, USD text prims, Unreal .uproject modules/plugins.
Named lanes: FBX (fbx2gltf/Assimp), .blend (headless Blender export),
Unity/Unreal full asset+logic graphs. Every importer outputs the same
semantic recipe; logic becomes FORGE behaviour nodes, physics becomes
FORGE colliders/constraints, materials become procedural recipes.

## Inventions to build (gates, not promises)

1. **Semantic refit engine** — recognise generators inside baked data
   (city, building, bolt, tree, human, vehicle…), refit parameters,
   residual-encode only what the generator cannot reproduce.
   Gate: 100MB real model → ≤5MB, reality-score delta ≤0.1, blind A/B.
2. **Texture-to-procedure compiler** — image → procedural material graph
   + tiny residual; gate: PSNR/reality delta measured, licence carried.
3. **Logic transpiler** — Unity C#/Unreal Blueprint → FORGE behaviour
   semantics with playability proof (solver-bot playthroughs, 0 softlocks).
4. **Perception-budget renderer** — spend samples only where the eye
   lands; hero identical, cost collapses. Gate: joules/frame ≥10× better
   than incumbent at equal reality score, on a real budget phone.
5. **Deterministic cross-device simulation** — same game state on every
   device, replay-verified; multiplayer without hardware advantage.

## Build order

Distiller v1 (done) → semantic refit for top asset classes → texture
compiler → FBX/Blender/Unity/Unreal full lanes → logic transpiler →
device calibration on real budget hardware → perception-budget renderer →
one-command `forge import game.zip` → playable everywhere.
