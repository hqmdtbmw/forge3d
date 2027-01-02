# The living world (v0): alive, instant camera, infinite zoom, one source of truth

`python -m forge.live` runs the four gates of Daniel's anti-fragmentation law
on the engine side, plus a quality check against the path-traced film.

## What it is

`forge.live.World` holds **one** scene. Physics writes into it (exact
event-driven contact, the same solver family as the Reality Score), typed
edits (`forge.act`) replace it, and every frame is drawn from it as it is at
that moment. Nothing is baked into a second copy that could go stale.

The live view draws a frame from the state and a camera alone:

- **Surfaces are analytic.** Spheres and the ground are intersected exactly at
  any distance.
- **Light is computed per pixel in closed form.** The sky is lit uniformly.
  Each other sphere blocks the cosine-weighted share of sky it covers (exact
  above the horizon, clipped smoothly below it), and the ground blocks the
  lower half for points above it. Blocked directions see the blocker lit by
  the sky (one bounce). There are no textures, grids or bakes, so nothing can
  pop, seam or run out of resolution as the camera closes in, and nothing has
  to be rebuilt when something moves.
- **Native code.** The same formula runs in C (`forge_render_live` in
  `forge/runtime_native.c`, OpenMP) and in numpy, and the two agree to one
  sRGB level.

## Gates (Intel Xeon 2.1 GHz, 4 cores, no GPU)

| gate | rule | measured |
|---|---|---|
| alive | the state changes every tick, and replaying gives the identical state hash every tick | 360 of 360 ticks distinct, replay identical, step 0.02 ms (p50) |
| instant camera | 120 random cuts/teleports mid-simulation at 1280×720: first frame within 16.7 ms (one 60 fps frame), and the arrival frame pixel-identical to a fresh world stepped to the same tick | 720p: p50 13.6–14.2 ms, **p95 16.0–18.2 ms over five runs (inside the budget in three, over it in two)**. 640×360: p95 5.1 ms. 1080p: p95 32.8 ms. Every arrival identical (6 of 6 per run) |
| infinite zoom | 300-frame log dolly from 100 m to 1 cm above a ball: no frame changes more than 3× the typical change around it | **0 pops**, all finite |
| one source | "make the big ball blue" typed mid-simulation shows on the next frame | 5 ms edit to visible, 11% of pixels changed |
| quality vs film | live frame vs path-traced film (1,024 spp) of the same still scene | demo scene SSIM 0.986, ΔE 0.59 (invisible) |

Across 8 random scenes, ΔE stays between 0.50 and 0.74, always under 1, but
SSIM ranges from 0.972 to 0.988: on 3 of the 8 it is under the 0.98 bar,
because the live contact shadows are softer than the film's. That is the gap
to close next, not a pass.

`python -m forge.live --diagnostic` exits on every gate except first-frame
time (which depends on the hardware), and is what CI runs.

## Not yet (UNVERIFIED)

- Sphere-sphere contact in the live world. This branch has ground contact
  only; #30 adds ball-to-ball contact, and the live world picks it up when
  both merge.
- The character (walk, jump and binding from #34/#37) running in the same world.
- Dot's compiled scene graph (#13) as the state the World holds, per the seam
  in issue #24.
- Sharper contact shadows (the 3 of 8 scenes above), PBR materials in the live
  view, meshes and boxes in the live view.
- First frame reliably under 16.7 ms at 720p (today it sits at the edge) and at 1080p (32.8 ms). Next: tile-level culling of spheres that can't shade a tile, and SIMD over pixels.
