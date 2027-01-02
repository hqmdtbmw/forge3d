# Ember Valley beauty tier — status: BELOW GATE, not proof

Daniel verdict on the first Ember Valley hero/video: 0/10. Nothing below a
realistic production gate gets shown as proof again.

## What was built
- `src/beauty-game.js`: same one-shot prompt, same directed game
  (audit 100/100, zero boxes, bot wins 8/8 in 6.22s game-time), recompiled
  for the Bob path tracer: recursive trees with leaf cards, ivy on the
  stone arch, reflective pond/river, worn stone, cloaked hero, blue-hour
  physical sky, fog, DOF, bloom, ACES.
- `scenes-bob/ember-valley-beauty.pipe`: generated scene.
- Drafts `proofs/antiboxy-beauty/draft*.png` (960x540, spp3-4), each
  inspected full-size. Best draft9: honest ~7.4/10 cinematic, NOT 8+.

## Defects found and fixed while iterating
- Transmission water + ripple bump = rainbow denoise band. Fixed: glossy
  dielectric water, no transmission. Regression-locked in test.
- Valley terrain intersecting meadow = rainbow horizon band. Removed.
- Foreground rings blocking frame, mushroom towers/lanterns, cartoon
  scarf stripe, floating voussoir cubes: removed/shrunk.
- OOM twice (leaf counts + fur + shared-VM contention): leaf budgets cut,
  then raised only where camera sees them.

## Next challenges to solve (gate stays 8+)
1. Canopy density/realism: leaf cards still sparse on backlit trees.
   Need clustered leaf volumes + translucency tuning, not just count.
2. Ground: fur grass speckles at dusk; need layered ground cover
   (soil, moss, fern, fallen leaves) with distance falloff.
3. Hero: cloaked silhouette reads cartoon up close; needs real body
   (CC0 seed lane), cloth folds, hands, face or deliberate distance.
4. Arch stone: smooth tube; needs block construction that follows the
   arc tangent correctly, cracks, moss in crevices.
5. Speed: 960x540 spp4 draft ~3min wall under contention (1.48M tris);
   beauty tier must get to seconds via LOD/instancing/adaptive spp,
   and the instant preview must predict this tier, not a stylised one.
6. Timed clock capture + final 1920 hero only after a draft passes 8+.

## Continuation (draft10-11, inspected full-size)
- Morning sun, closer camera, brighter/larger leaf cards, hero face/hands/
  belt/satchel/boots/cloak folds, scarf coordinate bug fixed, layered
  moss/fern/grass ground cover, calmer water, subtler rings.
- Enabling hidden voussoirs/banners/lanterns was tried and reverted:
  floating cubes, flat yellow rectangles, chess-pawn lanterns (preview-fast).
- Fur/fallen-leaf ground speckle killed; grass-leaf ground instead.
- Best draft11: honest ~7.6/10, still BELOW 8 gate. Remaining: flat smooth
  foreground, pancake path stones, hero still silhouette, washed sky,
  smooth mountains. Not proof, no timed capture yet.
- Speed tiers in code: preview (fast=true, 18% leaves, same scene so the
  instant preview predicts beauty), draft (55%, spp4), final (100%, spp12).
  Measured under heavy shared-VM contention: preview 82s wall / 21s user,
  draft 137-160s wall / 34-36s user; final 1280 killed after ~7min wall.
  Seconds-scale beauty remains the open challenge: LOD by camera distance,
  instanced leaf clusters, adaptive spp by region.
