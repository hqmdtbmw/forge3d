# Kernel beauty tier — any entity, beauty/instant, no per-example scenes

Daniel's anti-fragmentation correction applied to rendering: beauty is not
a scene per example. `src/kernel-beauty.js` compiles ANY reality-kernel
entity through one generic path — `forge beauty "<any noun>" [--tier
instant|draft|final] [--angle deg]`.

## How it works (inputs are only role / material / medium / topology)

- **Generic geometry** for every kernel node type (15/15: sphere, cylinder,
  prism, torus, capsule, lathe, blob→deformed icosphere, tube, arch, gear,
  cloth with fold tubes, terrain, water, tree with leaf cards, particles)
  compiled to the path tracer (Bob, MIT, separate process). Unknown node
  types render as organic solids, never boxes. FORGE y-up → Bob z-up by
  axis swap, rotations conjugated by the same swap.
- **Material micro-detail enforced** by preset + role: wear, dirt, grime,
  rough_var, bump, sheen, subsurface, aniso, noise shaders. Bare
  colour+roughness never reaches the render. Skin sits proud of body,
  surface/microstructure detail recedes, terrain colour deepened against
  sun wash, wetness darkening in crevices from material truth.
- **Motivated light by medium/viewpoint**: physical sky outdoors, window
  practical indoors, blue fog + god-light underwater, cold sun on ice,
  desert glare arid. Emissive parts become matched practical lights.
- **Camera anywhere**: orbit angle / elevation / distance, framing from
  entity bounds (tall things fit, small things fill), DOF, ACES, bloom,
  denoise. Same scene every tier, so instant predicts beauty.
- **Tiers**: instant 384×216 fast LOD (exists at creation, sub-second
  CPU), draft 960×540 spp4, final 1920×1080 spp12. Same scene/composition
  every tier, so instant predicts beauty.

## Measured (shared VM, parallel lanes contending)

- **Gate 12/12 pass, 11 topologies** (`proofs/kernel-beauty/report.json`):
  skyscraper, submarine, bakery interior, elephant, wristwatch interior,
  coral reef, airport, violin, glacier, robot hand, zorblax (invented),
  haunted elevator — all instant-rendered through the same compiler,
  124–496 micro-detail terms each, orbit changes the frame.
- Instant tier **2.9–8.8s** under contention (compile itself <0.4s).
  That is not yet Daniel-instant; the render, not the compile, is the cost.
- Draft renders 25–54s contended: skyscraper, elephant, underwater
  bakery, zorblax in `proofs/kernel-beauty/*-draft.png`.
- Test `tests/kernel-beauty.test.js` PASS, including source assertion of
  zero noun-keyed branches.

## Honest inspection (full-size, my own eyes)

Drafts are **~4.5–5/10, not the 8+ beauty gate**. Elephant reads clearly
(trunk, ear, legs, tail, real tree shadows), underwater bakery is moody
and coherent, skyscraper/zorblax are recognisable — but sky and ground
wash pale, forms are smooth, the support disc reads as a plinth, surface
detail dots float, flesh colour is generic brown. This proves the
*general* beauty path exists for any noun; hyperreal beauty per entity
remains the gate to climb, now without per-example scenes.

## Climb (sky/ground, plinth-free, attached, sub-second instant)

- **Sky/ground truth**: `physical=` is haze — 2.7 washed everything pale.
  Now clear air (1.5), low warm sun, faint cool fill, exposure −0.06, low
  camera framed by subject height (coverage ~1.45× entity, any noun).
  Terrain and ground patch carry bob's photo maps (grassfield/rock/
  flagstone) with grass + fern cover; a ring of hazed hills and a tree
  line closes the horizon. Vertical-stack facades compile to a real
  window wall (`mat("windows")`) by topology, not by noun.
- **Plinth-free contact**: the support disc dissolves into a ground
  patch — terrain material, top flush with terrain, circle broken by
  deform, grassed over. Feet sink to contact. No disc, no step.
- **Attached detail**: surface/microstructure nodes project onto their
  host body/skin ellipsoid and inherit its material darkened; small
  openings sit in the skin; interior/circulation/contents inside a
  living body are not rendered as poking blobs; living energy becomes
  ground vegetation. Detail is bumps/rivets on the host, never dots
  floating beside it.
- **Sub-second instant**: tier LOD everywhere (segment counts, blob
  subdivision, terrain res) and cheap silhouette trees at instant tier
  (trunk + canopy mass, same composition). Elephant instant triangles
  390k → ~11k; total CPU (node + renderer, `time` user) ~0.7s per
  instant frame. Wall time on this VM is dominated by parallel-lane
  contention (load 17–44 during measurement), so CPU is the honest
  instant metric here; re-measure wall on a quiet machine.

## Honest inspection after the climb (full-size, my own eyes)

Elephant draft ~6/10, skyscraper draft ~6.3/10 (was 4.5–5). Sky is
blue with a horizon, ground is green with cover and shadow, no plinth,
no floating dots, facade windows read. Still **not the 8 gate**: kernel
grammar forms are smooth/toy (capsule body, blob head, cylinder legs),
canopy masses are blobby, hills are smooth mounds, grass cover is thin
at distance. The beauty compiler is no longer the bottleneck — entity
form truth in the kernel grammar is. Next challenges, in order:

- Form truth per topology (anatomy-aware organism proportions, tower
  setbacks/crown, hull sheer) from shared grammar, still no noun code.
- Canopy/vegetation realism at draft (leaf-card density vs cost),
  ground-cover density near camera, hill texture/treeline breakup.
- Final tier 1920 proof + timed capture once draft honestly earns 8+.
- Wall-clock instant re-measure on a quiet/weak machine.
