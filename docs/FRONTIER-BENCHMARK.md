# FORGE Frontier Benchmark — versus the largest AI, in seconds

Daniel's law, 1 Jan 2027 19:53 WAT. This upgrades and continues every
earlier mandate; nothing here downgrades or contradicts them. Where a
number below sounds smaller than an earlier ambition, read it as a floor
being measured on the way to the ceiling, never as the ceiling.

## The opponent

We are **not testing against what humans can do**. We are testing against
what the **largest AI model** can achieve driving Blender-class tools.

Daniel's reported example: Claude Opus took roughly **6–10 hours**
building the work in his GitHub repository, burning credits, and then
about **5 hours** on his laptop to render even the rough, low-quality
preview. That is the benchmark to break.

FORGE's answer, in Daniel's correction of his own wording: minutes was a
mistake — **we are dealing in seconds**. A six-hour frontier job becomes
seconds (order of ten seconds, then less) at the same or better quality,
with the **lowest model**, no high-end GPU, no expensive machine. The
smartest AI on FORGE should get results no human can get; the stupidest
model on FORGE should still beat the frontier model on Blender, because
the engine carries the knowing.

## Rendering is not Blender-style

In Blender, rendering is a separate punishment after building. In FORGE:

- **Optimised while building.** Evaluation, geometry and previews are
  cached by content hash as the scene is built; the timeline is prewarmed
  (`InstantPipeline.prewarm`) so scrubbing and export start warm.
- **Instant preview.** You see what you are doing as you type it.
  Gate: preview and edit→preview **< 100 ms**.
- **Export is fast-forward.** Exporting a movie is the same incremental
  pipeline run forward, reusing cached frames. Gate: **≥ 2× realtime**,
  so a one-hour video exports in **≤ 30 minutes**, and a short export to
  send your boss is seconds. Render time is less than build time by
  design, and both collapse toward instant.

## The engine understands reality: semantic parts

A baked mesh does not know it is a chair. FORGE does. Every asset is a
typed **part graph** (`src/semantic-parts.js`): parts with semantic role,
layer, parent, material and geometry recipe; joints and fasteners between
them. Consequences that are painful or impossible with baked models
become trivial operations:

- **Take it apart.** `disassemble()` releases joints in children-first
  order and explodes parts along their separation axes; `reassemble()`
  is exact, proven by hash equality.
- **Recolour any part, role or layer.** `swapMaterial(chair, 'leg', …)`
  recolours four legs; `'structure'` recolours the whole chair. No
  hunting through a merged mesh.
- **Body is never baked into clothes.** Body, hair and clothing are
  separate layers, and the validator *rejects* clothing baked into the
  body. `swapOutfit()` changes the whole outfit — everyday, formal,
  red cap — while the body hash is proven invariant. Any clothes, any
  time, no remodelled character per outfit.
- This is one instance of the general law: **eliminate every modelling
  and animation pain point**, not just clothes. If reality separates it,
  FORGE separates it; if reality joins it, FORGE names the joint.

## Cost collapse

Cut the cost of AI-to-3D to the tiniest fraction. Daniel's example:
what cost 10,000 should cost **under 1 kobo** class. The mechanism is
the same everywhere in FORGE: the model sends a tiny semantic spec
(measured below at 45–66 bytes, ~12–17 token proxy), the engine does the
knowing locally, and no frontier tokens are burned modelling, repairing
or re-rendering. The benchmark reports the FORGE token/credit proxy on
every row; a cost *ratio* is only computed when a real baseline token
burn is supplied — ratios are never invented.

## The harness

`src/frontier-benchmark.js`, CLI `forge frontier [--repeats 3] [--format md]`.
Same tasks for every contender: **mechanism, rain, character,
chair/clothes-swap**. Each row measures, as medians of repeats:

| Measure | Gate |
|---|---|
| Build time (lowest-model spec → built scene) | ≤ 10 s |
| Preview latency (320×180 instant tier) | ≤ 100 ms |
| Edit → preview latency | ≤ 100 ms |
| Export (1 s @ 12 fps fast-forward) | ≥ 2× realtime (1 h → ≤ 30 min) |
| Quality (reality score, provenance named per task) | ≥ 8/10 |
| Spec bytes / token proxy | reported; collapse is the point |

Quality provenance is explicit: mechanism 8.5 and rain 8.0 are the v0.3
full-size-inspected finals (`docs/V03-FINALS.md`); character quality is
the one-shot identity score against a synthetic reference (pipeline
proof, not photo identity); chair/clothes 10 is semantic-check truth
(exact reassembly hash, body-hash invariance). The instant preview tier
is flat-shaded and depth-correct with a reported triangle budget/stride;
it never pretends to be the beauty render.

Baselines are inputs, never invented measurements. The default baseline
is Daniel's anecdote above, labelled as such in every report. Supply
`baseline: {buildHours, previewRenderHours, tokens}` for a lab baseline
and the same harness computes speedups and cost ratios against it.

## Measured run (this lane)

Shared VM under heavy parallel load (loadavg 27.2/17.5/11.5 recorded in
the report; medians of 3 repeats). Full JSON:
`proofs/frontier/measurements.json`.

| Task | Build s | Preview ms | Edit ms | Export s | × realtime | Quality | Spec B | Tokens~ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| mechanism | 0.001 | 416.5 | 284.2 | 1.414 | 0.71 | 8.5 | 50 | 13 |
| rain | 0.222 | 175.2 | 399.2 | 1.908 | 0.52 | 8.0 | 45 | 12 |
| character | 0.210 | 17.5 | 0.115 | 0.498 | 2.01 | 8.11 | 63 | 16 |
| chair-clothes-swap | 0.074 | 9.9 | 0.694 | 0.477 | 2.10 | 10 | 66 | 17 |

Honest reading: **build has already collapsed to seconds** on every task
(0.001–0.222 s against a 54,000 s baseline total: 23,000–96,000×).
Character and chair/clothes pass **every** gate including instant
preview and ≥2× realtime export, even under this load. Mechanism and
rain preview/export gates **fail under this contention** — that is the
next challenge to solve, not a roadblock: earlier same-day runs at lower
load measured rain preview at 80–85 ms, and the uncontended preview
raster is ~17 ms. The gate does not move; the engine gets faster.

## Instant pipeline (`src/instant.js`)

- Content-hash caches for evaluation and previews, with bounded size
  (memory discipline is part of speed; an unbounded cache OOM-killed a
  benchmark run during this lane and was fixed, not excused).
- Semantic preview LOD: particle/scatter counts and radial segments
  scale in the preview recipe only; authored recipe and GLB export keep
  full detail. Drawn triangles and stride are reported per preview.
- Scanline raster with per-mesh vertex projection reuse; depth-correct,
  deterministic, no shadow-map tax on the instant tier.
- `edit()` invalidates the preview, not the world; `prewarm()` samples
  the timeline while building; `exportMovie()` fast-forwards through the
  same cached path and returns a frame manifest with hashes.

## Next challenges to solve (engineering problems, in order)

1. **Timeline compiler.** Per-frame re-evaluation is the export tax.
   Compile animated transforms once; per frame, update only animated
   node matrices and dynamic fields. Target: mechanism/rain export
   ≥ 2× realtime on a contended VM, then ≥ 10×.
2. **Dynamic-field cache.** Rain/particles/water regenerate per frame.
   Cache by quantised time + seed; semantic LOD already cuts counts.
3. **WebGPU preview tier.** Same recipe, GPU raster in the studio;
   CPU instant tier remains the any-device floor.
4. **Dedicated-device calibration.** Re-run on Daniel's laptop and a
   budget phone; publish loadavg-normalised and device numbers side by
   side. No GPU required is a claim to prove on his actual machine.
5. **Lab frontier baseline.** Run a frontier model + Blender on these
   exact tasks with token/time logging, replacing the anecdote baseline
   with a measured one — then beat it in public.
6. **Semantic parts everywhere.** Importers (distill lane) must emit
   part graphs, not baked meshes: chair parts, garment layers, vehicle
   panels, building systems. Baked-in clothing becomes a defect code.
7. **Cost ledger.** Real token/credit accounting per build in the
   studio, so the 10,000 → under-1-kobo collapse is a receipt, not a
   slogan.

## Tests

`tests/frontier.test.js`: semantic chair disassembly/reassembly/recolour,
outfit swaps with body-hash invariance, baked-clothing rejection, instant
cache/edit/prewarm/export manifest, preview-LOD non-mutation, benchmark
structure and seconds gates. Timing gates are reported with loadavg in
the benchmark, never asserted absolute in tests under shared-VM
contention.
