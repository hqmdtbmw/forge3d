'use strict';
/* FORGE human system tests. Run: node tests/human.test.js
 * Plain-assert style, matching tests/smoke.js. No test framework.
 * Gates from the lane brief: proportions in anatomical ranges for a
 * 1.75 m adult, joint limits clamp, IK reaches < 1 cm, gait feet never
 * below ground and no stance slide (< 5 mm), COM inside support polygon
 * standing, pose export complete at 65 bones. */
const assert = require('assert');
const H = require('../src/human.js');

let checks = 0;
function ok(cond, msg) { assert.ok(cond, msg); checks++; }
function near(a, b, tol, msg) {
  assert.ok(Math.abs(a - b) <= tol, msg + ' (' + a + ' vs ' + b + ' tol ' + tol + ')'); checks++;
}
function inRange(v, lo, hi, msg) {
  assert.ok(v >= lo && v <= hi, msg + ' (' + v + ' not in [' + lo + ',' + hi + '])'); checks++;
}

const human = H.createHuman({ height: 1.75, sex: 'male', massKg: 72, bodyFat: 0.15, muscularity: 0.5 });
const rep = H.proportionReport(human);

/* ---- skeleton completeness ---- */
ok(human.boneCount === 65, 'exactly 65 bones, got ' + human.boneCount);
ok(new Set(human.bones.map(b => b.name)).size === 65, 'bone names unique');
for (const name of ['pelvis', 'spine', 'chest', 'upperChest', 'neck', 'head', 'jaw', 'eye.L', 'eye.R',
  'clavicle.L', 'scapula.R', 'upperArm.L', 'forearm.R', 'hand.L', 'thumb1.L', 'thumb3.R',
  'index2.L', 'middle3.R', 'ring1.L', 'little3.R', 'thigh.L', 'shin.R', 'foot.L',
  'toe1.L', 'toe5.R'])
  ok(!!human.boneByName[name], 'bone exists: ' + name);
for (const b of human.bones) {
  ok(!b.parent || human.boneByName[b.parent], b.name + ' parent exists');
  ok(b.limits && b.limits.flexion && b.limits.abduction && b.limits.rotation, b.name + ' has joint limits');
  ok(b.length > 0, b.name + ' has positive length');
}
/* parents precede children (FK order) */
const order = Object.fromEntries(human.bones.map((b, i) => [b.name, i]));
for (const b of human.bones) if (b.parent) ok(order[b.parent] < order[b.name], b.name + ' after parent');

/* ---- proportions: 1.75 m adult, anatomical ranges ---- */
near(rep.crownZ, 1.75, 0.005, 'crown at stature');
inRange(rep.headUnits, 7.3, 7.7, 'head units realistic adult (7.5 canon)');
inRange(rep.headHeight, 0.22, 0.25, 'head height m');
inRange(rep.eyeZ / 1.75, 0.92, 0.945, 'eye height fraction');
inRange(rep.shoulderZ / 1.75, 0.80, 0.84, 'shoulder joint height fraction');
inRange(rep.shoulderBreadth, 0.36, 0.42, 'biacromial breadth m');
inRange(rep.hipZ / 1.75, 0.51, 0.55, 'hip joint height fraction');
inRange(rep.hipBreadth, 0.16, 0.22, 'hip joint breadth m');
inRange(rep.kneeZ / 1.75, 0.26, 0.31, 'knee height fraction');
inRange(rep.ankleZ, 0.055, 0.085, 'ankle height m');
inRange(rep.upperArmLength / 1.75, 0.17, 0.20, 'upper arm fraction (de Leva 0.188)');
inRange(rep.forearmLength / 1.75, 0.13, 0.16, 'forearm fraction (de Leva 0.146)');
inRange(rep.handLength / 1.75, 0.095, 0.12, 'hand fraction (de Leva 0.108)');
inRange(rep.thighLength / 1.75, 0.23, 0.26, 'thigh fraction (de Leva 0.245)');
inRange(rep.shinLength / 1.75, 0.23, 0.26, 'shin fraction (de Leva 0.246)');
inRange(rep.footLength / 1.75, 0.14, 0.165, 'foot fraction (de Leva 0.152)');
inRange(rep.fingertipZ, 0.58, 0.78, 'fingertips reach mid-thigh standing');
inRange(rep.interpupillary, 0.058, 0.070, 'interpupillary distance m (~63mm)');
near(rep.massSum, 1, 1e-9, 'segment mass fractions sum to 1');
/* scaling: a 1.60 m and 1.90 m human keep the same fractions */
for (const hgt of [1.60, 1.90]) {
  const r2 = H.proportionReport(H.createHuman({ height: hgt }));
  near(r2.crownZ, hgt, 0.006, 'crown scales to ' + hgt);
  near(r2.thighLength / hgt, rep.thighLength / 1.75, 1e-9, 'thigh fraction height-invariant');
}
const female = H.proportionReport(H.createHuman({ height: 1.65, sex: 'female' }));
ok(female.hipBreadth / 1.65 > rep.hipBreadth / 1.75, 'female hip breadth relatively wider');
ok(female.shoulderBreadth / 1.65 < rep.shoulderBreadth / 1.75, 'female shoulders relatively narrower');

/* ---- joint limits clamp + report ---- */
{
  const pose = H.standingPose(human);
  pose.joints['shin.L'] = [-40, 0, 0];        // knee hyperextension: impossible
  pose.joints['forearm.R'] = [200, 0, 0];     // elbow past full flexion
  pose.joints['head'] = [0, 0, 120];          // neck rotation past range
  pose.joints['nope.L'] = [10, 0, 0];         // unknown bone
  const { pose: clamped, violations } = H.clampPose(human, pose);
  ok(violations.length === 4, 'four violations reported, got ' + violations.length);
  ok(clamped.joints['shin.L'][0] === 0, 'knee clamped to 0 (no hyperextension)');
  ok(clamped.joints['forearm.R'][0] === 150, 'elbow clamped to 150 flexion');
  ok(clamped.joints.head[2] === 45, 'head rotation clamped to 45');
  ok(violations.every(v => v.message && v.message.length > 5), 'violations carry messages');
  ok(H.checkPose(human, H.standingPose(human)).length === 0, 'standing pose is legal');
  /* a deep squat stays legal: hip 110, knee 130, ankle dorsiflexion 18 */
  const squat = H.standingPose(human);
  squat.joints['thigh.L'] = [110, 10, 0]; squat.joints['shin.L'] = [130, 0, 0]; squat.joints['foot.L'] = [18, 0, 0];
  ok(H.checkPose(human, squat).length === 0, 'deep squat within limits');
}

/* ---- FK sanity ---- */
{
  const pose = H.standingPose(human);
  const fk = H.forwardKinematics(human, pose);
  ok(Object.keys(fk.positions).length === 65, 'FK positions for all 65 bones');
  near(fk.positions['foot.L'][2], rep.ankleZ, 0.01, 'standing ankle height');
  /* raise right arm forward 90deg: hand comes in front (-y), near shoulder height */
  const raise = H.standingPose(human);
  raise.joints['upperArm.R'] = [90, 0, 0]; raise.joints['forearm.R'] = [0, 0, 0];
  const fk2 = H.forwardKinematics(human, raise);
  ok(fk2.positions['hand.R'][1] < -0.45, 'arm raised forward: hand in front of body');
  near(fk2.positions['hand.R'][2], rep.shoulderZ, 0.06, 'arm raised forward: hand at shoulder height');
  /* bend spine forward: head moves forward and down */
  const bend = H.standingPose(human);
  bend.joints.spine = [40, 0, 0]; bend.joints.chest = [30, 0, 0];
  const fk3 = H.forwardKinematics(human, bend);
  ok(fk3.positions.head[1] < -0.25 && fk3.positions.head[2] < fk.positions.head[2] - 0.15,
    'spine flexion brings head forward/down');
}

/* ---- two-bone IK ---- */
{
  const sol = H.solveTwoBoneIK([0, 0, 1.4], [0.2, -0.45, 1.1], 0.329, 0.256, [0.3, 1, -0.3]);
  ok(sol.reachable, 'arm target reachable');
  ok(sol.endError < 0.01, 'IK end error < 1cm: ' + sol.endError);
  near(H._math.V.dist(sol.root, sol.mid), 0.329, 1e-9, 'upper segment length preserved');
  near(H._math.V.dist(sol.mid, sol.end), 0.256, 1e-9, 'fore segment length preserved');
  ok(sol.mid[1] > sol.end[1], 'elbow bends backward (pole honoured)');
  const far = H.solveTwoBoneIK([0, 0, 0.9], [0, -1.6, 0.1], 0.429, 0.431, [0, -1, 0]);
  ok(!far.reachable && far.endError > 0.5, 'out-of-reach target reports shortfall, no fake reach');
  /* limb IK on the posed human, arm + leg */
  for (const [chain, target] of [['arm.R', [-0.35, -0.5, 1.3]], ['leg.L', [0.15, -0.35, 0.25]]]) {
    const { pose, solution } = H.limbIK(human, H.standingPose(human), chain, target);
    ok(solution.endError < 0.01, chain + ' IK error < 1cm');
    const fk = H.forwardKinematics(human, pose);
    const endName = chain === 'arm.R' ? 'hand.R' : 'foot.L';
    ok(H._math.V.dist(fk.positions[endName], target) < 0.01, chain + ' FK end at target < 1cm');
  }
}

/* ---- COM + balance + ground contact ---- */
{
  const pose = H.standingPose(human);
  const bal = H.balanceCheck(human, pose);
  ok(bal.inside, 'standing COM inside support polygon');
  ok(bal.margin > 0.03, 'standing balance margin > 3cm: ' + bal.margin.toFixed(3));
  inRange(bal.com[2] / 1.75, 0.53, 0.59, 'COM height fraction (~0.56)');
  near(bal.com[0], 0, 0.01, 'COM centred laterally standing');
  /* lean far forward: COM leaves the polygon, check must say so */
  const lean = H.standingPose(human);
  lean.root.position[1] -= 0.45; // body pitched past the toes; feet stay where they were
  const standingCorners = [];
  const fkStand = H.forwardKinematics(human, pose);
  for (const s of ['L', 'R']) standingCorners.push(...H.footSole(human, fkStand, s).corners);
  ok(!H.balanceCheck(human, lean, { corners: standingCorners }).inside,
    'COM outside polygon detected when pitched past toes');
  /* ground solve: drop the pose 5cm into the floor, solve lifts soles to 0 */
  const sunk = H.standingPose(human);
  sunk.root.position[2] -= 0.05;
  const solved = H.solveGroundContact(human, sunk);
  near(solved.lowestSoleZ, 0, 1e-6, 'ground solve puts lowest sole exactly on ground');
  ok(solved.lift > 0.04, 'ground solve lift reported');
}

/* ---- body layers ---- */
{
  const vols = H.bodyVolumes(human);
  for (const name of ['pelvis', 'chest', 'head', 'upperArm.L', 'thigh.R', 'shin.L', 'hand.R', 'foot.L', 'middle2.L', 'toe1.R'])
    ok(!!vols[name], 'volume for ' + name);
  ok(vols['thigh.L'].radii.belly[0] > vols['thigh.L'].radii.distal[0], 'thigh tapers to knee');
  ok(vols['shin.L'].bulgeAt < 0.45, 'calf bulge in upper shin');
  ok(vols['hand.L'].radii.proximal[1] < vols['hand.L'].radii.proximal[0] * 0.6, 'hand is flat, not a tube');
  const lean = H.bodyVolumes(H.createHuman({ height: 1.75, bodyFat: 0.07, muscularity: 0.85 }));
  const heavy = H.bodyVolumes(H.createHuman({ height: 1.75, bodyFat: 0.35, muscularity: 0.2 }));
  ok(heavy.pelvis.radii.proximal[0] > lean.pelvis.radii.proximal[0] * 1.12, 'body fat widens pelvis/waist strongly');
  ok(heavy.head.radii.proximal[0] < lean.head.radii.proximal[0] * 1.05, 'body fat barely changes head');
  ok(lean['upperArm.L'].radii.belly[0] > heavy['upperArm.L'].radii.belly[0] * 0.95, 'muscularity builds arm belly');
  ok(lean['thigh.L'].muscleShare > heavy['thigh.L'].muscleShare, 'muscle share tracks composition');
}
{
  const skin = H.skinSpec(human);
  ok(skin.bob.face.includes('mat("skin"') && skin.bob.face.includes('subsurface='), 'skin Bob mat has SSS');
  ok(skin.bob.face.includes('sss_radius=('), 'skin Bob mat has SSS radius');
  ok(skin.zones.tZone.roughness < skin.zones.cheek.roughness, 'T-zone glossier than cheek');
  ok(skin.zones.ears.subsurface > skin.zones.body.subsurface, 'ears scatter most (backlit glow)');
  ok(skin.zones.soles.roughness > skin.zones.face.roughness, 'soles matte');
  const hair = H.hairSpec(human, { style: 'short-coily' });
  ok(hair.bobFur.includes('fur(length=') && hair.strandCount > 80000, 'hair fur spec with strand count');
  ok(H.hairSpec(human, { style: 'bald' }).bobFur === null, 'bald emits no fur');
  const face = H.faceLandmarks(human);
  near(face.mouthWidth, face.noseWidth * 1.5, 1e-9, 'mouth = 1.5x nose width');
  near(face.eyeWidth, face.faceWidth / 5, 1e-9, 'eye = 1/5 face width');
  inRange(face.interpupillary, 0.058, 0.070, 'face IPD');
  ok(face.points.noseTip[1] < face.points.eyeL[1], 'nose tip proud of eyes');
  ok(face.points.chin[2] < face.points.lowerLip[2], 'chin below lower lip');
  const hand = H.handSpec(human, 'L');
  inRange(hand.length, 0.17, 0.20, 'hand length m');
  ok(hand.fingerLengths.middle[0] > hand.fingerLengths.little[0], 'middle finger longest base');
  const fist = H.applyGrip(H.standingPose(human), 'L', 'fist');
  ok(fist.joints['index2.L'][0] >= 95, 'fist curls middle joint ~100deg');
  ok(H.checkPose(human, fist).length === 0, 'fist within joint limits');
  const foot = H.footSpec(human, 'L');
  inRange(foot.length, 0.25, 0.28, 'foot length m');
  ok(foot.toeLengths[0] > foot.toeLengths[4], 'hallux longest toe');
  inRange(foot.archHeight, 0.015, 0.045, 'arch height plausible');
  const clothes = H.clothingSpec(human, ['jacket', 'jeans', 'sneakers']);
  ok(clothes.jacket.offset > clothes.jeans.offset, 'jacket shell looser than jeans');
  ok(clothes.jacket.shells['upperArm.L'].radii.proximal[0] > H.bodyVolumes(human)['upperArm.L'].radii.proximal[0],
    'clothing shell sits outside skin');
  ok(clothes.jeans.cloth.friction > 0 && clothes.jeans.cloth.bendingStiffness > 0, 'cloth physics params present');
  assert.throws(() => H.clothingSpec(human, ['spacesuit']), /unknown garment/); checks++;
}

/* ---- gait: planted feet, no slide, never below ground ---- */
for (const mode of ['walk', 'run']) {
  const g = H.gait(human, { mode, duration: 4, fps: 60 });
  ok(g.frames.length > 200, mode + ' baked frames');
  inRange(g.stepLength, mode === 'walk' ? 0.55 : 0.9, mode === 'walk' ? 0.85 : 1.6, mode + ' step length');
  let minSole = Infinity, maxSlide = 0, maxIk = 0, flight = 0, doubleSupport = 0;
  const prev = {};
  for (const f of g.frames) {
    if (!f.feet.L.contact && !f.feet.R.contact) flight++;
    if (f.feet.L.contact && f.feet.R.contact) doubleSupport++;
    for (const s of ['L', 'R']) {
      const ft = f.feet[s];
      minSole = Math.min(minSole, ft.soleZ, ft.heel[2], ft.toe[2]);
      maxIk = Math.max(maxIk, ft.ikError);
      if (ft.contact && prev[s] && prev[s].contact && prev[s].plantF === ft.plantF)
        maxSlide = Math.max(maxSlide, Math.abs(ft.soleOrigin[1] - prev[s].soleOrigin[1]),
          Math.abs(ft.soleOrigin[0] - prev[s].soleOrigin[0]));
      prev[s] = ft;
    }
    ok(f.com[2] > 0.7 && f.com[2] < 1.15, mode + ' COM height sane');
  }
  ok(minSole >= -1e-9, mode + ' feet never below ground (min sole ' + minSole + ')');
  ok(maxSlide < 0.005, mode + ' stance foot slide < 5mm (got ' + (maxSlide * 1000).toFixed(2) + 'mm)');
  ok(maxIk < 0.01, mode + ' leg IK error < 1cm (got ' + (maxIk * 1000).toFixed(1) + 'mm)');
  if (mode === 'walk') ok(doubleSupport > 0 && flight === 0, 'walk has double support, no flight');
  else ok(flight > 0, 'run has a flight phase');
  /* pelvis actually travels forward (-y) at the stated speed */
  const first = g.frames[0], last = g.frames[g.frames.length - 1];
  near((first.pelvis[1] - last.pelvis[1]) / (last.t - first.t), g.speed, 0.02, mode + ' pelvis speed');
  /* COM bob + hip sway present but bounded */
  const comZ = g.frames.map(f => f.com[2]);
  inRange(Math.max(...comZ) - Math.min(...comZ), 0.02, 0.11, mode + ' COM vertical excursion');
  const swayX = g.frames.map(f => f.pelvis[0]);
  ok(Math.max(...swayX) - Math.min(...swayX) > 0.015, mode + ' hip sway present');
  /* arms counter-swing: hands move fore/aft opposite phase */
  const handY = g.frames.map(f => f.fk.positions['hand.L'][1] - f.pelvis[1]);
  ok(Math.max(...handY) - Math.min(...handY) > 0.15, mode + ' arm swing amplitude');
}

/* ---- idle / reach / sit-stand / strain ---- */
{
  const idl = H.idle(human, { duration: 6, fps: 30 });
  ok(idl.frames.every(f => f.balance.inside), 'idle COM stays inside support polygon');
  const breaths = idl.frames.map(f => f.pose.meta.chestExpansion);
  ok(Math.max(...breaths) - Math.min(...breaths) > 0.008, 'idle breathing expands chest');
  const r = H.reach(human, { side: 'R', target: [-0.3, -0.55, 1.3] });
  const endHand = r.frames[r.frames.length - 1].hand;
  ok(H._math.V.dist(endHand, [-0.3, -0.55, 1.3]) < 0.01, 'reach hand arrives < 1cm');
  ok(r.frames[r.frames.length - 1].grasp > 0.95, 'reach ends grasped');
  ok(r.frames[0].grasp < 0.05, 'reach starts open');
  const sit = H.sitStand(human, { direction: 'sit', seatHeight: 0.45 });
  const lastSit = sit.frames[sit.frames.length - 1];
  inRange(lastSit.pose.root.position[2], 0.50, 0.58, 'seated pelvis at seat height + tissue');
  const ankle0 = sit.frames[0].fk.positions['foot.L'], ankle1 = lastSit.fk.positions['foot.L'];
  ok(H._math.V.dist(ankle0, ankle1) < 0.005, 'feet stay planted through sit');
  const stand = H.sitStand(human, { direction: 'stand', seatHeight: 0.45 });
  near(stand.frames[stand.frames.length - 1].pose.root.position[2], human.restPelvisZ, 0.01, 'stand returns to standing pelvis');
  const lift = H.strainLift(human, { loadKg: 60 });
  const beatNames = [...new Set(lift.frames.map(f => f.beat))];
  assert.deepStrictEqual(beatNames, ['approach', 'crouch-grip', 'brace', 'drive', 'lockout']); checks++;
  ok(Math.max(...lift.frames.map(f => f.effort)) > 0.5, 'heavy lift reaches high effort');
  ok(lift.frames.some(f => Math.abs(f.tremor) > 0.0005), 'tremor under load present');
  ok(lift.frames[lift.frames.length - 1].pose.meta.face.browLower > 0.2, 'facial strain params emitted');
  const light = H.strainLift(human, { loadKg: 5 });
  ok(Math.max(...light.frames.map(f => f.effort)) < Math.max(...lift.frames.map(f => f.effort)),
    'effort scales with load');
}

/* ---- keyframe tracks ---- */
{
  const clip = {
    name: 'wave', duration: 2,
    tracks: {
      'upperArm.R': [[0, [0, 7, 0]], [1, [150, 20, 0]], [2, [0, 7, 0]]],
      'effort': [[0, 0], [2, 1]],
    },
  };
  const mid = H.sampleKeyframes(human, clip, 1);
  near(mid.joints['upperArm.R'][0], 150, 1e-9, 'keyframe hits key value');
  const quarter = H.sampleKeyframes(human, clip, 0.5);
  ok(quarter.joints['upperArm.R'][0] > 40 && quarter.joints['upperArm.R'][0] < 110,
    'keyframe eases between keys');
  near(quarter.meta.channels.effort, 0.125, 0.01, 'scalar channel sampled');
  ok(H.bakeClip(human, clip, 30).length === 61, 'clip bakes at fps');
}

/* ---- export + Bob debug preview ---- */
{
  const pose = H.standingPose(human);
  const exp = H.exportPose(human, pose);
  ok(exp.boneCount === 65 && exp.bones.length === 65, 'pose export complete: 65 bones');
  ok(exp.bones.every(b => b.position.length === 3 && b.quaternion.length === 4), 'export positions + quaternions');
  ok(exp.bones.every(b => Math.abs(Math.hypot(...b.quaternion) - 1) < 0.01), 'quaternions normalised');
  JSON.parse(JSON.stringify(exp)); checks++; // serialisable
  const pipe = H.bobSkeletonPreview(human, pose);
  ok(pipe.includes('DEBUG') && pipe.includes('NOT final skin'), 'Bob preview labelled debug-only');
  ok((pipe.match(/tube\(/g) || []).length >= 55, 'Bob preview has a capsule per bone');
  ok(pipe.includes('mat("skin"'), 'Bob preview carries skin material');
  /* gait pose also exports complete */
  const g = H.gait(human, { duration: 1 });
  ok(H.exportPose(human, g.frames[15].pose).bones.length === 65, 'gait pose export complete');
}

console.log('human system: ' + checks + ' checks passed');
console.log('1.75m adult: crown ' + rep.crownZ.toFixed(3) + 'm, shoulder ' + rep.shoulderBreadth.toFixed(3) +
  'm, leg ' + rep.legLength.toFixed(3) + 'm, arm ' + rep.armLength.toFixed(3) +
  'm, COM z ' + rep.com[2].toFixed(3) + 'm (' + (rep.com[2] / 1.75 * 100).toFixed(1) + '% stature)');
console.log('ALL HUMAN TESTS PASS');
