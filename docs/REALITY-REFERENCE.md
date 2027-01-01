# FORGE Reality Reference — what real hyperreal 3D actually looks like

Daniel's law: **test on real-life simulations. 100% realism, cheap.**
FORGE v0.1 was rejected as flat toys (~2% of the vision). This document is
the reference study behind `docs/REALITY-BENCHMARK.md`: per scene class,
the exact visual and physics cues that make a frame read as reality, the
defects that instantly break it, and how to score it. The v0.2 lane owns
the code; this file is the target it builds toward.

## Sources studied

- **Infinite Desk** (youtube.com/@infinitedesk) — the mechanism standard.
  ~505K subs, ~247M views, 94–98% Shorts; winners weld steel (~28M),
  bolt-and-nut (~26M), faucet (~21M). Grammar: mechanism fills the frame,
  clean studio stage, cutaway reveals, problem → solution → flaw → better
  solution narration chain, tiny human-scale actor only as scale/action
  reference, camera macro and constantly reframing. Local autopsies:
  `~/workspace/infinite-desk-clone/proof-02/NOTES.md` (mechanism 7.5/10,
  character 5/10) and `proof-03/NOTES.md` (6.5/10, direction right, still
  clean stylised CG).
- **Zack D. Films** — borrow the *clarity*, not the materials. It is
  stylised 3D (smooth plasticine/clay SSS, exaggerated faces, dramatic rim
  light, macro camera, shallow DOF, dark clean backgrounds), deliberately
  not photoreal. What transfers: one visible answer per shot, camera that
  never stops (swing, push-in, pull-back, handheld feel), mood readable
  muted, cutaway/cross-section storytelling. What must NOT transfer into a
  reality test: clay skin, toy proportions, clean untextured surfaces.
- **Wet-street renders** — local proof: cpp-3d-styles #503 "Wet streets at
  night" (MOTION-TRAINING §10s): headlamp reflection breaks over painted
  stripes, lengthens in water, wheels planted. Plus PBR practice: wet =
  darker albedo (~×0.5), roughness ~0.03 in puddles vs ~0.35 damp ground,
  bump suppressed under water film, Fresnel grazing reflection, puddle
  needs something to reflect, darker soaked edge band around every puddle.
- **Product macro** — reflective objects are lit by controlling what they
  reflect: large soft sources, white cards for bright gradients, black
  cards to carve dark edges; raking side light reveals matte texture;
  shallow DOF at macro distance, focus on the front edge; dust, scratches
  and fingerprints become obvious at magnification.
- **Why CGI reads fake** (general realism literature): viewers read a few
  physical signals — light-direction consistency across every shadow,
  highlight and reflection; material-specific surface response (skin SSS,
  brushed metal streaks, rubber absorbs, ceramic sharp specular);
  contact and weight (contact shadows, grip tension, feet planting);
  optical artifacts (DOF, motion blur, slight chromatic fringe, grain,
  vignette). When signals disagree, the eye flags fake even if it cannot
  say why. Reality is dirty: micro-imperfection at the right scale is a
  cue, not noise. Motion exposes everything a still hides.
- **Daniel's locked 3D standard**: Pinterest reference
  https://pin.it/2zR6Wt50z (quality, look, lighting, elastic morphing,
  animation) and native 1080, never upscale, sample first, inspect
  full-size, honest scores.

## The universal realism laws (every scene class)

1. **One light story.** Every shadow, highlight, reflection and catchlight
   agrees on where the light is, its size (shadow softness) and its colour
   temperature. One object lit from the wrong side kills the frame faster
   than low detail.
2. **Contact is truth.** Objects touch with a dark, tight contact shadow
   that widens/softens with distance; weight compresses, grips tense,
   feet plant. Floating, sinking, interpenetration or edge-less shadows
   are the most common instant tell. (Daniel named this: bodies sinking
   into each other, game objects interpenetrating.)
3. **Materials answer differently.** If skin, metal, cloth, rubber and
   stone all respond to light the same way, the frame reads as plastic.
   Each hero material needs its own roughness/metalness/SSS/translucency
   behaviour plus 2–3 named imperfections (scratches, fingerprints, wear
   where hands touch, dust in recesses).
4. **Edges are never mathematically sharp.** Real edges are bevelled,
   worn, chipped or rounded, and catch a thin highlight line. Raw
   primitive edges and perfect corners read as CG immediately. Edge wear
   concentrates where contact happens.
5. **Reflections must contain the scene.** A mirror/puddle/metal surface
   that reflects nothing, or reflects the wrong thing, is fake. Grazing
   angles reflect most (Fresnel); reflections break up over roughness,
   stripes and ripples, and stretch vertically toward the camera on wet
   ground.
6. **Scale anchors everywhere.** Human-scale references (door height,
   kerb, hand, coin, window rhythm) and detail density that matches the
   claimed size. Detail too big = miniature; too clean = render.
7. **Air is visible.** Haze/atmospheric perspective with distance, dust in
   light beams, fog separating planes. Perfectly clear air over distance
   reads as a game level.
8. **Camera physics.** Real lens: DOF falloff fore/aft of the focus
   plane, motion blur tied to shutter, slight grain/noise in shadows,
   mild vignette, handheld micro-drift or breathing frame. Perfectly
   sharp, perfectly stable, everything-in-focus = illustration.
9. **Imperfection at the right scale.** Asymmetry, grime streaks, worn
   markings, cables, creases. Clean, symmetrical, repeated-identical
   assets are the loudest synthetic tell — but dirt at the wrong scale or
   uniform noise everywhere is also fake.
10. **Temporal coherence.** Micro-detail must not boil/shimmer between
    frames; physics must carry inertia (nothing stops dead, cloth/hair
    follow through a beat late, feet plant instead of skate). A flawless
    still that moves wrong is a failed reality test.

## Scoring rubric (per truth category)

Compatible with `REALITY-BENCHMARK.md` (5 categories × 0–2 = /10 total).
Score each category 0–10 against the anchors, then divide by 5 for the
benchmark row. Quarter steps on the 0–2 scale = 1.25 steps here; in
practice score whole numbers and name defects.

| Score /10 | Meaning (any category) |
|---|---|
| 0–1 | Absent or wrong; identified as fake at a glance (toy, diagram) |
| 2–3 | Recognisable subject, clearly modelled; major cues missing |
| 4–5 | Right family, wrong response; "good CG", nobody mistakes it for a photo |
| 6–7 | Plausible at thumbnail/small size; defects found on inspection |
| 8–9 | Survives full-size inspection; only named minor defects remain |
| 10 | Indistinguishable from the real reference in blind side-by-side |

Categories: **Geometry truth** (shape, proportion, scale, edge wear,
micro-detail) · **Material truth** (surface response of the real
substance) · **Light truth** (direction, falloff, bounce, shadow,
reflection, exposure) · **Physics truth** (contact, gravity, flow,
deformation, motion) · **Camera truth** (lens, DOF, blur, noise,
framing). Anti-inflation: any category below 10 carries a written defect
list; the defect list is the next version's work queue. Flagship gate:
8+/10 average with no category below 6, scored blind against a real
reference, clip + start/middle/end frames, native 1080.

Cost is scored on the same row (recipe bytes, build s, render s at 1080,
machine class) because the claim is "100% realism, cheap" — a reality
score without its cost is half a result.

---

## 1. Rain-drain street

**Reference:** phone video at eye level (~1.6 m) along a wet city street
in steady rain at dusk; kerb/gutter foreground, storm-drain grate taking
a visible stream, pedestrian with umbrella, lit windows, street lamp.

**Cues that read as reality**
- Asphalt darkened by wetness (albedo ~half of dry), aggregate grain at
  centimetre scale, worn/faded road markings, cracks and patch seams.
- Three wetness states blended on one street: dry → damp (darker,
  saturated, low roughness) → soaked film/puddle (near-mirror). Puddles
  irregular (never perfect ellipses), darker soaked band at every edge,
  mirroring sky/lamp/windows at grazing angle, reflection columns
  stretching toward camera and breaking over stripes/aggregate.
- Rain rings expanding and interfering on puddle surfaces; splash crowns
  where drops hit; gutter stream is one connected flow running downhill
  into the grate, with foam, leaves/debris damming at the bars, water
  level and speed varying with slope.
- Rain streaks: length/speed consistent with 5–9 m/s fall and shutter,
  brighter against dark backgrounds, depth-varied (near streaks longer,
  softer), drips gathering and falling off the umbrella edge and awnings.
- Cast-iron grate: thick bars with rounded worn tops, rust bloom in
  recesses, wet specular on bar edges, darkness inside the slots.
- Buildings grounded: human-scale shopfronts, recessed windows with
  frames/sills, some lit warm, grime streaks under sills, contact shadow
  where wall meets pavement. Pedestrian: wet coat sheen, umbrella fabric
  with seams/ribs and water beading, feet planting with small splashes,
  reflection of legs/lamp in the wet pavement.

**Instant defects** — flat blue puddle discs; mirror ground with no damp
transition; rain as uniform white lines all same length/brightness; water
flowing uphill or disconnected blobs; bubbles sitting on top of water;
cone umbrella; capsule human; flat window stickers on a box building;
no reflection of the lamp that is supposedly lighting the scene; dry
shoes/coat in pouring rain; street floating above void at frame edge.

**Cheap-but-true levers** — wetness mask + roughness contrast does 80% of
the work before any particles; one hero reflection source (lamp) placed
to stretch in the gutter; rain as instanced streaks with depth fade;
rings as animated normal perturbation only inside puddle mask.

## 2. Mechanism macro (Infinite Desk class)

**Reference:** macro product video, steel bolt/hex nut/wrench filling the
frame on a workbench or clean studio stage, shallow DOF, nut mid-tighten.

**Cues that read as reality**
- True helical V-thread: crest and root flats, pitch consistent, nut
  advances along the pitch as it rotates (rotation and translation locked
  by thread geometry — the single most convincing physics cue).
- Chamfered hex edges, washer face, stamped grade markings, machining
  lines (fine concentric/lathe marks), slight burrs, edge wear bright on
  corners, darker oil/grime in thread roots and under the washer.
- Anisotropic brushed steel: highlights streak along the brushing
  direction; reflection cards/environment visible in the metal as long
  gradients; black-card dark edges separating steel from background.
- Wrench jaws contact the flats exactly — no gap, no interpenetration —
  with contact shadow in the jaw corners; handle shows forging texture,
  size marking, wear where hands grip.
- Macro camera: focus plane on the nut face, fore/aft DOF falloff,
  slight focus breathing on push-in; bench surface with scratches, dust,
  oil stains at macro scale.
- Motion: strain (micro flex, creak timing) → break-free jolt → smooth
  run-down → seat with a hard stop and tiny rebound; vibration decays,
  nothing moves at constant robotic speed.

**Instant defects** — thread as a coil/spring wrapped on a cylinder;
sharp unchamfered hex; chrome-mirror steel with nothing to reflect;
blue-grey plastic metal; wrench floating near the nut or clipping into
it; nut rotating without advancing; everything in focus at macro
distance; speckled noise from undersampling presented as texture;
character with googly eyes/vinyl skin next to realistic steel (local
Proof 02 autopsy: mechanism 7.5, character 5 — the weak element drags
the frame down).

**Cheap-but-true levers** — lathe-profile thread with crisp ridges beats
a soft helical sweep (Proof 03 lesson); 3–4 reflection cards + anisotropic
roughness sells steel before sample count does; tight framing (mechanism
~70% of frame width) hides environment cost.

## 3. Human (portrait / action)

**Reference:** real photo/video of a person mid-action outdoors — walking,
lifting, gripping a tool — face and hands visible, ordinary clothes,
daylight. Hardest class; expected to lag. That is information, not an
excuse to ship a capsule.

**Cues that read as reality**
- Anatomy and balance: ~7.5-head proportions (adult), weight over the
  supporting foot, joints bending only the way joints bend, volume
  preserved at elbows/knees (no candy-wrapper collapse, no capsule seams).
- Skin: subsurface warmth (ears/nostrils/fingertips glow when backlit),
  soft terminator between light and shadow, pores and fine hair at close
  range, specular broken into small glints (nose bridge, forehead), not
  one plastic sheen; colour variation across face/hands.
- Eyes: wet meniscus line on lower lid, catchlight matching the scene's
  actual light source, iris detail, lids meeting naturally; micro-motion
  — irregular blinks, saccades, breathing, weight shifts. Frozen eyes =
  synthetic, however good the skin.
- Hair as strands/locks with clumping, flyaways, translucency at edges —
  never a helmet shell. Cloth: weave, seams, thickness at hems, folds
  that follow gravity and body movement, creases at joints, slight
  translucency against light.
- Hands actually gripping: fingers wrap, knuckles flex and blanch,
  fingernails, contact shadow where skin meets object. Feet plant, roll
  heel-to-toe, no skating or floating; shoe sole compresses slightly.
- Asymmetry: face, expression, posture. Perfect symmetry reads as a
  render.

**Instant defects** — capsule/mannequin body; googly or oversized eyes;
bulbous nose, slab boots, headband-strap artifacts (Proof 02 list);
vinyl-smooth skin; helmet hair; merged/missing fingers; hands hovering
near objects instead of gripping; feet sliding; cloth as painted-on
colour with no folds; black silhouette body with no fabric detail.

**Cheap-but-true levers** — faceless/tiny-scale/hands-only framings
(Infinite Desk grammar) dodge the face problem honestly while the body
catches up; Daniel's own rigged N.A.M.E. figure used as-is beats a
procedural capsule; SSS + catchlight + blink/saccade micro-motion buys
more realism than pore detail.

## 4. Water pouring

**Reference:** slow-motion phone video, water poured from a jug into a
glass on a counter, stream mid-air, glass half full, splash and bubbles.

**Cues that read as reality**
- Stream narrows as it accelerates (continuity), held smooth by surface
  tension near the lip, then necks and breaks into droplets with correct
  ballistic spacing lower down; slight wobble from the jug's motion.
- Refraction bends the background through stream and glass; caustics
  dance on the counter; glass has real wall thickness, heavy base, rim
  highlight, and the waterline shows a meniscus.
- Impact: crown splash, droplets arcing under gravity, air bubbles
  entrained, rising and shrinking, surface swirling and settling with
  decaying oscillation; foam only where aeration justifies it.
- Secondary wetness: droplets beading and running down the outside of the
  glass, wet ring on the counter, jug lip drip after the pour stops.
- Absorption: deeper water darker/more saturated (Beer–Lambert), not a
  uniform blue solid. Water is mostly reflection + refraction; its
  "colour" comes from what it bends and absorbs.

**Instant defects** — blue translucent cylinder as "water"; stream of
constant diameter; droplets as perfect spheres in a neat line; no
refraction (background straight through glass); splash as white blobs;
bubbles sitting on the surface; glass with no thickness; surface
perfectly still while pouring into it.

**Cheap-but-true levers** — refraction + caustic fake (animated light
pattern) sells more than particle count; stream as tapered tube with
normal ripple + droplet breakup only at the bottom third; meniscus +
wet ring are two small cues with outsized effect.

## 5. Fire

**Reference:** night video of a campfire/candle cluster: flames over
logs/wick, embers, smoke into dark air, surroundings lit by firelight.

**Cues that read as reality**
- Flame structure: blue root at the fuel, bright yellow-white core,
  orange outer tongues that detach, rise, shrink and vanish; colour tied
  to temperature (white → yellow → orange → red as it cools).
- Buoyancy: hottest gas rises fastest; flames lean and lick with air
  movement, flicker is irregular (never a perfect sine loop), light
  output flickers in sync with flame shape — surroundings brighten and
  dim with the same rhythm, shadows dance.
- Embers: glowing cracks in charred, cracked fuel, pulsing brighter when
  air feeds them; sparks on ballistic paths, cooling from white to red
  as they rise and fall.
- Smoke: soft volumetric, self-shadowed, lit warm from below near the
  fire and cooling to grey, curling and diffusing with distance; heat
  shimmer distorting the background above the flame.
- Fuel truth: bark/wood grain, ash grey where burnt, wax pool and wick
  for candles; ground/logs receive orange falloff with distance.

**Instant defects** — orange cone/teardrop mesh with emissive gradient;
flame as flat billboard sprites with visible repetition; flicker loop
you can count; fire that doesn't light its surroundings; smoke as grey
spheres; sparks falling upward or at constant speed; logs unburnt and
clean inside a fire.

**Cheap-but-true levers** — emissive volume/noise shader + synced
flickering point light sells fire before simulation does; blackbody
colour ramp keyed to a temperature field; spark particles with gravity
+ cooling colour are nearly free and read instantly.

## 6. Cloth drape

**Reference:** flag/garment in wind or fabric draped over a chair/table
edge, daylight.

**Cues that read as reality**
- Multi-scale folds: large drape curves from gravity + small wrinkles at
  contact/pinch points; folds sharpen where cloth is supported and relax
  where it hangs; fold self-shadowing and AO in the valleys.
- Material identity: weave visible at close range, seams/hems with
  stitching, thickness at edges, slight translucency when backlit,
  sheen direction following the weave (satin vs cotton vs denim read
  differently).
- Behaviour: free edges flutter with travelling waves, pinned edges
  still; cloth stretches only slightly (no rubber sheet), slides with
  friction, settles with damped oscillation; never sinks through the
  surface it rests on — contact line is clean with contact shadow.
- Weight: heavy fabric hangs in deep slow folds, light fabric lifts and
  snaps; motion lags the body/wind by a beat (follow-through).

**Instant defects** — cloth as a stiff shell or rubber sheet; uniform
sinusoidal waves; interpenetration with table/body; painted-on clothing
with no folds; folds that don't move when the body does; edges with zero
thickness like paper (unless it is paper).

**Cheap-but-true levers** — verlet cloth with bending stiffness per
fabric type + self-collision off but body collision on; wrinkle normal
detail driven by fold curvature; hem/seam geometry only on hero edges.

## 7. City street

**Reference:** street-level photo/video in a real city: road markings,
cars, pavements, shopfronts with signs, street furniture, people, varied
facades, daylight or dusk.

**Cues that read as reality**
- Facade grammar: recessed windows with frames, sills, lintels; AC
  units, signs, awnings, pipes, grime streaks under sills and ACs;
  floor rhythm and window rhythm consistent per building, varied between
  buildings; ground floor different from upper floors (shopfronts,
  shutters, entrances with steps).
- Street-level density: kerbs with dropped crossings, drains, bins,
  lamps, bollards, parked cars with reflective paint/glass and correct
  proportions, worn road markings, patched asphalt, pavement slabs with
  joints and stains. Nothing a repeated identical box.
- Light: building shadows with soft edges and sky bounce into shadow
  side; windows reflecting sky/street (dark glass by day, lit warm at
  dusk); atmospheric haze softening distance; exposure compromise
  between bright sky and shaded street.
- Scale and life: people and cars for scale, varied silhouettes, motion
  with weight (cars pitch under braking, pedestrians plant feet);
  camera micro-movement if handheld.

**Instant defects** — identical extruded boxes with window stickers;
windows flush with wall and uniformly lit; no ground-floor treatment;
empty street with no furniture/markings; cars as rounded boxes with
painted windows; razor-sharp shadows everywhere or no shadows; repeating
texture tiles visible; horizon/sky a flat gradient with no haze.

**Cheap-but-true levers** — facade grammar from a small recipe (bay
width, floor height, window inset, AC/sign probability) generates
variety from kilobytes; instancing with per-instance colour/grime
variation; haze + shadow softness sells depth before geometry does.

## 8. Interior light

**Reference:** phone/real-estate photo of a lived-in room: window daylight
raking across a floor, sofa/table/lamp, art, plants; bright window,
readable shadows.

**Cues that read as reality**
- Window light: bright patch on floor with soft mullion shadows, falloff
  with distance from window, colour temperature contrast (cool daylight
  vs warm lamp), bounce tinting walls/ceiling with floor/sofa colour,
  corners and under-furniture darkening (AO) without going pure black.
- Exposure compromise: window near clipping while shadows stay readable —
  a real camera cannot hold both perfectly; HDR-flat even brightness is
  the CG tell.
- Materials separate: matte painted wall, woven sofa fabric with cushion
  creases and seams, wood floor with grain direction and plank gaps,
  glass/metal accents reflecting the window, plant leaves translucent
  against light.
- Lived-in imperfection: cables, books slightly askew, cushion
  compression, rug edge curl, dust in the light shaft, curtain folds
  with light through fabric.
- Contact: furniture feet grounded with contact shadows, objects on
  table casting small soft shadows in the window direction.

**Instant defects** — evenly lit room with no light direction; window as
white rectangle with no falloff or mullions; furniture floating or
shadowless; showroom-perfect arrangement with no lived detail; every
material same roughness; pure black corners; wood texture repeating
visibly across planks.

**Cheap-but-true levers** — one area light at the window + bounce cards
+ AO does most of it; exposure/tonemap choice (AgX/ACES) with window
clipping sells "photograph"; 5–8 lived-in props beat 50 clean ones.

---

## How to use this in scoring

1. Pick the class, render the clip, extract start/middle/end frames.
2. Blind side-by-side with a real reference frame of the class; scorer
   names every giveaway first — those become the defect list, mapped to
   the cue lists above.
3. Score the five truth categories /10 (anchors above), convert to the
   benchmark's 0–2 per category, record cost on the same row.
4. A defect that appears in an "instant defects" list caps its category
   at 5/10 until fixed, however pretty the frame is. Pretty is not real.
5. The defect list, ordered by how fast a viewer spots it, is the next
   build queue. Fix contact/light/material truth before adding detail.

*Written 2027-01-01, FORGE support lane A. Companion to
`REALITY-BENCHMARK.md` (protocol + harness); this file is the visual
reference standard the scores are judged against.*
