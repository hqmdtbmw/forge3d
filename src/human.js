'use strict';
/*
 * FORGE human system — anatomical parametric human, zero dependencies.
 *
 * Coordinate convention (matches scenes-bob/human.pipe / Bob):
 *   +x = subject's left, +y = behind the subject, +z = up.
 *   The subject faces -y. Forward travel therefore decreases y.
 *   Units are metres, angles are degrees unless a name says otherwise.
 *
 * This module is the *body truth* layer: skeleton, proportions, joint
 * limits, FK/IK, centre of mass, body-volume layers (muscle/fat/skin),
 * face/hand/foot landmarks, procedural animation, clothing shells, and
 * exporters (JSON pose + a DEBUG-ONLY Bob capsule skeleton preview).
 * It is not a skin mesh. Final realism needs skinning deformation over
 * these bones plus sculpted surface detail — see docs/HUMAN.md.
 *
 * Anatomy data (see docs/HUMAN.md for sources):
 *   segment lengths / mass fractions: de Leva (1996) adjustments of
 *   Zatsiorsky–Seluyanov segment parameters, adult male reference,
 *   expressed as fractions of stature so any height scales correctly.
 *   joint ranges: standard goniometry (AAOS / Norkin & White norms).
 *   head-unit canon: 7.5 heads for a realistic adult (not the 8-head
 *   fashion canon).
 */

/* ------------------------------------------------------------------ */
/* small math                                                          */
/* ------------------------------------------------------------------ */
const D2R = Math.PI / 180, R2D = 180 / Math.PI;
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const lerp = (a, b, t) => a + (b - a) * t;
const V = {
  add: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]],
  sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
  scale: (a, s) => [a[0] * s, a[1] * s, a[2] * s],
  dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
  cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
  len: a => Math.hypot(a[0], a[1], a[2]),
  norm: a => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; },
  dist: (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]),
  lerp: (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)],
};
/* 3x3 matrices, row-major arrays of 9 */
const M = {
  ident: () => [1, 0, 0, 0, 1, 0, 0, 0, 1],
  mul: (A, B) => {
    const o = new Array(9);
    for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++)
      o[r * 3 + c] = A[r * 3] * B[c] + A[r * 3 + 1] * B[3 + c] + A[r * 3 + 2] * B[6 + c];
    return o;
  },
  apply: (A, v) => [
    A[0] * v[0] + A[1] * v[1] + A[2] * v[2],
    A[3] * v[0] + A[4] * v[1] + A[5] * v[2],
    A[6] * v[0] + A[7] * v[1] + A[8] * v[2],
  ],
  rx: d => { const c = Math.cos(d * D2R), s = Math.sin(d * D2R); return [1, 0, 0, 0, c, -s, 0, s, c]; },
  ry: d => { const c = Math.cos(d * D2R), s = Math.sin(d * D2R); return [c, 0, s, 0, 1, 0, -s, 0, c]; },
  rz: d => { const c = Math.cos(d * D2R), s = Math.sin(d * D2R); return [c, -s, 0, s, c, 0, 0, 0, 1]; },
  /* axis-angle (axis need not be unit) */
  axis: (axis, d) => {
    const [x, y, z] = V.norm(axis), c = Math.cos(d * D2R), s = Math.sin(d * D2R), t = 1 - c;
    return [
      t * x * x + c, t * x * y - s * z, t * x * z + s * y,
      t * x * y + s * z, t * y * y + c, t * y * z - s * x,
      t * x * z - s * y, t * y * z + s * x, t * z * z + c,
    ];
  },
  quat: A => {
    const tr = A[0] + A[4] + A[8]; let w, x, y, z;
    if (tr > 0) { const s = Math.sqrt(tr + 1) * 2; w = s / 4; x = (A[7] - A[5]) / s; y = (A[2] - A[6]) / s; z = (A[3] - A[1]) / s; }
    else if (A[0] > A[4] && A[0] > A[8]) { const s = Math.sqrt(1 + A[0] - A[4] - A[8]) * 2; w = (A[7] - A[5]) / s; x = s / 4; y = (A[1] + A[3]) / s; z = (A[2] + A[6]) / s; }
    else if (A[4] > A[8]) { const s = Math.sqrt(1 + A[4] - A[0] - A[8]) * 2; w = (A[2] - A[6]) / s; x = (A[1] + A[3]) / s; y = s / 4; z = (A[5] + A[7]) / s; }
    else { const s = Math.sqrt(1 + A[8] - A[0] - A[4]) * 2; w = (A[3] - A[1]) / s; x = (A[2] + A[6]) / s; y = (A[5] + A[7]) / s; z = s / 4; }
    const l = Math.hypot(w, x, y, z) || 1; return [x / l, y / l, z / l, w / l]; // xyzw
  },
};
const EASING = {
  linear: t => t,
  easeIn: t => t * t,
  easeOut: t => 1 - (1 - t) * (1 - t),
  easeInOut: t => t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2,
  smoothstep: t => t * t * (3 - 2 * t),
  smootherstep: t => t * t * t * (t * (t * 6 - 15) + 10),
  easeOutBack: t => { const c = 1.70158; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); },
  sine: t => 0.5 - 0.5 * Math.cos(Math.PI * t),
};

/* ------------------------------------------------------------------ */
/* anatomical reference data (fractions of stature H)                  */
/* ------------------------------------------------------------------ */
const PROPORTIONS = {
  headUnits: 7.5,               // realistic adult canon
  headHeight: 0.133,            // 1/7.5
  eyeHeight: 0.931,
  chinHeight: 0.870,
  shoulderJointHeight: 0.818,   // acromion / glenohumeral centre
  shoulderBreadth: 0.220,       // biacromial, joint-centre to joint-centre 0.220
  chestBreadth: 0.174, chestDepth: 0.120,
  waistBreadth: 0.152, waistDepth: 0.108,
  hipJointHeight: 0.530,        // greater trochanter level
  hipBreadth: 0.108,            // hip joint-centre to joint-centre
  bitrochantericBreadth: 0.191,
  kneeHeight: 0.285,
  ankleHeight: 0.039,
  /* segment lengths (de Leva 1996, male) */
  segment: {
    head: 0.130, neck: 0.065, trunk: 0.300,
    upperArm: 0.188, forearm: 0.146, hand: 0.108,
    thigh: 0.245, shin: 0.246, foot: 0.152,
  },
  /* mass fractions of total body mass (de Leva 1996, male; sums to 1) */
  mass: {
    head: 0.0694, trunk: 0.4346,
    upperArm: 0.0271, forearm: 0.0162, hand: 0.0061,
    thigh: 0.1416, shin: 0.0433, foot: 0.0137,
  },
  /* segment centre-of-mass position from proximal end (de Leva) */
  comFraction: {
    head: 0.500, trunk: 0.448,
    upperArm: 0.436, forearm: 0.430, hand: 0.506,
    thigh: 0.433, shin: 0.433, foot: 0.429,
  },
  armSpan: 1.000,               // fingertip to fingertip ~= stature (Vitruvian, approx)
  interpupillary: 0.036,        // ~63 mm at 1.75 m
};

/* Joint limits in degrees, semantic axes:
 *   flexion:   + = flexion (forward/up for limbs, forward bend for spine),
 *              - = extension. Stored as [min,max] so extension is negative.
 *   abduction: + = away from midline (limbs) / lateral bend (spine),
 *              signed per side internally; range is [adduction, abduction].
 *   rotation:  + = external rotation (limbs) / axial twist (spine).
 * Values: AAOS / Norkin & White goniometric norms, healthy adult. */
const JOINT_LIMITS = {
  pelvis:    { flexion: [-30, 30],   abduction: [-20, 20],   rotation: [-30, 30] },
  spine:     { flexion: [-25, 45],   abduction: [-20, 20],   rotation: [-15, 15] },
  chest:     { flexion: [-20, 35],   abduction: [-18, 18],   rotation: [-25, 25] },
  upperChest:{ flexion: [-15, 25],   abduction: [-15, 15],   rotation: [-25, 25] },
  neck:      { flexion: [-45, 45],   abduction: [-40, 40],   rotation: [-70, 70] },
  head:      { flexion: [-30, 30],   abduction: [-25, 25],   rotation: [-45, 45] },
  jaw:       { flexion: [0, 35],     abduction: [-8, 8],     rotation: [0, 0] },
  eye:       { flexion: [-30, 30],   abduction: [-35, 35],   rotation: [0, 0] },
  clavicle:  { flexion: [-15, 25],   abduction: [-15, 30],   rotation: [-30, 30] },
  scapula:   { flexion: [-10, 20],   abduction: [-20, 20],   rotation: [-25, 25] },
  shoulder:  { flexion: [-60, 180],  abduction: [-30, 180],  rotation: [-90, 90] },
  elbow:     { flexion: [0, 150],    abduction: [-5, 5],     rotation: [-85, 85] }, // rotation = pronation/supination
  wrist:     { flexion: [-70, 80],   abduction: [-20, 30],   rotation: [-10, 10] },
  fingerBase:{ flexion: [-20, 90],   abduction: [-20, 20],   rotation: [-10, 10] },
  fingerMid: { flexion: [0, 105],    abduction: [-5, 5],     rotation: [0, 0] },
  fingerTip: { flexion: [0, 80],     abduction: [-5, 5],     rotation: [0, 0] },
  thumbBase: { flexion: [-20, 60],   abduction: [-10, 55],   rotation: [-45, 45] },
  thumbMid:  { flexion: [0, 80],     abduction: [-10, 10],   rotation: [-20, 20] },
  thumbTip:  { flexion: [0, 90],     abduction: [-5, 5],     rotation: [0, 0] },
  hip:       { flexion: [-30, 125],  abduction: [-25, 45],   rotation: [-45, 45] },
  knee:      { flexion: [0, 140],    abduction: [-5, 5],     rotation: [-10, 10] },
  ankle:     { flexion: [-45, 20],   abduction: [-30, 20],   rotation: [-15, 15] }, // +flexion = dorsiflexion
  toe:       { flexion: [-40, 70],   abduction: [-10, 10],   rotation: [0, 0] },
};

/* ------------------------------------------------------------------ */
/* skeleton construction                                               */
/* ------------------------------------------------------------------ */
const FINGERS = ['thumb', 'index', 'middle', 'ring', 'little'];
/* finger segment lengths as fractions of hand length (proximal/mid/distal).
 * Middle finger total = 0.49 of hand; palm (wrist->knuckle) = 0.51. */
const FINGER_RATIOS = {
  thumb:  [0.30, 0.22, 0.18],   // metacarpal + proximal + distal
  index:  [0.20, 0.13, 0.10],
  middle: [0.22, 0.15, 0.12],
  ring:   [0.21, 0.14, 0.11],
  little: [0.16, 0.10, 0.08],
};
const TOE_RATIOS = [0.26, 0.22, 0.20, 0.17, 0.14]; // toe chain length / foot length, hallux..5th
const TOE_SUBSEGMENTS = [ // proximal/middle/distal shares of each toe chain
  [0.58, 0, 0.42], [0.45, 0.30, 0.25], [0.45, 0.30, 0.25], [0.45, 0.30, 0.25], [0.50, 0.28, 0.22],
];

function createHuman(opts) {
  opts = opts || {};
  const H = opts.height || 1.75;
  const sex = opts.sex || 'male';
  /* female reference adjustments (de Leva female + breadth norms) */
  const fem = sex === 'female';
  const P = JSON.parse(JSON.stringify(PROPORTIONS));
  if (fem) {
    P.shoulderBreadth = 0.205; P.hipBreadth = 0.116; P.bitrochantericBreadth = 0.198;
    P.mass = { head: 0.0668, trunk: 0.4258, upperArm: 0.0255, forearm: 0.0138, hand: 0.0056, thigh: 0.1478, shin: 0.0481, foot: 0.0129 };
  }
  const human = {
    height: H, sex,
    massKg: opts.massKg || (fem ? 62 : 72),
    bodyFat: opts.bodyFat !== undefined ? opts.bodyFat : (fem ? 0.24 : 0.15), // fraction
    muscularity: opts.muscularity !== undefined ? opts.muscularity : 0.5,     // 0..1
    proportions: P,
    bones: [], boneByName: {},
  };
  const seg = P.segment;
  const bones = [];
  function bone(name, parent, offset, o) {
    o = o || {};
    const b = {
      name, parent: parent || null,
      offset: offset,                       // rest offset from parent joint, metres
      length: o.length || V.len(offset),    // this bone's segment length (to its child/end)
      limits: JOINT_LIMITS[o.joint || 'spine'],
      jointType: o.joint || 'spine',
      side: o.side || null,                 // 'L' | 'R' | null
      flexSign: o.flexSign !== undefined ? o.flexSign : 1,
      massKey: o.massKey || null,
      endOffset: o.endOffset || null,       // segment end if no single child defines it
    };
    bones.push(b); return b;
  }
  const h = f => f * H;
  /* --- core: pelvis -> spine -> chest -> upperChest -> neck -> head --- */
  const pelvisZ = h(P.hipJointHeight + 0.012);
  bone('pelvis', null, [0, 0, pelvisZ], { joint: 'pelvis', length: h(0.075), massKey: 'trunkPelvis' });
  bone('spine', 'pelvis', [0, h(0.004), h(0.072)], { joint: 'spine', length: h(0.072), massKey: 'trunkSpine' });
  bone('chest', 'spine', [0, h(0.002), h(0.072)], { joint: 'chest', length: h(0.067), massKey: 'trunkChest' });
  bone('upperChest', 'chest', [0, 0, h(0.067)], { joint: 'upperChest', length: h(0.052), massKey: 'trunkUpper' });
  bone('neck', 'upperChest', [0, h(-0.002), h(0.052)], { joint: 'neck', length: h(seg.neck), massKey: 'trunkNeck' });
  bone('head', 'neck', [0, h(-0.004), h(seg.neck)], {
    joint: 'head', length: h(seg.head), massKey: 'head',
    endOffset: [0, h(0.006), h(seg.head)], // crown
  });
  bone('jaw', 'head', [0, h(-0.020), h(-0.035)], { joint: 'jaw', length: h(0.045), flexSign: -1 });
  for (const s of ['L', 'R']) {
    const sx = s === 'L' ? 1 : -1;
    bone('eye.' + s, 'head', [sx * h(P.interpupillary / 2), h(-0.046), h(0.061)],
      { joint: 'eye', side: s, length: h(0.024), endOffset: [0, h(-0.024), 0] });
  }
  /* --- arms + legs, both sides --- */
  for (const s of ['L', 'R']) {
    const sx = s === 'L' ? 1 : -1; // +x is subject's left
    bone('clavicle.' + s, 'upperChest', [sx * h(0.035), h(-0.010), h(0.045)],
      { joint: 'clavicle', side: s, length: h(0.085) });
    bone('scapula.' + s, 'upperChest', [sx * h(0.055), h(0.045), h(0.040)],
      { joint: 'scapula', side: s, length: h(0.090) });
    bone('upperArm.' + s, 'clavicle.' + s, [sx * h(P.shoulderBreadth / 2 - 0.035), h(0.004), h(0.018)],
      { joint: 'shoulder', side: s, length: h(seg.upperArm), massKey: 'upperArm', flexSign: -1 });
    bone('forearm.' + s, 'upperArm.' + s, [sx * h(0.012), 0, -h(seg.upperArm)],
      { joint: 'elbow', side: s, length: h(seg.forearm), massKey: 'forearm', flexSign: -1 });
    bone('hand.' + s, 'forearm.' + s, [sx * h(0.004), 0, -h(seg.forearm)],
      { joint: 'wrist', side: s, length: h(seg.hand), massKey: 'hand', flexSign: -1,
        endOffset: [0, 0, -h(seg.hand)] });
    /* fingers: base offsets across the knuckle line; thumb set forward/inward */
    const handLen = h(seg.hand), palmLen = handLen * 0.51;
    const knuckleX = { index: 0.030, middle: 0.010, ring: -0.010, little: -0.028 }; // metres at 1.75, scaled below
    const kScale = H / 1.75;
    for (const f of FINGERS) {
      const ratios = FINGER_RATIOS[f];
      let parent, off;
      if (f === 'thumb') {
        parent = 'hand.' + s;
        off = [sx * -0.034 * kScale, -0.020 * kScale, -handLen * 0.30];
      } else {
        parent = 'hand.' + s;
        off = [sx * knuckleX[f] * kScale, -0.004 * kScale, -palmLen];
      }
      const jointTypes = f === 'thumb' ? ['thumbBase', 'thumbMid', 'thumbTip'] : ['fingerBase', 'fingerMid', 'fingerTip'];
      const segNames = ['1', '2', '3'];
      for (let i = 0; i < 3; i++) {
        const nm = f + segNames[i] + '.' + s;
        bone(nm, parent, off, {
          joint: jointTypes[i], side: s, length: handLen * ratios[i], flexSign: -1,
          endOffset: i === 2 ? [0, 0, -handLen * ratios[i]] : null,
        });
        parent = nm; off = [0, 0, -handLen * ratios[i]];
      }
    }
    /* leg */
    bone('thigh.' + s, 'pelvis', [sx * h(P.hipBreadth / 2), 0, -h(0.012)],
      { joint: 'hip', side: s, length: h(seg.thigh), massKey: 'thigh', flexSign: -1 });
    bone('shin.' + s, 'thigh.' + s, [sx * h(0.004), h(0.002), -h(seg.thigh)],
      { joint: 'knee', side: s, length: h(seg.shin), massKey: 'shin', flexSign: 1 }); // knee flexes backward
    bone('foot.' + s, 'shin.' + s, [0, h(0.004), -h(seg.shin)],
      { joint: 'ankle', side: s, length: h(seg.foot), massKey: 'foot', flexSign: 1,
        endOffset: [0, -h(seg.foot * 0.77), -h(P.ankleHeight)] }); // toe tip
    const footLen = h(seg.foot);
    const toeX = [0.032, 0.012, -0.006, -0.022, -0.036]; // hallux medial (toward midline = -sx)
    for (let i = 0; i < 5; i++) {
      bone('toe' + (i + 1) + '.' + s, 'foot.' + s,
        [sx * -toeX[i] * kScale, -footLen * 0.52, -h(P.ankleHeight) + 0.012 * kScale],
        { joint: 'toe', side: s, length: footLen * TOE_RATIOS[i], flexSign: 1,
          endOffset: [0, -footLen * TOE_RATIOS[i], -0.008 * kScale] });
    }
  }
  human.bones = bones;
  for (const b of bones) human.boneByName[b.name] = b;
  human.boneCount = bones.length;
  human.restPelvisZ = pelvisZ;
  return human;
}

/* ------------------------------------------------------------------ */
/* poses, joint limits, forward kinematics                             */
/* ------------------------------------------------------------------ */
/* A pose: { root:{position:[x,y,z], rotation:[flex,abd,rot]},
 *           joints:{ boneName:[flexion,abduction,rotation] },
 *           ik:{ boneName:[x,y,z] }  // world targets overriding FK for
 *                                    // that joint (elbow/knee/wrist/ankle)
 *           meta:{...} }
 * Missing joints are 0 (anatomical standing, arms at sides). */
function standingPose(human, opts) {
  opts = opts || {};
  const joints = {};
  for (const s of ['L', 'R']) {
    joints['upperArm.' + s] = [0, 7, 0];       // arms hang slightly away from trunk
    joints['forearm.' + s] = [8, 0, 0];        // natural slight elbow bend
    joints['hand.' + s] = [0, 0, 0];
    for (const f of FINGERS) for (let i = 1; i <= 3; i++)
      joints[f + i + '.' + s] = [f === 'thumb' ? 10 : 14, 0, 0]; // relaxed curl
  }
  return {
    root: { position: opts.position || [0, 0, human.restPelvisZ], rotation: opts.rotation || [0, 0, 0] },
    joints, ik: {}, meta: { name: 'standing' },
  };
}
function clonePose(p) { return JSON.parse(JSON.stringify(p)); }

/* Clamp every joint to its anatomical range; report (never hide) violations. */
function clampPose(human, pose) {
  const out = clonePose(pose), violations = [];
  const axes = ['flexion', 'abduction', 'rotation'];
  for (const [name, ang] of Object.entries(out.joints || {})) {
    const b = human.boneByName[name];
    if (!b) { violations.push({ bone: name, axis: 'existence', value: null, limit: null, message: 'unknown bone "' + name + '"' }); continue; }
    for (let i = 0; i < 3; i++) {
      const [lo, hi] = b.limits[axes[i]];
      if (ang[i] < lo || ang[i] > hi) {
        violations.push({ bone: name, axis: axes[i], value: ang[i], limit: [lo, hi],
          message: name + ' ' + axes[i] + ' ' + ang[i].toFixed(1) + 'deg outside [' + lo + ',' + hi + ']' });
        ang[i] = clamp(ang[i], lo, hi);
      }
    }
  }
  return { pose: out, violations };
}
function checkPose(human, pose) { return clampPose(human, pose).violations; }

/* semantic joint angles -> rotation matrix.
 * flexion rotates about the mediolateral (x) axis; flexSign encodes
 * whether the segment points up (spine/head, +) or down (limbs, -) and
 * knee/ankle/toe special cases. Abduction rotates about the
 * anteroposterior (y) axis, mirrored per side so + is always away from
 * the midline. Rotation is about the segment's long axis (z in rest). */
function jointMatrix(bone, ang) {
  const [flex, abd, rot] = ang || [0, 0, 0];
  const sideSign = bone.side === 'R' ? -1 : 1;
  let m = M.rx(bone.flexSign * flex);
  m = M.mul(m, M.ry(-sideSign * abd * (bone.flexSign < 0 ? 1 : -1)));
  m = M.mul(m, M.rz(sideSign * rot));
  return m;
}

/* Forward kinematics. Returns { positions, orientations, ends } keyed by
 * bone name. IK targets in pose.ik override the named joint's world
 * position (its children then follow from that point); two-bone chains
 * should be solved with solveTwoBoneIK first so mid-joint + end agree. */
function forwardKinematics(human, pose) {
  const positions = {}, orientations = {}, ends = {};
  const rootPos = (pose.root && pose.root.position) || [0, 0, human.restPelvisZ];
  const rootRot = (pose.root && pose.root.rotation) || [0, 0, 0];
  for (const b of human.bones) {
    let pos, orient;
    if (!b.parent) {
      pos = rootPos.slice();
      orient = jointMatrix(b, rootRot);
    } else {
      const pOrient = orientations[b.parent];
      pos = V.add(positions[b.parent], M.apply(pOrient, b.offset));
      orient = M.mul(pOrient, jointMatrix(b, (pose.joints || {})[b.name]));
    }
    if (pose.ik && pose.ik[b.name]) pos = pose.ik[b.name].slice();
    positions[b.name] = pos;
    orientations[b.name] = orient;
    ends[b.name] = b.endOffset ? V.add(pos, M.apply(orient, b.endOffset)) : null;
  }
  /* segment end = first child's joint when no explicit endOffset */
  for (const b of human.bones) {
    if (!ends[b.name]) {
      const child = human.bones.find(c => c.parent === b.name);
      ends[b.name] = child ? positions[child.name].slice()
        : V.add(positions[b.name], [0, 0, -b.length]);
    }
  }
  return { positions, orientations, ends };
}

/* ------------------------------------------------------------------ */
/* two-bone IK (analytic, law of cosines)                              */
/* ------------------------------------------------------------------ */
/* root -> mid (len a) -> end (len b), reach target, bend toward pole.
 * Returns exact joint positions; endError is 0 for reachable targets,
 * and the shortfall (metres) when the target is out of reach. */
function solveTwoBoneIK(root, target, lenA, lenB, pole) {
  const toT = V.sub(target, root);
  const distRaw = V.len(toT);
  const maxReach = lenA + lenB, minReach = Math.abs(lenA - lenB);
  const dist = clamp(distRaw, Math.max(minReach, 1e-6), maxReach - 1e-9);
  const dir = distRaw > 1e-9 ? V.scale(toT, 1 / distRaw) : [0, -1, 0];
  const end = V.add(root, V.scale(dir, dist));
  /* distance from root to the mid joint's projection on root->end axis */
  const x = (lenA * lenA - lenB * lenB + dist * dist) / (2 * dist);
  const hgt = Math.sqrt(Math.max(0, lenA * lenA - x * x));
  let poleDir = V.sub(pole || [0, -1, 0], V.scale(dir, V.dot(pole || [0, -1, 0], dir)));
  if (V.len(poleDir) < 1e-6) poleDir = V.cross(dir, [0, 0, 1]);
  if (V.len(poleDir) < 1e-6) poleDir = V.cross(dir, [1, 0, 0]);
  poleDir = V.norm(poleDir);
  const mid = V.add(V.add(root, V.scale(dir, x)), V.scale(poleDir, hgt));
  const cosElbow = clamp((lenA * lenA + lenB * lenB - dist * dist) / (2 * lenA * lenB), -1, 1);
  return {
    root: root.slice(), mid, end,
    endError: Math.abs(distRaw - dist),
    reachable: distRaw <= maxReach && distRaw >= minReach,
    bendAngle: 180 - Math.acos(cosElbow) * R2D, // 0 = straight
    lengths: [lenA, lenB],
  };
}
/* Convenience: IK for a named chain in a posed human.
 * chain: 'arm.L' | 'arm.R' | 'leg.L' | 'leg.R' (or explicit bone names). */
function limbIK(human, pose, chain, target, pole) {
  const fk = forwardKinematics(human, pose);
  const map = {
    'arm.L': ['upperArm.L', 'forearm.L', 'hand.L'], 'arm.R': ['upperArm.R', 'forearm.R', 'hand.R'],
    'leg.L': ['thigh.L', 'shin.L', 'foot.L'], 'leg.R': ['thigh.R', 'shin.R', 'foot.R'],
  };
  const names = map[chain] || chain;
  const root = fk.positions[names[0]];
  const lenA = human.boneByName[names[0]].length;
  const lenB = human.boneByName[names[1]].length;
  const defaultPole = chain.indexOf('leg') === 0 ? [0, -1, 0.15] : [0, 1, -0.35]; // knees forward, elbows back/down
  const sol = solveTwoBoneIK(root, target, lenA, lenB, pole || defaultPole);
  const out = clonePose(pose);
  out.ik = out.ik || {};
  out.ik[names[1]] = sol.mid;
  out.ik[names[2]] = sol.end;
  return { pose: out, solution: sol, joints: names };
}

/* ------------------------------------------------------------------ */
/* centre of mass + balance                                            */
/* ------------------------------------------------------------------ */
const TRUNK_MASS_SPLIT = { trunkPelvis: 0.22, trunkSpine: 0.24, trunkChest: 0.26, trunkUpper: 0.20, trunkNeck: 0.08 };
function segmentMasses(human) {
  const m = human.proportions.mass, out = {};
  for (const b of human.bones) {
    if (!b.massKey) { out[b.name] = 0; continue; }
    if (TRUNK_MASS_SPLIT[b.massKey] !== undefined) out[b.name] = m.trunk * TRUNK_MASS_SPLIT[b.massKey];
    else out[b.name] = m[b.massKey] || 0;
  }
  return out;
}
function centreOfMass(human, pose, fk) {
  fk = fk || forwardKinematics(human, pose);
  const masses = segmentMasses(human);
  const comFrac = human.proportions.comFraction;
  let total = 0; const acc = [0, 0, 0]; const segments = {};
  for (const b of human.bones) {
    const mass = masses[b.name];
    if (!mass) continue;
    const key = b.massKey.indexOf('trunk') === 0 ? 'trunk' : b.massKey;
    const f = comFrac[key] !== undefined ? comFrac[key] : 0.45;
    const c = V.lerp(fk.positions[b.name], fk.ends[b.name], f);
    segments[b.name] = { mass, com: c };
    total += mass;
    acc[0] += c[0] * mass; acc[1] += c[1] * mass; acc[2] += c[2] * mass;
  }
  return { com: V.scale(acc, 1 / total), totalMassFraction: total, segments };
}
/* Foot sole rectangle (heel/toe, width) in world XY for one foot. */
function footSole(human, fk, side, pitchDeg, soleZ) {
  const ankle = fk.positions['foot.' + side];
  const H = human.height, footLen = human.proportions.segment.foot * H;
  const heelBack = footLen * 0.23, toeFwd = footLen * 0.77, halfW = 0.045 * H / 1.75;
  const pitch = (pitchDeg || 0) * D2R; // + = toe down
  const fwd = [0, -Math.cos(pitch), -Math.sin(pitch)];   // toward toes
  const up = [0, Math.sin(pitch), Math.cos(pitch)];
  const ankleH = human.proportions.ankleHeight * H;
  const origin = V.sub(ankle, V.scale(up, ankleH));       // sole point under ankle
  if (soleZ !== undefined) origin[2] = soleZ;
  const heel = V.add(origin, V.scale(fwd, -heelBack));
  const toe = V.add(origin, V.scale(fwd, toeFwd));
  const corners = [];
  for (const p of [heel, toe]) for (const sx of [-1, 1])
    corners.push([p[0] + sx * halfW, p[1], Math.max(0, p[2])]);
  return { ankle: ankle.slice(), heel, toe, origin, corners, pitchDeg: pitchDeg || 0 };
}
function convexHull(points) {
  const pts = points.map(p => [p[0], p[1]]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (pts.length < 3) return pts;
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const lower = [], upper = [];
  for (const p of pts) {
    while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], p) <= 0) lower.pop();
    lower.push(p);
  }
  for (let i = pts.length - 1; i >= 0; i--) {
    const p = pts[i];
    while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], p) <= 0) upper.pop();
    upper.push(p);
  }
  lower.pop(); upper.pop();
  return lower.concat(upper);
}
function pointInPolygon(pt, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
    if (((yi > pt[1]) !== (yj > pt[1])) && pt[0] < (xj - xi) * (pt[1] - yi) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}
function distToPolygon(pt, poly) {
  let best = Infinity;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const a = poly[j], b = poly[i];
    const ab = [b[0] - a[0], b[1] - a[1]];
    const t = clamp(((pt[0] - a[0]) * ab[0] + (pt[1] - a[1]) * ab[1]) / (ab[0] * ab[0] + ab[1] * ab[1] || 1), 0, 1);
    best = Math.min(best, Math.hypot(pt[0] - (a[0] + ab[0] * t), pt[1] - (a[1] + ab[1] * t)));
  }
  return best;
}
/* Balance: is the COM ground projection inside the support polygon?
 * contacts: array of sole corner arrays (default: both feet from FK). */
function balanceCheck(human, pose, opts) {
  opts = opts || {};
  const fk = opts.fk || forwardKinematics(human, pose);
  const { com } = centreOfMass(human, pose, fk);
  let corners = opts.corners;
  if (!corners) {
    corners = [];
    for (const s of (opts.feet || ['L', 'R']))
      corners = corners.concat(footSole(human, fk, s, (opts.pitch || {})[s], opts.soleZ).corners);
  }
  const polygon = convexHull(corners);
  const proj = [com[0], com[1]];
  const inside = polygon.length >= 3 && pointInPolygon(proj, polygon);
  const margin = polygon.length >= 3 ? distToPolygon(proj, polygon) * (inside ? 1 : -1) : -Infinity;
  return { com, projection: proj, supportPolygon: polygon, inside, margin };
}
/* Ground-contact solve: shift root vertically (and optionally replant
 * feet by IK) so the lowest sole point sits exactly on groundZ.
 * Returns a corrected pose; never leaves a foot below ground. */
function solveGroundContact(human, pose, opts) {
  opts = opts || {};
  const groundZ = opts.groundZ || 0;
  const out = clonePose(pose);
  let fk = forwardKinematics(human, out);
  let lowest = Infinity;
  for (const s of ['L', 'R']) {
    const sole = footSole(human, fk, s, (opts.pitch || {})[s]);
    lowest = Math.min(lowest, sole.heel[2], sole.toe[2]);
  }
  const lift = groundZ - lowest;
  if (Math.abs(lift) > 1e-9) {
    out.root.position[2] += lift;
    if (out.ik) for (const k of Object.keys(out.ik)) out.ik[k][2] += lift;
    fk = forwardKinematics(human, out);
  }
  const soles = { L: footSole(human, fk, 'L', (opts.pitch || {}).L), R: footSole(human, fk, 'R', (opts.pitch || {}).R) };
  return { pose: out, lift, soles, lowestSoleZ: Math.min(soles.L.heel[2], soles.L.toe[2], soles.R.heel[2], soles.R.toe[2]) };
}

/* ------------------------------------------------------------------ */
/* body layers: muscle / fat / skin volume                             */
/* ------------------------------------------------------------------ */
/* Base ellipsoid radii [rx (side), ry (front-back)] in metres at
 * H=1.75, bodyFat 15%, muscularity 0.5, plus how strongly fat and
 * muscle scale each segment, and where the muscle belly bulges
 * (fraction along segment). Fat deposits preferentially on trunk,
 * hip, thigh, upper arm; almost none on head/hands/feet/shin front.
 * Muscle belly position is real anatomy: biceps/quad proximal,
 * calf (gastrocnemius) at ~1/3 down the shin, forearm flexors proximal. */
const SEGMENT_VOLUME = {
  pelvis:    { r: [0.160, 0.112], fat: 1.00, muscle: 0.35, bulgeAt: 0.55, bulge: 0.06, shape: 'ellipsoid' },
  spine:     { r: [0.142, 0.098], fat: 1.05, muscle: 0.30, bulgeAt: 0.50, bulge: 0.03, shape: 'ellipsoid' },
  chest:     { r: [0.168, 0.112], fat: 0.70, muscle: 0.55, bulgeAt: 0.45, bulge: 0.07, shape: 'ellipsoid' },
  upperChest:{ r: [0.172, 0.104], fat: 0.55, muscle: 0.65, bulgeAt: 0.40, bulge: 0.08, shape: 'ellipsoid' },
  neck:      { r: [0.056, 0.060], fat: 0.45, muscle: 0.55, bulgeAt: 0.50, bulge: 0.04, shape: 'capsule' },
  head:      { r: [0.088, 0.102], fat: 0.06, muscle: 0.02, bulgeAt: 0.50, bulge: 0.00, shape: 'ellipsoid' },
  upperArm:  { r: [0.056, 0.054], fat: 0.75, muscle: 1.00, bulgeAt: 0.38, bulge: 0.16, shape: 'capsule' },
  forearm:   { r: [0.046, 0.044], fat: 0.45, muscle: 0.80, bulgeAt: 0.30, bulge: 0.18, shape: 'capsule' },
  hand:      { r: [0.043, 0.019], fat: 0.15, muscle: 0.25, bulgeAt: 0.45, bulge: 0.05, shape: 'ellipsoid' },
  thigh:     { r: [0.084, 0.090], fat: 0.85, muscle: 0.95, bulgeAt: 0.36, bulge: 0.14, shape: 'capsule' },
  shin:      { r: [0.057, 0.062], fat: 0.40, muscle: 0.85, bulgeAt: 0.32, bulge: 0.20, shape: 'capsule' },
  foot:      { r: [0.046, 0.055], fat: 0.15, muscle: 0.20, bulgeAt: 0.40, bulge: 0.04, shape: 'ellipsoid' },
  clavicle:  { r: [0.052, 0.048], fat: 0.35, muscle: 0.70, bulgeAt: 0.30, bulge: 0.12, shape: 'capsule' }, // deltoid cap
};
function volumeKey(boneName) {
  const base = boneName.replace(/\.[LR]$/, '');
  if (SEGMENT_VOLUME[base]) return base;
  if (/^(thumb|index|middle|ring|little)/.test(base)) return 'finger';
  if (/^toe/.test(base)) return 'toe';
  return null;
}
/* Per-bone body volume: capsule/ellipsoid radii along the segment
 * (proximal / belly / distal), scaled by height, body fat, muscularity.
 * This is the surface a skinning layer wraps; radii here are skin surface. */
function bodyVolumes(human) {
  const k = human.height / 1.75;
  const fatDelta = (human.bodyFat - 0.15) / 0.15;      // -1 at 0% .. +1.67 at 40%
  const muscDelta = (human.muscularity - 0.5) * 2;     // -1 .. +1
  const out = {};
  for (const b of human.bones) {
    const key = volumeKey(b.name);
    if (!key) continue;
    let spec;
    if (key === 'finger') spec = { r: [0.0095, 0.0090], fat: 0.20, muscle: 0.15, bulgeAt: 0.40, bulge: 0.05, shape: 'capsule' };
    else if (key === 'toe') spec = { r: [0.011, 0.010], fat: 0.15, muscle: 0.10, bulgeAt: 0.35, bulge: 0.04, shape: 'capsule' };
    else spec = SEGMENT_VOLUME[key];
    const scale = (1 + 0.16 * fatDelta * spec.fat) * (1 + 0.13 * muscDelta * spec.muscle);
    const taper = key === 'forearm' || key === 'shin' ? 0.62
      : key === 'thigh' || key === 'upperArm' ? 0.72
      : key === 'finger' || key === 'toe' ? 0.80 : 0.92;
    const rx = spec.r[0] * k * scale, ry = spec.r[1] * k * scale;
    out[b.name] = {
      shape: spec.shape,
      radii: {
        proximal: [rx, ry],
        belly: [rx * (1 + spec.bulge), ry * (1 + spec.bulge)],
        distal: [rx * taper, ry * taper],
      },
      bulgeAt: spec.bulgeAt,
      length: b.length,
      /* muscle vs fat share of the cross-section, for deformation rules
       * (muscle firms/shortens on contraction, fat jiggles/lags) */
      muscleShare: clamp(0.35 + 0.45 * human.muscularity - 0.55 * (human.bodyFat - 0.15), 0.05, 0.9),
      fatShare: clamp(human.bodyFat * (0.5 + spec.fat), 0.01, 0.75),
    };
  }
  return out;
}

/* Skin PBR specification. Real skin: subsurface scattering (red-heavy
 * radius ~1-4mm effective in path tracers), pore-scale bump, roughness
 * zones (oily T-zone glossier, cheeks matte, lips semi-gloss, palms/
 * soles thick matte), specular F0 ~0.028 (IOR 1.4). Emits Bob mat()
 * strings in the exact syntax scenes-bob/human.pipe already uses. */
function skinSpec(human, opts) {
  opts = opts || {};
  const tone = opts.tone || [0.40, 0.255, 0.17];       // linear-ish albedo, deep brown reference
  const zones = {
    face:   { roughness: 0.46, subsurface: 0.75, sssRadius: [0.010, 0.004, 0.002], poreScale: 900, poreBump: 0.18 },
    tZone:  { roughness: 0.34, subsurface: 0.70, sssRadius: [0.009, 0.004, 0.002], poreScale: 1100, poreBump: 0.14 },
    cheek:  { roughness: 0.50, subsurface: 0.80, sssRadius: [0.011, 0.005, 0.002], poreScale: 800, poreBump: 0.20 },
    lips:   { roughness: 0.36, subsurface: 0.55, sssRadius: [0.006, 0.003, 0.0015], poreScale: 1400, poreBump: 0.10, clearcoat: 0.5 },
    ears:   { roughness: 0.48, subsurface: 0.95, sssRadius: [0.013, 0.006, 0.003], poreScale: 700, poreBump: 0.16 },
    body:   { roughness: 0.54, subsurface: 0.65, sssRadius: [0.009, 0.004, 0.002], poreScale: 650, poreBump: 0.22 },
    palms:  { roughness: 0.68, subsurface: 0.40, sssRadius: [0.007, 0.003, 0.0015], poreScale: 500, poreBump: 0.30 },
    soles:  { roughness: 0.74, subsurface: 0.30, sssRadius: [0.006, 0.003, 0.0015], poreScale: 420, poreBump: 0.38 },
  };
  const fmt = v => '(' + v.map(x => +x.toFixed(4)).join(', ') + ')';
  function bobMat(zone, color) {
    const z = zones[zone] || zones.body;
    let s = 'mat("skin", color=' + fmt(color || tone) +
      ', roughness=' + z.roughness + ', rough_var=0.45, wear=0.15' +
      ', subsurface=' + z.subsurface + ', sss_radius=' + fmt(z.sssRadius) +
      ', sss_color=(0.62, 0.28, 0.18)' +
      ', shader="noise", scale=' + z.poreScale + ', bump=' + z.poreBump;
    if (z.clearcoat) s += ', clearcoat=' + z.clearcoat;
    return s + ')';
  }
  return {
    tone, zones, bobMat,
    ior: 1.4, specularF0: 0.028,
    bob: { face: bobMat('face'), body: bobMat('body'), lips: bobMat('lips', [0.36, 0.19, 0.15]), palms: bobMat('palms') },
    truth: 'SSS glow through ears/fingers/nostrils; gloss only where oil/sweat lives (T-zone, lips); pore bump at mm scale breaks specular into skin, never plastic',
  };
}

/* Hair specification: scalp density ~100k-150k strands, strand diameter
 * 50-100um (coily hair elliptical cross-section), style parameters that
 * map onto Bob fur() (proven in human.pipe) now and strand groom later. */
function hairSpec(human, opts) {
  opts = opts || {};
  const style = opts.style || 'short-coily';
  const styles = {
    'short-coily': { length: 0.016, density: 2.2, thick: 0.00055, curl: 0.85, clump: 0.65, lift: 0.55 },
    'buzz':        { length: 0.006, density: 2.6, thick: 0.0005,  curl: 0.85, clump: 0.4,  lift: 0.3 },
    'afro':        { length: 0.055, density: 1.6, thick: 0.0006,  curl: 0.95, clump: 0.8,  lift: 0.9 },
    'waves':       { length: 0.028, density: 2.0, thick: 0.00055, curl: 0.45, clump: 0.7,  lift: 0.35 },
    'long-straight':{ length: 0.32, density: 1.4, thick: 0.0007,  curl: 0.08, clump: 0.55, lift: 0.12 },
    'bald':        { length: 0.0,   density: 0.0, thick: 0.0,     curl: 0.0,  clump: 0.0,  lift: 0.0 },
  };
  const p = Object.assign({}, styles[style] || styles['short-coily'], opts.params || {});
  const color = opts.color || [0.045, 0.038, 0.033];
  const fmt = v => '(' + v.map(x => +x.toFixed(4)).join(', ') + ')';
  return {
    style, params: p, color,
    strandCount: Math.round(120000 * (p.density / 2.2)),
    strandDiameter: p.thick * 2,
    hairline: { foreheadHeight: 0.055 * human.height / 1.75, templeRecession: opts.templeRecession || 0.15, napeHeight: 0.035 },
    bobMat: 'mat("hair", color=' + fmt(color) + ', roughness=0.55, sheen=0.35, rough_var=0.4)',
    bobFur: p.length > 0
      ? 'fur(length=' + p.length + ', density=' + p.density + ', thick=' + p.thick +
        ', lift=' + p.lift + ', clump=' + p.clump + ', curl=' + p.curl + ', jitter=0.6, lie=(0, 0.25, -1), color=' +
        fmt(color) + ', tip=' + fmt(color.map(c => Math.min(1, c * 1.9 + 0.02))) + ')'
      : null,
    truth: 'individual strands with clumping and flyaways; hairline is a soft density falloff, never a hard cap edge',
  };
}

/* Face landmarks: classical proportions, measured values.
 * Face thirds: hairline-brow / brow-noseBase / noseBase-chin ~equal.
 * Eye width = 1/5 face width; intercanthal distance = one eye width;
 * nose width = intercanthal; mouth width = 1.5x nose width.
 * Coordinates are metres in head-local space (origin at head joint,
 * facing -y), scaled to this human. */
function faceLandmarks(human) {
  const k = human.height / 1.75;
  const faceW = 0.152 * k, eyeW = faceW / 5;
  const ipd = human.proportions.interpupillary * human.height;
  const lm = {
    faceWidth: faceW, eyeWidth: eyeW, interpupillary: ipd,
    noseWidth: eyeW, mouthWidth: eyeW * 1.5,
    thirds: { upper: 0.062 * k, middle: 0.060 * k, lower: 0.061 * k },
    /* head-local landmark points [x,y,z] */
    points: {
      crown: [0, 0.006 * k, 0.228 * k],
      hairline: [0, -0.082 * k, 0.178 * k],
      browL: [0.034 * k, -0.090 * k, 0.117 * k], browR: [-0.034 * k, -0.090 * k, 0.117 * k],
      eyeL: [ipd / 2, -0.088 * k, 0.107 * k], eyeR: [-ipd / 2, -0.088 * k, 0.107 * k],
      noseBridge: [0, -0.094 * k, 0.108 * k],
      noseTip: [0, -0.116 * k, 0.062 * k],
      noseBase: [0, -0.102 * k, 0.045 * k],
      nostrilL: [eyeW / 2, -0.104 * k, 0.046 * k], nostrilR: [-eyeW / 2, -0.104 * k, 0.046 * k],
      mouthL: [eyeW * 0.75, -0.088 * k, 0.004 * k], mouthR: [-eyeW * 0.75, -0.088 * k, 0.004 * k],
      upperLip: [0, -0.096 * k, 0.010 * k], lowerLip: [0, -0.094 * k, -0.008 * k],
      chin: [0, -0.078 * k, -0.058 * k],
      jawAngleL: [0.062 * k, 0.010 * k, -0.030 * k], jawAngleR: [-0.062 * k, 0.010 * k, -0.030 * k],
      cheekL: [0.068 * k, -0.062 * k, 0.055 * k], cheekR: [-0.068 * k, -0.062 * k, 0.055 * k],
      earL: [0.088 * k, 0.008 * k, 0.085 * k], earR: [-0.088 * k, 0.008 * k, 0.085 * k],
      templeL: [0.072 * k, -0.055 * k, 0.140 * k], templeR: [-0.072 * k, -0.055 * k, 0.140 * k],
    },
    eye: { irisDiameter: 0.012 * k, pupilDiameter: 0.004 * k, eyeballRadius: 0.012 * k, lidOpening: 0.010 * k },
    ear: { height: 0.062 * k, width: 0.034 * k },
  };
  return lm;
}

/* Hand specification + grip poses (finger joint flexion degrees). */
const GRIP_POSES = {
  open:      { thumb: [5, 5, 5],    index: [2, 2, 2],    middle: [2, 2, 2],    ring: [2, 2, 2],    little: [2, 2, 2],    opposition: 0.1 },
  relaxed:   { thumb: [15, 15, 10], index: [25, 30, 18], middle: [28, 34, 20], ring: [32, 38, 22], little: [38, 44, 26], opposition: 0.3 },
  fist:      { thumb: [35, 30, 25], index: [85, 100, 65],middle: [88, 102, 68],ring: [88, 100, 68],little: [85, 98, 65], opposition: 0.6 },
  powerGrip: { thumb: [40, 35, 30], index: [70, 85, 55], middle: [72, 88, 58], ring: [74, 88, 58], little: [76, 90, 60], opposition: 0.85 },
  pinch:     { thumb: [30, 25, 20], index: [45, 50, 30], middle: [55, 65, 40], ring: [70, 85, 55], little: [80, 95, 60], opposition: 1.0 },
  hook:      { thumb: [10, 10, 10], index: [35, 95, 60], middle: [35, 98, 62], ring: [35, 95, 60], little: [35, 90, 58], opposition: 0.2 },
  point:     { thumb: [40, 40, 30], index: [0, 0, 0],    middle: [85, 100, 65],ring: [85, 100, 65],little: [85, 98, 65], opposition: 0.5 },
};
function handSpec(human, side) {
  const H = human.height, handLen = human.proportions.segment.hand * H;
  return {
    side: side || 'L', length: handLen, palmLength: handLen * 0.51,
    palmWidth: 0.086 * H / 1.75, palmThickness: 0.030 * H / 1.75,
    fingerRatios: FINGER_RATIOS,
    fingerLengths: Object.fromEntries(FINGERS.map(f => [f, FINGER_RATIOS[f].map(r => r * handLen)])),
    grips: GRIP_POSES,
  };
}
/* Apply a grip (name or 0..1 curl blend relaxed->powerGrip) to a pose. */
function applyGrip(pose, side, grip) {
  const out = clonePose(pose);
  let g;
  if (typeof grip === 'number') {
    const a = GRIP_POSES.relaxed, b = GRIP_POSES.powerGrip, t = clamp(grip, 0, 1);
    g = { opposition: lerp(a.opposition, b.opposition, t) };
    for (const f of FINGERS) g[f] = a[f].map((v, i) => lerp(v, b[f][i], t));
  } else g = GRIP_POSES[grip] || GRIP_POSES.relaxed;
  for (const f of FINGERS) for (let i = 0; i < 3; i++) {
    const abd = f === 'thumb' ? g.opposition * 35 : 0;
    const rot = f === 'thumb' ? g.opposition * 40 : 0;
    out.joints[f + (i + 1) + '.' + side] = [g[f][i], i === 0 ? abd : 0, i === 0 ? rot : 0];
  }
  return out;
}

/* Foot specification: arch, toe ratios, sole zones. */
function footSpec(human, side) {
  const H = human.height, footLen = human.proportions.segment.foot * H;
  return {
    side: side || 'L', length: footLen, width: 0.098 * H / 1.75,
    ankleHeight: human.proportions.ankleHeight * H,
    heelToAnkle: footLen * 0.23, ankleToToeTip: footLen * 0.77,
    archHeight: 0.028 * H / 1.75, archType: 'normal', // medial longitudinal arch apex
    toeRatios: TOE_RATIOS, toeSubsegments: TOE_SUBSEGMENTS,
    toeLengths: TOE_RATIOS.map(r => r * footLen),
    soleZones: { heel: 0.30, midfoot: 0.18, forefoot: 0.38, toes: 0.14 }, // load share standing
  };
}

/* Clothing: offset shells over body volumes per garment zone, with
 * cloth parameters for the physics lane (XPBD cloth). Offset = air gap
 * between skin and cloth inner surface; drape/fold wavelength derives
 * from bending stiffness vs weight. */
function clothingSpec(human, garments) {
  garments = garments || ['jacket', 'tee', 'jeans', 'sneakers'];
  const LIB = {
    tee:      { zones: ['chest', 'upperChest', 'spine', 'upperArm'], offset: 0.008, thickness: 0.0008,
                cloth: { density: 0.18, bendingStiffness: 0.02, stretchStiffness: 0.55, friction: 0.55, damping: 0.06 },
                bobMat: 'mat("fabric", color=(0.82, 0.80, 0.76), roughness=0.92, sheen=0.5, shader="noise", color2=(0.72, 0.70, 0.66), scale=320, bump=0.35, wear=0.35)' },
    jacket:   { zones: ['chest', 'upperChest', 'spine', 'pelvis', 'upperArm', 'forearm'], offset: 0.022, thickness: 0.0022,
                cloth: { density: 0.42, bendingStiffness: 0.16, stretchStiffness: 0.85, friction: 0.6, damping: 0.09 },
                bobMat: 'mat("fabric", color=(0.13, 0.15, 0.19), roughness=0.88, sheen=0.65, shader="noise", color2=(0.10, 0.115, 0.15), scale=260, bump=0.5, wear=0.55, dirt=0.3, rough_var=0.4)' },
    jeans:    { zones: ['pelvis', 'thigh', 'shin'], offset: 0.014, thickness: 0.0014,
                cloth: { density: 0.38, bendingStiffness: 0.13, stretchStiffness: 0.9, friction: 0.65, damping: 0.08 },
                bobMat: 'mat("fabric", color=(0.16, 0.20, 0.30), roughness=0.92, sheen=0.4, wear=0.6, shader="noise", color2=(0.12, 0.155, 0.24), scale=280, bump=0.55, dirt=0.35, rough_var=0.4)' },
    shorts:   { zones: ['pelvis', 'thigh'], offset: 0.016, thickness: 0.0012,
                cloth: { density: 0.30, bendingStiffness: 0.09, stretchStiffness: 0.8, friction: 0.6, damping: 0.07 },
                bobMat: 'mat("fabric", color=(0.20, 0.22, 0.26), roughness=0.9, sheen=0.4, wear=0.45, bump=0.4)' },
    sneakers: { zones: ['foot'], offset: 0.012, thickness: 0.004,
                cloth: { density: 1.1, bendingStiffness: 0.7, stretchStiffness: 0.98, friction: 0.85, damping: 0.12 },
                bobMat: 'mat("canvas", color=(0.75, 0.73, 0.70), roughness=0.85, sheen=0.4, wear=0.55, dirt=0.45, shader="noise", color2=(0.62, 0.60, 0.57), scale=200, bump=0.4)' },
  };
  const volumes = bodyVolumes(human);
  const out = {};
  for (const g of garments) {
    const spec = LIB[g];
    if (!spec) throw new Error('unknown garment "' + g + '"; known: ' + Object.keys(LIB).join(', '));
    const shells = {};
    for (const z of spec.zones) {
      for (const name of Object.keys(volumes)) {
        if (volumeKey(name) !== z) continue;
        const v = volumes[name];
        shells[name] = {
          offset: spec.offset,
          radii: {
            proximal: [v.radii.proximal[0] + spec.offset, v.radii.proximal[1] + spec.offset],
            belly: [v.radii.belly[0] + spec.offset, v.radii.belly[1] + spec.offset],
            distal: [v.radii.distal[0] + spec.offset, v.radii.distal[1] + spec.offset],
          },
        };
      }
    }
    out[g] = Object.assign({}, spec, { shells });
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* animation: keyframe tracks                                          */
/* ------------------------------------------------------------------ */
/* Track: { bone: [[t, [flex,abd,rot]], ...] } or scalar channels
 * { 'root.z': [[t, v]], 'effort': [[t, v]] }. Sampling interpolates
 * with per-track easing (default easeInOut between keys). */
function sampleTrack(keys, t, easing) {
  const ease = EASING[easing || 'easeInOut'] || EASING.easeInOut;
  if (t <= keys[0][0]) return keys[0][1];
  if (t >= keys[keys.length - 1][0]) return keys[keys.length - 1][1];
  for (let i = 0; i < keys.length - 1; i++) {
    const [t0, v0] = keys[i], [t1, v1] = keys[i + 1];
    if (t >= t0 && t <= t1) {
      const u = ease((t - t0) / (t1 - t0 || 1));
      if (Array.isArray(v0)) return v0.map((v, j) => lerp(v, v1[j], u));
      return lerp(v0, v1, u);
    }
  }
  return keys[keys.length - 1][1];
}
function sampleKeyframes(human, clip, t, basePose) {
  const pose = clonePose(basePose || standingPose(human));
  const channels = {};
  for (const [name, keys] of Object.entries(clip.tracks || {})) {
    const v = sampleTrack(keys, t, (clip.easing || {})[name]);
    if (human.boneByName[name]) pose.joints[name] = v;
    else if (name === 'root.position') pose.root.position = v;
    else if (name === 'root.rotation') pose.root.rotation = v;
    else channels[name] = v;
  }
  pose.meta = Object.assign({}, pose.meta, { clip: clip.name || 'clip', t, channels });
  return pose;
}
function bakeClip(human, clip, fps, basePose) {
  fps = fps || 30;
  const frames = [], n = Math.max(2, Math.round(clip.duration * fps) + 1);
  for (let i = 0; i < n; i++) {
    const t = clip.duration * i / (n - 1);
    const pose = sampleKeyframes(human, clip, t, basePose);
    frames.push({ t, pose, fk: forwardKinematics(human, pose) });
  }
  return frames;
}

/* ------------------------------------------------------------------ */
/* procedural gait — walk / run with planted feet                      */
/* ------------------------------------------------------------------ */
/* Feet are planted in WORLD space: during stance the sole origin is
 * fixed (zero slide by construction, heel-strike and toe-off roll
 * about the contact point), during swing the foot travels from the
 * previous plant to the next with clearance. The pelvis advances at
 * constant speed; knees/elbows come from two-bone IK. Forward = -y,
 * so forward distance f = -y.
 * Defaults from gait literature: walk 1.35 m/s, cadence ~120 steps/min,
 * duty factor (stance fraction) 0.62, step width ~0.09 m per side,
 * COM vertical excursion ~0.045 m; run 3.5 m/s, duty 0.35 (flight
 * phase), clearance and bob larger, trunk lean forward. */
function gait(human, opts) {
  opts = opts || {};
  const mode = opts.mode || 'walk';
  const run = mode === 'run';
  const speed = opts.speed || (run ? 3.5 : 1.35);
  const cadence = opts.cadence || (run ? 170 : 120);          // steps per minute
  const stepLength = speed / (cadence / 60);
  const strideLength = stepLength * 2;                        // per foot, full cycle
  const cycleTime = strideLength / speed;
  const duty = opts.dutyFactor || (run ? 0.35 : 0.62);
  const duration = opts.duration || cycleTime * 2;
  const fps = opts.fps || 30;
  const H = human.height, k = H / 1.75;
  const stepHalfWidth = (opts.stepWidth || 0.18) / 2;
  const clearance = opts.clearance || (run ? 0.16 : 0.055) * k;
  const ankleH = human.proportions.ankleHeight * H;
  const footLen = human.proportions.segment.foot * H;
  const heelBack = footLen * 0.23, toeFwd = footLen * 0.77;
  const legLen = (human.proportions.segment.thigh + human.proportions.segment.shin) * H;
  const pelvisBaseZ = human.restPelvisZ - (run ? 0.075 : 0.065) * k; // gait pelvis rides below standing height; knees never locked
  const bobAmp = (run ? 0.038 : 0.022) * k;
  const swayAmp = (run ? 0.012 : 0.020) * k;
  const lean = run ? 12 : 4;
  const startF = opts.startF || 0;

  /* one foot at time t: returns plant/ankle/sole state in world coords */
  function footAt(side, t) {
    const offset = side === 'L' ? 0 : 0.5;
    const phaseRaw = t / cycleTime + offset;
    const cycle = Math.floor(phaseRaw);
    const p = phaseRaw - cycle;                               // 0..1 in this foot's cycle
    /* plant position: foot is under the pelvis at mid-stance */
    const midStanceT = (cycle - offset + duty / 2) * cycleTime;
    const plantF = startF + speed * midStanceT;
    const x = (side === 'L' ? 1 : -1) * stepHalfWidth;
    let f, soleZ, pitch, contact, plantFixed = null;
    if (p < duty) {
      /* stance: sole origin planted, roll heel -> flat -> toe */
      const u = p / duty;
      contact = true; plantFixed = plantF;
      soleZ = 0;
      let contactS;                                           // contact point along sole from ankle projection
      if (u < 0.14) { pitch = lerp(-16, 0, EASING.smoothstep(u / 0.14)); contactS = -heelBack; }
      else if (u < 0.68) { pitch = 0; contactS = 0; }
      else { pitch = lerp(0, run ? 42 : 36, EASING.smoothstep((u - 0.68) / 0.32)); contactS = toeFwd * 0.82; }
      const pr = pitch * D2R;
      const contactF = plantF + contactS;
      /* ankle rides the roll arc about the fixed contact point */
      f = contactF + (-contactS) * Math.cos(pr) + ankleH * Math.sin(pr);
      const ankleZ = (-contactS) * -Math.sin(pr) + ankleH * Math.cos(pr);
      return { side, phase: p, contact, plantF: plantFixed, pitchDeg: pitch,
        ankle: [x, -f, ankleZ], soleOrigin: [x, -plantF, 0], soleZ: 0,
        heel: [x, -(plantF + contactS + (-heelBack - contactS) * Math.cos(pr)), Math.max(0, -(-heelBack - contactS) * Math.sin(pr))],
        toe: [x, -(plantF + contactS + (toeFwd - contactS) * Math.cos(pr)), Math.max(0, -(toeFwd - contactS) * Math.sin(pr))] };
    }
    /* swing: previous plant -> next plant, smooth travel + clearance */
    const u = (p - duty) / (1 - duty);
    contact = false;
    const fromF = plantF, toF = plantF + strideLength;
    f = lerp(fromF, toF, 0.45 * u + 0.55 * EASING.smootherstep(u)); // foot must not arrive early and wait in the air
    soleZ = clearance * Math.sin(Math.PI * Math.pow(u, 0.85));
    pitch = u < 0.25 ? lerp(30, 8, u / 0.25) : u > 0.8 ? lerp(2, -14, (u - 0.8) / 0.2) : lerp(8, 2, (u - 0.25) / 0.55);
    const pr = pitch * D2R;
    /* ankle high enough that the lowest sole point clears by soleZ */
    const drop = Math.max(toeFwd * Math.sin(pr), heelBack * -Math.sin(pr), 0);
    const ankleZ = soleZ + ankleH * Math.cos(pr) + drop;
    return { side, phase: p, contact, plantF: null, pitchDeg: pitch,
      ankle: [x, -f, ankleZ], soleOrigin: [x, -f, soleZ], soleZ,
      heel: [x, -(f - heelBack * Math.cos(pr)), soleZ + Math.max(0, heelBack * Math.sin(pr))],
      toe: [x, -(f + toeFwd * Math.cos(pr)), soleZ + Math.max(0, -toeFwd * Math.sin(pr))] };
  }

  const frames = [];
  const n = Math.max(2, Math.round(duration * fps) + 1);
  for (let i = 0; i < n; i++) {
    const t = duration * i / (n - 1);
    const pelvisF = startF + speed * t;
    const cyclePhase = (t / cycleTime) % 1;
    /* COM bob: two rises per cycle walking (over each stance leg),
     * one big rise per step running with flight */
    const bob = -bobAmp * Math.cos(2 * Math.PI * 2 * cyclePhase); // low at double support/contact, high over stance leg / in flight
    const sway = swayAmp * Math.sin(2 * Math.PI * cyclePhase);       // toward stance leg
    const pelvisYaw = (run ? 6 : 8) * Math.sin(2 * Math.PI * cyclePhase);
    const chestYaw = -(run ? 5 : 7) * Math.sin(2 * Math.PI * cyclePhase); // counter-rotation
    const pose = standingPose(human, { position: [sway, -pelvisF, pelvisBaseZ + bob] });
    pose.root.rotation = [lean * 0.35, 2.5 * Math.sin(2 * Math.PI * cyclePhase), pelvisYaw];
    pose.joints.spine = [lean * 0.3, 0, chestYaw * 0.4];
    pose.joints.chest = [lean * 0.25, 0, chestYaw * 0.6];
    pose.joints.upperChest = [lean * 0.1, 0, chestYaw * 0.4];
    pose.joints.neck = [-lean * 0.55, 0, -chestYaw * 0.3];            // gaze stays level/forward
    pose.joints.head = [-lean * 0.2, 0, 0];
    /* breathing superimposed: ~1 breath per 2 steps at walk */
    const breath = Math.sin(2 * Math.PI * t * (run ? 0.55 : 0.32));
    pose.meta = { name: 'gait-' + mode, breath, chestExpansion: 0.012 * (0.5 + 0.5 * breath) * (run ? 2.2 : 1) };

    const feet = { L: footAt('L', t), R: footAt('R', t) };
    /* legs by IK to planted/swinging ankles */
    let fk = forwardKinematics(human, pose);
    for (const s of ['L', 'R']) {
      const hip = fk.positions['thigh.' + s];
      const sol = solveTwoBoneIK(hip, feet[s].ankle,
        human.boneByName['thigh.' + s].length, human.boneByName['shin.' + s].length, [0, -1, 0.1]);
      pose.ik['shin.' + s] = sol.mid;
      pose.ik['foot.' + s] = sol.end;
      feet[s].knee = sol.mid;
      feet[s].ikError = sol.endError;
      pose.joints['foot.' + s] = [-feet[s].pitchDeg, 0, 0];
      pose.joints['toe1.' + s] = [feet[s].contact && feet[s].pitchDeg > 5 ? feet[s].pitchDeg * 0.9 : 0, 0, 0];
    }
    /* arms counter-swing to same-side leg, elbows bent (more when running) */
    fk = forwardKinematics(human, pose);
    const armSwing = (run ? 0.34 : 0.20) * k;
    for (const s of ['L', 'R']) {
      const phase = (t / cycleTime + (s === 'L' ? 0.5 : 0)) % 1; // opposite the same-side leg
      const swingF = armSwing * Math.cos(2 * Math.PI * phase);
      const shoulder = fk.positions['upperArm.' + s];
      const handTarget = [
        shoulder[0] + (s === 'L' ? 1 : -1) * 0.055 * k,
        shoulder[1] - swingF,
        shoulder[2] - (run ? 0.42 : 0.52) * k + 0.05 * k * Math.abs(Math.sin(2 * Math.PI * phase)),
      ];
      const sol = solveTwoBoneIK(shoulder, handTarget,
        human.boneByName['upperArm.' + s].length, human.boneByName['forearm.' + s].length,
        [s === 'L' ? 0.4 : -0.4, 1, -0.3]);
      pose.ik['forearm.' + s] = sol.mid;
      pose.ik['hand.' + s] = sol.end;
      let p2 = applyGrip(pose, s, run ? 0.55 : 0.12);
      pose.joints = p2.joints;
    }
    fk = forwardKinematics(human, pose);
    const { com } = centreOfMass(human, pose, fk);
    frames.push({ t, phase: cyclePhase, pose, fk, feet, com,
      pelvis: pose.root.position.slice(), speed, mode });
  }
  return { mode, speed, cadence, stepLength, strideLength, cycleTime, dutyFactor: duty,
    duration, fps, frames, legLength: legLen };
}

/* Idle: breathing (chest expansion + shoulder rise), postural sway
 * (COM wanders inside the support polygon), micro head movement,
 * weight shift. Deterministic — no RNG, so renders are reproducible. */
function idle(human, opts) {
  opts = opts || {};
  const duration = opts.duration || 6, fps = opts.fps || 30;
  const breathRate = opts.breathRate || 0.22; // Hz, ~13 breaths/min resting
  const frames = [], n = Math.max(2, Math.round(duration * fps) + 1);
  for (let i = 0; i < n; i++) {
    const t = duration * i / (n - 1);
    const breath = Math.sin(2 * Math.PI * breathRate * t - Math.PI / 2); // -1 exhaled .. +1 inhaled
    const swayX = 0.008 * Math.sin(2 * Math.PI * 0.07 * t) + 0.004 * Math.sin(2 * Math.PI * 0.23 * t + 1.3);
    const swayY = 0.006 * Math.sin(2 * Math.PI * 0.09 * t + 0.7);
    const pose = standingPose(human, { position: [swayX, swayY, human.restPelvisZ + 0.002 * breath] });
    pose.root.rotation = [0.6 * Math.sin(2 * Math.PI * 0.09 * t), 1.2 * Math.sin(2 * Math.PI * 0.07 * t), 0];
    pose.joints.chest = [1.5 * breath, 0, 0];
    pose.joints.upperChest = [1.0 * breath, 0, 0];
    pose.joints.neck = [-1.2 * breath + 1.5 * Math.sin(2 * Math.PI * 0.05 * t), 0, 3 * Math.sin(2 * Math.PI * 0.04 * t + 2)];
    pose.joints.head = [0, 0, 2 * Math.sin(2 * Math.PI * 0.045 * t)];
    for (const s of ['L', 'R']) {
      pose.joints['clavicle.' + s] = [2.2 * breath, 1.5 * breath, 0]; // shoulders rise on inhale
      pose.joints['upperArm.' + s] = [1.5 * breath, 7 + 0.8 * breath, 0];
    }
    pose.meta = { name: 'idle', breath, chestExpansion: 0.014 * (0.5 + 0.5 * breath) };
    const fk = forwardKinematics(human, pose);
    frames.push({ t, pose, fk, com: centreOfMass(human, pose, fk).com,
      balance: balanceCheck(human, pose, { fk }) });
  }
  return { duration, fps, frames };
}

/* Reach + grasp: arm IK to a target, trunk assists, fingers close on
 * arrival. Returns baked frames from standing to grasp and hold. */
function reach(human, opts) {
  opts = opts || {};
  const side = opts.side || 'R';
  const target = opts.target || [(side === 'L' ? 0.25 : -0.25), -0.55, 1.25];
  const duration = opts.duration || 1.6, fps = opts.fps || 30;
  const base = standingPose(human);
  const fk0 = forwardKinematics(human, base);
  const handStart = fk0.positions['hand.' + side];
  const frames = [], n = Math.max(2, Math.round(duration * fps) + 1);
  for (let i = 0; i < n; i++) {
    const t = duration * i / (n - 1), u = t / duration;
    const move = EASING.smootherstep(clamp(u / 0.72, 0, 1));       // reach, then grasp+hold
    const grasp = EASING.smoothstep(clamp((u - 0.72) / 0.2, 0, 1));
    const pose = standingPose(human);
    /* trunk rotates/leans toward the target as the arm extends */
    const assist = move * clamp(V.dist(handStart, target) / 0.7, 0, 1);
    pose.joints.chest = [10 * assist, 0, (side === 'L' ? 14 : -14) * assist];
    pose.joints.upperChest = [5 * assist, 0, (side === 'L' ? 8 : -8) * assist];
    pose.joints['clavicle.' + side] = [8 * move, 10 * move, 0];   // protraction
    pose.root.position[1] -= 0.03 * assist;
    const handPos = V.lerp(handStart, target, move);
    handPos[2] += 0.06 * Math.sin(Math.PI * move);                  // natural arc, not a straight line
    const fk = forwardKinematics(human, pose);
    const shoulder = fk.positions['upperArm.' + side];
    const sol = solveTwoBoneIK(shoulder, handPos,
      human.boneByName['upperArm.' + side].length, human.boneByName['forearm.' + side].length,
      [side === 'L' ? 0.5 : -0.5, 0.8, -0.6]);
    pose.ik['forearm.' + side] = sol.mid;
    pose.ik['hand.' + side] = sol.end;
    let p2 = applyGrip(pose, side, 0.1 + 0.85 * grasp);
    pose.joints = p2.joints;
    pose.meta = { name: 'reach', grasp, ikError: sol.endError };
    frames.push({ t, pose, fk: forwardKinematics(human, pose), hand: sol.end, grasp });
  }
  return { side, target, duration, fps, frames };
}

/* Sit / stand: feet stay planted (IK), pelvis travels back+down to the
 * seat, trunk leans forward to keep COM over the feet during transition. */
function sitStand(human, opts) {
  opts = opts || {};
  const seatHeight = opts.seatHeight || 0.45;
  const duration = opts.duration || 2.4, fps = opts.fps || 30;
  const direction = opts.direction || 'sit'; // 'sit' | 'stand'
  const frames = [], n = Math.max(2, Math.round(duration * fps) + 1);
  const base = standingPose(human);
  const fk0 = forwardKinematics(human, base);
  const ankles = { L: fk0.positions['foot.L'], R: fk0.positions['foot.R'] };
  for (let i = 0; i < n; i++) {
    const t = duration * i / (n - 1);
    let u = EASING.smootherstep(t / duration);
    if (direction === 'stand') u = 1 - u;
    const pose = standingPose(human);
    const pelvisZ = lerp(human.restPelvisZ, seatHeight + 0.09, u);
    const pelvisY = lerp(0, 0.34, u);                              // hips travel back to seat
    pose.root.position = [0, pelvisY, pelvisZ];
    const lean = Math.sin(Math.PI * clamp(u, 0, 1)) * 26 + u * 6;   // forward lean mid-transition
    pose.root.rotation = [lean * 0.4, 0, 0];
    pose.joints.spine = [lean * 0.35, 0, 0];
    pose.joints.chest = [lean * 0.25, 0, 0];
    pose.joints.neck = [-lean * 0.6, 0, 0];
    for (const s of ['L', 'R']) {
      pose.joints['upperArm.' + s] = [18 * u, 10, 0];               // hands toward thighs/seat edge
      pose.joints['forearm.' + s] = [25 * u + 8, 0, 0];
    }
    let fk = forwardKinematics(human, pose);
    for (const s of ['L', 'R']) {
      const sol = solveTwoBoneIK(fk.positions['thigh.' + s], ankles[s],
        human.boneByName['thigh.' + s].length, human.boneByName['shin.' + s].length, [0, -1, 0.05]);
      pose.ik['shin.' + s] = sol.mid;
      pose.ik['foot.' + s] = sol.end;
    }
    fk = forwardKinematics(human, pose);
    pose.meta = { name: direction, seatHeight, seated: u };
    frames.push({ t, pose, fk, com: centreOfMass(human, pose, fk).com, seated: u });
  }
  return { direction, seatHeight, duration, fps, frames };
}

/* Strain / lift acting beats: crouch to grip, brace breath, drive,
 * lockout, tremor under load, facial strain parameters. This is the
 * "acting" layer — effort is visible in breath, tremor, jaw, brow. */
function strainLift(human, opts) {
  opts = opts || {};
  const loadKg = opts.loadKg || 40;
  const duration = opts.duration || 4.5, fps = opts.fps || 30;
  const effortMax = clamp(loadKg / (human.massKg * 1.4), 0.15, 1);
  const beats = [
    { name: 'approach', t0: 0.00, t1: 0.15 }, { name: 'crouch-grip', t0: 0.15, t1: 0.35 },
    { name: 'brace', t0: 0.35, t1: 0.48 },    { name: 'drive', t0: 0.48, t1: 0.75 },
    { name: 'lockout', t0: 0.75, t1: 1.00 },
  ];
  const frames = [], n = Math.max(2, Math.round(duration * fps) + 1);
  const base = standingPose(human);
  const fk0 = forwardKinematics(human, base);
  const ankles = { L: fk0.positions['foot.L'], R: fk0.positions['foot.R'] };
  for (let i = 0; i < n; i++) {
    const t = duration * i / (n - 1), u = t / duration;
    const beat = beats.find(b => u >= b.t0 && u <= b.t1) || beats[beats.length - 1];
    /* crouch depth curve: down by grip, held through brace, rises in drive */
    let crouch;
    if (u < 0.35) crouch = EASING.smootherstep(clamp((u - 0.12) / 0.23, 0, 1));
    else if (u < 0.48) crouch = 1;
    else if (u < 0.75) crouch = 1 - EASING.smootherstep((u - 0.48) / 0.27);
    else crouch = 0;
    const effort = u < 0.48 ? effortMax * 0.35 * crouch
      : u < 0.75 ? effortMax * (0.75 + 0.25 * Math.sin(Math.PI * (u - 0.48) / 0.27))
      : effortMax * 0.55;
    const tremor = effort > 0.5 ? (effort - 0.5) * 0.006 * Math.sin(2 * Math.PI * 9 * t) : 0;
    const braceBreath = u >= 0.35 && u < 0.48 ? Math.sin(Math.PI * (u - 0.35) / 0.13) : 0;
    const pose = standingPose(human);
    pose.root.position = [tremor, 0.16 * crouch, human.restPelvisZ - 0.34 * crouch + Math.abs(tremor) * 0.5];
    const lean = 42 * crouch + 4;
    pose.root.rotation = [lean * 0.35, 0, 0];
    pose.joints.spine = [lean * 0.4, 0, 0];
    pose.joints.chest = [lean * 0.25 - 3 * braceBreath, 0, 0];
    pose.joints.neck = [-lean * 0.55, 0, 0];
    pose.joints.jaw = [effort * 14, 0, 0];                          // jaw clenches/opens under strain
    for (const s of ['L', 'R']) {
      pose.joints['upperArm.' + s] = [38 * crouch + 4, 12, 0];      // arms reach down to the load
      pose.joints['forearm.' + s] = [10, 0, 0];
      pose.joints['clavicle.' + s] = [-6 * effort, -4 * effort, 0]; // shoulders pulled down by load
    }
    let fk = forwardKinematics(human, pose);
    for (const s of ['L', 'R']) {
      const sol = solveTwoBoneIK(fk.positions['thigh.' + s], ankles[s],
        human.boneByName['thigh.' + s].length, human.boneByName['shin.' + s].length, [0, -1, 0.05]);
      pose.ik['shin.' + s] = sol.mid;
      pose.ik['foot.' + s] = sol.end;
      let p2 = applyGrip(pose, s, u < 0.3 ? 0.15 : 0.95);
      pose.joints = p2.joints;
    }
    fk = forwardKinematics(human, pose);
    pose.meta = { name: 'strain-lift', beat: beat.name, effort, loadKg,
      face: { browLower: effort * 0.9, eyeSquint: effort * 0.7, jawClench: effort * 0.85,
              lipPress: effort * 0.6, nostrilFlare: effort * 0.5, breathHold: u >= 0.48 && u < 0.75 } };
    frames.push({ t, pose, fk, beat: beat.name, effort, crouch, tremor,
      com: centreOfMass(human, pose, fk).com });
  }
  return { loadKg, duration, fps, beats, frames };
}

/* ------------------------------------------------------------------ */
/* export: pose JSON + Bob debug skeleton preview                      */
/* ------------------------------------------------------------------ */
function exportPose(human, pose, opts) {
  opts = opts || {};
  const fk = forwardKinematics(human, pose);
  const volumes = bodyVolumes(human);
  const masses = segmentMasses(human);
  const bones = human.bones.map(b => ({
    name: b.name,
    parent: b.parent,
    position: fk.positions[b.name].map(v => +v.toFixed(5)),
    end: fk.ends[b.name].map(v => +v.toFixed(5)),
    quaternion: M.quat(fk.orientations[b.name]).map(v => +v.toFixed(5)), // xyzw, world
    jointAngles: ((pose.joints || {})[b.name] || [0, 0, 0]).slice(),
    length: +b.length.toFixed(5),
    massFraction: +(masses[b.name] || 0).toFixed(5),
    volume: volumes[b.name] ? {
      shape: volumes[b.name].shape,
      radii: volumes[b.name].radii,
      bulgeAt: volumes[b.name].bulgeAt,
    } : null,
  }));
  const { com } = centreOfMass(human, pose, fk);
  return {
    format: 'forge-human-pose/1',
    height: human.height, sex: human.sex, massKg: human.massKg,
    bodyFat: human.bodyFat, muscularity: human.muscularity,
    boneCount: bones.length,
    root: pose.root, meta: pose.meta || {},
    centreOfMass: com.map(v => +v.toFixed(5)),
    bones,
  };
}
/* Bob pipe skeleton preview: one capsule (tube) per bone + joint spheres.
 * DEBUG ONLY — this is the mannequin under the skin, labelled as such in
 * the emitted pipe. Final skin comes from skinning/sculpting over these
 * bones (docs/HUMAN.md), never from these capsules. */
function bobSkeletonPreview(human, pose, opts) {
  opts = opts || {};
  const fk = forwardKinematics(human, pose);
  const volumes = bodyVolumes(human);
  const fmt = v => '(' + v.map(x => +x.toFixed(4)).join(', ') + ')';
  const parts = [];
  for (const b of human.bones) {
    const a = fk.positions[b.name], e = fk.ends[b.name];
    if (V.dist(a, e) < 0.004) continue;
    const vol = volumes[b.name];
    const r0 = vol ? Math.max(vol.radii.proximal[0], vol.radii.proximal[1]) : 0.012;
    const r1 = vol ? Math.max(vol.radii.distal[0], vol.radii.distal[1]) : 0.010;
    const mid = V.lerp(a, e, vol ? vol.bulgeAt : 0.5);
    const rm = vol ? Math.max(vol.radii.belly[0], vol.radii.belly[1]) : (r0 + r1) / 2;
    parts.push('  tube([' + fmt(a) + ', ' + fmt(mid) + ', ' + fmt(e) + '], [' +
      r0.toFixed(4) + ', ' + rm.toFixed(4) + ', ' + r1.toFixed(4) + '], segs=18)');
    parts.push('  sphere(' + Math.max(0.008, r0 * 0.92).toFixed(4) + ', segs=18, rings=10, at=' + fmt(a) + ')');
  }
  const skin = skinSpec(human, opts);
  return [
    '# FORGE human DEBUG skeleton preview — capsules per bone, NOT final skin.',
    '# Pose truth: src/human.js FK/IK. Skinning + sculpted surface is the',
    '# flagship lane; do not ship this mannequin as a human.',
    'smooth(50)',
    'skeleton_debug = join([',
    parts.join(',\n'),
    ']) | ' + skin.bob.body,
    '',
  ].join('\n');
}

/* Proportion report: measured values from the built skeleton, for tests
 * and for the flagship lane to verify a recipe before rendering. */
function proportionReport(human) {
  const pose = standingPose(human);
  /* anatomical position for measurement: arms straight down */
  for (const s of ['L', 'R']) { pose.joints['upperArm.' + s] = [0, 0, 0]; pose.joints['forearm.' + s] = [0, 0, 0]; }
  const fk = forwardKinematics(human, pose);
  const H = human.height, P = human.proportions;
  const headTop = fk.ends.head[2];
  const fingertip = fk.ends['middle3.L'][2];
  return {
    height: H, boneCount: human.boneCount,
    headUnits: H / (P.headHeight * H),
    headHeight: P.headHeight * H,
    crownZ: headTop,
    eyeZ: fk.positions['eye.L'][2],
    shoulderZ: fk.positions['upperArm.L'][2],
    shoulderBreadth: Math.abs(fk.positions['upperArm.L'][0] - fk.positions['upperArm.R'][0]),
    hipZ: fk.positions['thigh.L'][2],
    hipBreadth: Math.abs(fk.positions['thigh.L'][0] - fk.positions['thigh.R'][0]),
    kneeZ: fk.positions['shin.L'][2],
    ankleZ: fk.positions['foot.L'][2],
    fingertipZ: fingertip,
    upperArmLength: human.boneByName['upperArm.L'].length,
    forearmLength: human.boneByName['forearm.L'].length,
    handLength: human.boneByName['hand.L'].length,
    thighLength: human.boneByName['thigh.L'].length,
    shinLength: human.boneByName['shin.L'].length,
    footLength: human.boneByName['foot.L'].length,
    legLength: human.boneByName['thigh.L'].length + human.boneByName['shin.L'].length,
    armLength: human.boneByName['upperArm.L'].length + human.boneByName['forearm.L'].length + human.boneByName['hand.L'].length,
    interpupillary: Math.abs(fk.positions['eye.L'][0] - fk.positions['eye.R'][0]),
    massSum: Object.values(segmentMasses(human)).reduce((a, b) => a + b, 0),
    com: centreOfMass(human, standingPose(human)).com,
  };
}

module.exports = {
  PROPORTIONS, JOINT_LIMITS, FINGERS, FINGER_RATIOS, TOE_RATIOS, TOE_SUBSEGMENTS,
  GRIP_POSES, EASING,
  createHuman, standingPose, clonePose, clampPose, checkPose, jointMatrix,
  forwardKinematics, solveTwoBoneIK, limbIK,
  segmentMasses, centreOfMass, footSole, convexHull, pointInPolygon, balanceCheck,
  solveGroundContact, bodyVolumes, skinSpec, hairSpec, faceLandmarks,
  handSpec, applyGrip, footSpec, clothingSpec,
  sampleTrack, sampleKeyframes, bakeClip,
  gait, idle, reach, sitStand, strainLift,
  exportPose, bobSkeletonPreview, proportionReport,
  _math: { V, M, clamp, lerp },
};
