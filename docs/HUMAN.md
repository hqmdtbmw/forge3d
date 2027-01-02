# FORGE human system

`src/human.js` is the anatomical body-truth layer for FORGE humans: a
parametric 65-bone skeleton with real proportions and joint limits,
FK/IK, centre of mass and balance, muscle/fat/skin body layers, face /
hand / foot landmarks, procedural animation (gait, idle, reach, sit /
stand, strain/lift), clothing shells, and exporters. Zero dependencies,
CommonJS, deterministic (no RNG anywhere — the same recipe renders the
same human every time).

It exists because Daniel's bar is 100% realism: complete body, real
anatomy, real bone structure, animate anyhow perfectly. Whatever stock
or tool does not exist, we build it. This module is the part that makes
every later layer (skinning, sculpting, cloth, hair) land on a body
that is already correct, instead of decorating a mannequin with wrong
proportions and impossible joints.

**Honest scope:** this module is not a skin. It produces the skeleton,
the volume the skin wraps, the materials the skin uses, and the motion.
The visible surface still needs skinning deformation + sculpted detail
(see "Next missing pieces"). The Bob capsule preview it emits is
labelled DEBUG ONLY for exactly that reason — shipping capsules as a
human is the v0.1 toy failure.

## Coordinates and units

Matches `scenes-bob/human.pipe` / Bob: **+x = subject's left, +y =
behind the subject, +z = up; the subject faces −y.** Forward travel
decreases y. Units are metres; angles are degrees. Joint angles are
semantic: `[flexion, abduction, rotation]`, flexion positive =
forward/up for limbs and forward bend for the spine, abduction
positive = away from the midline (mirrored per side internally),
rotation positive = external rotation / axial twist. Knee flexion is
backward, ankle "flexion" is dorsiflexion, elbow rotation is
pronation/supination — all per anatomical convention.

## Anatomy data: sources and values

### Segment lengths and masses — de Leva (1996)

Segment lengths, mass fractions, and segment COM positions are the
de Leva (1996) adjustments of the Zatsiorsky–Seluyanov segment
parameters (the standard biomechanics reference set, measured on
living subjects), expressed as fractions of stature H so any height
scales correctly. Male reference, female adjustments applied for
`sex: 'female'`:

| Segment | Length / H | Mass fraction | COM from proximal |
|---|---|---|---|
| Head | 0.130 | 0.0694 | 0.500 |
| Trunk | 0.300 | 0.4346 | 0.448 |
| Upper arm | 0.188 | 0.0271 | 0.436 |
| Forearm | 0.146 | 0.0162 | 0.430 |
| Hand | 0.108 | 0.0061 | 0.506 |
| Thigh | 0.245 | 0.1416 | 0.433 |
| Shin | 0.246 | 0.0433 | 0.433 |
| Foot | 0.152 | 0.0137 | 0.429 |

Mass fractions sum to exactly 1.000 (tested). Trunk mass is split
pelvis/spine/chest/upperChest/neck = 0.22/0.24/0.26/0.20/0.08 for COM
computation along the spine chain.

### Proportions — realistic canon, not fashion canon

7.5 head-units (head height 0.133 H). The 8-head canon is a fashion
drawing convention; real adults measure 7–7.5. Key heights (fraction
of stature): eyes 0.931, chin 0.870, shoulder joint 0.818, hip joint
0.530, knee 0.285, ankle 0.039. Breadths: biacromial (joint-centre)
0.220 H male / 0.205 female, hip joint-centre 0.108 / 0.116,
bitrochanteric 0.191 / 0.198. Interpupillary distance 0.036 H
(63 mm at 1.75 m, population mean).

Measured on the built 1.75 m reference human (test-verified):
crown 1.750 m, shoulder breadth 0.385 m, leg (thigh+shin) 0.859 m,
arm (upper+fore+hand) 0.774 m, fingertips at 0.665 m (mid-thigh),
COM at 0.988 m = 56.4% of stature (literature: ~55–57% male).

### Joint limits — goniometric norms

Ranges follow AAOS / Norkin & White healthy-adult goniometry. Examples:
shoulder flexion −60…180, abduction −30…180, rotation ±90; elbow
flexion 0…150 (no hyperextension); hip flexion −30…125, abduction
−25…45; knee flexion 0…140; ankle dorsiflexion 20 / plantarflexion
45; neck rotation ±70 plus head ±45; finger base flexion −20…90, mid
0…105, tip 0…80; thumb opposition via base abduction/rotation.
`clampPose()` clamps every joint and **reports** each violation
(bone, axis, value, limit) — violations are never silently hidden,
because a pose that needs an impossible joint is a bug upstream.

### Face, hands, feet

Face: classical measured proportions — thirds (hairline–brow /
brow–nose-base / nose-base–chin ≈ equal), eye width = ⅕ face width,
intercanthal distance = one eye width, nose width = intercanthal,
mouth width = 1.5 × nose width, iris Ø 12 mm, eyeball radius 12 mm.
`faceLandmarks()` returns head-local metre coordinates for 24
landmarks (brows, eyes, nose bridge/tip/base/nostrils, mouth corners,
lips, chin, jaw angles, cheeks, ears, temples) — the sculpt lane
places features on these, not by eye.

Hands: palm = 0.51 of hand length; finger segment ratios per finger
(middle longest: 0.22/0.15/0.12 of hand length; thumb metacarpal +
proximal + distal 0.30/0.22/0.18). Grip poses (`open`, `relaxed`,
`fist`, `powerGrip`, `pinch`, `hook`, `point`) are joint-angle sets
with thumb opposition; `applyGrip(pose, side, 0..1)` blends
relaxed→power grip for grasp animation.

Feet: length 0.152 H, heel-to-ankle 0.23 of foot length, medial arch
apex ~28 mm, toe chain ratios hallux→5th = 0.26/0.22/0.20/0.17/0.14
of foot length with proximal/middle/distal subsegment shares (hallux
has two phalanges, lesser toes three), standing load share
heel/midfoot/forefoot/toes = 0.30/0.18/0.38/0.14.

### Body volume — muscle / fat / skin

Each segment carries ellipsoid/capsule radii (proximal / belly /
distal) at the skin surface, scaled by height, body-fat fraction, and
muscularity (0–1). Fat deposits preferentially where it really does —
trunk, pelvis, thigh, upper arm strongly; head, hands, feet barely
(tested: 7%→35% body fat widens the pelvis >12% and the head <5%).
Muscle belly position is anatomy: biceps and quadriceps proximal,
gastrocnemius at ~⅓ down the shin, forearm flexors proximal. Each
volume also reports `muscleShare` / `fatShare` so the deformation
lane can apply the right secondary motion (muscle firms and shortens
on contraction; fat lags and jiggles).

Skin PBR (`skinSpec()`): subsurface scattering with red-heavy radius
(ears scatter most — backlit glow; soles least), pore-scale bump,
roughness zones (oily T-zone 0.34 glossier than cheek 0.50, lips 0.36
with clearcoat, palms 0.68, soles 0.74), IOR 1.4 / F0 0.028. Emits
Bob `mat("skin", …)` strings in the exact syntax `human.pipe` already
uses, per zone.

Hair (`hairSpec()`): scalp density ~120k strands at reference,
styles `short-coily` (default), `buzz`, `afro`, `waves`,
`long-straight`, `bald`, with length/density/thickness/curl/clump/
lift mapping onto Bob `fur()` now and a strand groom later; hairline
is a density falloff, never a hard cap edge.

Clothing (`clothingSpec()`): offset shells over the body volumes per
garment zone (tee 8 mm air gap, jeans 14 mm, jacket 22 mm, sneakers
12 mm) with cloth parameters for the physics lane — density, bending
stiffness, stretch stiffness, friction, damping — and Bob fabric
`mat()` strings with weave bump, sheen, wear, dirt.

## Architecture

```
createHuman({height, sex, massKg, bodyFat, muscularity})
  └─ bones[65]  pelvis→spine→chest→upperChest→neck→head (+jaw, eyes)
                per side: clavicle, scapula, upperArm, forearm, hand,
                15 finger bones, thigh, shin, foot, 5 toe bones
pose = { root:{position, rotation}, joints:{name:[flex,abd,rot]},
         ik:{name:[x,y,z]}, meta }
clampPose(human, pose)        -> {pose, violations[]}
forwardKinematics(human, pose)-> {positions, orientations, ends}
solveTwoBoneIK(root, target, lenA, lenB, pole)
                              -> {mid, end, endError, reachable, bendAngle}
limbIK(human, pose, 'arm.R'|'leg.L'|…, target, pole)
centreOfMass / balanceCheck / solveGroundContact / footSole
bodyVolumes / skinSpec / hairSpec / faceLandmarks / handSpec /
  applyGrip / footSpec / clothingSpec
gait / idle / reach / sitStand / strainLift   -> baked frames
sampleKeyframes / bakeClip    keyframe tracks with easing
exportPose(human, pose)       JSON: 65 bones, world position/end,
                              quaternion (xyzw), joint angles, length,
                              mass fraction, volume radii, COM
bobSkeletonPreview(human, pose)  DEBUG-ONLY Bob pipe, capsule per bone
proportionReport(human)       measured values for verification
```

IK targets in a pose override that joint's FK position; children
follow from the overridden point. Two-bone IK is analytic (law of
cosines): reachable targets land with end error 0 (tested < 1 cm,
in practice ~1e-16); unreachable targets report the shortfall in
metres instead of faking a reach. Default poles: knees forward,
elbows back/down — the anatomical bend directions.

Balance: `balanceCheck()` projects the COM onto the ground plane and
tests it against the convex hull of the foot sole rectangles,
returning signed margin in metres (standing reference: inside, margin
7.0 cm). `solveGroundContact()` lifts a pose so the lowest sole point
sits exactly on the ground plane.

## Animation

- **Gait** (`gait(human, {mode:'walk'|'run', speed, cadence, …})`):
  feet are planted in **world space**. During stance the sole origin
  is fixed — zero slide by construction (tested < 5 mm; measured
  0.00 mm) — with heel-strike and toe-off roll about the contact
  point. Swing travels plant-to-plant with clearance (55 mm walk,
  160 mm run) and dorsiflexion before strike. Pelvis advances at
  constant speed with hip sway toward the stance leg, COM bob (low at
  double support, high over the stance leg; measured excursion
  42 mm walk / 78 mm run), pelvis/chest counter-rotation, gaze
  stabilisation, arm counter-swing with elbow bend, superimposed
  breathing. Defaults: walk 1.35 m/s, 120 steps/min, step 0.675 m,
  duty factor 0.62 (double support, no flight); run 3.5 m/s,
  170 steps/min, step 1.235 m, duty 0.35 (flight phase present).
  Leg IK error across all baked frames: 0.0 mm.
- **Idle**: breathing (chest expansion, shoulder rise on inhale,
  ~13 breaths/min), postural sway keeping COM inside the support
  polygon (tested every frame), micro head movement. Deterministic
  layered sines — no RNG, reproducible renders.
- **Reach/grasp**: arm IK along an arced hand path (not a straight
  line), trunk assist and clavicle protraction scaled by reach
  distance, fingers close on arrival. Hand lands < 1 cm (measured 0).
- **Sit/stand**: feet planted by IK (ankle drift < 5 mm tested),
  pelvis travels back/down to seat height, trunk leans forward
  mid-transition to keep COM over the feet.
- **Strain/lift acting beats**: approach → crouch-grip → brace
  (breath) → drive → lockout, with effort scaled by load, 9 Hz tremor
  under high effort, jaw clench, and facial strain parameters
  (brow lower, eye squint, lip press, nostril flare, breath hold)
  emitted per frame for the face lane.
- **Keyframe tracks**: per-bone angle tracks and scalar channels
  (`effort`, `root.position`, …) with easing (linear, easeIn/Out,
  smoothstep, smootherstep, easeOutBack, sine), sampled or baked.

## How the flagship human render uses this

`scenes-bob/human.pipe` (flagship lane, not edited here) currently
hand-places joints for one mid-stride pose. The intended wiring:

1. Build the human: `createHuman({height, sex, bodyFat, muscularity})`
   from the recipe; verify with `proportionReport()` before rendering.
2. Pose/animate from this module: `gait()` frame (or idle/reach/lift)
   gives joint world positions + foot plant/contact state, so feet
   plant with contact shadow and never skate — truth cue #5 of the
   `human-portrait-action` reality test.
3. Skin surface wraps `bodyVolumes()` radii along each bone (capsule
   radii proximal/belly/distal, bulge position), with `skinSpec()`
   Bob mats per zone, `hairSpec()` fur, `faceLandmarks()` feature
   placement, `handSpec()`/`applyGrip()` finger wrap for gripping,
   `clothingSpec()` shells + cloth params for garments.
4. `exportPose()` JSON is the interchange format for any other lane
   (skinning, GLB export, studio preview); `bobSkeletonPreview()` is
   for debugging pose/volume only and must never ship as the human.

Until skinning exists, the flagship pipe's sculpted lofts/tubes should
be driven from these joint positions and radii rather than hand-typed
coordinates, so pose, proportions, and contact stay true when the
recipe changes height, build, or action.

## Reality-test gate (8+)

The human lane is judged by the `human-portrait-action` reality test
(`src/reality.js`): geometry / material / light / physics / camera,
0–2 each, **gate ≥ 8/10 total with no category below 1.5**, scored
against a real photo/video frame of a person mid-action, defects
named per category (a sub-2 score without named defects is rejected
by the harness). This module's contribution to that gate, and how it
is proven:

- **Geometry**: proportions in anatomical ranges, 65-bone structure,
  joint limits enforced — `tests/human.test.js`, 907 checks.
- **Physics**: planted feet (0.00 mm stance slide), feet never below
  ground, COM inside support polygon standing/idle, balance margin
  reported, ground-contact solve exact.
- **Material**: skin SSS zones, pore bump, hair fur spec, cloth
  shells with wear/dirt — emitted as Bob mats, judged in render.
- **Motion** (part of the test's motion beats): gait/idle/reach/
  sit/lift baked frames with breathing, sway, counter-rotation,
  tremor — no frozen mannequin, no skating.

Passing this module's tests does **not** claim 8/10. The render gate
is scored on inspected frames at 1080p against the reference, honest
scores only. What this module guarantees is that failures will be
surface/render failures, not anatomy failures.

## Next missing pieces to build

In dependency order — each is a build, not a wish:

1. **Skinning deformation**: smooth skin mesh over the 65 bones
   (linear-blend + dual-quaternion correction at shoulders/elbows/
   hips to stop candy-wrapper collapse), volume preservation,
   muscle-bulge on contraction using `muscleShare`, fat lag/jiggle
   using `fatShare`. This is the single biggest realism jump.
2. **Sculpted surface detail**: head/face sculpt on `faceLandmarks()`
   (eye sockets, brow, nose, lips, ears — `human.pipe` proves the
   Bob sculpt route), hands with knuckle creases and nails, feet with
   arch and toe separation, skin pore/wrinkle normal detail beyond
   procedural bump.
3. **Facial blendshapes / FACS**: brow, lids, gaze (eye bones exist),
   jaw (exists), lips, cheeks; driven by the strain/idle/reach
   facial parameters already emitted, plus speech visemes later.
4. **Hair strands**: groomed strand system (guide strands + clumping,
   hairline falloff, dynamics) replacing fur-shell approximation;
   brows/lashes as strands.
5. **Cloth simulation**: XPBD cloth over `clothingSpec()` shells with
   body collision against `bodyVolumes()`, seams, thickness, fold
   formation at elbows/knees/waist.
6. **Contact and interaction**: hand–object contact (grip wrap +
   contact shadow), foot–ground pressure/roll deformation, self-
   collision (arms vs trunk, thighs), carried-load COM shift.
7. **Soft-tissue dynamics**: breathing chest deformation as geometry
   (expansion already parameterised), heartbeat/pulse micro-motion,
   sweat/wetness skin state.
8. **Identity variation**: age (child proportions are not scaled
   adults — head units, segment ratios change), ancestry-linked
   feature variation in face/hair/skin parameters, individual
   asymmetry. Parameterised honestly, never caricature.

## Tests

```
node tests/human.test.js
# human system: 907 checks passed
# 1.75m adult: crown 1.750m, shoulder 0.385m, leg 0.859m, arm 0.774m,
# COM z 0.988m (56.4% stature)
# ALL HUMAN TESTS PASS
```

Gates proven: 65 bones complete and parent-ordered; proportions in
anatomical ranges at 1.75 m and height-invariant fractions at
1.60/1.90 m; joint limits clamp with reported violations; IK end
error < 1 cm (arm and leg, plus unreachable-target honesty); gait
feet never below ground, stance slide < 5 mm (measured 0.00 mm),
walk double-support / run flight, pelvis speed exact, COM bob and
arm swing present; COM inside support polygon standing and through
idle; ground solve exact; body-fat/muscularity volume behaviour;
skin/hair/face/hand/foot/clothing specs; reach lands and grasps;
sit/stand feet planted; strain beats and load-scaled effort;
keyframe sampling; pose export complete at 65 bones with normalised
quaternions; Bob preview labelled debug-only with a capsule per bone.
