# One-Shot Reference — engine vision, realtime, alive

Daniel's real test, 1 Jan 2027 18:45 WAT. A normal person gives any AI
agent the FORGE repo + skill + a character reference (his example:
MASKD characters) and says: make each character in 3D, give them
motion, make them alive, exactly as the reference, perfectly. One
shot. The only limit is the reference visual itself; ask for an upgrade
to 100% realistic and it upgrades. No hours of modelling, no
iterate-iterate-iterate, no wrong model at the end. No high-end PC.
No intelligent large-context model. The stupidest trained model works
because **the engine has vision even if the model does not see**, and
the engine knows reality and physics, so what the model knows is
useless and irrelevant inside FORGE. Realtime interface: upload the
reference and in under a second it is built and appearing; type an
adjustment ("red hat", "red cap") and it appears as you type. Export
GLB or any extension. Animate walk, jump. None of the Blender-model
mistakes: hand folding backwards, camera angle failures, dynamics
ignorance. Those mistakes belong to engines that make the model do
the knowing. FORGE does the knowing.

## What is built now (measured, this lane)

`src/oneshot.js`, `tests/oneshot.test.js` (13 tests pass),
`studio/oneshot.html`, CLI `forge oneshot <ref.json> --say "red hat, jump" --export glb`.

- **Engine vision slice** `analyzeReference`: flood-fill background
  segmentation (light shoes on light backdrop survive), silhouette
  width profile, proportions (head units, shoulder/hip/leg widths),
  deterministic k-means palette, garment bands (hair/face/top/bottom/
  shoes), symmetry, **identity lock** (hash + readable signature of
  proportions + palette + bands + silhouette). Descriptor references
  (words / character sheet) expand to the same analysis shape.
- **Character compiler** `compileCharacter`: anatomical human system
  (65 bones, joint limits), coloured segment parts by zone, style dial
  realism 0 = exactly the reference proportions (chibi stays chibi),
  realism 1 = 7.5-head realistic anatomy; identity hash invariant
  across the dial, palette/garments preserved.
- **Alive system**: idle breath (0.22 Hz) + sway + deterministic blink
  and gaze-saccade schedule; walk gait (lazy-compiled, cached); jump
  with anticipation crouch, real ballistic flight (g = 9.81, apex
  0.42 m, flight 0.585 s), landing absorption. Every pose joint-limit
  clamped by the human system.
- **Realtime session** `createSession/adjust`: upload -> alive timed;
  typed adjustments parse colour + garment / action / realism / height
  in either word order, apply as recipe diffs, rebuild only parts,
  re-check identity lock. Studio page applies on every keystroke.
- **Export**: GLB (glTF magic verified), OBJ, recipe JSON, via the
  core exporter; characters inherit every format the core grows.
- **Stupid-model protocol**: model sends `{ref, want, say}` — 57 bytes
  in the measured test. It never describes anatomy, physics, camera,
  lighting, materials, and needs no vision, large context or GPU.
  Engine returns identity hash, defect checks, exports.

### Measured numbers (shared 1.5-CPU VM, other lanes running; honest variance)

| Metric | Gate | Measured |
|---|---|---|
| Upload -> alive | < 1000 ms | 13–599 ms across runs (descriptor + synthetic pixels) |
| Typed adjustment | < 100 ms | 0.02–1.7 ms typical, 72 ms worst observed under load |
| Identity score vs synthetic reference | ≥ 8.5/10 | 10/10 (synthetic bands recovered exactly — see honesty note) |
| Animation defects (joint limit, ground penetration, dead gaze) | 0 | 0 |
| Jump joint violations / min root Z | 0 / ≥ 0 | 0 / 0 |
| Walk clip compile (lazy, cached) | — | ~200–500 ms first request, 0 after |
| GLB export | valid glTF | 237,424 bytes, capsule-segment character |
| Stupid-model spec size | tiny | 57 bytes |

Honesty note: the identity 10/10 is against a synthetic reference
whose flat colour bands classical CV recovers exactly. It proves the
pipeline and the measurement, not photo identity. Real references
(painted, shaded, occluded, multi-character sheets) need the learned
vision layer below; identity score there is the gate that matters and
it is not claimed yet.

## The full vision stack (design, plugs behind the same interface)

1. **Ingestion**: any image/sheet/video frames; character detection
   and per-character crop (a sheet of MASKD characters becomes N
   one-shot builds); background/occlusion handling; view estimation.
2. **Segmentation + parsing**: body-part and garment parsing, hair,
   accessories, held props; alpha matting; line-art mode for comic
   sheets (ink vs flat colour vs shading separated).
3. **Proportion + pose recovery**: landmark skeleton from the
   reference pose, head-unit canon, build, asymmetry signature.
4. **Identity embedding + lock**: face/body/garment identity vector;
   every compile and adjustment is scored against it; drift beyond
   threshold is a defect code (`IDENTITY_DRIFT`), auto-repaired or
   refused, never silently shipped. This is what "exactly as it is"
   means mechanically.
5. **Multi-view completion**: unseen back/sides completed from the
   identity + anatomy priors, uncertainty marked per region; a second
   reference view collapses uncertainty. Completion is invention, and
   the engine says which parts are invented.
6. **Style vs realism dial**: reference-faithful <-> photoreal human,
   identity invariant; intermediate stops (clean 3D, stylised-real,
   Spider-Verse) are the same dial with style engines attached.
7. **Surface**: sculpted skin/clothing/hair over the rig
   (human-surface lane), material recipes from palette + garment
   class, print/pattern extraction from the reference.
8. **Alive + acting**: breath/gaze/blink baseline always on;
   performance layer (inner life, listening, subtext) from
   DEEP-EXPANSION; walk/run/jump/reach/sit/strain clips contact- and
   joint-checked; no hand ever folds backwards because anatomy is
   engine law, not model opinion.

## Realtime architecture

- Incremental everything: reference analysis cached by identity hash;
  adjustments are typed recipe diffs; only affected zones recompile;
  preview renders the diff, beauty render catches up progressively.
- Typing stream: partial words pre-warm likely completions ("red h…"
  prepares hat); applied state always shows latency + identity held.
- Upload path: first alive frame from the classical slice in <1 s,
  learned vision refines identity/surface in place without restarting
  the character. Magic is latency budget discipline, not a demo trick.
- Any device: same session protocol on potato CPU to cinema tier
  (UNIVERSAL-COMPILE degradation ladder, hero never degraded).

## Benchmark (the millions of tests, organised)

Per reference, per character: identity score (palette Δ, proportion
error, silhouette IoU, embedding distance when learned layer lands),
time-to-alive, adjustment latency p50/p95, animation defect counts
(joint limit, foot skate, ground penetration, grip gap, dead gaze),
export validity per format, realism-dial identity invariance,
stupid-model test (smallest available model, 57-byte-class spec,
same gates). Gate failure localises, repairs, regression-locks —
same law as DEEP-EXPANSION.

## MASKD protocol

MASKD characters are the named real test. Rules, non-negotiable:
Daniel's original reference sheets only, Production Bible
(`workspace/maskd-fresh-20261226/COMIC-PRODUCTION-BIBLE.md`) read end
to end plus character sheet before any MASKD build, identity
invariant per character, Ekos is sheet 32, world is Vael Concord.
This lane deliberately tested on a synthetic generic reference and
did not touch MASKD assets; the MASKD one-shot run is its own gated
task under those rules, sample first, Daniel approve/redraw/reject.

## Next inventions, in order

1. Learned parsing + identity embedding behind `analyzeReference`.
2. Multi-character sheet splitter (one upload, every character alive).
3. Multi-view completion with uncertainty map.
4. Surface/pattern extraction to sculpted character (identity-scored).
5. Typing-stream pre-warm + progressive beauty preview in studio.
6. Acting/performance layer on the alive baseline.
7. MASKD gated one-shot run under Bible rules.
