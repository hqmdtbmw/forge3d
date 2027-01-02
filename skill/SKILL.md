---
name: forge3d
description: Build studio-quality 3D scenes, sculpted objects, characters and animation as a JSON scene recipe with the FORGE engine. Use for any 3D model, mechanism explainer, product shot, character, environment, water/fire/smoke/cloth effect, or 3D animation task. Works for small models: follow the loop, copy the numbers, repair from checks.
---

# FORGE — agent-first 3D

You do not sculpt vertices. You write a **scene recipe** (JSON), the engine builds,
checks and renders it, you repair from the check JSON. Quality comes from
proportions, bevels, materials, light, camera and timing — all numbers below.
Copy them. Do not improvise values you have not tested.

CLI (from `~/workspace/forge3d/`):

```
node src/cli.js check  scene.json            # validate only, prints check JSON
node src/cli.js build  scene.json            # build + checks + scene.obj
node src/cli.js render scene.json out.png    # build + checks + PNG (add --frames N for animation strip)
```

Exit 0 + `"ok":true` = shippable geometry. Never present a render you have not
checked. Never claim "studio quality" — report the check numbers.


## ALWAYS-LAW (from the beginning, not new)
Absolute realism, 100% perfection every shot, engine puts everything
together itself. User/model needs no skill: arranging, lighting,
camera, checking, directing, repairing, judging are engine jobs.
Read `docs/DEEP-EXPANSION.md` — intent, taste, story, performance,
sound, senses, time, ecology, truth, manufacturing, safety, education,
games, XR, distribution, offline, energy, rights, money, failure,
trust, ethics, learning, meta blind spots — each with gate. Examples
floor, never ceiling. If you are only rendering, you are narrowing.


## ALIVE BY DEFAULT — the bare minimum (Daniel, 1 Jan 2027)
Everything made in FORGE is alive by default: every material, object,
character, environment. Single command, no skill needed:
`node src/cli.js make "anything"` (build+enliven+audit+timed) or
`node src/cli.js alive scene.json --out alive.json` for any scene.
Universal channels: micro-motion, physics response, wetness, wind,
ageing, interaction; kind channels (breath/blink, flutter/wick/tear,
flow, sway/grow, flicker, oxidise, weather) follow material truth.
Gate rejects dead/static/unresponsive/not-breathing output
(`src/alive.js`, `docs/ALIVE-BY-DEFAULT.md`). Never ship a frozen thing.

## INFINITE ZOOM — WHOLE REALITY, INSTANT (Daniel, 1 Jan 2027)
FORGE understands the whole living thing, never a camera-facing shell:
orbit/pan/top/zoom-out/rotate/screenshot anywhere, zoom valley->tree->
flower->petal->cell->molecule->atom sharp at every scale (semantic scale
LOD, detail regenerates, no blur cliff). Render instant: model created =
rendering already created, nobody waits, edits animate live.
`node src/cli.js zoom` audits ladder+live; `LiveSession` in `src/zoom.js`
(create/camera/top/zoomOut/zoomTo/edit/animate/screenshot).
Gate rejects BLUR_CLIFF/DEAD_AT_SCALE/ONE_SIDED. Docs:
`docs/INFINITE-ZOOM-WHOLE-REALITY.md`.

## ANTI-FRAGMENTATION — UNIVERSAL REALITY KERNEL (Daniel, 1 Jan 2027)
Examples are probes, never scope. Cloth video != build cloth theory;
zoom example != build mountains. A surprise noun (skyscraper, anything)
must never need retraining or per-thing code. Use the kernel for ANY noun:
`node src/cli.js reality "<any noun>"` / `node src/cli.js surprise`.
Pipeline: feature inference (morphology/modifiers/semantic fields, no
builder branches keyed to nouns) -> universal part grammar (support,
body, skin, interior, opening, circulation, energy, sensing, articulation,
surface, contents, environment, microstructure — every entity, always)
-> shared topology (vertical-stack/hull/room/organism/branching/
layered-field/network-place/radial-mechanism/resonator/articulated/
solid-object) -> material truth -> physics (mass/support/buoyancy/wind/
joints/failure) -> alive-by-default -> scale ladder to atomic -> orbit
whole -> instant render, live edit/animate. Semantics refine, grammar
carries: lexicon-disabled surprise nouns still pass the full audit
(`src/reality-kernel.js`, `docs/UNIVERSAL-REALITY-KERNEL.md`).
Never build a per-example subsystem again; add shared primitives instead.

## 0. HYPERREALISM LAW (v0.2 — Daniel rejected v0.1 flat toys)

Reality is the benchmark (`docs/REALITY-BENCHMARK.md`): geometry, material,
light, physics and camera truth, each scored /2. Flat colour, flat puddle
discs, raw primitives and floating/sinking bodies score ~2/10. To get real:

1. **Final beauty = path-traced.** Use the hyperreal compiler:
   `node src/cli.js hyperreal spec.json --out render.png` (semantic parts +
   material NAMES + rig NAME + camera preset; engine enforces bevels,
   wear/dirt materials, physical light, DOF, ACES, grain via Bob MIT).
   Preview renderer is for iteration only, never the deliverable.
2. **Materials by name only** (`node src/cli.js materials`): wetAsphalt,
   puddleWater, castIronDrain, machinedSteel, zincBolt, skin, denim…
   Never invent bare colour+roughness — no micro-detail = toy.
3. **Wet = dark + glossy + broken.** Wet surfaces darken, roughness drops
   unevenly, puddles are near-mirror (roughness 0.02–0.08) with ripple
   normals so practical lights stretch and shatter. Never a flat blue disc.
4. **Physics truth:** nothing sinks, floats or interpenetrates. Run the
   physics checks; feet/tyres/objects contact with shadow. Water flows
   downhill to the drain. Cloth drapes, rope hangs, hinges swing.
5. **Camera truth:** macro fov 32, portrait 36, street 46; aperture is lens
   diameter in metres (0.008–0.028) with focus on the hero. Grain + ACES.
6. **Score against reality, not taste.** Defect-list per truth category
   before claiming a score. Flagship = honest 8+/10 or name the missing tech.

## 1. The loop (always, in order)

1. **Decompose** the reference/brief into a part list: name, primitive, size ratio,
   material, position. Reference image → read `REFERENCE-DECOMPOSITION.md` first.
2. **Block proportions/silhouette.** Grey material, no detail. Hero object fills
   55–70% of frame height. If the silhouette does not read at thumbnail size,
   fix proportions before anything else. Motion will not save a bad still.
3. **Build parametric parts.** One node per real part. Name nodes semantically
   (`nut`, `bolt_shaft`, `visor`) — checks and repairs address nodes by name.
4. **Materials** from the table in §5. Never pure black (≥0.02) or pure white (≤0.95).
5. **Light** three-point + environment (§6). One key light. Shadows on.
6. **Camera** from §7. Frame, then lock. Animate the subject, not the camera,
   unless the shot is a camera move.
7. **Animate** pose-to-pose: key poses first, easing second (§8). No linear keys
   except constant rotation (wheels, screws) and physics-driven motion.
8. **Check.** Run `check`, read every warning. Fix errors, then warnings.
9. **Repair** one symptom at a time from §10. Re-check after each fix. Max 5
   repair rounds; if still failing, simplify the scene (fewer parts, bigger
   bevels, fewer lights) — simple and correct beats complex and broken.

Benchmark rule: build ONE hero object/shot first, check it, then scale to the
full scene. Never build 40 parts before the first check.

## 2. Scene JSON schema

Units: **metres**. Y-up, right-handed. Rotations: degrees `[x,y,z]`, applied
XYZ. Colours: sRGB hex. All fields optional except `nodes`; defaults shown.

```jsonc
{
  "name": "scene-name",
  "units": "m",
  "background": "#101418",              // or {"env":"studio"} for env backdrop
  "environment": {"preset":"studio", "intensity":1.0},  // studio|sunset|overcast|night|none
  "camera": {
    "position":[0,1.6,4.2], "target":[0,0.9,0],
    "fov":40,                            // vertical degrees; see focal table §7
    "aspect":"9:16"                      // 9:16 | 16:9 | 1:1 | 4:5
  },
  "lights": [
    {"type":"directional","name":"key","position":[3,5,4],"intensity":3.0,
     "color":"#fff2e0","castShadow":true},
    {"type":"directional","name":"fill","position":[-4,2,3],"intensity":0.8,"color":"#dfe8ff"},
    {"type":"directional","name":"rim","position":[-2,4,-5],"intensity":2.0,"color":"#ffffff"},
    {"type":"point","name":"practical","position":[0,2,0],"intensity":10,"color":"#ffb46b","distance":6},
    {"type":"ambient","intensity":0.15}
  ],
  "materials": {
    "steel": {"color":"#b8bcc2","metalness":0.9,"roughness":0.32}
  },
  "nodes": [ /* see node table */ ],
  "animation": {"duration":4.0,"fps":30,"tracks":[ /* see §8 */ ]}
}
```

### Node

```jsonc
{"name":"nut","type":"hexPrism","size":[0.42,0.30,0.42],   // [w,h,d] metres, full extents
 "position":[0,0.15,0],"rotation":[0,30,0],"scale":[1,1,1],
 "material":"steel",                  // name from materials, or inline material object
 "bevel":0.012,                       // edge bevel metres; DEFAULT ON, see §4
 "segments":48,                       // radial smoothness for round types
 "parent":"bolt",                     // optional; inherits transform + animation
 "visible":true,
 "params":{ /* type-specific, below */ },
 "children":[ /* nested nodes, transforms local to parent */ ]}
```

| type | params | use for |
|---|---|---|
| `box` | — | blocks, slabs, screens, crates. Always bevel. |
| `sphere` | — | heads, joints, droplets. `size` = diameter per axis (ellipsoid ok). |
| `cylinder` | `radiusTop,radiusBottom` (default from size) | shafts, cans, limbs, pipes |
| `cone` | — | spikes, roofs, nozzles |
| `torus` | `tube` (tube radius, default 0.25×ring radius) | rings, tyres, handles, coils |
| `hexPrism` | `hole` (through-hole diameter, 0=none) | nuts, bolt heads, crystals |
| `threadedBolt` | `pitch` (thread spacing m), `threadDepth`, `head:"hex"\|"none"` | bolts, screws, lead screws. Axis = Y; rotate to aim. |
| `capsule` | — | limbs, fingers, pills. Smooth ends, no bevel needed. |
| `tube` | `points:[[x,y,z],…]`, `radius`, `taper` | cables, pipes, drips, tails, claw marks — geometry that catches light |
| `lathe` | `profile:[[r,y],…]` | bottles, vases, faucets, lamp shades — any turned profile |
| `terrain` | `height` (max m), `roughness` 0–1, `seed` | ground, hills. Size = footprint. |
| `cityBlock` | `rows,cols,seed,maxHeight` | background buildings with lit windows |
| `character` | `height` (m), `pose` (see §8), `outfit` {top,bottom,skin,accent colours} | rigged humanoid; animate via pose tracks |
| `particles` | `count,emitter:"point"\|"box"\|"disc",velocity:[x,y,z],spread,gravity,life,size,color,opacity,additive` | fire, smoke, sparks, rain, spray (§9) |
| `plane` | — | ground, backdrop, cards. Receives shadow. |
| `group` | — | transform-only parent for assemblies |

Boolean-ish construction without booleans: overlap solids deliberately (sink a
shaft 20–30% into its socket). Intersecting solids render fine and read as one
machined part IF materials match and the seam sits in a shadowed crease. Holes:
use `hexPrism.hole`, or fake with a dark inset cylinder (colour ×0.25, roughness
+0.2) sunk 2 mm below the surface — reads as a bore at any normal distance.

### Check JSON (what you repair from)

```jsonc
{"ok":true,"score":94,"errors":[],
 "warnings":[{"code":"DEEP_OVERLAP","node":"bolt∩nut","fix":"parts interpenetrate — intended join or misplacement?"}],
 "stats":{"nodes":7,"meshes":12,"instances":99,"triangles":48210,"vertices":31000,
          "bounds":{"min":[-1,0,-1],"max":[1,1.8,1]},"frameFill":{"x":0.9,"y":0.75}}}
```

Codes you will meet (actual v0.1 engine): `DUP_ID`, `UNKNOWN_TYPE`,
`TRACK_TARGET_MISSING` (errors); `DEEP_OVERLAP` (declare `"joins":["otherId"]`
for intended sockets), `OPEN_SHELL`, `HUGE_NODE` (units are metres),
`BEHIND_CAMERA`, `SUBJECT_SMALL` (fill <35% — push in), `SUBJECT_CROPPED`,
`DEFAULT_LIGHTS`. Score = 100 − 25/error − 6/warning. `forge critique` adds
director notes (composition/life/motion/lighting) on top.

Canonical core names (aliases above are accepted and compiled): `prism`
(sides,r,h,hole-radius), `bolt` (r,len,pitch), `city`
(blocksX,blocksZ,blockSize,maxHeight), plus `nut,wrench,gear,blob,lathe,
extrude,arch,stairs,building,tree,cloth,water,scatter`. Node fields:
`id,pos,rot,scale,material,children,repeat,joins,background`; type params
sit flat on the node (a `params:{}` wrapper is also accepted). Full spec:
`forge spec`.

## 3. Worked example — hero bolt + nut, tightening (9:16)

Copy this shape. Change numbers, keep structure.

```json
{
  "name": "tighten-the-nut",
  "background": "#14171c",
  "environment": {"preset": "studio", "intensity": 1.0},
  "camera": {"position": [1.15, 1.05, 2.6], "target": [0, 0.55, 0], "fov": 38, "aspect": "9:16"},
  "lights": [
    {"type":"directional","name":"key","position":[3,5,4],"intensity":3.2,"color":"#fff1dd","castShadow":true},
    {"type":"directional","name":"fill","position":[-4,2,3],"intensity":0.7,"color":"#d8e4ff"},
    {"type":"directional","name":"rim","position":[-2,4,-5],"intensity":2.4,"color":"#ffffff"},
    {"type":"ambient","intensity":0.12}
  ],
  "materials": {
    "steel":      {"color":"#b9bdc4","metalness":0.92,"roughness":0.30},
    "steelDark":  {"color":"#6d7278","metalness":0.90,"roughness":0.42},
    "groundMat":  {"color":"#23272e","metalness":0.0,"roughness":0.9}
  },
  "nodes": [
    {"name":"ground","type":"plane","size":[8,0,8],"position":[0,0,0],"material":"groundMat"},
    {"name":"bolt","type":"threadedBolt","size":[0.34,1.5,0.34],"position":[0,0.75,0],
     "material":"steel","bevel":0.008,"segments":64,
     "params":{"pitch":0.09,"threadDepth":0.028,"head":"hex"}},
    {"name":"nut","type":"hexPrism","size":[0.62,0.42,0.62],"position":[0,1.05,0],
     "rotation":[0,30,0],"material":"steelDark","bevel":0.015,
     "params":{"hole":0.36}},
    {"name":"washer","type":"cylinder","size":[0.78,0.05,0.78],"position":[0,0.28,0],
     "material":"steel","bevel":0.01,"segments":64}
  ],
  "animation": {"duration":3.0,"fps":30,"tracks":[
    {"node":"nut","property":"position.y","keys":[[0,1.05],[0.4,1.05],[2.2,0.52],[2.6,0.50],[3.0,0.50]],"ease":"easeInOut"},
    {"node":"nut","property":"rotation.y","keys":[[0,30],[0.4,30],[2.2,750],[3.0,750]],"ease":"easeInOut"},
    {"node":"camera","property":"position","keys":[[0,[1.3,1.15,2.9]],[3.0,[1.05,0.95,2.35]]],"ease":"easeOut"}
  ]}
}
```

Why it works: nut descends exactly one `pitch` per revolution (0.53 m over 2
turns ≈ pitch×turns — keep screw motion honest: `Δy = pitch × Δrotation/360`).
Hold 0.4 s before motion (anticipation/reading time), settle overshoot 0.02 m,
camera pushes slowly, never cuts mid-action.

## 4. Modelling rules (the quality levers, in order)

1. **Silhouette first.** Block with 3–7 big primitives. Squint test: recognisable
   outline at 64 px tall. Detail never fixes a wrong outline.
2. **Bevel every visible edge.** Real objects have no infinitely sharp edges;
   bevels catch a highlight line that sells "machined/real". Default
   `bevel = 1.5–3% of the part's smallest dimension`, min 0.002 m, max 0.03 m.
   Hero parts 3%, background 1.5%. `bevel:0` only for paper/cards/blades.
3. **Proportion ratios, not eyeballs.** Measure the reference in units of one
   known part (head height, bolt diameter). Build to ratios; scale whole scene last.
4. **Detail hierarchy.** Primary forms (silhouette) → secondary (panels, joints,
   fasteners) → tertiary (scratches, labels). Spend nodes 60/30/10. A part
   smaller than 2% of frame height is invisible: merge it or delete it.
5. **Segments:** hero round parts 48–64, mid 32, background 16–24. Faceting on a
   hero curve = instant CG tell. Flat-shaded only when style demands it.
6. **Grounding.** Everything touches ground/support or visibly hangs from
   something. Contact shadow must exist under every resting object. `FLOATING`
   is always a real defect.
7. **Asymmetry budget.** Perfect symmetry reads CG. Rotate props 3–8°, offset
   duplicates, vary roughness ±0.05 between copies. Keep engineered parts
   (bolts, screens) exact; break symmetry in placement, not manufacture.
8. **Seams and gaps.** Panel gaps 2–5 mm dark inset lines sell manufactured
   goods. Parts that meet flush with identical material merge into a blob —
   separate by value (Δlightness ≥8%), roughness (Δ≥0.15) or a gap.
9. **Scale anchors.** One familiar object (hand-sized character, coin, door
   2.1 m, chair seat 0.45 m) tells the viewer the size of everything else.
   Giant-mechanism shots: tiny character ON the mechanism, acting on it.
10. **Character proportions.** Realistic 7.5 heads, stylised hero 5.5–6.5,
    chibi 2.5–3.5 (only if briefed cute). Head width ≈ 0.66× head height.
    Hands ≈ face length. Shoulder width ≈ 2 head widths (hero) / 1.6 (slim).
    Legs ≈ 48% of height. Never noodle limbs: capsule radius ≥ 4% of height
    for upper arm/thigh, taper to 60% at wrist/ankle.

## 5. Materials (PBR values — copy, then tint)

`metalness` is 0 or ~0.9, almost never in between (exception: worn paint 0.2).
Roughness does the storytelling: low = polished/new, high = worn/soft.

| material | color | metal | rough | notes |
|---|---|---|---|---|
| polished steel/chrome | `#c9ccd1` | 1.0 | 0.12 | needs env preset or it goes black |
| machined steel | `#b9bdc4` | 0.92 | 0.30 | hero mechanism default |
| brushed/dark steel | `#6d7278` | 0.90 | 0.42 | contrast partner to machined |
| cast iron | `#3c3f44` | 0.85 | 0.62 | rough, heavy |
| aluminium | `#d4d7da` | 0.95 | 0.38 | lighter, softer than steel |
| brass/gold | `#c9a227` | 1.0 | 0.28 | colour lives in metal; keep env warm |
| copper | `#b87333` | 1.0 | 0.32 | |
| glass | `#dfeef2` | 0.0 | 0.05 | `opacity:0.18, transparent:true`; thickness fake: inner darker shell |
| glossy plastic | tint | 0.0 | 0.25 | toys, product shells |
| matte plastic | tint | 0.0 | 0.55 | |
| rubber | `#1c1d1f` | 0.0 | 0.92 | tyres, grips; never pure black |
| skin | `#c68863` (vary) | 0.0 | 0.55 | `subsurface:0.35` if supported; no metal, ever |
| cloth/cotton | tint | 0.0 | 0.95 | add slight colour variation between garments |
| leather | tint | 0.0 | 0.6 | |
| wood | `#9a6b43` | 0.0 | 0.7 | grain via `params.grain` if supported, else two-tone planks |
| painted metal | tint | 0.15 | 0.45 | cars, machines; chips = dark rough patches |
| concrete/stone | `#8d8d89` | 0.0 | 0.95 | |
| water surface | `#2e6f8e` | 0.0 | 0.08 | `opacity:0.75`; animate normal ripple via §9 |
| emissive screen/lamp | tint | 0.0 | 0.4 | `emissive:"#ffd9a0","emissiveIntensity":2.0` |

Rules: adjacent parts differ in value or roughness (see §4.8). Metals without
an environment preset look black — always pair metalness >0.5 with
`environment.preset`. One accent colour per scene; saturation budget: hero
accent 60–80%, everything else ≤40%.

## 6. Lighting

Three-point + environment. Ratios matter more than absolute values:

- **Key** directional, intensity 3.0, from upper-front-side: azimuth 30–45° off
  camera axis, elevation 35–55°. Warm `#fff1dd` daylight, neutral `#ffffff`
  studio. `castShadow:true`, only ONE shadow-casting light by default.
- **Fill** opposite side, intensity 0.6–1.0 (key:fill ≈ 3:1 to 5:1). Cool
  `#d8e4ff` outdoors (sky bounce), neutral in studio. No shadow.
- **Rim/back** behind subject, intensity 2.0–3.0, elevation 40–60°. This is
  what separates subject from background. If silhouette merges with backdrop,
  raise rim before touching anything else.
- **Ambient/hemisphere** 0.10–0.20 only. Ambient above 0.3 flattens everything
  (`FLAT_LIGHT`). Environment preset supplies reflections + soft fill:
  `studio` product/mechanism, `sunset` warm drama, `overcast` soft even,
  `night` low blue + practicals. Env intensity 0.8–1.2.
- **Practicals** (lamps, screens, fire): point light at the visible source,
  colour matched to emissive, intensity 5–20, distance 4–8 m. Light must have
  a visible reason.
- Shadow softness: large key = soft. If shadows are razor hard on a product
  shot, raise env/ambient slightly and lower key to 2.5.
- Exposure target: mean luminance 0.25–0.55, <2% pixels clipped white,
  <5% crushed black (unless night scene). Fix with light ratios, not by
  brightening materials.

## 7. Camera

Focal length → `fov` (vertical, full-frame equivalent). Pick by intent:

| shot | focal | fov | feel |
|---|---|---|---|
| epic environment / distortion drama | 18–24 mm | 74–90 | space stretches, edges warp — keep hero centred |
| wide establishing | 28–35 mm | 54–65 | context + subject |
| natural / mechanism hero | 40–50 mm | 40–47 | honest proportions, default |
| portrait / product beauty | 85 mm | 24 | compression, flattering, background melts |
| macro detail | 100 mm | 20 | thread/grain fills frame; move camera far, not close |

- Distance beats zoom for perspective: wide+close = dramatic distortion;
  long+far = flat, premium. Mechanism close-ups: fov 35–42, camera 2.5–4×
  subject size away.
- Framing: hero 55–70% of frame height (mechanism/product), 35–50%
  (character in environment), ≥80% only for texture/detail beats. Headroom
  6–10% above hero in 9:16; keep focal point on upper-third intersection.
  Check all four edges — nothing important cropped by accident; crop
  deliberately (part exits frame = scale cue) or not at all.
- Angle: eye-level = neutral; low (camera below subject centre, looking up
  10–25°) = power/size; high (looking down 20–45°) = vulnerability/map.
  Three-quarter view (azimuth 25–40°) shows form; dead-front only for
  symmetry/icon shots; profile for mechanism action readability.
- Moves: push-in = importance (scale 1.0→1.15 over shot, ease-out), pull-back
  = context reveal, orbit 15–40° = form showcase, static = confidence.
  One move per shot. Overlap moves across cuts so velocity never hits zero
  mid-sequence; match ease character across position/rotation or frame slides.
  (MOTION-TRAINING.md §5, camera smoothness.)
- 9:16: compose vertical — stack action top-to-bottom, hero centre-upper,
  captions/action in lower third kept clear of subject feet.

## 8. Animation

Tracks: `{"node":"nut","property":"position.y"|"position"|"rotation.y"|"scale"|
"opacity"|"pose.<joint>","keys":[[t,value],…],"ease":"easeOut"}`.
Ease per track or per key (`[t,value,"easeIn"]` overrides). Times in seconds.

Easing family (Daniel's locked curves, MOTION-TRAINING.md §4.6/§5):
`easeOut` = cubic-bezier(0.22,1,0.36,1) fluid default; `easeSoft` =
(0.16,1,0.3,1); `easeInOut` = (0.65,0,0.35,1); `easeIn` = (0.55,0,1,0.45)
exits/falls; `linear` constant rotation/physics only; `spring` small overshoot
— amount and decay are separate: big+fast-decay = snappy, small+long = toy-like.
Default: tiny overshoot, fast decay, ONE property only (position OR scale OR
rotation), never everything at once.

Timing numbers (MOTION-TRAINING.md §4–§5, §9b — do not invent others):

- Anticipation: 80–150 ms opposite move before main action (wind-up, crouch,
  pull-back). Bigger action = bigger anticipation (scale: 2–5% of travel).
- Entrances 240–420 ms ease-out. Exits 60–70% of entrance duration, ease-in.
- Stagger siblings 30–80 ms. Less = blob, more = queue.
- Hold after a big move 300–600 ms before next beat. Designed breath 0.6–1.5 s.
  No dead frames: one living thing per hold (breathing, drift, glint).
- Median move ≈ 10 frames / 0.33 s. New beat every 0.8–2.2 s. ≤1 visible
  spring per film. Land decelerates, leave accelerates. Cuts on action/beat,
  never on rest; match focal position across cuts so the eye never re-searches.
- Spacing IS velocity: cluster keys where eye lingers (starts/ends), spread
  where speed lives. Even spacing = robotic. Diagnose wrong feel by spacing
  before duration; exaggerate spacing past physical — subtle vanishes at speed.
- Follow-through: parts stop at different times, stagger 30–80 ms down the
  chain (shoulder→elbow→wrist→fingers; body→cloth→hair).
- Squash & stretch, volume preserved: impact squash scaleY 0.92–0.96 with
  scaleXZ 1.03–1.06 for 60–120 ms; stretch on fast moves 1.04–1.10 along
  motion. Subtle in realistic work, never cartoon unless briefed.
- Arcs: living things arc (add mid-key raised 3–8% of travel), machines move
  straight. Choose deliberately, say why in scene `name`/notes.
- Weight: heavy = slow accel, less overshoot, longer settle (settle 400–800 ms);
  light = fast, springy, settle 150–300 ms. Timing sells mass more than size.
- Character: weight shift before step, head leads body by 60–100 ms, arms
  counter-swing legs, idle = breath scaleY ±0.5% at 0.2 Hz + micro sway.
  Pose keys: `pose.hips, pose.spine, pose.head, pose.armL/R, pose.legL/R`
  as `[x,y,z]` degrees. Block 3–5 key poses per action, then ease.
- Mechanism honesty: screw Δy = pitch×turns; gear ratio = teeth ratio;
  lever/wheel angular speed consistent across contact. Viewers feel wrong
  mechanics even when they cannot name it.
- Loop: first key = last key value, velocity matched (easeInOut both ends or
  linear rotation). Check seam at 50% speed.

## 9. Physics recipes (particles + params)

All: `type:"particles"`, animate intensity via light tracks / count per recipe revision (v0.1).

- **Fire:** count 300–600, emitter disc r=fire radius, velocity up 0.8–1.5 m/s,
  spread 0.25, gravity −0.4 (buoyant), life 0.5–0.9 s, size 0.06→0.01 shrink,
  colours white-yellow core `#fff3b0` → orange `#ff7b1c` → dark red, additive,
  opacity 0.85. Plus point light `#ff9a3c` intensity flicker 8–14 at 8–12 Hz
  (track with noisy keys), plus smoke emitter above. Flame leans with wind:
  velocity.x = wind.
- **Smoke:** count 150–300, velocity up 0.4–0.8, spread 0.4, gravity −0.15,
  life 2.5–4 s, size grows 0.1→0.6, colour `#9aa0a6` opacity 0.18–0.30,
  NOT additive. Dark smoke (oil/rubber) `#2a2a2c` opacity 0.4.
- **Sparks:** count 100–250, burst velocity 2–5 m/s radial, gravity 9.8,
  life 0.4–1.0 s, size 0.008–0.02, `#ffd27a` additive, bounce on ground if
  supported. Emit on impact frames only — sync to contact key.
- **Water spray/jet:** count 400–800, velocity along jet 3–6 m/s, spread 0.08,
  gravity 9.8, life until ground, size 0.01–0.03, colour `#cfe8f2`
  opacity 0.55, slight additive. Splash ring: torus scale-up + fade at impact.
- **Water surface:** plane, water material (§5), animate `params.ripple`
  amplitude 0.005–0.02 m, speed 0.5–1.5 Hz; objects bob: position.y sine
  ±0.02 m, rotation.z ±1.5°, period 2–4 s, phase-offset per object.
- **Rain:** count 800–1500, emitter box above frame, velocity down 8–12 m/s
  + wind slant, size streak 0.002×0.06, opacity 0.35, life = fall time.
  Splashes: small expanding rings, random phase.
- **Cloth/flag:** plane segments 24×16, `params.cloth:{pin:"left",wind:2.5,
  stiffness:0.6}`; wave amplitude grows away from pinned edge; frequency
  1–2 Hz. Cape/banner same, pin top edge. No cloth = stiff board; always
  add at least idle sway rotation ±1° at 0.3 Hz to hanging fabric.
- **Dust/debris:** count 100–300, slow drift 0.1–0.4 m/s, gravity 1–3,
  life 1.5–3 s, tan/grey, opacity 0.25. Sells impact weight.
- **Explosion (composite):** flash light 30→0 in 120 ms + fire burst 0.4 s +
  smoke 3 s + sparks + dust ring + camera shake 0.01 m decaying 300 ms.
  Order matters; stagger layers 30–80 ms.

## 10. QA checklist (all must pass before presenting)

Geometry: `ok:true`, zero errors; warnings fixed or explicitly accepted.
Hero frameFill 0.55–0.70; nothing `OUT_OF_FRAME` unintentionally; no
ground everything; interpenetration only deliberate sockets (declare `joins`). Triangles < 250k for
real-time, < 1M stills. Every visible edge bevelled or intentionally sharp.

Image: mean luminance 0.25–0.55; clipped white <2%, crushed black <5%;
key:fill ≥2.5:1; rim separates silhouette from background on all sides;
contact shadows present; accent colour appears once; thumbnail (64 px) still
reads; four edges checked; no part <2% frame height carrying meaning.

Animation: no linear keys except rotation/physics; anticipation before every
major action; follow-through staggered; holds have one living element; cuts
on action; loop seam invisible; check at 50% speed for spacing hitches
(key-spacing jumps = fix spacing, not duration); mechanism ratios honest.

Present ONE version + check stats + three weakest points, honestly scored.
Sample/hero first; scale only after approval when a human is in the loop.

## 11. Repair recipes (symptom → fix, in order)

| symptom | fix |
|---|---|
| Looks like a toy / CG | bevels up to 3%; roughness +0.1; desaturate colours 20%; add env preset; break symmetry 3–8° |
| Flat / washed out | ambient →0.12; key:fill to 4:1; rim +1.0; darken background 30% |
| Too dark / black metal | add/raise environment (metals need it); fill 0.8; never raise material colour past table |
| Blown highlights | key 3.2→2.5; roughness +0.08 on blown part; env intensity 0.8 |
| Silhouette lost in background | rim intensity up; background value opposite subject (dark subject→light bg); accent edge light |
| Parts merge into blob | separate by value Δ≥8% or roughness Δ≥0.15; add 3 mm dark gap; bevel up |
| Floating / weightless | lower to contact; contact shadow on; squash 0.95 on land; settle 400 ms+ |
| Faceted curves | segments 32→64 hero; smooth shading; check scale didn't stretch sphere |
| Robotic motion | replace linear with easeOut; cluster spacing at ends; add anticipation 100 ms; stagger children 50 ms |
| Motion feels wrong, can't say why | spacing first (MOTION-TRAINING §5): plot positions per frame, fix gaps; then timing; effects last |
| Overshoot feels toy-like | decay faster, amount smaller; overshoot one property only; retime move before adding spring |
| Camera feels seasick | one move per shot; ease character matched across axes; amplitude halved; composed stops |
| Character stiff/dead | head leads 80 ms; breath idle; weight shift before steps; follow-through arms/hair/cloth |
| Fire looks like orange balls | additive on; size shrink over life; count up, size down; colour ramp to dark red; add smoke + flicker light |
| Scene empty / unfinished | scale anchor prop; background layer (cityBlock/terrain/backdrop gradient); foreground occluder at frame edge, blurred dark |
| Too busy / noisy | delete tertiary detail; one accent colour; hero scale up to 65% frame; background desaturate + darken 40% |
| Check fails repeatedly | simplify: fewer nodes, bigger bevels, one light fewer; rebuild hero alone, re-add parts one check at a time |

Sources: timing/easing/camera/animation numbers from
`~/workspace/goals/mdtbmw-motion-video-system/files/MOTION-TRAINING.md` §4–§5,
§9b (Daniel's locked easing family, spacing-as-velocity, eye-trace, overshoot
decay, benchmark-first QA). Reference work: `REFERENCE-DECOMPOSITION.md`.

## Creative Director — you direct, the human gives an idea

Daniel gives an idea ("generate a video of my destiny"); you return directed
studio work, not raw modelling labour. Run this loop every time:

1. **Logline + visual metaphor** — one sentence, one image that carries it.
2. **Shot list** (`forge direct "<idea>"`) — hook (0-18%, extreme detail,
   outcome first) → establish (18-42%, wide) → action (42-78%, hero working)
   → payoff (78-100%, hero frame + settle hold). One idea per shot.
3. **Mood design** — pick a mood (`forge moods`: noirRain, studioHero,
   goldenCity, nightElements) or author one: palette (2 colours + 1 accent),
   key/fill/rim, fog, exposure. Apply with `forge mood scene.json --name X`.
4. **Camera language** — fov 35-45 hero, push = importance, pull = context,
   pan = journey, static = confidence; overlap moves so velocity never hits
   zero mid-sequence; eye-trace across cuts.
5. **Pacing** — anticipation 80-150ms, entrances 240-420ms easeOut family
   cubic-bezier(0.22,1,0.36,1), stagger 30-80ms, holds 300-600ms, sound hits
   land on settle/contact. Never linear for living things.
6. **Build** the recipe (sections above), then **critique**
   (`forge critique scene.json`): director score, composition, life, motion,
   lighting notes with repair orders. Revise the listed areas only —
   preserve what already works — and re-critique until ship verdict.
7. **Inspect frames full-size yourself** before showing Daniel. Honest score
   against the reference/bar, three weakest points named. Never ship unchecked.

### Worked flagship: rain drain (wet street, flowing water, reflections)
Recipe: `scenes/rain-drain.json` (~5 KB). Wet asphalt = near-black,
roughness 0.16, metalness 0.35 (specular streaks do the reflection work);
gutter = water strip + `particles kind:flow` travelling to a drain grate
(frame + repeated slot boxes, `joins` declared); rain = `particles kind:rain`
streaks (count 1500, height 9.5); splashes = small `kind:water` at drain and
puddles; reflections = emissive streak boxes under lamp/sign at opacity 0.3
plus puddle discs (roughness 0.04); one yellow figure under an umbrella as
the colour accent; sodium point light vs blue moon directional; low camera
dolly-in. Next technology: true planar reflection pass + screen-space
reflections (DISCOVERY.md).

### Universal Compile
Existing model/game -> FORGE: `src/distill.js` (GLB/OBJ/Unity/USD/Unreal
slices, measured error bound, declutter). One recipe -> film/video/short/
game/XR on any device tier: `src/runtime.js` (degrade cost, never hero).
Playable game slice: `game/index.html`. Doc: docs/UNIVERSAL-COMPILE.md.

### One-shot reference (engine vision + realtime)
Reference in -> alive character out, one shot, any model: the engine
sees, so the model does not have to. `src/oneshot.js`:
analyzeReference (segmentation/proportions/palette/identity lock),
compileCharacter (rigged, idle breath/gaze/blink, walk, jump,
joint/contact checked, realism dial identity-invariant),
createSession/adjust (typed "red hat" diffs recipe, <100ms),
exportCharacter (GLB/OBJ/JSON), expandSpec (stupid-model protocol:
{ref, want, say}). CLI: `forge oneshot <ref.json> --say "red hat, jump" --export glb`.
Studio: studio/oneshot.html. Doc: docs/ONE-SHOT-REFERENCE.md.
MASKD: original sheets + Production Bible end to end first, identity
invariant, Ekos sheet 32 — never from memory.

### Frontier Benchmark (vs largest AI, in seconds)
Opponent is the largest AI model + Blender-class tools (hours + credits
+ hours of preview render), never humans. FORGE answers in seconds with
the lowest model, no GPU: build <=10s, preview/edit <100ms, export
>=2x realtime (1h video <=30min). `forge frontier [--repeats 3]` runs
mechanism/rain/character/chair-clothes tasks with quality provenance and
token proxy per row (src/frontier-benchmark.js). Semantic parts:
src/semantic-parts.js — part graph with role/layer/joints; disassemble/
reassemble exact, recolour by part/role/layer, body never baked into
clothes, outfit swap body-hash invariant (`forge parts chair|character`).
Instant pipeline: src/instant.js — cached evaluation/preview, semantic
preview LOD, prewarm while building, fast-forward export. Doc:
docs/FRONTIER-BENCHMARK.md. Minutes is a mistake; dealing in seconds.

### Scale-Breaking (reinvented scale + expert audit)
Opponent is every engine that will ever exist, not Blender/game/movie CGI.
`forge scale [--format md]` measures 24 dimensions in 6 families (time
collapse, model independence, semantic reality, production completeness,
collapse, evidence) in orders of magnitude past gates incumbents cannot
even express; declared targets are named, never claimed with invented
numbers. `forge audit` is the adversarial expert harness: boxy rejection,
one-shot production, bot-proven playability, zero boxes, deterministic
replay, adversarial rejections, claim receipts (hashed evidence or the
audit fails), model independence, no GPU. Moat = 8 compounding loops in
src/scale.js. Doc: docs/SCALE-BREAKING.md. Results legible, claims are
receipts, method illegible — experts must learn the new scale to rate us.

## Beauty tier (any noun, no per-example scenes)
`forge beauty "<any noun>" [--tier instant|draft|final] [--angle deg]` — src/kernel-beauty.js compiles any kernel entity generically (role/material/medium/topology only, zero noun branches) to path-traced beauty: clear-air sky + photo-mapped ground + horizon hills, plinth-free ground-patch contact, surface detail attached to its host, window-wall facades for vertical stacks, camera anywhere framed by subject height, instant tier LOD sub-second CPU. Gate: tests/kernel-beauty.test.js, docs/KERNEL-BEAUTY.md.
