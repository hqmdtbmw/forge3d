# Reference → FORGE scene recipe

How to turn a reference image (photo, render, screenshot, frame) into a scene
JSON that actually matches it. Read `SKILL.md` first; this file is the
measurement and iteration protocol. Rule zero: **the reference is the brief,
not inspiration.** Match it; improve only where told. Never build from memory
of the reference — keep it open, measure, write numbers down.

## 1. First pass: read the image (5 minutes, no building)

Write these down before touching JSON:

1. **Subject + action.** One sentence: what is it, what is it doing, what is
   the single focal point? If two things compete, the bigger/brighter is hero.
2. **Shot type.** Mechanism close-up / product hero / character / environment /
   macro detail. This picks camera fov and frameFill targets (SKILL §7).
3. **Style.** Photoreal, stylised-clean, flat, voxel, clay? Style decides
   bevel size, saturation, roughness floor. Photoreal: rough ≥ table values,
   desaturated. Stylised: bigger bevels (4–6%), cleaner colour, fewer parts.
4. **What is cropped.** Parts exiting frame = scale cue. Note which edges crop
   what; reproduce the crop deliberately or not at all.
5. **Background.** Studio sweep / environment / flat colour / gradient.
   Sample its colour at 3 points (top, mid, bottom) — gradients are common
   and a flat wrong background is the fastest mismatch tell.

## 2. Measure proportions

Never eyeball sizes. Pick a **unit** visible in the image and measure
everything in it:

- Character present → **head height** (chin to crown). Realistic adult
  7.5 heads, hero stylised 5.5–6.5, chibi 2.5–3.5. Measure: total height,
  shoulder width (≈2 heads hero), hip height (≈3.8 heads from crown),
  arm reach, leg length (≈48% height). Record as `part = X heads`.
- Mechanism/product → **hero part diameter or width = 1.0 unit**. Nut across
  flats, wheel diameter, screen width. Every other part as a ratio:
  `shaft Ø 0.55, thread pitch 0.14, washer Ø 1.25, height 2.4`.
- Environment → **door 2.1 m, storey 3 m, car length 4.5 m, chair seat
  0.45 m** as anchors.

Grid method: overlay mentally a 10×10 grid on the frame. Record hero bounding
box in grid units (`x 2–8, y 1–9` → frameFill 0.8 height, centred-left).
Record each major part's box the same way. These become position/size ratios
directly; absolute metres come last (set hero real size, scale all).

Perspective correction: parts nearer camera measure bigger. If depth differs
a lot (hand toward lens, long machine receding), ratios from the image are
screen ratios, not world ratios. Correct by estimating depth order (§5) and
shrinking far parts' correction: world size ≈ screen size × (depth/heroDepth).
When unsure, build screen-true and adjust in iteration — silhouette match
beats physical truth for a single shot; physical truth wins if camera moves.

## 3. Identify primitives under the surface

Decompose every visible form into FORGE node types. Ask of each part:
*could a lathe/box/cylinder/tube make this silhouette?*

| seen in reference | node | notes |
|---|---|---|
| turned profile (bottle, faucet, knob, lamp) | `lathe` | trace profile as [r,y] pairs, 6–14 points, from axis outward |
| nut, bolt head, crystal, pencil | `hexPrism` | across-flats = size.x; add `hole` if bore visible |
| screw/bolt shaft with thread | `threadedBolt` | count thread ridges over visible length → pitch = length/ridges |
| cable, pipe run, drip, tail, handle | `tube` | 4–8 points along centreline; radius = half thickness |
| limb, finger, sausage form | `capsule` | taper via two capsules if needed |
| shell, casing, phone, crate | `box` + big bevel | bevel 4–8% reads as moulded product |
| dome, joint, eye, droplet | `sphere` (scaled) | squash axis = ellipsoid |
| ring, tyre, coil, ear | `torus` | tube radius from ring thickness |
| ground, hills | `terrain` / `plane` | plane + backdrop for studio; terrain only if relief visible |
| buildings backdrop | `cityBlock` | match density/height, not individual buildings |
| flame, spray, smoke, sparks | `particles` | recipes SKILL §9 |
| humanoid | `character` | pose from §8; outfit colours sampled §4 |

Part list format (write it, then translate 1:1 to nodes):

```
nut        hexPrism  1.00u wide, 0.68u tall, hole 0.58u   steelDark   centre, y=1.7u
bolt       threaded  Ø0.55u, len 2.4u, pitch 0.14u          steel       vertical, behind nut
washer     cylinder  Ø1.25u, 0.08u thick                    steel       under nut
ground     plane     —                                      #23272e     y=0
```

Count fasteners, teeth, ridges, windows, spokes. Counts are identity:
a 5-spoke wheel rebuilt with 6 spokes is wrong even if prettier. If a count
is hidden, use the standard for the object (hex = 6, gear teeth from module).

Hidden structure: build only what the camera sees + 20% margin for camera
move/animation. Back sides get plausible simple forms, not detail.

## 4. Materials from the image

Sample colour from a **mid-tone area** of each part — not highlight (white),
not shadow (black), not reflection. Then correct: sampled colour is
material × light. Warm light makes everything yellower; if light is warm
(§5), shift material colour slightly cooler than sample, and vice versa.

Classify each part by highlight behaviour:

- Sharp white highlight + coloured reflections → metal (metalness 0.9+,
  roughness from highlight size: pinpoint 0.1, soft blob 0.35, diffuse 0.6).
- Broad soft highlight, colour stays → glossy plastic/paint (rough 0.25–0.45).
- No highlight, colour even → matte/cloth/rubber (rough 0.85–0.95).
- See-through with bright rim → glass (opacity 0.15–0.25).
- Glowing → emissive + point light at same spot.

Then take exact numbers from SKILL §5 table and tint colour to sample.
Adjacent parts: check value separation in the reference (squint / desaturate
mentally). If two parts read as one in your render but two in reference, your
value gap is too small — widen to Δlightness ≥8%.

Texture detail (grain, scratches, labels, wear): note location and scale.
Reproduce with geometry where it catches light (tube drips, inset panels,
dark gap lines), material params where flat. Text/labels: only if legible in
reference at delivery size; otherwise a tonal patch of same value/size.

## 5. Light: direction, temperature, ratio

Read shadows and highlights, in this order:

1. **Key direction.** Cast shadows point away from key. Shadow of a vertical
   edge on ground: direction = azimuth, length vs object height = elevation
   (shadow ≈ height → 45°; shadow 2× height → ~27°; shadow 0.5× → ~63°).
   Highlight position on spheres/cylinders confirms: highlight sits between
   camera and light.
2. **Key temperature.** Warm highlights + cool shadows = warm key, sky fill
   (sunset/tungsten). Neutral highlights + blue shadows = daylight. Everything
   one temperature = studio. Map to colours: warm key `#fff1dd`, neutral
   `#ffffff`, cool fill `#d8e4ff`, sunset key `#ffb46b`.
3. **Ratio.** Shadow side vs lit side brightness: shadow ≈ 1/2 lit → soft
   overcast, fill high (key:fill 2:1); 1/4 → studio 4:1; 1/8 or black →
   dramatic, fill 0.3, ambient 0.05. Estimate, then verify by histogram (§7).
4. **Rim.** Bright edge on subject's dark side = rim/back light. Note which
   side; place rim opposite key azimuth, behind subject.
5. **Environment.** Reflections in metal/glass show the room: bright band =
   window/softbox (studio preset), blue top = sky (overcast/sunset).
   Pick preset by reflection colour, intensity by reflection strength.
6. **Practicals.** Every visible lamp/screen/flame gets emissive + point
   light. Glow halos in reference = bloom; fake with larger faint emissive
   shell if engine has no bloom.

One shadow-casting key by default. Multiple hard shadow directions in
reference = multiple keys (rare; stage/product shots) — match count, keep
one dominant.

## 6. Camera: angle and focal estimate

- **Azimuth:** how many faces visible? One face = front/profile (0°/90°).
  Two faces, front wider = three-quarter 25–40°. Top visible = elevation
  above subject; underside visible = below. Horizon line position in frame
  = camera height vs subject: horizon at subject centre = eye-level with it.
- **Elevation:** ground plane foreshortening: circles on ground (washer,
  wheel base) become ellipses; ellipse minor/major ≈ sin(elevation).
  Ratio 0.5 → ~30° down; 0.25 → ~15°; near-circle → top-down.
- **Focal length:** parallel lines converging hard + near parts oversized vs
  far parts = wide (fov 60–85). Lines near-parallel, depth compressed,
  background large = long (fov 20–35). Product/mechanism hero default
  fov 38–45. Faces: nose/ears proportion distortion = wide+close; flat
  flattering = 85 mm (fov 24). When in doubt fov 40, move camera to frame.
- **Distance:** set from frameFill: hero height H, fill f, fov θ →
  distance ≈ (H/2) / (f × tan(θ/2)). Place camera, target hero centre
  (or upper-third point), then nudge ±10% in iteration.
- **Aspect:** match reference aspect for comparison renders even if delivery
  differs; reframe after match is proven.

## 7. Lock vs guess

| lock (measure, never drift) | guess (plausible default, note it) |
|---|---|
| silhouette ratios, part counts | hidden/back-side forms |
| hero position + frameFill + crop | exact metres (ratios first) |
| material class per part (metal/matte/glass) | micro-texture, scratches |
| key direction + ratio class | fill exact intensity (±30% ok) |
| camera azimuth/elevation/fov class | env preset variant |
| accent colour + where it sits | background detail density |
| pose key angles (character) | fingers, cloth folds |

Guesses get table defaults from SKILL.md, never invented numbers. List
guesses in scene `name`/notes so a human can override the right ones.

## 8. Character pose from reference

Measure joint angles from silhouette: hips, spine lean, head tilt, upper/
forearm, thigh/shin, each ±10° is enough. Weight leg = straight, under hips;
free leg = bent, toe/ball contact. Head leads: gaze direction = head yaw.
Hands: open/fist/grip + what they touch — contact points are locks (hand ON
wrench handle, foot ON nut), exact finger curl is a guess. Build pose as
`character` params + `pose.*` tracks if animating; animate INTO the reference
pose as the key pose, anticipation before it (SKILL §8 numbers).

## 9. Iteration protocol (render vs reference)

Render same aspect, same size class. Compare in this order — fix upstream
before downstream; never polish materials on a wrong silhouette:

1. **Silhouette overlap.** Hero bounding box within ±3% of frame dims;
   outline landmarks (top, widest points, crop edges) within ±2%. Overlay
   mentally via grid boxes from §2. Fix: proportions, then camera.
   Target overlap (IoU of hero masks) ≥0.90 hero shot, ≥0.80 environment.
2. **Value structure.** Squint/desaturate both: same light/dark pattern?
   Mean luminance within ±0.07; shadow-side/lit-side ratio class matches;
   background value within ±0.05. Fix: light ratio, background, material value.
3. **Colour.** Sample 3–5 corresponding mid-tone points; each within
   ΔE ≈ 6 (roughly: same hue family, lightness ±5%). Accent colour exact
   hue. Fix: material tint first, light temperature second.
4. **Detail.** Counts correct, seams/gaps present, bevels catching light,
   contact shadows grounding every part. Fix: add/remove secondary parts.
5. **Finish.** Highlight sharpness (roughness), reflection content (env),
   edge crop, headroom. Fix: roughness ±0.05 steps, camera nudge ±5%.

One variable class per iteration. Re-render, re-measure, log what changed.
Stop conditions: thresholds met, OR 6 iterations with <2% improvement —
then report honestly: what matches (numbers), what does not, best guess why
(hidden geometry, unknown material, perspective ambiguity). A checked 85%
match reported honestly beats a claimed 100%.

Animation from a still: reference pose = key pose at t≈60% of action
(anticipation 80–150 ms before, follow-through + settle after, hold
300–600 ms). From video reference: extract key poses at direction changes,
measure timing in frames, spacing between poses = velocity map; rebuild
keys at those times with SKILL §8 easing; verify at 50% speed.
(MOTION-TRAINING.md §4–§5: block poses first, spacing before duration,
cuts on action, eye-trace across cuts.)

## 10. Failure patterns

- **Pretty but wrong:** improved proportions/colours away from reference.
  Re-lock to measurements; taste applies only to guesses.
- **Detail-first:** threads/labels perfect, silhouette off. Return to step 1.
- **Light from nowhere:** highlights with no matching shadow direction.
  One key, shadows prove it.
- **Grey soup:** all materials mid-value. Reference has value separation;
  find the darkest and lightest part, anchor them, spread the rest.
- **Floating hero:** no contact shadow. Ground it or show what holds it.
- **Camera drift:** fixing framing by moving parts. Lock parts, move camera.
