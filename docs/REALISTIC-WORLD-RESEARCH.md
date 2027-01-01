# Realistic world rebuild — research first

Daniel scored Ember Valley 0/10 twice (2027-01-01): stylised cones/blobs,
never should have been shown. This lane researched before building.

## Sources (web, 2027-01-01)
- 80 Level, Pacific Northwest forest (Tyler Smith, AAA environment):
  geology first (mountains/hills/river valleys around playable space),
  boulders placed then terrain sculpted around them, erosion logic,
  forest-floor clumps masking tiling ground, leaf-cluster silhouette
  positive/negative space, subtle value/colour variation.
  https://80.lv/articles/take-a-walk-in-a-stylized-pacific-northwest-forest-visualized-in-3d
- 80 Level, dark fantasy ruins forest: references for architecture,
  materials, lighting, foliage, sculpts first; camera blockout and scale
  before assets; dappled forest light, obvious focal point, contrasted
  silhouettes. https://80.lv/articles/breakdown-how-to-create-a-dark-fantasy-environment-of-ruins-in-a-forest
- Experience Points, Stylized Wilderness (UE5): clear focal point,
  directionality/leading lines (rocks, river) toward it, foreground
  framing in shadow, fog lightening distance for depth, warm/cold
  contrast at focal point, movement revolving around focal point.
  https://www.exp-points.com/math-roodhuizen-the-stylized-wilderness
- Landscape rendering guide: golden-hour/GI light first, macro terrain
  following erosion not artificial smoothness, rule of thirds, leading
  lines, foreground/midground/background layering, vegetation variation
  + density gradients (thick near water, sparse on rock), fog/haze.
  https://cms.yourhavendesign.com/blog/what-makes-a-great-3d-landscape-rendering-a-complete-guide/
- Unreal photoreal nature workflow: Lumen-style bounced light (green
  foliage bounce, warm grass bounce, cool canopy fill), geography in
  words first (elevation, water direction, wind, sun), hydraulic/thermal
  erosion, large boring terrain shapes with detail at transitions,
  foliage by rule (grass low slope, shrubs transition, trees where soil/
  water allow, dead wood near water), 2-3 species, aggressive scale/
  rotation/tilt variation, subtle two-axis wind.
  https://domer.io/blog/photorealistic-nature-landscapes-unreal-engine-ai-workflow
- Realistic game fixes: normal+roughness on every surface, sky light so
  shadows never pure black, AO so things touch ground, filmic tonemap,
  AA, then fog/bloom/DOF last — they cannot save a flat scene.
  http://uxmate.co.in/blog/make-3d-game-look-realistic/
- Local: docs/REALITY-REFERENCE.md (10 realism laws, rubric, 8+ gate,
  no category <6), Bob photoreal landscape.pipe + alpine_valley.pipe +
  pond_real.pipe + tree_real.pipe (physical sky, height fog, alpine
  shader, ripple water, recursive limbs, leaf cards with SSS, grass
  blades, sRGB colours).

## Reference grammar applied (src/realistic-world.js)
1. Geography first: river valley leading line diagonal to focal hero,
   mountains + height fog background, forest walls framing both sides.
2. Eye-level camera (~1.7m human), hero on right third, foreground
   rocks/grass out of focus, midground hero/river, background range.
3. No fantasy toys: no rings, no gate, no orb, no banners. A traveller
   on a riverbank in a real valley is the game world.
4. Vegetation by rule: dense near water, species limited (oak/beech/
   spruce/willow), every tree varied height/seed/colour, grass carpet
   + fern clumps masking ground tiling, bushes transition band.
5. Materials answer differently: ripple water (roughness 0.05,
   clearcoat), wet dark bank band, mossy noise-bump rock, bark/leaf
   SSS, fabric sheen cloak, worn stone.
6. One light story: low golden sun side-back, physical sky, height fog,
   warm practical only from hero staff gem, shadows never pure black.
7. Camera truth: DOF focus hero, ACES/AgX, bloom only on emissive,
   lens effect, native 1920x1080.
8. Gate: inspect full-size ruthless; report proof only if honest 8+,
   else name next challenge. Speed/clock captured separately; a fast
   ugly frame is 0/10 however instant.

## Verdict 2027-01-01 (inspected full-size, ruthless)
hero-1920.png honest **5/10 — NOT proof, do not show Daniel as success.**
Better than Ember Valley (real trees, river leading line, eye-level,
haze depth, no fantasy toys) but still stylised: flat saturated ground
(grass texture not reading at scale), smooth blob boulders, smooth
mountain cones, cloak-cone hero with yellow scarf slab, daytime
firefly pollen. Categories: geometry 5, material 5, light 6,
physics/contact 5, camera 6.
Timing: world built 21ms from prompt; 1920x1080 spp10 beauty render
596s wall on contended shared VM (parallel lanes, load >18) — instant
claim NOT met for beauty tier; build is instant, render is not.
Next challenges in order: (1) ground truth — real grass/forest-floor
texture at correct scale + dense instanced blades near camera without
OOM; (2) rock truth — fractured/displaced boulders, not smooth
icospheres; (3) hero truth — rigged human (CC0 seed lane), cloth
cloak with folds, no scarf slab; (4) mountain truth — ridged erosion
detail + treeline; (5) render speed — beauty tier in seconds
(timeline compiler / WebGPU / own core), memory budget so vegetation
density stops OOMing under parallel load.
