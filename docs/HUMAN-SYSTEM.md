# FORGE Human System — 100% realism real humans, built not borrowed

Daniel's spec (1 Jan 2027): real humans, complete body, real anatomy, real
bone structure, animate anyhow perfectly. Whatever stock doesn't exist,
we build it. Nothing stops us.

This document is the architecture, the stock audit (what exists, what its
licence actually allows), what we must build ourselves, and the build
order gated by reality tests (`REALITY-REFERENCE.md` §3 Human, rubric
8+/10 average, no category below 6, instant defect caps category at 5).

---

## 1. The core decision

A real human is not a mesh. It is a stack of coupled systems, and
realism fails at whichever layer is fake:

```
ACTING      intent, beats, gaze, breath, micro-motion, emotion (FACS)
MOTION      locomotion, IK, balance, weight, contacts, physics coupling
DEFORMATION muscle/fat/skin volume, correctives, wrinkle/strain maps
SURFACE     skin SSS, hair strands, eyes/teeth wetness, cloth over body
ANATOMY     skeleton (206 bones), joints+limits, muscle bellies, fat pads
IDENTITY    parametric body+face shape space (age/sex/build/ancestry/…)
```

FORGE builds this stack as data + solvers in the recipe, so a small
model selects parameters (`human{age:34, build:athletic, …}` +
`act{beat:lift, emotion:strain}`) and the engine enforces anatomy,
physics and material truth. The model never freehands a vertex, a joint
angle beyond anatomical limits, or a skin shader.

Two fidelity tiers share one contract (per RENDERING-RESEARCH.md):
preview (WebGPU, hair cards, screen-space SSS) and final (Bob path
trace, strand hair, true SSS). Same human, same motion, honest tier
difference.

## 2. Stock audit — what exists, what we may actually use

Licence is architecture. A component we cannot ship inside a commercial
benchmark engine is not stock, it is a trap.

| Source | What it gives | Licence | Verdict |
|---|---|---|---|
| **MPFB2 / MakeHuman assets** | Parametric base mesh, macro/detail targets (age, weight, muscle, height, proportions), rigs, poses, expressions, eyes/teeth/tongue, hair, skin, clothes | Assets **CC0 1.0**; add-on code GPLv3 (build-time tool only, never vendored) | **ADOPT as body donor.** Cleanest licence in the field. Output has no claim on it. Use MPFB2, NOT MakeHuman standalone (its CC0 grant carves out automated/mass export — exactly our architecture; MPFB2 removed that carve-out) |
| **ICT-FaceKit (Face Model Light)** | Morphable face: 9,409-vert face topology, identity PCA shape vectors from light-stage scans, ~53 ARKit-style expression shapes, eyeballs, lacrimal fluid, lashes, teeth/gums/tongue | **MIT** (USC ICT) | **ADOPT as face donor.** Identity + expression basis we can ship. Full ICT model is separate licence — Light only |
| **BodyParts3D** | Named anatomical structures: bones, muscles, organs, vessels, skin (male base; female fitted) | **CC BY 4.0** (relicensed 2025; older files CC BY-SA 2.1 JP — use 4.0 release, attribute) | **ADOPT as anatomy truth.** Skeleton/muscle geometry + names/FMA ids for our anatomical layer |
| **Z-Anatomy / Écorché** | Refined atlas: 198 bones, 362+ muscle meshes, face/jaw muscles, attachments | **CC BY-SA 4.0** (share-alike) | **REFERENCE + optional SA pack.** Study attachments/landmarks; ship only in a clearly separated share-alike asset pack, never merged into core data |
| **SMPL / SMPL-X / MANO / STAR** | Learned parametric body+hands+face (10,475 verts, 54 joints), pose correctives | **Non-commercial research only**; commercial via Meshcapade/Max-Planck licence, no redistribution | **REJECT as stock.** Study the maths (shape+pose blendshapes), build our own equivalent on CC0 topology. Optional paid licence later only if it buys measurable realism |
| **AMASS / HumanML3D / LAFAN1** | Mocap corpora in SMPL parameters | Non-commercial; training for commercial use prohibited | **REJECT as training/shipping data.** Our motion comes from procedural biomechanics + our own capture, not borrowed corpora |
| **Mixamo** | Auto-rigger + animation library, characters | Royalty-free in finished commercial projects; **no raw-file redistribution, no ML training** | **REFERENCE + per-project use only.** Cannot ship its rigs/clips inside FORGE. Daniel's figure.glb is Mixamo-rigged (see §3) — usable in his projects, not redistributable as engine stock |
| **MetaHuman / Character Creator** | Photoreal humans, digital-human shaders | Proprietary, engine/store locked | **BENCHMARK BAR only.** This is the quality target, never a dependency |
| **FACS (Ekman & Friesen)** | ~44 Action Units mapped to facial muscles | Scientific taxonomy (facts; manual itself copyrighted) | **ADOPT vocabulary.** AU↔muscle map is our acting language |
| **ARKit 52 blendshapes** | De-facto interchange names for face capture | Apple spec (names/facts) | **ADOPT names.** Our shapes are ours (from ICT MIT basis); names make capture/retarget interoperable |

Net: the clean stock gives us a parametric body (CC0), a morphable face
(MIT), and anatomical truth (CC BY). Everything that makes it *alive* —
muscle deformation, skin/hair/eye realism, acting, procedural motion,
cloth coupling, checks — does not exist as shippable stock. We build it.
That is the breakthrough surface.

## 3. Local asset audit — Daniel's figure.glb

`~/workspace/mdtbmw-site/hqmdtbmw-main/public/assets/name-gallery/figure.glb`
(3.28 MB), inspected directly:

- 1 mesh, **16,340 verts**, 1 material (`Ch03_Body`), 4 images, **0 morph targets**
- **65-joint Mixamo rig** (`mixamorig:` hips→spine×3→neck→head, full
  finger chains ×10, legs with toe), animations `SambaDance` + `TPose`
- `figure-clips.json`: idle/walk/agree mocap-style clips on the same rig
- Outfit texture in `figure-outfit.png` (white top, yellow trousers,
  glasses-headphones identity)

Verdict: a real rigged identity asset — use **as-is** for Daniel's
channels (never recolor/deform identity, per standing rule). It is not
the FORGE human: no face shapes, no anatomy layers, single material, no
hair/eye system, Mixamo licence bars redistribution as stock. Its role:
identity reference + retargeting test target (FORGE motion must drive it
cleanly), and proof that rigged-as-is beats procedural capsule every time.

## 4. Architecture, layer by layer

### 4.1 Identity — parametric shape space (build on CC0/MIT donors)
- Body: MPFB macro targets (age, sex, weight, muscle, height,
  proportions) + detail targets, re-expressed as FORGE recipe parameters
  with anatomical ranges. Topology stays deformation-friendly (loops at
  eyes/mouth/shoulders/elbows/hips/knees/fingers).
- Face: ICT identity PCA basis (sampled/coefficient-driven) fused to the
  body topology at the neck seam; landmark set for fitting to reference
  photos (reference-to-human: fit identity coefficients + proportions,
  report uncertainty per region, per ARCHITECTURE.md).
- Asymmetry is mandatory: seeded left/right variation (brow height,
  eyelid fold, lip volume, fat distribution). Perfect symmetry = render.
- Diversity is parameter truth, not texture paint: ancestry variation
  lives in bone structure/proportions + skin optics parameters, authored
  respectfully from anatomical data, never caricature sliders.

### 4.2 Anatomy — the truth layer (build; BodyParts3D as reference)
- **Skeleton:** 206-bone model (BodyParts3D CC BY geometry, simplified
  tiers) registered inside the body shape space: when identity changes,
  bones rescale/reposition by landmark rules, not uniform scaling.
  Skull, ribcage, pelvis, hands (27 bones), feet (26) all present —
  cutaway/x-ray/é corché views are free once this exists.
- **Joints:** anatomical joint types (ball, hinge, pivot, saddle,
  condyloid) with real range-of-motion limits per joint, coupled motion
  (forearm pronation, shoulder girdle, spine curvature distribution,
  knee screw-home). The animation system *cannot* pose outside limits —
  checks report `JOINT_LIMIT` with degrees over.
- **Muscles:** named bellies with origin/insertion attachments (from
  Z-Anatomy/BodyParts3D reference), fibre direction, volume. ~200
  superficial + deep groups that matter for surface form; face muscles
  mapped to FACS AUs. This layer drives deformation (§4.4) and
  écorché rendering.
- **Fat/skin envelope:** regional thickness map (cheeks, abdomen,
  buttocks, eyelids…) varying with identity parameters; skin slides
  over muscle within limits.

### 4.3 Rig — control layer (build)
- Production rig generated from anatomy: FK/IK limbs, spine IK, foot
  roll, finger curl/spread, jaw/eye controls, FACS face controls.
- Retargeting both ways: FORGE motion → Mixamo/UE/Unity rigs (Daniel's
  figure included) and mocap/clips → FORGE, with proportion compensation
  and contact preservation (feet/hands stay planted through retarget).
- Joint-limit + self-collision enforcement in the rig itself.

### 4.4 Deformation — volume truth (build; the hard part)
Tiered, cheapest first, all measured against reality tests:
1. **Dual-quaternion skinning** + twist helper joints (no candy-wrapper).
2. **Pose-space correctives:** sculpted/generated corrective shapes at
   joint extremes (elbow/knee/shoulder flexion bulge, buttock fold,
   neck turn), RBF-interpolated — generated from the muscle layer where
   possible instead of hand-sculpted per identity.
3. **Muscle-belly deformation:** contraction = volume-preserving bulge
   (isochoric: shorter = thicker), driven by joint torque/activation
   from the motion layer; skin displaced by underlying belly + fat.
4. **Flesh simulation (final tier):** XPBD soft-body layer (per
   PHYSICS-RESEARCH.md unified solver) for jiggle, compression where
   body meets chair/floor/hands, belly/breast dynamics — coupled with
   cloth and contacts, no silos.
5. **Wrinkle/strain maps:** normal/roughness detail blended by
   deformation weights (forehead lines on brow raise, knuckle creases,
   elbow fold), so expression reads in the surface, not just silhouette.

### 4.5 Surface — skin, hair, eyes, teeth (build)
- **Skin:** layered PBR + SSS (path-traced final; screen-space/pre-
  integrated preview): albedo variation (redness nose/ears/knuckles,
  under-eye tone, lip colour), roughness breakup (oily T-zone, dry
  cheeks), micro-normal pores/fine lines, thickness-masked scattering
  (ears/nostrils/fingertips glow backlit), peach fuzz, regional oil
  sheen. Procedural from seed + identity; no scanned texture dependency.
  Melanin/haemoglobin parameterisation so all skin tones scatter
  correctly, not one shader tinted.
- **Eyes:** anatomical eyeball (cornea bulge + refraction, iris depth/
  pattern procedural, pupil dilation by light level, sclera veins,
  limbus), wet tear meniscus + lacrimal geometry (ICT donor), lids that
  meet, lashes as strands/cards, catchlight from the scene's real light.
  Gaze system in §4.7 — frozen eyes fail regardless of shading.
- **Hair:** groom system — guide curves → strand interpolation with
  clumping, flyaways, root-to-tip colour, anisotropic dual-lobe
  specular (Marschner-class), translucency at edges; cards tier for
  preview/crowds. Beard/brows/lashes/body hair same system. Hair
  simulates (verlet strands/guides) coupled to head motion + wind.
- **Teeth/mouth:** 32 teeth, gums, tongue (ICT/MPFB donors), wet
  clearcoat, oral cavity darkness; lip-sync visemes from FACS set.
- **Nails, ears, nostrils:** modelled, not textured — macro shots find
  every shortcut.

### 4.6 Cloth over body (build, on physics core)
- Garment patterns (2D panels → sewn 3D) for common clothing; XPBD
  cloth with body collision (no interpenetration — Daniel's named
  defect), seams/hems/thickness, weave normal, fold behaviour by fabric
  parameters (stiffness, friction, weight). Cloth follows the flesh
  layer, wrinkles at joints, drapes under gravity, moves a beat late.

### 4.7 Motion + acting — animate anyhow (build)
Layered, every layer weighted and checkable:
1. **Locomotion:** procedural gait from biomechanics (phase tables,
   Raibert foot placement, Froude-scaled walk/run), speed-matched stride
   (no skating), pelvis bob/roll, arm swing counter-rotation, lean into
   acceleration/turns. Terrain adaptation: two-bone leg IK, foot plant
   + sole alignment, pelvis drop, stair/step logic.
2. **Balance + weight:** centre-of-mass over support polygon, capture-
   point stepping when pushed, weight shift before limb lift, load
   carrying changes posture/gait, fatigue/injury modifiers.
3. **Upper body:** FABRIK/two-bone IK reaching with anatomical pole
   control, grip system (fingers wrap objects, knuckle flex/blanch,
   contact shadows, grip force vs object weight), two-hand coordination,
   look-at distributed across spine/neck/eyes with inertia.
4. **Face acting:** FACS AU performance — emotion presets as AU recipes
   with onset/apex/offset timing and asymmetry, speech visemes +
   coarticulation, blink/saccade/micro-saccade generator, breath
   (chest/shoulder/nostril), swallow, gaze targets with attention model.
   Duchenne rule: real smile = AU6+AU12; mouth-only smile reads fake
   and the checker flags it.
5. **Performance direction:** the creative director issues beats
   (anticipation → action → follow-through → settle, MOTION-TRAINING
   principles), the human system executes with weight/timing; secondary
   motion (hair/cloth/flesh) follows through a beat late, automatically.
6. **Physics coupling:** active ragdoll blend (pose-following XPBD body),
   hits/falls/catches, sitting/standing transitions, object interaction
   forces feeding back into posture.
7. **Our own motion data:** procedural first; capture later with phone/
   webcam pose estimation on Daniel/consenting performers to build a
   clean, owned clip library. No AMASS/Mixamo training data, ever.

### 4.8 Checks — the small model sees its mistakes (build)
Compact defect codes with measurements + machine-applicable repairs,
same contract as physics audit:
`JOINT_LIMIT`, `FOOT_SKATE` (mm/s), `FLOATING_FOOT`, `INTERPENETRATION`
(body/cloth/object, mm), `GRIP_GAP`, `CANDY_WRAPPER` (volume loss %),
`GAZE_DEAD` (no saccade/blink in window), `SYMMETRY_TELL`,
`PROPORTION` (head-units, limb ratios vs identity), `CONTACT_MISSING`.
Score = REALITY-REFERENCE human rubric; any instant defect caps at 5.

## 5. What we build ourselves (the stock that doesn't exist)

1. Anatomy registration: skeleton+muscles fitted to parametric identity.
2. Muscle/fat deformation stack (correctives generated, not hand-sculpted).
3. Skin optics procedural system (all tones), eye/hair/teeth shaders.
4. Groom system (guides→strands, simulation, cards tier).
5. FACS acting engine + gaze/breath/micro-motion generators.
6. Procedural locomotion/balance/grip (biomechanics, no borrowed mocap).
7. Garment pattern + cloth-over-flesh coupling.
8. Human checks/audit + reality benchmark fixtures.
9. Reference-to-human fitting (photo → identity coefficients + uncertainty).
10. Owned motion-capture pipeline (phone/webcam → clean clip library).

## 6. Build order — each phase gated by a reality test

| Phase | Build | Reality test (gate) |
|---|---|---|
| H1 | MPFB body + ICT face fused, identity params, rig + joint limits, retarget to/from Daniel's figure | Neutral turntable + proportion audit; pose extremes without candy-wrapper; figure.glb driven by FORGE motion, feet planted |
| H2 | Skin/eye/teeth/hair-card surface stack, SSS preview+Bob final | Portrait still vs real photo reference, daylight + backlit ear test; catchlight matches scene light |
| H3 | FACS face + gaze/blink/breath, visemes | Expression set (joy Duchenne, anger, fear, speech) scored blind; 10 s idle clip — no frozen eyes |
| H4 | Procedural locomotion + balance + foot IK + terrain | Walk/run/turn/stop/stairs clip: zero foot skate measured, weight reads, no floating |
| H5 | Grip + reach + load + cloth garments | Lift/grip tool macro (Infinite Desk grammar): fingers wrap, knuckles blanch, cloth folds, no interpenetration |
| H6 | Muscle deformation + flesh XPBD + wrinkle maps | Flex/lift strain close-ups; sit/stand compression; volume preservation measured |
| H7 | Anatomy layers exposed (skeleton/muscle/écorché), strand hair final tier, reference-to-human fit | Écorché turntable vs atlas; photo-fit identity scored; hair macro vs reference |
| H8 | Acting director integration + owned mocap library + crowd LOD tiers | Directed 15 s performance from one sentence, blind-scored ≥8 average, no category <6 |

Cost recorded on every test row (recipe bytes, build s, render s @1080,
machine) — 100% realism, cheap, is one claim.

## 7. Sources

- MPFB2 licence (assets CC0, code GPLv3): https://github.com/makehumancommunity/mpfb2/blob/master/LICENSE.md
- ICT-FaceKit (MIT): https://github.com/USC-ICT/ICT-FaceKit
- SMPL-X licence (non-commercial; commercial via Max-Planck): https://smpl-x.is.tue.mpg.de/modellicense.html
- AMASS licence (non-commercial, no commercial training): https://amass.is.tue.mpg.de/license.html
- Mixamo terms summary (royalty-free in projects; no raw redistribution/ML training): https://community.adobe.com/questions-696/mixamo-faq-licensing-royalties-ownership-eula-and-tos-589400
- BodyParts3D / Z-Anatomy / Écorché licences: https://github.com/Charleeh/ecorche · https://3danatomylab.com/licenses/
- FACS↔ARKit mapping reference: http://vtubermodel.wiki/live2d/arkit/
- Local: `REALITY-REFERENCE.md` §3, `PHYSICS-RESEARCH.md`, `RENDERING-RESEARCH.md`, figure.glb audit §3 above
