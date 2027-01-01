# FORGE Scale-Breaking — break the scale, reinvent the scale

Daniel's law, 1 Jan 2027 20:54 WAT. Experts will come and analyse whether
this is industry standard. On every benchmark that exists for a perfect,
capable, end-to-end production engine — any movie, any game, anything — we
climb the scale, break it a billion times, until **the scale itself has to
be reinvented**. We are not beating Blender, game engines, movie/CGI
engines: they are way too below to be the opponent. We are beating engines
that will ever exist. Final discovery: solve it in totality, in absolute,
so there is no other discovery of this kind left to make and no other
problem of this kind left to solve. Experts see only the results; they will
have to go and learn, study, to even benchmark or rate what we built. Build
it so tight that the biggest AI agent in the world, billions of them
together, told "build something more powerful than this", crack their
brains and can only build lower — they cannot even build the same. So
powerful chip companies come begging: please tone it down. This is iBOGin
Labs research; the AI-requiring-massive-GPU problem is next, later — this
one first, perfect, no limitations, work in the craziest way possible.

This document + `src/scale.js` is that law as an instrument, not a slogan.

## The reinvented scale (`forge scale`)

24 dimensions in 6 families. Most **do not exist on any incumbent
benchmark** — that is the point: an expert arriving with the old scale
(render time, triangle count, viewport fps) literally cannot express what
FORGE is measured on, and must learn the new scale first.

- **Time collapse** — intent→production-ready, edit→preview while typing,
  export as fast-forward of building. Incumbents measure render time; we
  measure prompt→done.
- **Model independence** — lowest-model spec bytes, decisions the engine
  makes itself, worst-case default quality floor (anti-boxy). No incumbent
  benchmark has this axis at all; it is where "any model, same result"
  becomes a number.
- **Semantic reality** — separable named parts with exact reassembly,
  body/clothes separation with hash invariance, physics-truth residual,
  identity lock. A baked mesh scores zero here by construction.
- **Production completeness** — complete systems in one shot, bot-proven
  playability, one source compiling film/video/short/game/XR × device
  tiers with hero identical, cheapest-device frame budget.
- **Collapse** — world generated per spec byte, token proxy per result,
  GPUs required (zero), joules per perfect frame.
- **Evidence** — determinism double-run hash, claim receipts (every claim
  verified against hashed evidence), adversarial rejection, result
  legibility vs engine illegibility.

Each dimension names the old scale's ceiling, the FORGE gate past it, and a
live probe. Scoring is **orders of magnitude past the gate** (log10), so
"a billion times" is a measurable direction, not poetry. A dimension is
`measured` (probe ran now), `evidence` (labelled prior inspected result),
or `declared-target` (named and gated, **not claimed** — no invented
numbers, ever; the test suite asserts declared targets carry no value).

Measured this lane (shared VM, CPU-only, loadavg ~26, full table in
`proofs/scale/report.md`, JSON in `proofs/scale/measurements.json`):
**22/22 scored gates pass**, 2 declared targets (real human 8/10, joules
per frame) named not claimed. Highlights: intent→complete directed game
**0.019s** (1.71 orders past the 1s gate), typed edit **0.056ms**, lowest-
model spec **63 bytes / ~16 token proxy**, directed decisions **55**,
anti-boxy default **100/100 with zero boxes** while the naive jammed-squares
default is rejected at 2/100, bot wins the real game, 25 target×tier
compile plans hero-identical, potato-tier est. **9.15ms/frame**, 364 nodes
generated per 100 spec bytes, **0 GPUs**. Identity 10/10 is against the
synthetic reference family (pipeline proof, labelled — not photo identity).
Beauty 8.5/10, physics residual 0mm and export 2.01× realtime are
evidence rows from prior inspected lanes, labelled as such in the table.

Weakest rows sit exactly at their gates (separability 10 parts,
playability 1 win, compile 25 plans): those are the next challenges to
solve by orders of magnitude. The gate does not move; the engine grows.

## The expert audit (`forge audit`)

The adversarial harness an industry expert — or a rival frontier AI told to
beat us — runs. Result-first: passing requires no understanding of the
engine, and every failure names exactly which claim dies.

1. Boxy default rejected (naive jammed squares < 20/100, not shipped).
2. One-shot production (prompt → complete game under the 1s gate).
3. Playable, not a screenshot (bot plays real rules to a win).
4. Zero boxes in the directed result.
5. Deterministic replay (double-run hash identical).
6. Adversarial rejections (boxy + baked-clothing + tampered result).
7. Claim receipts (every registered claim verified against hashed
   evidence; an unsupported claim fails the whole audit).
8. Model independence (lowest-model spec under gate).
9. No GPU (entire audit CPU-only).

This lane: **PASS all 9.** The audit is the moat made testable: results are
legible to anyone, claims are receipts, and the method stays illegible —
an expert can verify everything and still have to study to understand how.

## Moat architecture — why copying converges to lower

`MOAT` in `src/scale.js`. Eight compounding loops; an imitator must rebuild
**all of them simultaneously, at our current depth**, while ours keep
compounding from every build, rejection and repair:

1. **Semantic world graph** — every asset teaches part/role/joint/material
   truth; baked-mesh imitators start at zero semantics.
2. **Director taste** — every defect detected/repaired becomes a permanent
   gate; taste is accumulated rejections, not a prompt.
3. **Identity lock** — character/brand vaults deepen per creator; switching
   cost is their own history.
4. **Evidence ledger** — hashed receipts per claim; trust compounds,
   marketing-only rivals cannot retro-fit proof.
5. **Device invariance** — per-device cost models calibrated from real
   compiles; hero-identical degradation is measured, not hoped.
6. **Recipe corpus** — kilobyte recipes generate worlds; intent→world pairs
   train the next director generation.
7. **Rejection museum** — every adversarial failure becomes a regression
   gate; the engine gets harder to fool daily.
8. **Cross-medium compiler** — one source, every medium/tier; each new
   target multiplies the value of every existing recipe.

That is the honest mechanism behind "billions of agents can only build
lower": not secrecy, but compounding depth across coupled loops, verified
in public by an audit anyone can run.

## iBOGin Labs framing

FORGE is the first heat: prove totality here — one prompt, any model, any
device, production reality, evidence attached. The next lab problem,
named and parked by Daniel, is AI requiring massive GPU to function; the
same collapse pattern (tiny spec, engine carries the knowing, cost
degrades never quality, receipts for every claim) is the template. Focus
stays on this one until it is perfect.

## Next challenges to solve (in order)

1. Push at-gate rows orders past gate: separability (whole-asset part
   graphs from importers), playability (1M-bot proof, 0 softlocks),
   compile (more targets/tiers, real budget-phone calibration).
2. Close declared targets: real human 8/10 inspected (CC0 seed lane),
   joules-per-perfect-frame measured on real devices.
3. Beauty-tier directed game at instant speed (anti-boxy hero was 5–6/10
   stylised; directed systems are production, pixels must match).
4. Expert-audit v2: blind result-only scoring by external experts/rival
   AIs, rebuild-from-result gap timed (copy attempt as a benchmark row).
5. Lab frontier baseline with real token/time logging, replacing the
   anecdote baseline — then break it in public.

Tests: `tests/scale.test.js` (24+ dimensions, 6 families, no invented
numbers for declared targets, audit PASS, moat loops). CLI: `forge scale
[--format md]`, `forge audit` (exit 2 on FAIL).
