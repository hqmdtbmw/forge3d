# FORGE v0.3 lane C — human surface step

Base: v0.2 `e852cf7`. Anatomy system `src/human.js` untouched (true:
65 bones, proportions, joint limits, gait). This lane adds the surface
layer on top of it and improves the Bob scene. It does **not** produce a
realistic human and does not claim to: the figure is still lofted tubes +
a sculpted head. Honest scores below.

## Files (new only)

- `src/human-surface.js` — deformation/optics/face/hair/hand/fold rules +
  Bob emitters + CC0 assessment as data. Zero deps, deterministic.
- `tests/human-surface.test.js` — 162 checks, all pass.
- `scenes-bob/human-v03.pipe` — based on `human.pipe`, surface/face/hair/
  clothing improved.
- `proofs/v03/human-r1.png`, `human-r2.png`, `human-r3.png` (960×540,
  spp 10 iterations), `human-final.png` (1920×1080, spp 12).
- This doc. Nothing committed or published.

## CC0 seed route verdict

**Adopt MPFB2 assets, build-time fetch, never vendor code.** Checked
2027-01-01 against MPFB2's `LICENSE.md` (primary source,
github.com/makehumancommunity/mpfb2/blob/master/LICENSE.md):

- Bundled assets — base mesh, targets/modifiers, textures, clothes,
  rigs/poses/expressions, mesh JSON — are **CC0 1.0 Universal** (§C).
- Add-on code is **GPLv3** (§B): build-time tool only, never vendored
  into FORGE core, no code copied.
- Output carries **no claim** by the MakeHuman team (§D), scripted
  export included — the exact architecture FORGE needs.
- **Avoid MakeHuman standalone**: its grant carves out automated/mass
  export. Avoid SMPL/AMASS (non-commercial), Mixamo raw files (no
  redistribution).

Sizes (research-verified): `base.obj` 1,749,303 B — 19,158 verts with
helper shell, **13,380 verts / 13,378 quads** clean; `rig.game_engine.json`
40,936 B (53 bones); `weights.game_engine.json` 3,026,778 B. The traps:
macro targets ≈30 MB (young-adult subset, 96 files) to ≈110 MB (full,
348 files); `makehuman_system_assets` pack ≈281 MB. None vendored whole.

**Not downloaded this lane, deliberately**: lane file scope is new
surface files only, and embedding 13k verts as a Bob `mesh()` literal
would make a multi-MB recipe, breaking the small-recipe contract. The
cleanly fetchable small asset is `base.obj` (1.75 MB) + game_engine rig
+ weights (≈4.8 MB total) — noted here and in
`cc0SeedAssessment()` for the integration step:

1. Pinned fetch (commit + sha256) into an assets cache outside core,
   licence file kept beside it.
2. Clean-room OBJ + `.target` delta parser; no MPFB2/MakeHuman code.
3. Strip helper shell (19,158 → 13,380 verts), keep quad loops.
4. Retarget 53-bone rig onto `human.js` 65 bones; re-derive weights.
5. Distill macro targets to FORGE identity params (sampled PCA /
   curated subset), never the 110 MB set.
6. Skin/hair/eye/cloth stay FORGE-built (this module) on the seed.

## What changed in code (`src/human-surface.js`)

- **Skinning/deformation**: `muscleBulge(segment, flexDeg)` —
  volume-preserving (isochoric) contraction: radius factor
  `1/sqrt(1−shortening)`, capped per muscle group (biceps/triceps,
  quads/hamstrings, gastroc…), belly migrates proximally, fat peak lags
  distally, lean arms bulge more than fat arms at equal flexion.
  Upper arm at 100° flexion: skin radius ×1.088.
- `skinSlide(joint, flexDeg)` — axial skin excursion (elbow 12.3 mm at
  100°), inner-joint wrinkle depth/count (quadratic), outer stretch +
  thinning, blanching.
- `limbProfile(human, bone, flexDeg)` — deformed radius profile along a
  segment (base taper from `bodyVolumes` + belly gaussian + ≥82%
  candy-wrapper guard + wrinkle ripple), `bobTubeRadii()` emitter.
- **Skin optics**: `skinOptics(human, {melanin})` — 14 zones
  (forehead/T-zone/nose/cheek/under-eye/lips/ears/chin/neck/body/hands/
  knuckles/palms/soles) with albedo variation (redder nose/ears/
  knuckles, paler palms), roughness breakup (T-zone 0.36 vs cheek 0.52
  vs palms 0.68), pore scale/bump, thickness-scaled SSS (ears widest,
  ≈13.7 mm red radius at melanin 0.72; palms/soles least), melanin
  parameterisation (darkens albedo, shortens visible SSS, hides
  haemoglobin redness). Emits Bob `mat("skin", …)` per zone.
- **Face structure**: `faceStructure()` — socket depth, iris 12 mm,
  fissure 10 mm so lids always crop the iris (upper-lid cover 2.2 mm),
  warm off-white sclera (never paper white), tear meniscus, nose
  alar width/nostrils/columella, two-volume lips (lower fuller),
  ear protrusion 22° + helix/lobe/concha, seeded asymmetry
  (deterministic hash, no RNG).
- **Hair groom**: `hairGroom()` — 90 guide clumps with uneven
  length/curl, flyaways, hairline density falloff 12 mm + sideburns +
  nape taper; Bob `fur()` emitter (denser, more clumped than v0.2).
- **Hands**: `handSurface()` — varied finger lengths (middle longest),
  knuckle bulge ×1.11 + blanch at curl 0.7, nails, webbing, thenar
  mound.
- **Clothing folds**: `clothingFolds(fabric, flexDeg)` — fold count/
  amplitude/wavelength from fabric stiffness (denim: few deep folds;
  jersey: many shallow), tension lines, hem lag.
- `surfaceAudit()` — defect codes: `VOLUME_LOSS`, `CANDY_WRAPPER`,
  `GOOGLY_EYE`, `PAPER_SCLERA`, `UNIFORM_SKIN`, `SYMMETRY_TELL`.
  Clean on the reference human.

## What changed in scene (`human-v03.pipe` vs `human.pipe`)

- Skin: desaturated deep-brown zone materials (face / redder thin zones
  ears+alar / hands with weak SSS), pore noise, roughness breakup.
  v0.2 orange plastic and bright-red hands are gone.
- Head: wider skull (0.092), shorter jaw stack, protruding ears with
  dark conchae, nostril wings + openings, two-volume lips + mouth line
  (torus ring removed), brow asymmetry.
- Eyes: recessed, smaller whites, larger iris, upper/lower lid volumes
  cropping the iris, lash line, warm sclera.
- Hair: shorter, denser, more clumped fur, darker tip, sideburns,
  light jaw stubble. (r1 hair covered the eyes; fixed r2.)
- Clothing: muscle-bulge limb taper, elbow/knee fold rings, jacket
  rolled front edges + lapels + pocket flaps, ribbed cuffs, tee
  neckline rib + darker tee, jean pocket stitching.
- Hands: varied finger lengths, thicker fingers, knuckle spheres,
  nails, thenar mound.
- Camera closer (subject fills frame, face readable), cooler key,
  sodium blowout reduced, towers dimmer.

Iteration defects found by inspection and fixed: r1 grey afro blob
covering eyes, bare-shoulder trapezius, tee fold slats, white nail
dots, sticking pocket flaps → r2; iris invisible under catchlight,
grey-blue hair sheen, lost lips, white-slab tee → r3/final.

## Honest score

- v0.2: **~3.5/10** (given; confirmed on inspection — googly eyes,
  orange plastic skin, red stick hands, tube limbs, helmet hair).
- v0.3: **~4.5/10**. Skin, hands, head proportions, clothing structure
  and framing are visibly better; it is still unmistakably a mannequin.
  Remaining tells, named: eyes read as bright catchlight dots at this
  distance (iris/lid structure too small to resolve, specular too
  strong), hair fur catches cool key as grey-blue sheen, face surface
  flat with no pore/wrinkle relief at render scale, jacket/jeans still
  smooth lofts with ring folds rather than draped cloth, no skin
  sliding/wrinkle geometry on the body (rules exist in code, scene
  only approximates with fold rings), background towers still crude.
  No category is near the 8/10 reality gate; geometry is the cap.

## Render cost

960×540 spp 10 iterations: 64–116 s wall (shared CPU, high variance;
trace 49–97 s, 128k tris). Final 1920×1080 spp 12: 6m42s wall
(trace 360 s, denoise 10 s; an spp 14 attempt with cropped feet took
7m39s and was discarded for framing). Scene file declares spp 20;
final proof rendered `--spp 12` for CPU economy, denoise on.

## Next tech (in order)

1. **CC0 seed integration** (above): pinned fetch of `base.obj` +
   game_engine rig/weights, clean-room parser, helper strip, retarget
   to 65 bones. This is the single biggest jump — real topology loops
   at eyes/mouth/joints instead of lofts.
2. **Skinning solve** on that topology: dual-quaternion + this module's
   bulge/slide/wrinkle correctives as pose-space shapes; measure
   volume preservation and candy-wrapper on flexed elbow/knee/shoulder.
3. **Face**: ICT-FaceKit Light (MIT) identity/expression basis fused at
   neck seam, or sculpt correctives on seed topology; FACS AU shapes;
   eyeball with cornea refraction + tear meniscus geometry; gaze/
   blink/saccade layer so eyes stop being catchlight dots.
4. **Skin texture**: procedural albedo/roughness/normal maps from zone
   optics (pores, fine lines, stubble, lip lines) baked to seed UVs —
   Bob noise shader alone cannot carry pore relief.
5. **Hair**: strand groom from clump guides (cards tier first),
   anisotropic specular; kill the grey sheen.
6. **Cloth**: XPBD garment shells over body volumes with collision;
   fold rings retire.
7. **Hands/feet** on seed topology with knuckle crease correctives
   driven by `handSurface` curl/blanch.
