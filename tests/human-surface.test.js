'use strict';
/* FORGE v0.3 lane C: human surface layer tests. Run: node tests/human-surface.test.js */
const H = require('../src/human.js');
const S = require('../src/human-surface.js');

let checks = 0;
function ok(cond, msg) { checks++; if (!cond) { console.error('FAIL: ' + msg); process.exit(1); } }
function near(a, b, tol, msg) { ok(Math.abs(a - b) <= tol, msg + ' (' + a + ' vs ' + b + ')'); }

const human = H.createHuman({ height: 1.75, sex: 'male', bodyFat: 0.15, muscularity: 0.55 });

/* --- muscle bulge: monotonic, volume-preserving, capped --- */
for (const seg of ['upperArm', 'thigh', 'shin', 'forearm']) {
  let prev = 0;
  for (const flex of [0, 30, 60, 90, 120, 150]) {
    const b = S.muscleBulge(seg, flex);
    ok(b.activation >= 0 && b.activation <= 1, seg + ' activation in range at ' + flex);
    ok(b.skinRadius >= prev - 1e-9, seg + ' bulge monotonic at ' + flex);
    ok(b.skinRadius <= 1.20, seg + ' bulge capped at ' + flex);
    prev = b.skinRadius;
  }
  const full = S.muscleBulge(seg, 150);
  ok(full.skinRadius > 1.03, seg + ' visibly bulges at full flexion: ' + full.skinRadius.toFixed(3));
  ok(full.bellyShift < 0, seg + ' belly migrates proximally on contraction');
  ok(full.fatPeakShift > 0, seg + ' fat peak lags distally');
  /* isochoric check where the cap does not bind */
  const mid = S.muscleBulge(seg, 45);
  if (mid.muscleRadius < 1 + S.MUSCLE_DRIVE[seg].bulgeMax - 1e-9) {
    ok(mid.volumeError < 0.02, seg + ' volume preserved mid-range, err=' + mid.volumeError.toFixed(4));
  }
}
near(S.muscleBulge('upperArm', 0).skinRadius, 1, 1e-9, 'no bulge at neutral');
ok(S.muscleBulge('upperArm', 90, { activation: 1 }).skinRadius >
   S.muscleBulge('upperArm', 90, { activation: 0.2 }).skinRadius, 'explicit activation drives bulge');
ok(S.muscleBulge('upperArm', 120, { fatShare: 0.8, muscleShare: 0.2 }).skinRadius <
   S.muscleBulge('upperArm', 120, { fatShare: 0.05, muscleShare: 0.9 }).skinRadius,
   'lean muscular arm bulges more than fat arm at same flexion');

/* --- skin slide / wrinkle --- */
const s0 = S.skinSlide('elbow', 0), s90 = S.skinSlide('elbow', 90), s140 = S.skinSlide('knee', 140);
ok(s0.slideM === 0 && s0.innerWrinkleDepthM === 0, 'no slide/wrinkle at neutral');
ok(s90.slideM > 0.006 && s90.slideM < 0.025, 'elbow skin slide mm-scale: ' + (s90.slideM * 1000).toFixed(1) + 'mm');
ok(s140.slideM > s90.slideM, 'knee slides more than elbow');
ok(s90.outerStretch > 1.05 && s90.outerThinning < 1, 'outer skin stretches and thins');
ok(s90.innerWrinkleCount >= 2, 'multiple inner creases at 90deg');

/* --- limb profile --- */
const prof = S.limbProfile(human, 'upperArm.L', 100, { joint: 'elbow' });
ok(prof.profile.length === 13, 'profile samples');
const radii = prof.profile.map(p => p.radius);
ok(Math.max(...radii) > Math.min(...radii) * 1.25, 'profile has a belly, not a tube');
ok(Math.min(...radii) > 0.030, 'no candy-wrapper collapse: min r=' + Math.min(...radii).toFixed(3));
const profRest = S.limbProfile(human, 'upperArm.L', 0, { joint: 'elbow' });
ok(Math.max(...radii) > Math.max(...profRest.profile.map(p => p.radius)), 'flexed belly larger than rest');
const thigh = S.limbProfile(human, 'thigh.R', 60, { joint: 'knee' });
ok(Math.max(...thigh.profile.map(p => p.radius)) > 0.075, 'thigh volume present');
ok(S.bobTubeRadii(prof, 0.02).startsWith('[0.'), 'bob radii list emitted');
let threw = false; try { S.limbProfile(human, 'nope.L', 0); } catch (e) { threw = true; }
ok(threw, 'unknown bone throws');

/* --- skin optics --- */
const skin = S.skinOptics(human, { melanin: 0.72 });
ok(skin.zones.tZone.roughness < skin.zones.cheek.roughness, 'T-zone glossier than cheek');
ok(skin.zones.ears.sss > skin.zones.body.sss, 'ears scatter most');
ok(skin.zones.ears.sssRadius[0] > skin.zones.palms.sssRadius[0], 'ear SSS radius > palm');
ok(skin.zones.lips.clearcoat > 0, 'lips clearcoat');
ok(skin.zones.nose.albedo[0] / skin.zones.nose.albedo[2] >
   skin.zones.cheek.albedo[0] / skin.zones.cheek.albedo[2], 'nose redder than cheek');
ok(skin.zones.palms.albedo[0] > skin.zones.body.albedo[0], 'palms paler than body');
const roughs = Object.values(skin.zones).map(z => z.roughness);
ok(Math.max(...roughs) - Math.min(...roughs) > 0.25, 'roughness varies by zone (anti-plastic)');
for (const [name, mat] of Object.entries(skin.bob)) {
  ok(mat.startsWith('mat("skin"') && mat.includes('subsurface=') && mat.includes('sss_radius='),
     'bob mat emitted for ' + name);
}
const pale = S.skinOptics(human, { melanin: 0.1 });
ok(pale.baseTone[0] > skin.baseTone[0], 'melanin darkens base albedo');
ok(pale.zones.ears.sssRadius[0] > skin.zones.ears.sssRadius[0], 'melanin shortens visible SSS radius');
ok(pale.zones.nose.red > skin.zones.nose.red || pale.zones.nose.albedo[0] > skin.zones.nose.albedo[0],
   'redness more visible at low melanin');

/* --- face structure: the googly-eye fix, as numbers --- */
const face = S.faceStructure(human, { seed: 7 });
ok(face.eye.upperLidCover > 0.001, 'upper lid crops iris');
ok(face.eye.fissureHeight < face.eye.irisDiameter, 'fissure shorter than iris diameter (lids always crop)');
ok(face.eye.socketDepth > 0.005, 'eyeball recessed in socket');
ok(face.eye.scleraColor[0] < 0.93 && face.eye.scleraColor[0] > 0.80, 'sclera warm off-white');
near(face.eye.irisDiameter, 0.012, 0.001, 'iris 12mm');
ok(face.lips.lowerVolume > face.lips.upperVolume, 'lower lip fuller than upper');
ok(face.nose.alarWidth > face.landmarks.noseWidth, 'alar width wider than intercanthal');
ok(face.ear.protrusionDeg >= 15, 'ears stand off skull');
ok(Math.abs(face.asymmetry.browHeightL - face.asymmetry.browHeightR) > 0.00005, 'seeded asymmetry present');
const face2 = S.faceStructure(human, { seed: 7 });
ok(face.asymmetry.browHeightL === face2.asymmetry.browHeightL, 'asymmetry deterministic per seed');
const face3 = S.faceStructure(human, { seed: 99 });
ok(face.asymmetry.browHeightL !== face3.asymmetry.browHeightL, 'different seed, different face');

/* --- hair groom --- */
const groom = S.hairGroom(human, { style: 'short-coily', seed: 11 });
ok(groom.clumps.length === 90, 'groom clumps');
const lens = groom.clumps.map(c => c.lengthMul);
ok(Math.max(...lens) - Math.min(...lens) > 0.3, 'clump length uneven (no helmet)');
ok(groom.clumps.some(c => c.flyaway), 'flyaways present');
ok(groom.hairline.falloffM > 0.005, 'hairline falloff, not hard edge');
ok(groom.bobFur && groom.bobFur.startsWith('fur(') && groom.bobFur.includes('clump='), 'bob fur emitted');
ok(S.hairGroom(human, { style: 'bald' }).bobFur === null, 'bald emits no fur');

/* --- hands --- */
const hand = S.handSurface(human, 'L', 0.7);
ok(hand.fingers.middle.total > hand.fingers.index.total, 'middle finger longest');
ok(hand.fingers.middle.total > hand.fingers.little.total, 'little finger shorter');
ok(hand.fingers.index.knuckleBulge > 1.08, 'knuckles bulge on curl');
ok(hand.fingers.index.knuckleBlanch > 0.1, 'knuckles blanch on curl');
ok(S.handSurface(human, 'L', 0).fingers.index.knuckleBulge === 1, 'no knuckle bulge open hand');
ok(hand.fingers.thumb.baseRadius > hand.fingers.index.baseRadius, 'thumb thicker');
ok(hand.palm.thenarBulge > 0, 'thenar (thumb mound) present');

/* --- clothing folds --- */
const denim90 = S.clothingFolds('denim', 90), denim0 = S.clothingFolds('denim', 0);
ok(denim90.folds.length >= 2, 'denim folds at flexed knee/elbow');
ok(denim0.folds.every(f => f.amplitudeM === 0), 'no fold amplitude at neutral');
ok(Math.max(...denim90.folds.map(f => f.amplitudeM)) > 0.003, 'fold amplitude mm-scale');
const jersey90 = S.clothingFolds('jersey', 90, { zoneM: 0.16 });
ok(jersey90.folds.length > denim90.folds.length, 'soft jersey folds more often than stiff denim');
ok(Math.max(...denim90.folds.map(f => f.amplitudeM)) >
   Math.max(...jersey90.folds.map(f => f.amplitudeM)), 'denim folds deeper than jersey');

/* --- CC0 assessment recorded honestly --- */
const cc0 = S.cc0SeedAssessment();
ok(cc0.licence.assets.includes('CC0'), 'CC0 asset licence recorded');
ok(cc0.licence.code.includes('GPL'), 'GPL code boundary recorded');
ok(cc0.downloadedThisLane === false, 'honest: seed not downloaded this lane');
ok(cc0.assets[0].bytes === 1749303 && cc0.assets[0].vertsClean === 13380, 'base mesh size/verts recorded');
ok(cc0.integration.length >= 5, 'integration steps recorded');

/* --- audit --- */
const audit = S.surfaceAudit(human, {});
ok(audit.ok, 'surface audit clean: ' + JSON.stringify(audit.defects));

console.log('human-surface: ' + checks + ' checks passed');
console.log('upperArm flex100 skinRadius x' + prof.bulge.skinRadius.toFixed(3) +
  ', elbow slide ' + (prof.slide.slideM * 1000).toFixed(1) + 'mm' +
  ', ear SSS r=' + (skin.zones.ears.sssRadius[0] * 1000).toFixed(1) + 'mm' +
  ', base tone (' + skin.baseTone.map(c => c.toFixed(3)).join(', ') + ')');
console.log('ALL HUMAN-SURFACE TESTS PASS');
