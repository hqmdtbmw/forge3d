# FORGE — The 99% We Invent

Daniel's law (1 Jan 2027): FORGE is **99% brand-new discovery, breakthrough
and benchmark; ~1% what people already built.** Bob, Sculta and openSculpt
are seed and reference — proof the direction works — never the product.
Every subsystem answers one question first: *what is the new invention here?*
If the answer is "we wrapped someone else's tool", it does not ship as FORGE.

## The inventions (ours)

1. **Semantic world compiler.** One typed scene graph (stable IDs, units,
   provenance, constraints) compiled to every truth a production needs:
   beauty render, collision, navigation, measurement/BIM, simulation
   domains, game runtime, XR. Edit one door; plan, mesh, collision and nav
   update together. Nobody ships this as one agent-native contract.
2. **Small-model action compiler.** The model issues semantic actions
   (place, widen, relight, strain); FORGE expands them through verified
   recipes, enforces units/scale/contact/budgets, and makes malformed or
   physically impossible actions unrepresentable. Studio judgement moves
   from the model's weights into the engine — that is how the smallest
   model directs like a studio.
3. **Evidence engine / defect attribution.** Not pixels: RGB + depth +
   normals + object-ID + numeric readouts (penetration mm, contact error,
   exposure, frame-fill). Every defect is attributed to a cause
   (geometry vs camera vs light vs material vs physics) with a machine
   repair. Every fix becomes a permanent regression test.
4. **Reality Benchmark.** Real-life simulation tests scored against reality
   itself: geometry/material/light/physics/camera truth, blind A/B vs real
   frames, cost in recipe bytes + render seconds on a small machine.
   10 = indistinguishable from reality. The benchmark is the product's
   conscience and, published, the industry's yardstick.
5. **Unified physics substrate.** One XPBD small-steps solver for rigid,
   joints, rope, cloth, soft body and PBF fluid — no silos that ignore each
   other (Bob's cloth/fluid explicitly don't interact; ours must).
   Interpenetration audit with mm depths + auto-repair: nothing sinks,
   floats or tunnels, ever, and the engine proves it in text.
6. **Procedural micro-detail materials.** Reality from seeds, not texture
   files: wetness darkening + clearcoat film, puddle Fresnel + ripple
   normals, anisotropic brushing, wear/dirt/edge grazing, SSS skin.
   A city of materials in kilobytes; detail generated at render scale.
7. **Human system.** Parametric anatomical skeleton (real proportions,
   joint limits), muscle/fat/skin layers, face/hands/feet, skin optics for
   all tones, groom, FACS acting + gaze/blink/breath, procedural locomotion
   with foot planting and weight. Built by us where no shippable stock
   exists (see HUMAN-SYSTEM.md / HUMAN.md).
8. **Self-improving skill.** Every build's failures become minimised
   failure→repair pairs, regression fixtures and reviewed recipe/skill
   updates, proven on held-out reality tests. The skill gets smarter from
   use; a small model inherits every lesson every previous build learned.
9. **Creative director in the engine.** Shot design, lens language,
   lighting mood, pacing, critique rubric with repair orders. The user
   brings an idea ("a video of my destiny"); FORGE directs it.
10. **Recipe compression as format.** Scenes are programs: kilobytes-to-
    megabytes describing what bakes to gigabytes, regenerated identically
    anywhere, content-addressed provenance (script + seed + engine = hash).


11. **Perfection Director + deep-expansion inventions.** Auto-arrangement,
    auto camera/light/material, defect auto-repair until gate — because
    no-skill-needed perfection was always the law. Plus the full stack
    in `docs/DEEP-EXPANSION.md`: intent-to-consequence compiler, audience
    mind simulator, taste adversary, attention choreographer, inner-life
    performance, acoustic world, cultural transcreation, sense truth
    ledger, chrono-material ledger, organism kernel, truth kernel,
    matter-to-market compiler, hazard prophecy, playability proof engine,
    presence budget compiler, semantic distribution + loss-audit
    certificate, degradation ladder, joules-per-perfect-frame,
    rights-aware semantic compiler, provenance-paid creation, shot
    autopsy + repair compiler, adversarial verifier council, consent
    compiler, layered memory + memory receipts, distinctiveness guardian,
    omission director, sovereign world capsule, century format, trust
    repair protocol, constructive refusal, engine immune system.

## The 1% we borrow (seed, interim, replaceable)

| Borrowed | From | Role today | Replacement path |
|---|---|---|---|
| Path-traced beauty render | Bob (MIT) | Interim renderer behind FORGE semantics | FORGE hyperreal core: BVH + GGX + ReSTIR-class reuse + guided denoising, WebGPU preview tier (RENDERING-RESEARCH.md §9) |
| Watertight boolean kernel ideas | Sculta (MIT) | Reference for kernel + agent contract | FORGE hybrid B-Rep/SDF/mesh kernel with error-bounded conversion |
| Sculpt workflow taxonomy | openSculpt (GPL, ideas only) | Brush/retopo/reference-fit direction | FORGE field-sculpting as program, clean-room |
| Body/face stock | MPFB2/MakeHuman CC0, ICT-FaceKit MIT | Human seed geometry | FORGE anatomy registration + deformation (HUMAN-SYSTEM.md H1–H8) |

Delegation is a bridge, not a destination: every borrowed piece sits behind
a FORGE interface, is measured by the Reality Benchmark, and has a named
invention scheduled to replace it. When our core beats the bridge on
reality-per-second, the bridge comes out.

## The test Daniel set

Where is the breakthrough? Answer, per subsystem, in one line each — and
then prove it on a reality test at measured cost. Anything that cannot
answer is 1% wearing a FORGE badge, and it gets rebuilt until it can.

## Full-software scope (Daniel expansion)

FORGE is not a realism filter. It is the whole studio: everything Blender
does (modelling, sculpt, retopo, UV, texture paint, rig, animation,
simulation, rendering, compositing, motion tracking, video editing, 2D /
Grease Pencil, geometry nodes, scripting) plus Houdini/Maya/Unreal/ZBrush/
Substance/Marvelous territory, done better, at ~1% of the power — because
scenes are recipes not bakes, checks replace eyeballs, one semantic world
compiles to many truths, and fidelity is spent only where the camera looks.
Model-agnostic: any AI that can reason gets the same quality; the engine
carries the expertise. Humans too, 100%. Style is first-class beside
hyperrealism: Spider-Verse-class stylised animation (halftone, offset
print, stepped timing, graphic line) is a benchmark lane, not a filter.
Full matrix: docs/CAPABILITY-MAP.md.

## Universal Compile inventions
Semantic refit engine (recognise generators in baked data, residual only),
texture-to-procedure compiler, logic transpiler (Unity/Unreal -> FORGE
behaviour + playability proof), perception-budget renderer (hero identical
on any device, cost collapses), deterministic cross-device simulation.
Proof and gates: docs/UNIVERSAL-COMPILE.md.

## One-shot reference inventions
Engine-vision identity lock (reference fingerprint, drift = defect), stupid-model protocol (57-byte spec, engine does the knowing), realtime recipe-diff studio (typing -> visible change <100ms), alive baseline (breath/gaze/blink always on), realism dial with identity invariance. Learned parsing/embedding + multi-view completion plug behind analyzeReference. See docs/ONE-SHOT-REFERENCE.md.

## Frontier Benchmark inventions
Benchmark-versus-frontier-AI as product conscience (seconds gates, token/
credit proxy, quality provenance per row), semantic part graph (role/
layer/joint/fastener; disassemble/reassemble exact by hash; body/clothing
separation enforced, baked clothing rejected), instant pipeline
(content-hash eval/preview caches, semantic preview LOD, timeline
prewarm while building, edit-invalidates-preview-not-world, fast-forward
export manifest). Next: timeline compiler, dynamic-field cache, WebGPU
preview tier, device calibration, lab frontier baseline, part-graph
importers, cost ledger. See docs/FRONTIER-BENCHMARK.md.
