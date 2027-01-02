# FORGE — Upstream Study: Bob, Sculta, openSculpt

Date: 2027-01-01. Sources: Bob and Sculta read as plain text from local clones
(`README`, `docs/FAQ.md`, `AGENTS.md`, `ROADMAP.md`, `llms.txt`, `docs/BENCHMARKS.md`,
`Cargo.toml`); nothing was run or built. **openSculpt clone was absent/partial** (clone
terminated after Bob+Sculta); its facts are web-sourced from its public GitHub README
(crawled 2027-01-01) and unverified against source. All speed/size/pass-rate numbers are
**vendor-claimed** unless marked verified — none were independently verified in this study,
because executing upstream code was out of bounds. Treat every number as a claim to
reproduce in FORGE's own benchmark harness.

## The three in one line each

- **Bob** (`Bndrwe/bob`, MIT): the broadest engine — modelling + sculpting + path-traced
  photoreal render + physics/cloth/fluid + rigged characters in one ~1.3 MB static binary,
  language derived from Sculta-Pipe. Written in Rattle (Anthropic's verified systems
  language, `.rt` sources, Bazel proofs); Windows/macOS/GPU builds are separate/experimental.
- **Sculta** (`wrong-nebula/sculta`, MIT, v0.6.0): the sharpest kernel — pure-Rust
  watertight polyhedral modelling, ~820-token spec, GBNF grammar, transactional MCP,
  20-format conversion, WASM/edge deployment. Deliberately no photoreal render, rig, or
  physics in core; those are planned companion apps.
- **openSculpt** (`ig-shadow-walker/openSculpt`, GPL-3.0-or-later, web-sourced): the
  sculptor — headless digital sculpting for agents, C++ engine compiled to WASM under a
  TypeScript CLI/MCP/library (Node 22+), 300+ tools, retopology/UV/painting, reference-image
  fitting, versioned project folders. No renderer of its own (examples rendered in Blender).

## Capability matrix

| Capability | Bob | Sculta | openSculpt (web) |
|---|---|---|---|
| Modelling ops | Primitives, revolve/extrude/loft/sweep/tube/sheet, gears, threads, 3D text, terrain, trees/foliage, sketches (`rect2d`/`fillet2d`/`cut2d`), bend/twist/taper/lattice, instancing, groups/hierarchy with pivots, `join` without boolean | Same family (Bob follows Sculta-Pipe): primitives, gear, thread, text3d, revolve, loft, sweep, sheet, extrude2d with holes/planes, patterns, `map_surface`, relational placement (`on`, `align`), semantic edge/face selectors (`top_rim`, `vertical`) | Scripted parts (`box`, `lathe`, `extrude`, `loft`, `tube`, `sweep`, `cut`), sizes separated from shapes so one number rebuilds dependents; sandboxed scripts, 3 s limit |
| Booleans / kernel | Exact local booleans + BSP fallback; local redo (160 sequential cuts ~0.05 s, claimed); smooth (SDF-style) add/cut/intersect; bevel, shell, inset, subsurf, mirror, array | Double-precision polyhedral kernel, BVH booleans, multi-hole batching, bevel, shell, crease-aware Catmull-Clark subsurf, voxel remesh, QEM decimate; strict-by-default manifold check with rollback | Booleans, bevels, cuts, voxel remesh, subdivision levels; closed named parts; merge parts with one unwrap/texture each |
| Sculpting | Brush strokes as text (`sculpt([...])`: draw/clay/dig/crease/ridge/pinch/pull/inflate/flatten/fill/smooth, mirror, paths), adaptive triangles, stays closed | None in core (remesh/decimate only); retopology delegated to companion Hullyeah | Core strength: 300+ tools — brushes with symmetry, masks, noise/pores/wrinkles, cloth, hair strands, starter head/body/hand meshes, tool discovery by words |
| Materials / texturing | Principled BSDF (metal/glass/clearcoat/sheen/emission/SSS), procedural shaders (wood, marble, brick, windows-with-rooms, wear/dirt), photo textures, fur/grass, `unwrap()` UVs; **one material per part** | PBR `mat()` (colour/metallic/roughness/alpha/transmission/ior/emissive), vertex colours, LSCM UV via `unwrap()`, tangents; no procedural shader library | Painting: fills, masks, layers, view-projection repaint via external image tools, colour settling in grooves; per-part textures; normal-map baking to game asset |
| Lighting / render | CPU path tracer (BVH, denoiser, HDRI, physical sky, DOF, bloom, AgX/ACES), `--fast` raster mode, `photo()` one-line room/window/lens, weather (snow/rain/fog/wind), live preview window + LAN/phone + single-file HTML; optional `bob-gpu` (NVIDIA, AMD experimental), Metal experimental | Zero-GPU studio PNG preview (~4 ms 4-view quad, claimed), SVG dimensioned blueprints, section views; photoreal/EEVEE-style renderer explicitly a future companion app | Look/preview images for agent inspection; final rendering external (Blender Cycles in examples); reference-image compare/fit is its visual loop instead |
| Animation / rig | Keyframes/`t`-driven scripts, motion blur, GIF/Y4M/PNG frames, animated GLB; skeletons (biped/bird/quadruped/custom), auto-skinning, cycles (walk/run/idle/jump/wave/flap), IK-ish `reach`, jiggle, morph targets (blink/talk/smile), named clips, humanoid/mixamo/unreal bone names, sockets, root motion | None in core; rigging/animation planned as companion (BoneDry); group/inst hierarchy in GLB only | Parts can be animated/rebuilt individually (per README); no rig/skinning system described — verify against source |
| Physics / sim | Rigid-body `drop` (≤1,000 parts), hinge/slider joints with motors/springs/limits, `push`, rope/chain, cloth, soft bodies, particle fluid (~8k drops), joint outcome report lines | None in core (optional `sculta-fem` crate exists in workspace; scope unverified); clearance/section queries instead | Cloth listed among sculpt tools; no rigid-body/fluid sim described |
| Export / import | Out: GLB (PBR+lights+camera+clips), STL, OBJ, 3MF, STEP (true cyl/cone faces where scripted), USDZ/USDA, PLY, OFF, AMF, DAE, X3D, WRL, SVG drawing; FBX via separate `bob-fbx`. In: GLB/glTF, STL, OBJ, 3MF, PLY, OFF (no `.blend`, no STEP import) | Out/in across ~20 formats: GLB/glTF, analytic B-Rep STEP AP214, 3MF, STL, OBJ, PLY, OFF, USDA/USDZ, DAE, AMF, X3D, WRL, FBX, VOX, DXF/SVG (2D↔3D), `.blend` via Blender bridge; STEP import needs separate `sculta-cad` | In/out: GLB, FBX, OBJ, STL, PLY, USD. No STEP/CAD, no 3MF claimed |
| Agent interface | `bob spec` ~1,200 tokens core, topics on demand (`bob spec gear rig`); per-part checks (watertight, genus, volume, bbox, near-touch warnings); all errors in one run with line/column/fix; `assert` contracts (clearance/connected/grounded/swing_clear); `--preview`; MCP with script-diff updates; batch variants (token cost <½ per model, claimed); skill file | `sculta spec` ~820 tokens; MCP 4 tools ~1,300 tokens total; transactional eval with rollback, checkpoint/undo, delta-first observations (~85-token diagnostics), zero-token-when-clean lint/critique, CAD facts drill-down (bores, wall thickness, symmetry), GBNF grammar for constrained decoding, HTTP server, JS/WASM + edge runtimes | CLI + MCP (17 tools defined once) + TypeScript library + skill; short text answers; transactional step lists (all-or-nothing with reason); persistent versioned project folder (undo next day, human/agent turn-taking); reference-image `compare` numeric diff + `--fit` |
| Binary / runtime | 1,299,010-byte static binary, no deps (Linux x86-64 AVX2 is the proved build; no-AVX2/Win/macOS experimental); MCP needs Python 3.8+; peak ~2 MB RAM on its bench (claimed) | Native ~6–9 MB, WASM ~3 MB, zero deps, pure Rust (1.82+); npm `sculta-3d`, Docker ~15 MB scratch image, Python sandbox wrapper | 57 MB on disk (351 MB with Node), 35 MB download (claimed); Node 22+, engine is prebuilt WASM in-repo, Emscripten only to rebuild engine; ~300 MB+ RAM per command (claimed) |
| Speed claims (all vendor) | 31-part bench: 1.97 ms whole run vs Sculta 3.95 ms (2.0×) vs Blender 482 ms (245×); modelling-only 0.65 ms; cold start 0.77 ms; 268-crater sphere ~1.1 s. Own test parts, shared 4-core box, startup-dominated vs Blender | 12 models × 9 labs: 95.5% pass@3 vs 79.1% Blender `bpy`, 3.5× fewer completion tokens; cold eval+export ~15 ms; 100-scene stress 100/100 watertight; fuzz 11k ops/2.46 s byte-identical GLB. Pre-v0.6 numbers, not rerun for 0.6.0 | vs Blender 5.2 on M4 Pro: start+ball+GLB 0.16 s vs 0.57 s; 500k-tri boolean 0.10 s vs 0.27 s; 400k→5k quads 2.9 s; loses on unwrap (1.6 s vs 0.02 s), subdivide, voxel remesh memory. Command ~0.2 s end-to-end |

## What FORGE takes from each

**From Sculta (the kernel + agent contract):** Sculta-Pipe as the base language grammar
(pipe ops, semantic selectors, relational placement, comprehensions/macros); the
~820-token progressive spec pattern; transactional eval with rollback and delta-first
observations; strict watertight-by-default with near-touch/clearance/section queries and
`assert` contracts; GBNF constrained-decoding grammar for small local models; analytic
STEP + 20-format conversion discipline; WASM/edge deployment shape. MIT: absorb directly.

**From Bob (the breadth + look):** proof that one small binary can carry modelling,
sculpt brushes, path tracing, physics, cloth/fluid, rigs and clips behind the same pipe
language — FORGE's module map. Specifically: `photo()` one-line staging, procedural
shader library, fur/weather/buildings as scene verbs, joint/rope/cloth/soft/fluid with
text outcome reports an agent can verify without seeing pixels, skeleton/cycle/morph
system with engine-standard bone names, batch-variant token economics, live preview +
single-file HTML share. MIT: absorb directly; reimplement in FORGE's chosen runtime
rather than inheriting the Rattle/Bazel toolchain unless its proof story is wanted.

**From openSculpt (the sculpt workflow, clean-room):** brush/mask/symmetry tool taxonomy
and discovery-by-words; retopology-to-even-quads and unwrap/bake finishing pipeline;
reference-image loop (cut out, measure outline/colour/depth, numeric `compare`, `--fit`
pull-to-silhouette, 2–4 views → closed coloured model); view-projection painting;
versioned project folder with durable undo and human/agent turn-taking; named-parts
philosophy (parts a person would name, each closed, hide/recolour/rebuild). GPL: ideas
and workflow only in the core; actual engine via separate-process adapter or GPL edition
(see `LICENCES.md`).

## Gaps none of them solve yet — FORGE discovery targets

1. **One engine, all the way to a finished film.** Bob renders/physics/rigs but is
   triangle-soup sculpting with one material per part; Sculta stops at preview PNG;
   openSculpt stops before rendering. Nobody carries a scene from script → sculpt →
   retopo/UV → PBR → rig → sim → path-traced 1080p video with sound, in one
   deterministic, agent-checkable pipeline. FORGE target: unified scene IR where every
   stage is a pure function of the script + seed, renderable identically CPU/GPU/browser.
2. **Small-model reliability beyond CAD parts.** Sculta's 95.5% is exact-dimension parts;
   open-ended props/characters still need multi-pass visual refinement everywhere.
   FORGE target: hierarchical decomposition verbs (part trees with budgets), visual
   self-critique against reference silhouettes (openSculpt's compare, generalised),
   and constrained decoding + repair operators so a small model converges in ≤3 turns
   on organic subjects, measured on a public FORGE bench.
3. **True multi-material, editable topology.** One material per part (Bob), triangle
   sculpting without face loops (Bob/openSculpt), quad retopo as a finishing step rather
   than a living representation. FORGE target: per-face material/attribute channels and
   quad-dominant sculpt topology with crease/loop preservation through booleans.
4. **Exact CAD + organic in one kernel.** STEP output is analytic only where the script
   used analytic primitives; sculpted/smooth-blended forms degrade to faceted planes.
   FORGE target: hybrid B-Rep/SDF/mesh kernel with error-bounded conversion both ways,
   so a sculpted part can still be measured, sectioned, and manufactured.
5. **Simulation that composes.** Bob's rigid/cloth/soft/fluid are separate systems that
   ignore each other (fluid vs cloth explicitly); no fracture, no two-way coupling, no
   determinism guarantee across machines stated. FORGE target: one solver substrate
   (e.g. position-based dynamics) for rigid/cloth/soft/rope/fluid/fracture with
   fixed-seed determinism and text-verifiable outcomes.
6. **Characters that act.** Ready cycles and morphs exist (Bob); nobody has
   dialogue-driven facial/body performance, retargeting from video, or cloth/hair that
   survives export as editable rigs rather than baked morphs. FORGE target: performance
   layer (phoneme/viseme + gesture tracks as script verbs) over standard humanoid rigs.
7. **Procedural worlds, not just props.** Trees/buildings/weather are garnish verbs;
   no terrain+city+vegetation+atmosphere system with LOD/streaming, and fur/weather
   don't export. FORGE target: instanced procedural environment generation with
   exportable LODs and a 10–50 MB scene budget via procedural regeneration, not baked data.
8. **Speed where it hurts.** Modelling is milliseconds everywhere; rendering, fluid,
   cloth, unwrap, and retopo are seconds-to-minutes and mostly CPU. FORGE target:
   GPU/WebGPU path for render + sim + sculpt with CPU fallback, incremental
   re-evaluation (only changed subtrees rebuild/re-render), and honest per-stage budgets
   in the agent feedback loop.
9. **Verification of looks, not just solids.** Checks prove watertightness, not that the
   mug looks like the reference or the mechanism reads on camera. FORGE target:
   render-based assertions (silhouette IoU, colour/lighting targets, readability at
   thumbnail size) as first-class `assert`s beside geometric ones.
10. **Provenance and reproducibility.** Byte-identical output is claimed by Sculta for
    GLB; nobody ships signed scene provenance (script+seed+engine version → hash) for
    generated assets. FORGE target: content-addressed builds, so any asset can be
    regenerated and audited from its script alone.

## Other serious engines worth absorbing (web-sourced, licences as reported)

1. **build123d / CadQuery on OpenCascade (OCCT)** — Apache-2.0 (OCCT itself LGPL-2.1
   with exception). Exact B-Rep CAD-as-code in Python; current text-to-CAD benchmark
   leader. Take: true B-Rep operations (fillets, lofts, sweeps with exact surfaces),
   STEP fidelity, and the agent-harness patterns around them. Adapter or reference,
   given Python/OCCT weight.
2. **Manifold** (`elalish/manifold`) — Apache-2.0. Guaranteed-manifold mesh booleans,
   C++/WASM/JS. Take: robust boolean kernel design and SDF-to-mesh; a credible
   embeddable kernel candidate for FORGE core.
3. **Blender headless (`bpy`)** — GPL-3.0-or-later. The full studio (Cycles, Geometry
   Nodes, sculpt, rig, sim) as a separate process. Take: adapter target for final
   render/sim, `.blend` interchange, and the benchmark baseline every upstream already
   measures against. GPL: adapter/GPL-edition only, never linked into a non-GPL core.
4. **Three.js + WebGPU/WebGL** — MIT. Browser scene graph, glTF pipeline, node materials.
   Take: FORGE's live studio/viewer layer and single-file HTML export; WebGPU compute
   as the GPU path for sculpt/sim/render previews.
5. **libfive / Fidget (implicit SDF kernels)** — MPL-2.0. Functional implicit modelling
   with derivatives and adaptive meshing. Take: smooth-blend SDF algebra and
   error-bounded meshing for organic forms that stay exact and editable.
6. **OpenUSD** — Apache-2.0 (modified). Scene composition, variants, instancing,
   time-sampled animation. Take: FORGE scene IR design lessons (composition arcs,
   payloads/LOD) and USD as a first-class export beside GLB, not an afterthought.

Gaussian splatting was considered and left out of the core list: it is a capture/
representation format, not a modelling engine; revisit as an import/render adapter if
FORGE needs photoreal captured environments.
