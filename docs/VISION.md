# FORGE — Vision

**FORGE is the universal, agent-native creation engine and open standard for building living 3D worlds from intent.**

Not a renderer with an AI button. Not a text-to-mesh toy. Not another editor a human must babysit for weeks.

FORGE is the layer where a person, a small model on a phone, a frontier model in the cloud, or a team of specialised agents can say what should exist — in words, a sketch, a photo, a video, a voice note, a reference board, a CAD file, a sensor stream — and get back an editable, verifiable, realtime world: film, game, building, product, molecule, robot cell, classroom, city, planet, universe.

Daniel's founding examples are the floor, never the ceiling:

- A city described in 10–50 MB of recipe instead of ~13 GB of baked assets.
- Renders that took days finishing in minutes, with the preview already honest.
- The smallest model building to studio quality because the system carries the expertise.
- Reference in, exact scene out — editable, not a flattened imitation.
- Water, fire, cloth, hair, rigs, animation, performance, sound — as first-class citizens, not plug-in afterthoughts.

If FORGE only did those things, it would already matter. It must do far more. Those examples prove a direction. The destination is the global benchmark nobody can outbuild because they would have to outbuild the format, the protocol, the benchmark, the skill, the ecosystem, and the runtime at the same time.

FORGE merges the best ideas from Bob, Sculta, and openSculpt into a clean-room core — procedural construction, sculptural form, direct manipulation — then goes past all three: agent-native from the first line, recipe-first, check-driven, realtime everywhere, and open by design.

---


## The always-law (Daniel, from the beginning — not new)

Absolute realism, 100% perfection at every shot, whatever you want to
build. The engine already knows how to put everything together itself:
arranging, checking, lighting, camera, directing, repairing, judging
are engine responsibilities. The user/model does not have to be good
at anything. Muse failed to expand to this extent on 1 Jan 2027 and
Daniel corrected it; the full adversarial audit of every dimension —
intent, taste, story, performance, sound, senses, time, ecology,
truth, manufacturing, safety, education, games, XR, distribution,
offline, energy, collaboration, rights, money, failure, trust, ethics,
learning, and the meta blind spots — is `docs/DEEP-EXPANSION.md`.
Examples are floor, never ceiling.

## Alive by default — the bare minimum (Daniel, 1 Jan 2027)

The primary lesson of the wet-nylon Short is not cloth tearing. It is
that **everything generated or made in FORGE is alive by default** —
every material, object, character and environment, from a single
command, with no technical know-how or skill needed. Micro-motion,
physics response, wetness, wind, ageing and interaction are universal
channels; breathing, flutter/wicking, flow, sway/growth, flicker,
oxidation and weathering follow from what a thing is made of. Dead or
static output is rejected by the gate (`src/alive.js`,
`docs/ALIVE-BY-DEFAULT.md`), the same way boxy output is rejected.
`forge make "anything"` is the whole interface.

## Infinite zoom — whole reality, instant (Daniel, 1 Jan 2027)

Not a back-view shot, not Blender front/back/side modelling. FORGE
understands the whole living thing: pan/orbit around it, zoom into the
tiniest detail sharp and real down to molecular/atomic level, same speed
or faster. Render is instant — model created means rendering already
created, nobody waits, changes animate live, camera anywhere (pan, top,
zoom out, rotate, screenshot). Semantic scale LOD + LiveSession in
`src/zoom.js`, proof `proofs/zoom/`, law `docs/INFINITE-ZOOM-WHOLE-REALITY.md`.

## 1. The problem nobody has solved

3D creation is still organised around a lie: that worlds are files.

A world is not a mesh. A city is not 13 GB of triangles. A character is not a frozen surface with a skeleton glued inside. Fire is not a texture. A building is not a render. A robot cell is not a picture of a robot cell.

A world is a set of decisions: proportions, materials, light, behaviour, physics, history, intent, constraints, taste. Today's tools bake those decisions into heavy, opaque data, then charge humans and machines to reverse-engineer them every time anything changes.

That produces five failures at once:

**1. Creation does not scale down.**
Studio quality requires studio headcount, studio machines, studio time. A solo creator, a teacher in Benin City, a student on a phone, a small open model offline — all are told to accept less. The tools assume a trained specialist driving a GUI for hours. Agents inherit that assumption and drown in screenshots, menus, and uncheckable state.

**2. Creation does not scale up.**
A street becomes a city, a city becomes a planet, a planet becomes a universe with weather, traffic, economies, ecologies, and history — and the pipeline collapses under baked data, manual placement, and render queues. Procedural tools exist, but they are islands: one for terrain, one for buildings, one for crowds, one for destruction, none speaking one editable language.

**3. Nothing is truly editable after generation.**
Generative 3D today mostly returns blobs: a mesh, a video, a splat. Pretty from one angle, dead on arrival for production. You cannot move the window, relight the room, re-rig the shoulder, change the story beat, fix the physics, or ask *why* it looks wrong — because there is no recipe, only residue.

**4. Quality is argued, not measured.**
"Looks good" is not a standard. Studios survive on tacit taste held by senior artists. Models hallucinate confidence. Renders pass or fail by whoever shouts loudest in review. There is no public, reproducible benchmark that says: this model, this engine, this recipe produced studio-grade silhouette, light, material, motion, and simulation — or did not, and here is exactly where it failed.

**5. Every domain rebuilds the same engine badly.**
Film rebuilds it for shots. Games for levels. Architecture for buildings. Product design for objects. Science for molecules and organs. XR for presence. Robotics for simulation. Education for explanation. Each silo invents its own format, its own physics compromises, its own asset store, its own dead ends. A discovery in one never compounds in the others.

Nobody has solved the compound problem: **intent in, living world out, editable forever, verifiable at every step, realtime on any device, buildable by the smallest model, extensible to any domain.**

That is FORGE.

---

## 2. What FORGE covers

One engine, one recipe language, one check system — every domain where a world must be built, seen, tested, or inhabited:

- **Film and animation:** shots, sequences, characters with performance, camera language, lighting continuity, sound-aware timing, final-frame quality without final-frame waiting.
- **Games:** levels, worlds, NPC behaviour, destruction, streaming cities and planets, playable from the recipe, not exported into existence.
- **Architecture and cities:** buildings that know structure, light, circulation, materials, cost, climate, and code constraints; streets to districts to megacities from rules plus art direction.
- **Product and industrial design:** objects that know manufacturing, tolerances, materials, assembly, and use — a chair, a phone, a factory line, each editable at the level of intent.
- **Science and education visualisation:** molecules, cells, organs, geology, weather, orbits, chemistry, physics — simulations a student can touch, rewind, break, and rebuild, with correctness checks, not just beauty checks.
- **XR and presence:** the same recipe at room scale, body scale, planet scale; hands, gaze, voice, and space as native inputs.
- **Digital twins and robotics simulation:** factories, warehouses, hospitals, grids, robot cells synced to real sensors, tested in simulation before reality pays for the mistake.
- **Procedural worlds and universes:** terrain, oceans, weather, ecosystems, civilisations, histories — generated from seeds and rules, directed by taste, reproducible to the last stone.
- **Characters with performance:** body, face, muscle, cloth, hair, voice, emotion, intention. Not puppets. Performers.
- **Physics, chemistry, fluids, fire, cloth, hair:** one simulation ladder from instant preview to hero fidelity, same recipe, deterministic seeds.
- **Sound-aware motion:** dialogue drives lips and breath, music drives cuts and camera, impact drives deformation and dust. Sound is a director, not a soundtrack added later.

The point is not a feature list. The point is compounding: a better cloth solver improves film, games, fashion, and surgery training. A better city recipe improves games, architecture, twins, and climate visualisation. A better check improves every model that ever touches FORGE.

---

## 3. The world standard in 1 / 5 / 20 years

### In 1 year: the proof nobody can wave away

- A public `.forge` recipe format and runtime that runs in the browser, on a phone, on Vercel, and offline.
- Reference-to-world that returns an *editable recipe*: image, sketch, text, or voice in; scene graph, materials, light, camera, and animation out — each part named, movable, checkable.
- A small open model, given the FORGE skill, repeatedly beating a frontier model without it on published studio tasks. Not once. On a leaderboard, with seeds, with failures shown.
- Hero proofs across domains: a city block in megabytes, a character performance with cloth and hair, water and fire in realtime, a product exploded view, a classroom molecule, a robot cell twin — all from recipes a person can read and diff.
- The first public benchmark suite: fixed tasks, fixed checks, any model or engine can enter, results reproducible by strangers.
- A recipe ecosystem with provenance: remix a building, a rig, a material, a world — attribution and licence travel with the recipe.

The 1-year standard is simple: **if it cannot be edited, checked, and rerun from its recipe, it is not finished.**

### In 5 years: the default way worlds are made

- `.forge` is to 3D what HTML is to documents and Git is to code: the open format other tools import, export, and eventually think in. Blender, game engines, CAD, film pipelines, and XR runtimes bridge to it because their users demand recipes, not blobs.
- Multi-agent studios are normal: a director agent holds intent and taste, modeler and sculptor agents build form, animator and performer agents move it, lighter and FX agents finish it, a checker agent refuses to pass weak work. Humans direct, approve, and own the vision. Small models do most of the labour because the skill, checks, and context kernel carry them.
- Realtime everywhere is assumed: the same world edits on a phone, presents in XR, renders hero frames in the cloud, and simulates offline on a laptop — progressive refinement, never a different scene.
- Digital twins run on FORGE recipes synced to reality; architecture is reviewed as living simulation, not static renders; classrooms build worlds instead of watching videos about them.
- The benchmark is the industry scoreboard. "Studio quality" stops being marketing and becomes a published score with named failure modes. Model releases are judged on FORGE tasks the way they are judged on code and maths today.
- Asset stores sell recipes, behaviours, materials, performances, and world rules — kilobytes to megabytes, remixable, licensed, versioned — not just baked meshes.

The 5-year standard: **a world is a recipe with checks, and any serious tool can read it.**

### In 20 years: infrastructure for inhabited imagination

- FORGE-class recipes describe everything from a prosthetic hand to a generation ship to a simulated Earth twin used to test climate, city, and disaster decisions before reality.
- Children learn physics, biology, history, and engineering by building living worlds with small local models — no studio, no render farm, no permission.
- Film, games, architecture, science, and robotics share one compounding commons of recipes, solvers, checks, and performances. A breakthrough anywhere lifts everywhere within days.
- Personal worlds are as normal as personal websites: your home twin, your studio, your classroom, your universe — owned as recipes, portable across devices and decades, never locked in a vendor's binary.
- The open standard outlives any single company, including HeyTek. That is the point. Standards win by being adopted, not by being hoarded. HeyTek wins by building the best engine, skill, benchmark, and ecosystem on top of the standard it gave the world.

The 20-year standard: **if humanity can imagine it, describe it, or measure it, it can be built as a living, editable, verifiable world — by anyone, with any model, on any device.**

---

## 4. Why everyone stops here — and the moat

Everyone stops at a renderer, a generator, or an editor. Each is necessary. None is sufficient. Each alone is copyable in a quarter by a richer rival.

- A better renderer is beaten by hardware and time.
- A better generator is beaten by the next model release.
- A better editor is beaten by habit and distribution.

FORGE's moat is the compound system nobody can copy in one move:

**Format + Protocol + Benchmark + Skill + Ecosystem + Runtime.**

- **Format:** the `.forge` recipe — human-readable, diffable, versionable, deterministic. Whoever owns the format everyone writes in owns the gravity.
- **Protocol:** how agents, humans, tools, sensors, and runtimes collaborate on a recipe — roles, locks, handoffs, merges, checks, approvals. A protocol becomes infrastructure; infrastructure is almost never replaced.
- **Benchmark:** the public definition of studio quality. Whoever writes the test the industry trusts shapes what every model optimises for.
- **Skill:** the self-improving FORGE skill that teaches any model — especially small ones — to build, check, fail, autopsy, and improve. The skill compounds with every build and every failure across every user who opts in. A rival can copy today's skill. They cannot copy ten thousand autopsied failures.
- **Ecosystem:** recipes, materials, rigs, performances, world rules, solvers, and checks with provenance and licensing. Ecosystems compound socially, not just technically.
- **Runtime:** realtime everywhere — WebGPU/WASM in the browser, native on phone and desktop, server refinement on Vercel-class infrastructure, offline small-model mode. The same recipe, every surface, progressive quality.

Copy one layer and you have a feature. To beat FORGE you must rebuild all six, persuade the ecosystem to move, beat the benchmark you did not write, and out-learn a skill that improves from failures you never saw. That is why nobody outbuilds it: not because any single piece is magic, but because the pieces lock together and compound.

This is also why FORGE is open. Closed 3D formats die as company assets. Open standards become civilisation assets — and the company that stewards the standard, builds the best tools on it, and runs the trusted benchmark captures value for decades.

---

## 5. What we must invent that does not exist yet

Each invention below names the mechanism, why it does not exist, and the first experiment that proves or kills it. No hype without a test.

### 1. Forge Recipe Language (FRL)

**What it is:** A deterministic, human-readable, diffable language for worlds: geometry as construction history, materials as physical recipes, light as intent plus rig, animation as performance curves, simulation as seeded solvers, behaviour as rules. A city is streets, blocks, buildings, materials, traffic, weather — described once, generated everywhere, edited at any level. Version control for worlds: branch a district, merge a character, revert a lighting pass.

**Why it doesn't exist:** Formats optimised for playback (meshes, USD stages, game packages) or for one vendor's editor. None optimised simultaneously for small-model authoring, human reading, deterministic regeneration, and cross-domain semantics.

**First experiment:** Describe one city block — buildings, street, vehicles, trees, signage, day/night light — in under 5 MB of FRL, regenerate it bit-identically on browser and phone, change one building's height in one line, and show only the dependent checks rerun.

### 2. Reference-to-World Compiler

**What it is:** Image, video, sketch, text, voice, or reference board in; editable FRL out — scene graph, proportions, materials, light direction, camera, motion beats — with confidence per element and named unknowns the director can resolve. Not image-to-mesh. Image-to-*decisions*.

**Why it doesn't exist:** Generative models are trained to produce pixels and blobs, not editable construction history with uncertainty. Nobody has made the compiler the product.

**First experiment:** One reference photo of a room. Output a recipe where the table, window light, and camera can each be moved independently, and a check scores silhouette, light direction, and material match against the reference. Move the window; the light, shadows, and checks update. A blob cannot pass this test.

### 3. Small-Model Context Kernel

**What it is:** The scene-memory system that lets a tiny model work on a huge world: progressive disclosure (world → district → building → room → object), local edit windows, summarised neighbourhoods, check feedback in tokens the model can act on, and hard budgets per task. The kernel carries context so the model carries judgement.

**Why it doesn't exist:** Agent tools dump whole files or screenshots at models and hope. Nobody has built context management specifically for spatial, temporal, physical worlds.

**First experiment:** A small open model edits one shopfront in a generated city — signage, awning, window display — using under a fixed token budget, without loading the city, and passes the same checks a frontier model passes with full context.

### 4. Verifiable Beauty — Studio Checks

**What it is:** Measurable quality gates for taste: silhouette readability, composition, light contrast and continuity, material believability, colour harmony, motion weight, contact and grounding, simulation plausibility, performance readability. Each check returns a score, a location, and a fix hint an agent can execute. Checks, not vibes.

**Why it doesn't exist:** Taste lives in senior artists' heads and review meetings. The industry never codified it into reproducible, model-actionable tests.

**First experiment:** Take ten scenes Daniel rates blind. Show the check suite's ranking correlates with his, and that an agent fixing only check-flagged faults raises both scores on re-render — without human art direction in the loop.

### 5. Adaptive Simulation Ladder

**What it is:** One description of water, fire, smoke, cloth, hair, destruction, chemistry, or crowds that runs at preview fidelity in realtime, production fidelity in minutes, and hero fidelity on demand — same recipe, same seed, same story beats, escalating solver resolution. The preview is honest about the final.

**Why it doesn't exist:** Simulators are built per fidelity and per domain; preview and final are different systems with different behaviour, so artists guess and render queues decide.

**First experiment:** A cloth flag, a splash, and a flame in one scene. Preview at 60 fps on a phone; hero refinement in minutes in the browser; beat timings (first ripple, splash crown, flame lick) match within a published tolerance across all three rungs.

### 6. Living Character Graph

**What it is:** Character as one graph: skeleton, muscle, face, skin, cloth, hair, voice, emotion, intention, habit. Direct the intention — "hesitant, then proud" — and the graph resolves posture, breath, gaze, cloth, and timing. Performance is a recipe, reusable across characters, editable per beat.

**Why it doesn't exist:** Rigging, facial capture, cloth, hair, and acting direction are separate pipelines owned by separate specialists. Nobody unified performance as data.

**First experiment:** One character, one line of dialogue, three directed intentions. Checks score lip sync, gaze target, weight shift, and cloth contact; a viewer panel identifies each intention blind above chance.

### 7. Multi-Agent Studio Protocol

**What it is:** The collaboration contract for director, modeler, sculptor, animator, lighter, FX, checker, and human roles: who owns which recipe subtree, how handoffs carry intent and checks, how conflicts merge, how a director rejects work with machine-actionable reasons. A studio as a protocol, not a meeting.

**Why it doesn't exist:** Multi-agent frameworks pass messages. None pass spatial ownership, taste constraints, and verifiable acceptance between creative roles.

**First experiment:** Five small-model agents build one shot end to end under the protocol. Compare against one frontier model solo on the same benchmark task: score, cost, time, and number of human interventions. Publish all four.

### 8. Self-Improving Skill Memory

**What it is:** Every build, check failure, rejection, and fix becomes a structured autopsy: task, recipe diff, failure mode, repair, outcome. The FORGE skill updates its playbooks, examples, and checks from autopsies — with regression tests so yesterday's fix never breaks last month's win. The engine learns in public, measurably.

**Why it doesn't exist:** Skills are static documents. Nobody closes the loop from production failure to tested skill improvement as a first-class system.

**First experiment:** Run the benchmark, autopsy the top three failure modes, patch the skill, rerun. Show score movement on held-out tasks the patch never saw. If it only improves on memorised tasks, it failed.

### 9. Open Scene Format and Interchange Protocol

**What it is:** `.forge` as a versioned open standard with bridges to USD, glTF, Blender, game engines, CAD, and film pipelines — lossless where semantics exist, explicit where they do not. Other tools adopt it because recipes travel better than blobs.

**Why it doesn't exist:** Incumbents profit from lock-in; open formats optimised for interchange of baked data, not authoring intent.

**First experiment:** Round-trip a scene FORGE → Blender → FORGE and FORGE → glTF → FORGE. Publish exactly what survived, what degraded, and the recipe diff. Honesty about loss is the adoption strategy.

### 10. Public Studio Benchmark Suite

**What it is:** Fixed, seeded, reproducible tasks across film, games, architecture, product, science, characters, simulation, and worlds — scored by checks plus blind human panels, open to any model or engine, with failure galleries. The scoreboard the industry argues from instead of arguing about.

**Why it doesn't exist:** Benchmarks measure code and maths because they are easy to score. Nobody did the hard work of scoring worlds.

**First experiment:** Twenty tasks, three models (small, mid, frontier), with and without the FORGE skill. Publish scores, costs, times, recipes, and failures. The headline claim — small-plus-FORGE beats frontier-alone — stands or falls in public.

### 11. Realtime Everywhere Runtime

**What it is:** One runtime contract across WebGPU/WASM, native mobile/desktop, XR, and server refinement: same recipe, deterministic seeds, progressive quality, offline-capable, small-model-friendly. Days-long renders become minutes because the recipe is compact, the preview is the product, and refinement is incremental — only what changed recomputes.

**Why it doesn't exist:** Runtimes are built per platform and per industry; offline, browser, and hero rendering are different worlds with different scenes.

**First experiment:** The same city recipe at 60 fps on a mid-range phone, in a browser tab, and refined to hero stills server-side — with a published table of frame time, memory, recipe size, and refinement time. No numbers, no claim.

### 12. Sound-Aware Motion Graph

**What it is:** Audio as a directing input: dialogue drives lips, breath, and gesture; music drives cuts, camera, and impact timing; environmental sound drives behaviour (a crowd turns at a crash). Motion, camera, and simulation read one timing graph.

**Why it doesn't exist:** Sound is post-production in every pipeline. Nobody made it a scene-graph citizen.

**First experiment:** One 15-second scene driven only by a voice line and a music track: lip sync, gesture beats, and camera cuts land on measured audio events within a published frame tolerance, checked automatically.

### 13. Recipe Ecosystem with Provenance

**What it is:** Remixable recipes — materials, rigs, performances, buildings, world rules, solvers, checks — with attribution, licence, version, and dependency graph travelling inside the recipe. Fork a city, credit its authors automatically, pay its contributors when it earns.

**Why it doesn't exist:** Asset stores sell baked files with licence PDFs. Provenance as data, remix as a first-class act, does not exist for worlds.

**First experiment:** Build a scene from five creators' recipes, export it, and show the full attribution and licence chain generated from the recipe alone — no spreadsheet, no memory.

### 14. Digital Twin Sync Layer

**What it is:** Recipes bound to reality: sensors, robot state, building systems, weather, traffic update the recipe; simulation predicts; divergence between twin and reality is itself a check that alarms. Sim-to-real and real-to-sim in one loop.

**Why it doesn't exist:** Twins are dashboards bolted onto baked models. The recipe — the thing you can edit, test, and version — is missing.

**First experiment:** One room or robot cell twin fed by a live sensor or recorded stream, where a predicted event (overheat, collision, congestion) is flagged by checks before it occurs in the stream, with lead time published.

---

## 6. How v0.1 seeds every pillar

v0.1 is not a smaller vision. It is the vision with extension points where the future plugs in. Every pillar ships as a seed with a named seam:

| Pillar | v0.1 seed | Extension point |
|---|---|---|
| Recipe language | FRL core: scene graph, construction history, materials, light, camera, animation curves, seeds | New node types register with schema + checks; old recipes keep running |
| Reference-to-world | Text + single image to editable recipe with confidence and unknowns | Video, sketch, voice, board, CAD, sensor inputs as new compiler front-ends |
| Small-model-first | Context kernel v0: progressive disclosure, local edit windows, token budgets | Learned summarisation, per-domain context packs |
| Studio checks | Core checks: silhouette, grounding/contact, light, material, composition, motion timing | Domain check packs: architecture code, science correctness, twin divergence |
| Simulation | Ladder v0: cloth, particles/fluids, fire/smoke at preview + refined rungs, seeded | Hair, destruction, chemistry, crowds, ocean/weather as solver plug-ins on the same ladder |
| Characters | Rig + face + cloth basics, intention beats, lip sync from audio | Muscle, hair, emotion/habit graphs, performance library |
| Multi-agent studio | Role definitions, subtree ownership, handoff + rejection format, checker gate | Director taste profiles, human approval surfaces, studio-scale scheduling |
| Self-improving skill | Autopsy format + failure taxonomy + benchmark regression gate for skill patches | Opt-in shared autopsy commons, per-domain playbooks |
| Open format | `.forge` spec v0, versioned, with glTF/USD/Blender bridge stubs and published loss reports | Full bridges, standard governance, conformance suite |
| Benchmark | 20 seeded tasks, check scores + blind panel protocol, public results format | Domain suites, seasonal tasks, model/engine leaderboards |
| Runtime | Browser WebGPU/WASM + offline mode, progressive refinement, deterministic seeds | Native, XR, server refinement, phone-first profiles |
| Sound-aware motion | Audio timing graph: dialogue beats, music beats, impact events | Environmental audio behaviour, generative score direction |
| Ecosystem | Recipe packaging with provenance + licence fields, local remix | Registry, payments, contributor splits, discovery |
| Digital twins | Sensor/recorded-stream binding to recipe nodes, divergence check | Live robotics, building systems, city feeds |

The rule for v0.1: **nothing ships as a dead end.** If a feature cannot name its extension point, it is redesigned until it can.

---

## 7. Principles

**Recipe, not baked data.**
The recipe is the product. Meshes, renders, and videos are views of it. If you cannot read it, diff it, branch it, and regenerate it, FORGE has failed that scene.

**Checks, not vibes.**
Every claim of quality names its check, its score, and its failure location. Taste is codified, argued with, and improved — never used as a fog machine.

**Small-model-first.**
Design for the smallest model and the weakest device that must succeed; frontier models and render farms then feel like superpowers instead of requirements. Expertise lives in the system — skill, checks, kernel, recipes — not in model size.

**Realtime everywhere.**
Browser, phone, XR, desktop, server, offline: same recipe, progressive quality, honest preview. Waiting is a bug with a budget.

**Open standard.**
Format, protocol, and benchmark are open and versioned. HeyTek competes on engine, skill, ecosystem, and trust — not on hostage data.

**Reference in, decisions out.**
Every input modality compiles to editable intent with confidence and unknowns. Blobs are exports, never the source of truth.

**Deterministic by default.**
Seeds everywhere. Same recipe, same world, every machine, every year — until someone deliberately changes a line and the diff says exactly what changed.

**Failure is fuel.**
Every rejection is autopsied, every autopsy can patch the skill, every patch must pass regression. FORGE improves from evidence, not from launches.

**One world, every domain.**
Film, games, architecture, product, science, XR, twins, robotics, education: shared core, domain packs. A breakthrough anywhere compounds everywhere.

**Owned by its creators.**
Provenance, licence, and attribution travel inside the recipe. Remix is honourable because credit is automatic.

---

## 8. The standard we hold ourselves to

FORGE does not ask to be believed. It asks to be measured.

- Publish the benchmark, the recipes, the scores, the costs, the failures.
- Show the small model winning, or show exactly where it lost and what the autopsy changed.
- Show the city recipe size next to the baked equivalent. Show preview frame time next to hero refinement time.
- Show reference in and editable decisions out, with the window moved and the light following.
- Ship v0.1 as seeds with seams, then grow every pillar in public.

Daniel's examples are the floor: a city in megabytes, minutes not days, smallest model at studio quality, reference to exact editable scene, water and fire and cloth and performance alive in realtime.

The ceiling is a world where anyone — a founder in Benin City, a student on a phone, a scientist, a filmmaker, a robot, a child — can build any world they can imagine or measure, edit it forever, prove its quality, and share it as a recipe the whole planet can build on.

That is the benchmark. FORGE is how we set it.

---
**Architecture synthesis (ChatGPT Dot lane):** FORGE = semantic world
compiler — one typed scene graph compiled to many derived representations,
incremental regeneration, evidence/quality gates, versioned recipes,
small-model action compiler, ten inventions A1-A10, Y1/Y5/Y20 horizons.
Full text: `docs/ARCHITECTURE.md`. Dot thread:
https://chatgpt.com/dots/98893581e7643650dd52636ae32633f2f11b4d72fc0751921400e55c6fea3fc2~6b115573c03483eaa3f023e55cdb6df6

## Universal Compile (Daniel, 1 Jan 2027)
One engine for gaming, movies, videos, short films, everything. Compile a
game: 100% quality retained, playable same quality on any device, cheap
budget device, no Nvidia GPU or expensive phone. Existing games/models
from other engines rebuild into FORGE in a few commands, decluttered,
10GB model -> 2-5MB same exact quality via semantic refit. Measured, not
delusion: docs/UNIVERSAL-COMPILE.md.

## One-shot reference (Daniel, 1 Jan 2027 18:45 WAT)
The real test: any person, any agent, repo + skill + character reference -> each character in 3D, motion, alive, exactly as the reference, one shot. Only limit is the reference visual; realism upgrade on request. Engine has vision even if the model does not see; model knowledge of reality/physics is irrelevant inside FORGE. Upload -> alive under a second, typed adjustments appear instantly, export any format, animate without Blender-model mistakes. See docs/ONE-SHOT-REFERENCE.md; slice built in src/oneshot.js with measured gates.

## Frontier Benchmark (Daniel, 1 Jan 2027 19:53 WAT)
Not versus humans — versus the largest AI model. Frontier AI + Blender
took ~6-10h building plus ~5h low-quality preview render on Daniel's
laptop; FORGE breaks that benchmark in seconds with the lowest model,
no GPU. Rendering is optimised while building: instant preview (<100ms),
export as fast-forward (>=2x realtime, 1h video <=30min, short export in
seconds), render time below build time. The engine understands reality
as semantic separable parts — chair parts disassemble/recolour, body is
never baked into clothes, outfits swap freely — eliminating modelling/
animation pain points broadly. AI-to-3D cost collapses to the tiniest
fraction (10,000 -> under 1 kobo class). Anything that sounds like a
downgrade is a floor being measured, never a ceiling; earlier mandates
stand and are enhanced. Harness + measured run: docs/FRONTIER-BENCHMARK.md,
src/frontier-benchmark.js, src/semantic-parts.js, src/instant.js.

## Anti-fragmentation / Universal Reality Kernel (Daniel, 1 Jan 2027)
Examples are probes, never scope. A cloth video is not "build cloth
theory"; a zoom example is not "build mountains". If a surprise noun
(skyscraper, anything) needs retraining or per-thing code, FORGE has
failed. Every lesson lives in shared primitives: any noun -> feature
inference (morphology/modifiers/semantic fields) -> universal part
grammar (support/body/skin/interior/opening/circulation/energy/sensing/
articulation/surface/contents/environment/microstructure) -> shared
topology -> material truth -> physics -> alive-by-default -> scale
ladder to atomic -> whole-object orbit -> instant render. Semantics
refine, grammar carries: with the lexicon disabled, surprise nouns still
pass the full audit. `src/reality-kernel.js`, `forge reality "<noun>"`,
`forge surprise`, docs/UNIVERSAL-REALITY-KERNEL.md.
