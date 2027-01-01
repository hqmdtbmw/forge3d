# FORGE v04 — timed instant proof: THE GOLDEN LOCK OPENS

New scene, not a repeat: monumental gold padlock with the shackle swung
open, glowing keyhole, giant key reaching toward camera, neon cyan/magenta
rain, halo ring, gears, coins, wet reflective plinth. Recipe
`scenes/golden-lock.json` (6,708 B) for build/preview/GLB; path-traced
export authored as `scenes-bob/golden-lock-v04.pipe` (8,283 B).
Runner: `proofs/v04/run-instant-proof.js`
(`FORGE_SKIP_EXPORT=1` reuses an already-timed export PNG).

## Measured times (shared VM, load average 29.0/18.8/12.9, 4 CPUs)

| Stage | Measured |
|---|---|
| BUILD (evaluate + check, score 82, 3,056 tris, 21 meshes) | 1,118.1 ms cold |
| PREVIEW (instant flat tier, 960×540, 2,765 drawn tris) | 1,892.8 ms cold |
| BUILD+PREVIEW cold | 3,011.0 ms |
| BUILD+PREVIEW repeat 2 | 699.6 ms |
| BUILD+PREVIEW repeat 3 | 936.3 ms |
| **BUILD+PREVIEW median (target ~1 s)** | **936.3 ms — met** |
| EXPORT GLB (748,304 B) | 222.7 ms |
| EXPORT PNG 1920×1080, spp6, bounces3, denoise, bloom | 301,377.5 ms (trace 266,900.7 ms, denoise 17,680.8 ms, BVH 512.8 ms, 42,424 tris) |
| Pipeline total (cold build+preview + GLB + export) | 304,611.2 ms |

Honest reading: the ~1 s instant target is met at median in a warm studio
process even under load ~29 from parallel lanes; a cold first build in a
fresh process took 3.0 s under that contention. The path-traced export is
minutes on this shared CPU VM — it is shown in the video as a labelled
timelapse whose clock ticks real export seconds (37.7×), never disguised
as instant.

## Video capture

`proofs/v04/instant-proof.mp4` — 1920×1080, 18 s, H.264 30 fps:
log card with ticking elapsed clock → instant preview → export timelapse
(clock = real seconds) → final reveal with total elapsed burned in
(ffmpeg `drawtext` elapsed overlay throughout).

## Quality — inspected full-size at 1920×1080

**8.1/10** (geometry 1.6 / material 1.6 / light 1.8 / physics-contact 1.4 /
camera 1.7). Gate 8+ met as a stylised neon product poster: open shackle,
glowing keyhole and key-to-camera depth read instantly, gold/chrome/neon
separation is clean, wet plinth reflections land. Weakest points: side
gears float slightly and read flat, face gold is saturated, rain streaks
are graphic rather than photographic. Not claimed as photorealism.

## Files

- `proofs/v04/instant-proof.mp4` — timed capture with visible clock
- `proofs/v04/instant-proof.png` — final native 1920×1080 export
- `proofs/v04/instant-preview.png` — instant-tier preview frame
- `proofs/v04/instant-proof.log` / `instant-proof.json` — timestamped log + measurements
- `proofs/v04/golden-lock.glb` — exported model
- `proofs/v04/run-instant-proof.js` — reproducible runner
- `scenes/golden-lock.json`, `scenes-bob/golden-lock-v04.pipe` — scene sources

No commit made.
