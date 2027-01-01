# FORGE Architecture — the semantic world compiler

*Synthesis of Daniel's spec, the Bob/Sculta/openSculpt study, and the
ChatGPT Dot research lane (thread:
https://chatgpt.com/dots/98893581e7643650dd52636ae32633f2f11b4d72fc0751921400e55c6fea3fc2~6b115573c03483eaa3f023e55cdb6df6).
Daniel's examples are the floor, never the ceiling.*

## Core thesis

FORGE is not a modeller with extras. It is a **semantic world compiler**:
one typed scene graph — stable IDs, real units, provenance, constraints —
compiled to many derived representations of the same truth:

- render mesh (realtime preview and path-traced beauty)
- collision / physics proxies
- navigation meshes
- BIM / architecture quantities
- simulation domains (fluid, fire, cloth, rigid, soft)
- game runtime assets, XR scenes, digital-twin state

Change one node and only its affected dependencies regenerate
(incremental compilation; v0.1 seed: geometry cache keyed by recipe hash).
Every stage passes evidence/quality gates before it ships. Recipes are
versioned; identity is stable across revisions, so agents, tools and humans
can diff, merge and roll back a world like code.

## Pipeline, widened

Studio spine (11 stages): brief → previs → asset build → rig → layout →
animation → sim/FX → lighting → render → comp → grade/QC
(`docs/PIPELINE.md` details each stage, its automation and its check).

The same graph feeds parallel lanes — film/animation, games, architecture
(BIM), product design, science/education visualisation, XR, digital
twins/robotics, procedural worlds — because lanes differ in derived
representation, not in underlying truth. Multi-agent studio roles
(director, modeler, sculptor, animator, lighter, FX, compositor, QA) work
through **revisioned transactions**: propose a change against a graph
revision, run gates, commit or roll back. No agent silently overwrites
another's work.

## Why small models fail at 3D — and the fix

Diagnosis: planning horizon, spatial/numerical reasoning, technique
knowledge, taste, error detection, iteration discipline, tool fluency.
None of these is fixed by a bigger prompt. The fix is a **small-model
action compiler**:

- compact typed action language (the recipe) + schema validation /
  constrained decoding, so invalid scenes are unrepresentable;
- verified recipe retrieval — select and parameterise proven recipes
  instead of inventing geometry from scratch;
- engine-enforced units, scale, contact and budgets (checks with repair
  orders, not vibes);
- **evidence, not just pixels**: RGB + depth + normals + ID masks +
  numeric readouts, so a model can attribute a defect to a node;
- short plan → act → verify loops with rollback;
- measured small-vs-large on held-out tasks (the public benchmark suite),
  so "smallest model, studio quality" is a number, not a slogan.

## Modules

| Module | Contract | v0.1 seed |
|---|---|---|
| Scene graph | typed nodes, stable IDs, units (metres), provenance, constraints | recipe JSON, node IDs, `joins`, background tags |
| Recipe language | typed ops, seeded deterministic streams, dependency hashes, bounded evaluation | 30 node types, seeded RNG/noise, geometry cache |
| Procedural compression | instancing, grammars, LOD streaming — recipe ≪ baked data | city/scatter/particles: KB recipes → 100k+ tris |
| Renderer tiers | one contract, realtime preview + path trace where it pays, denoising, adaptive sampling, cache unchanged deps | WebGL studio + deterministic software renderer; Bob adapter for path trace |
| Simulation compiler | typed quantities, solver capability declarations, fidelity profiles, conservation reporting | particle/cloth/water recipes; solver profiles next |
| Performance representation | beats + contacts + constraints + curves, editable and retargetable | keyframe tracks, pose params, easing family |
| Reference fusion | image/video/text/sketch/voice → graph, with explicit uncertainty per attribute | decomposition protocol in skill; fusion engine next |
| Self-repair loop | every fix becomes a regression test | checks + critique + smoke tests |
| Multi-agent transactions | revisioned proposals, gates, rollback | roles defined; transaction log next |
| Open format | USD/glTF adapters + conformance tests, other tools adopt the protocol | GLB/OBJ export, spec command |
| Recipe registry | versioned, verified recipes/assets ecosystem | scenes/ as seed corpus |
| Distribution | BYO keys client-side, web studio (Vercel), installable skill, offline small models | studio + skill + CLI |

Bob/Sculta/openSculpt policy: audit first, adopt behind FORGE interfaces
via separate-process adapters, keep what passes the gates, rebuild the
rest clean-room. Licences in `docs/LICENCES.md` (Bob MIT, Sculta MIT,
openSculpt GPL-3.0-or-later — adapter only, never linked).

## Ten inventions to build (A1–A10)

1. **A1 Semantic world compiler** — multiple derived truths from one graph.
2. **A2 Versioned recipe language** — stable identity across revisions.
3. **A3 Small-model action compiler** — constrained, verified, retrievable.
4. **A4 Multiresolution evidence + defect attribution** — depth/normals/ID
   masks tied to node IDs, so repair is surgical.
5. **A5 Fidelity-aware simulation compiler** — declare fidelity, get solver
   + cost + conservation report.
6. **A6 Editable performance** — beats/contacts/constraints, retargetable.
7. **A7 Incremental cross-agent transactions** — many agents, one world,
   no silent overwrites.
8. **A8 Reference fusion with uncertainty** — know what the reference
   proves vs what was guessed.
9. **A9 Portable quality contract** — gates travel with the recipe; any
   tool/model can be measured against them.
10. **A10 Self-improving skill loop** — proven on held-out tasks, every
    failure becomes training data + regression test.

## Horizons

- **Year 1:** trustworthy workbench — schema/protocol, studio, skill,
  benchmark suite, flagship proofs (rain drain, mechanism, city).
- **Year 5:** interoperable production platform — registry, multi-agent
  transactions, reference fusion, sim profiles, lanes beyond film.
- **Year 20:** world-model interchange layer — the standard other tools
  compile to and from.

**Moat:** standard adoption, recipe corpus, benchmark authority,
failure-to-repair flywheel, skill distribution, trust/editability.
Test: if a frontier model gets 10× better tomorrow, FORGE still makes its
output more reliable and more editable. That is why everyone stops here.

## Roadmap (dependency-ordered, each step gated by benchmarks)

Foundations (schema/IDs/units/transactions/evidence harness) → recipe
language → sculpt/retopo adapters → camera/lighting/studio → rigs/animation
→ simulation profiles → reference fusion → multi-agent/registry/
self-improvement.

## Handbook items to commission next

Per-domain quality metrics and fixtures; concrete schema draft; recipe
grammar; solver specifications; audio/acoustics; CAD tolerances;
governance; business model; accessibility and collaboration UX.
