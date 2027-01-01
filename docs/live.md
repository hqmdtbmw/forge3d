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
  its facing side, lit by the sky as much as that side faces up and by the
  ground for the rest (one bounce). There are no textures, grids or bakes, so nothing can
  pop, seam or run out of resolution as the camera closes in, and nothing has
  to be rebuilt when something moves.
- **Native code.** The same formula runs in C (`forge_render_live` in
  `forge/runtime_native.c`, OpenMP) and in numpy, and the two agree to one
  sRGB level.

## Gates (Intel Xeon 2.1 GHz, 4 cores, no GPU)

| gate | rule | measured |
|---|---|---|
| alive | the state changes every tick, and replaying gives the identical state hash every tick | 360 of 360 ticks distinct, replay identical, step 0.02 ms (p50) |
| instant camera | 120 random cuts/teleports mid-simulation at 1280×720: first frame within 16.7 ms (one 60 fps frame), and the arrival frame pixel-identical to a fresh world stepped to the same tick | 720p: p50 13–17 ms, **p95 15–22 ms across runs on this shared machine (inside the budget in some runs, over it in others)**. 640×360: p95 5.1 ms. 1080p: p95 32.8 ms. Every arrival identical (6 of 6 per run) |
| infinite zoom | 300-frame log dolly from 100 m to 1 cm above a ball: no frame changes more than 3× the typical change around it | **0 pops**, all finite |
| one source | "make the big ball blue" typed mid-simulation shows on the next frame | 5 ms edit to visible, 11% of pixels changed |
| quality vs film | live frame vs path-traced film (1,024 spp) of the same still scene | demo scene SSIM 0.988, ΔE 0.54 (invisible) |

Across 6 random valid scenes (four balls, none overlapping, 2,048-spp film),
ΔE is 0.31–0.48, always under 1, and SSIM is 0.9785–0.9835. Four of the six
clear the 0.98 bar and two sit just under it (0.9797 and 0.9785). Giving the
blocker's facing side its own sky-and-ground light, instead of one constant,
lifted SSIM from 0.976–0.982 to these numbers. Closing the last gap is still
open. Scenes with overlapping balls (which the perfection loop repairs before
they get here) are out of scope for this model: one such test scene read
ΔE 1.13.

`python -m forge.live --diagnostic` exits on every gate except first-frame
time (which depends on the hardware), and is what CI runs.

## Not yet (UNVERIFIED)

- Sphere-sphere contact in the live world. This branch has ground contact
  only; #30 adds ball-to-ball contact, and the live world picks it up when
  both merge.
- The character (walk, jump and binding from #34/#37) running in the same world.
- Dot's compiled scene graph (#13) as the state the World holds, per the seam
  in issue #24.
- The last step on contact shadows (2 of 6 valid scenes just under SSIM 0.98), PBR materials in the live
  view, meshes and boxes in the live view.
- First frame reliably under 16.7 ms at 720p (today it sits at the edge) and at 1080p (32.8 ms). Next: tile-level culling of spheres that can't shade a tile, and SIMD over pixels.
