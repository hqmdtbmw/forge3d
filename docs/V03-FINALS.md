# FORGE v0.3 finals — measured, inspected full-size

Daniel's law: **no limits.** Every limit is a challenge to debunk and solve,
never a roadblock. Scores below are honest inspection of the actual pixels
(geometry / material / light / physics / camera, each /2), not detector
diagnostics. Render wall times are shared-VM contention (other lanes
rendering in parallel, load 5–31); user CPU is the comparable cost.

| Frame | Size / spp | Score | Cost |
|---|---|---:|---|
| `proofs/v03/rain-final.png` | 1920×1080, spp8, bounces3 | **8.0/10** (1.5/1.6/1.7/1.6/1.6) — gate 8+ met | trace 872s wall-contended, user 257s; scene final spp6 measured 184 user-s |
| `proofs/v03/mechanism-final.png` | 1920×1080, spp12, bounces4 | **8.5/10** (1.7/1.8/1.7/1.6/1.7) — toward 9 | trace 463s wall-contended, user 176s |
| `proofs/v03/director-before.png` | 1920×1080, spp4 | **1.0/10** naive input as-is | recipe 1,678 B |
| `proofs/v03/director-after.png` | 1920×1080, spp12 | **7.0/10** directed from naive | director compute 6.1s, defects 42→0, detector 21→100 |
| `proofs/v03/human-final.png` | 1920×1080, spp12 | **4.5/10** surface step, mannequin still | 6m42s wall contended |

## What was solved this round

- Rain: background facade grammar (rooms behind glass, piers, parapets,
  towers), readable car, tapered bollards/ribbed bin, narrow grate bars,
  irregular puddle/gutter, sodium wash balanced against cool dusk.
  Preview lane scored fix3 8.1/10 at 960×540; final inspected 8.0/10.
- Mechanism: wrench rebuilt as combination spanner resting front-down on
  the plate (was vertical lollipop slab), loose-nut bore truly through,
  washers darkened, oil blobs removed, thread to chamfer, tighter frame.
  Preview lane 8.4/10; final inspected 8.5/10.
- Director: steep unsupported wrench handle is now a detected defect and
  the solver targets a shallow ~24° action diagonal (test-locked ≤35°).
  Naive spec still directs 42→0 defects in 4 rounds, deterministically.

## Next challenges to solve (work queue, not limits)

1. Mechanism to 9+: offset/bent ring head so hero bolt sits fully on the
   plate, machined step under hero, un-mirror marking, fill right plate.
2. Rain beyond 8: car body sculpt, café pane interior depth, grate hero
   higher in frame, slab sheen control.
3. Director visual to flagship: wrench forged section + panel in the
   compiled pipe, gear wear, tighter plate/camera fill — detector 100
   must equal pixels 8+.
4. Human: CC0 MPFB2 seed integration (see V03-HUMAN.md), skinning solve,
   face basis, strand hair, cloth shells.
5. Render speed: own core replacing the Bob bridge, adaptive sampling,
   denoiser headroom — minutes become seconds, quality held.

## Tests (all pass)

smoke, physics, reality (190 checks), human (907), human-surface (162),
perfection (42→0, determinism, generic intent), universal, oneshot
(13/13, time-to-alive 695ms under load, typing adjustment 0.8ms).
