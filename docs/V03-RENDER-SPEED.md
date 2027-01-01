# FORGE v0.3 lane B — render speed, measured

Machine: shared Linux VM, 1.5 shared CPUs, no GPU, Bob binary
`upstream/bob/dist/bob-linux-x86_64`. Other lanes were rendering in parallel
throughout (load average 5–25), so **wall seconds are contention, not
renderer cost**. The fair metric is child **user CPU seconds**; wall is
reported alongside for honesty. Uncontended wall on this VM is roughly
user ÷ 1.5 (CPU quota) at best.

## Where v0.2 rain time went (ablation, 480×270, spp8, v0.2 scene)

| Variant | user CPU | vs base |
|---|---|---|
| base (spp8, bounces5, rain 0.7) | 13.4 s | — |
| rain off | 7.5 s | −44% |
| bounces 5→2 | 10.8 s | −19% |
| bounces 5→3 | 12.6 s | −6% |
| fog off | 14.1 s | ~0 (fog is cheap) |

Rain particles are the single biggest cost; bounces beyond 3 buy little in a
wet street; fog is nearly free. v0.2 flagship: 1920×1080, spp14, bounces5,
**564 s wall (9m24s)**.

## What v0.3 changed

Rain (`scenes-bob/rain-drain-v03.pipe`), final **1920×1080, spp6, bounces3,
denoise on, clamp 7**:

- spp 14→6 with denoise (measured spp5 ≈ spp8 visually at 960×540; spp6 is
  the safety margin), bounces 5→3.
- Rain rebalanced, not reduced in look: amount 0.7→1.1 but size 0.85→1.12
  (bigger streaks read denser per particle; r1 at amount 1.35/size 0.85 cost
  71.2 user-s at 960×540 spp8, r2 at 1.1/1.12 cost 56.4 with more geometry).
- Puddle/gutter transmission water → glossy dielectric ripple material
  (clearcoat, no transmission): same stretched reflections, no transmission
  paths.
- ~150 random emissive window boxes → explicit facade grammar in a few
  joined parts (frames/mullions/curtains/silhouettes/dark glass), skyline
  windows-shader bands → dark towers + sparse emissive panes.
- Lights 6→4 (lantern/far-area dropped, emissive + world carry them).
- Segment trims where invisible (rings, leaves, manhole, lamp tubes).

Mechanism (`scenes-bob/mechanism-v03.pipe`), final **1920×1080, spp12,
bounces4, denoise on, clamp 8** (v0.2: spp20, bounces6): bounces 6→4,
spp 20→12, segment trims (thread 56→48, torus/washer segs), reflection
strip cards instead of extra bounces.

## Measured tiers (user CPU s / wall s under parallel-lane contention)

### Rain-drain v0.3

| Tier | Settings | user CPU | wall |
|---|---|---|---|
| fast (raster, not photoreal) | `--fast` 960×540 | 7.9 | 55.8 |
| preview | `--preview` (400px, spp8) | 9.2 | 43.8 |
| draft | 960×540 spp3 bounces3 | 26.3 | 121.1 |
| lookdev | 960×540 spp5 bounces3 | 35.0 | 89.5 |
| lookdev | 960×540 spp8 bounces3 | 53.7 | 163.7 |
| **final** | **1920×1080 spp6 bounces3** | **183.9** | **437.3** |

Earlier final render of the same settings (pre cross-street facade, load
~12): 160.2 user / 235.1 wall — 2.4× faster wall than v0.2's 564 s despite a
denser scene. The 437.3 s wall above was measured at load average ~31 with
every lane rendering; user CPU (183.9 s) is the comparable number, giving
~123 s derived uncontended wall at the 1.5-CPU quota — minutes, not 9m24s.

### Mechanism v0.3

| Tier | Settings | user CPU | wall |
|---|---|---|---|
| fast (raster, not photoreal) | `--fast` 960×540 | 4.4 | 28.3 |
| draft | 960×540 spp8 bounces4 | 27.6 | 65.1 |
| lookdev | 960×540 spp14 bounces4 | 45.3 | 114.9 |
| **final** | **1920×1080 spp12 bounces4** | **176.6** | **592.2** |

Earlier final render (load ~12): 155.8 user / 311.3 wall. The 592.2 s wall
above was at load ~31; user CPU is the comparable number (~118 s derived
uncontended wall at the 1.5-CPU quota).

## Rules that fell out

1. Spend spp on denoise headroom, not convergence: spp5–6 + denoise held
   the rain frame; spp14 was paying for noise the denoiser already removes.
2. Rain amount is a budget line: raise streak size before amount.
3. Bounces 3 (street) / 4 (macro metal) are enough with emissive strip
   cards and clearcoat fakes doing the reflection work.
4. Transmission water is a luxury: glossy dielectric ripple reads the same
   in a puddle at a fraction of the path cost.
5. `--fast` is for composition only (drawn, not ray traced — never final);
   `--preview` is 400px/spp8. Draft tier for lookdev is 960×540 spp3–5.

## Concurrency note

A second lane edited `scenes-bob/rain-drain-v03.pipe` and
`scenes-bob/mechanism-v03.pipe` while this lane was rendering (scene mtimes
17:59–18:00, camera/composition changed under the final renders). Final
frames on disk are therefore the merged result of both lanes' work; timings
above are exact for the renders that produced them, and tier renders used
distinct `*-tier-*.png` names so nothing was overwritten. Re-render finals
once, sequentially, before quoting a single wall number.
