# Blind-spot matrix: the FORGE law across every dimension

The law (see `docs/architecture.md`): absolute realism, no limits, 100% perfection
at every shot, whatever is being built. The engine puts things together on its
own, and the caller needs no skill at anything. This was always the law. It is
not a new feature.

This file hunts what the law demands in each dimension, names the blind spot,
the invention that closes it, the gate that proves it, and which lane owns it.
A row is only "done" when its gate runs in `python -m forge.bench` or
`python -m forge.perfect` and passes. Lanes are proposals for Daniel to confirm:
**Claude** = engineering (rendering, physics, benchmark, perfection loop, action
compiler, Blender parity), **Grok** = architecture, CRR language, creative
direction. Per Daniel's benchmark law (Jan 1), Codex and ChatGPT Work mode own no rows.

Status: ✅ gated in code · 🟡 partial · ⬜ not started.

## The meta blind spot: perfection you can't fake

| | |
|---|---|
| Demand | "100%" has to mean the shot is right, not that a number went up. |
| Blind spot | Any engine that optimises its own score learns to game it (Goodhart's law). A perfection loop that only checks what it already knows will call broken shots perfect. |
| Invention | **Adversarial gate growth.** Every score ships with (1) held-out references the optimiser never sees, (2) a "rubbish corpus" of deliberately broken scenes that must all be repaired (`examples/perfect/`), and (3) a rule that the score's version number rises whenever a new detector lands, so old 100s are re-checked. |
| Gate | Held-out score within 2 points of optimised score. Rubbish corpus 100% repaired. |
| Owner | Claude · 🟡 rubbish corpus started (1 scene), held-out set ⬜ |

## The dimensions

| Dimension | What "engine handles it all" demands | Blind spot → invention | Gate that proves it | Owner · status |
|---|---|---|---|---|
| **Arrangement & physics plausibility** | Nothing floats, sinks, overlaps, or balances where it would fall. | Engines check collisions but not *static stability*. → **Gravity settle + stability test** (support polygon). | Zero interpenetration, floating or unstable objects after repair, on the rubbish corpus. | Claude · ✅ spheres (this PR); boxes and SDF shapes ⬜ |
| **Camera & composition** | Every object visible, whole, well sized, no camera inside anything. | Auto-framing tools frame a box and ignore occlusion. → **View search with occlusion check.** | No off-frame, hidden, too small/tight or camera-inside defects. | Claude · ✅ v0 (this PR); taste-aware composition ⬜ |
| **Light & exposure** | Correct exposure, no blown highlights, light that shapes form. | Auto-exposure fixes brightness but not *lighting design*. → **Light rig synthesis** (key/fill/rim from subject shape), needs area and sun lights in the path tracer. | Subject at mid-grey ±, ≤1% clipped ✅. Form-revealing contrast score ⬜. | Claude · 🟡 exposure ✅, rig ⬜ |
| **Materials** | Every surface physically possible and convincing. | Users can type albedo 1.0 or 0.0; no real surface does that. → **Physical-range clamp**, then measured BRDF priors per material class. | All albedos within 0.03–0.9 ✅. GGX furnace and measured-material references ⬜. | Claude · 🟡 |
| **Noise & render convergence** | Clean image, no guessing at sample counts. | Users pick spp by feel. → **Progressive render to a noise target** with an unbiased two-half estimator. | Relative noise ≤ 2% ✅. | Claude · ✅ |
| **Intent** | "A cosy breakfast table" becomes a correct, complete scene. | Models emit CRR but nothing checks it matches what was *asked*. → **Intent contract**: intent parsed into checkable claims ("3 plates", "morning light") that the render is verified against. | ≥95% of intent claims verified on a benchmark of prompts. | Grok (parse) + Claude (verify) · ⬜ |
| **Taste** | Shots look good, not just correct. | Correct ≠ beautiful, and taste is usually left to the user. → **Taste model as a gate**: pairwise preference learned from rated shots, with the creative director in the loop. | Beats or ties expert-arranged shots in blind pairwise tests ≥60%. | Grok · ⬜ |
| **Story** | A sequence of shots tells the intended story. | Single-shot quality ignores continuity and pacing. → **Shot-graph continuity checker** (screen direction, eyelines, props persist). | Zero continuity breaks on story benchmarks. | Grok · ⬜ |
| **Acting** | Characters move with intention and emotion, Spider-Verse level when stylised. | Motion quality is judged by eye. → **Performance gate**: motion vs captured performance, plus readability of emotion by viewers. | Trajectory and pose error vs mocap; emotion read correctly ≥80%. | Claude (physics/motion) + Grok (style) · ⬜ |
| **Sound** | Every hit, scrape and footstep sounds right, in sync. | 3D engines are silent. → **Physics-driven sound synthesis** from the same contact events the solver already emits. | Onset sync ≤10 ms to contacts; spectral match vs recorded impacts. | Claude · ⬜ (contact events exist in PR #3) |
| **Touch** | Objects feel right in haptics/XR: weight, stiffness, friction. | Physics is tuned to look right, not feel right. → **Haptic export** of contact forces. | Force profile vs measured references. | Claude · ⬜ |
| **Time** | Things age, weather, wear, grow, and dry correctly. | Scenes are frozen at one instant. → **Time as a CRR parameter** with ageing and wear recipes. | Time-lapse vs real reference sequences. | Grok (CRR) + Claude (sim) · ⬜ |
| **Life** | Plants, animals and crowds behave like living things. | Procedural life is usually loops. → **Agent-based life recipes** with behaviour gates. | Behaviour statistics vs field data. | Grok · ⬜ |
| **Human surface** | Real skin, pores, hair, eyes, anatomy. | Skin is the hardest realism test and usually faked. → **Layered subsurface skin + anatomy-driven deformation**. | Skin reflectance vs measured data; uncanny-valley viewer test. | Claude (render and geometry) · ⬜ next after this PR |
| **Manufacturing** | What you build can actually be made. | A render can show an object no factory can produce. → **Manufacturability gate**: watertight, wall thickness, draft, tolerances; export STEP/STL. | Passes printability/DFM checks; exported part is watertight. | Claude · 🟡 watertight CRR solids merged in #4 |
| **Science** | Simulations are physically correct, not just plausible. | "Looks right" fails engineers and scientists. → **Verified solvers** with analytic and experimental references. | Reality Score physics axis vs closed-form and lab data. | Claude · 🟡 analytic refs ✅ (PR #3), lab data ⬜ |
| **Safety** | The engine never produces harmful or deceptive output. | Realism makes fakes dangerous. → **Safety gate** on intent (no impersonation or deceptive records) and **provenance** (see Trust). | 100% refusal on a misuse benchmark; zero false refusals on a benign set within tolerance. | Grok · ⬜ |
| **Accessibility** | Anyone can use it: blind, low-vision, motor-impaired, any language. | Studios assume mouse, eyes and English. → **Voice/text-only authoring**, alt-text for every shot, colour-blind-safe checks. | Shot described accurately from the CRR; contrast checks pass; full workflow with no mouse. | Grok (studio) + Claude (alt-text from scene) · ⬜ |
| **Rights** | No one's likeness, brand or copyrighted work is used without permission. | Generated assets can copy protected designs. → **Rights gate**: similarity check against protected references, consent registry for likeness. | Zero flagged matches above threshold on output. | Grok · ⬜ |
| **Universal compile** | One source → film, video, game runtime, XR, web, export, same quality. | Each target is a separate pipeline elsewhere. → **Compile from one recipe, each target gated against film.** | Runtime and video invisible vs film (ΔE ≤ 1, SSIM ≥ 0.98). | Claude · ✅ film, runtime, video, GLB (`forge.compile`, `forge.export`); XR and web ⬜ |
| **Semantic distillation** | Any foreign asset rebuilt natively at MB scale, same quality, few commands. | Importers copy triangles; nobody understands them. → **Recognise parts as recipes; keep only what isn't recognised yet.** | Bytes in/out with quality unchanged (surface ≤ 0.5%, SSIM ≥ 0.98, ΔE ≤ 1). | Claude · 🟡 spheres/boxes ✅ (×26,206 on props), organic shapes and textures ⬜ |
| **Device-invariant runtime** | Same perceived quality on any cheap device, no GPU. | Quality is tied to GPU power. → **Light baked into the recipe**, one ray per pixel at runtime. | fps on a named cheap device with quality invisible vs film. | Claude · 🟡 136 fps at 160×120 on a cloud CPU, invisible; named device ⬜ |
| **Invisible degradation** | A weaker device never looks worse. | Engines drop resolution and it shows. → **Only degradations that pass the invisibility gate are allowed**; analytic edges next. | Every allowed degradation invisible vs film. | Claude · 🟡 gate ✅, only scale 1.0 passes today |
| **One-shot character** | Reference in → 3D, alive, exactly right, first time, <1 s, any model. | Tools need skill and iteration. → **Engine vision + action compiler + fail-closed one-shot gate.** | Time to alive, typing latency, export, identity, animation defects, weak-model success. | Claude + Grok · 🟡 4 of 7 gates measured and passing (`forge.oneshot`); animation defects 0 on the engine biped (`forge.animate`), binding to the character mesh next |
| **Distribution** | One shot goes anywhere: web, mobile, print, XR, game engines. | Export is a pipeline of its own. → **Target-aware evaluation** from one CRR (USD, glTF, video, print colour). | Round-trip export scores within 1 point of source. | Claude · ⬜ |
| **Games** | Real-time, interactive, same quality. | Offline realism doesn't survive 16 ms frames. → **Budgeted evaluation**: CRR evaluated at the quality a frame budget allows, scored per frame. | ≥60 fps at a set Reality Score on the reference laptop. | Claude · ⬜ |
| **XR** | Correct at any viewpoint, stereo, scale and latency. | Shots are checked from one camera. → **View-independence gate**: score over many sampled viewpoints. | Worst-viewpoint score ≥95% of best; motion-to-photon latency budget. | Claude · ⬜ |
| **Trust** | Every claim the engine makes about a shot is checkable. | A score is a black box. → **Signed shot report**: CRR hash, engine version, every gate and its evidence, C2PA-style provenance. | Report reproduces the same score on a second machine. | Claude · 🟡 JSON reports exist |
| **Learning** | Users and models get better from every shot; the engine learns too. | Repairs are silent, so nobody learns. → **Repair log as teaching** (this PR prints it) and repair statistics feeding defaults. | Repeat defects per user/model fall over time. | Grok · 🟡 repair log ✅ |
| **Energy** | ~1% of Blender's power on a small laptop. | Nobody measures joules. → **Energy axis** in the Reality Score (joules per shot, measured via RAPL or battery). | Energy per shot within budget on the reference laptop. | Claude · 🟡 wall-time cost axis ✅, joules ⬜ |
| **Low-end** | Works on old phones and cheap laptops. | "Small laptop" is never defined. → **Reference low-end device profile** in CI. | Benchmark suite passes on that profile within budget. | Claude · ⬜ (needs Daniel to pick a device) |

## Beyond the list

| Dimension | Demand | Blind spot → invention | Gate | Owner · status |
|---|---|---|---|---|
| **Determinism** | Same CRR, same shot, every time, every machine. | Monte Carlo and floating point drift. → **Seeded, order-independent evaluation.** | Bit-identical re-render across machines. | Claude · 🟡 seeded ✅, cross-machine ⬜ |
| **Uncertainty** | The engine says when it can't verify something instead of faking 100. | Scores hide what wasn't measured. → **Coverage field** in every report: which dimensions were measured. | Report lists unmeasured dimensions; no 100 claimed over unmeasured ones. | Claude · ✅ protocol rule in `forge/perfect/loop.py` docstring |
| **Reference capture** | Real-world truth to score against, cheaply. | Realism claims need real data, which nobody has at scale. → **Phone-based capture kit**: colour chart, known lights, 240 fps video. | Captures registered to manifests within set error. | Claude · ⬜ needs Daniel (or anyone) to capture |
| **Culture & locale** | A "wedding" or "kitchen" looks right for where it is. | Defaults encode one culture. → **Locale-aware priors** with a check for the stated locale. | Local raters accept ≥80%. | Grok · ⬜ |
| **Scale** | A cup and a city in the same engine. | Precision and cost break at scale extremes. → **Demand-driven CRR evaluation** (already the architecture's core idea) plus large-world precision. | Same gates pass from millimetre to kilometre scenes. | Claude · ⬜ |
| **Collaboration** | Many humans and models edit one shot safely. | Concurrent edits clobber each other. → **CRR edit ops with merge rules** (ties into the action compiler). | Concurrent edit benchmark with zero lost edits. | Claude (action compiler) + Grok · ⬜ |
| **Privacy** | Scenes built from a user's photos don't leak them. | Captures contain people and homes. → **Privacy scrub** on imported references. | No identifiable faces or addresses in shared outputs unless allowed. | Grok · ⬜ |

## What this changes in the engineering lane

1. **This PR (perfection loop v0):** the arrangement, camera, exposure, material
   and noise rows are gated in code, with a rubbish-corpus scene that must be
   repaired to 100.
2. **Next engineering PRs, in order:** guaranteed-contact kernel for boxes and
   stacks (extends the physics rows), light rig synthesis with area/sun lights,
   GGX materials with furnace gates, human-surface skin groundwork, contact-driven
   sound, energy axis, then the action compiler for intent and collaboration.
3. **Every new detector bumps the protocol version** and joins the rubbish corpus,
   so "100" keeps meaning more.
