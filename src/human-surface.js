'use strict';
/*
 * FORGE human surface layer (v0.3, lane C).
 *
 * src/human.js is body truth: skeleton, proportions, joint limits, volume
 * radii, motion. This module is the layer that makes that truth READ as a
 * person instead of a mannequin:
 *
 *   1. Skinning/deformation rules driven by joint angle: volume-preserving
 *      muscle bulge on contraction, fat lag, skin sliding over the joint,
 *      inner-joint wrinkle compression and outer-joint skin stretch.
 *   2. Skin optics per zone: albedo variation (redder nose/ears/knuckles,
 *      paler palms), roughness breakup (oily T-zone vs matte cheek), pore
 *      scale/bump, thickness-scaled SSS (ears/lips/nose scatter most),
 *      melanin parameterisation so tones are physics, not a tint.
 *   3. Face structure numbers the sculpt lane places features from: eye
 *      socket depth, eyeball/iris/lid coverage (the v0.2 googly-eye fix:
 *      upper lid covers the top of the iris, sclera is never paper white),
 *      nose profile, lip volumes, ear helix, seeded asymmetry.
 *   4. Hair groom clumps (guides -> clumps -> Bob fur), hairline falloff.
 *   5. Hands: knuckle bulge by curl, nail spec, finger taper/length truth.
 *   6. Clothing folds: fold wavelength/amplitude at elbow/knee/waist as a
 *      function of joint flexion and fabric stiffness.
 *   7. The CC0 seed-route assessment (MPFB2/MakeHuman) as data, so the
 *      decision is recorded in code, not folklore.
 *
 * Zero dependencies, CommonJS, deterministic: the same recipe produces the
 * same surface every time. Asymmetry uses a seeded hash, never Math.random.
 *
 * Honest scope: these are deformation/optics RULES plus Bob emitters. They
 * do not magically create a sculpted mesh. Until the CC0 seed mesh (or an
 * equivalent sculpted topology) is integrated, the Bob scene is still
 * lofted tubes + sculpted head, and it must be scored as such.
 */

const H = require('./human.js');

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const lerp = (a, b, t) => a + (b - a) * t;
const smoothstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };

/* Deterministic seeded hash -> [0,1). Same seed, same human. */
function hash01(seed, n) {
  let h = (seed | 0) ^ Math.imul((n | 0) + 1, 2654435761);
  h = Math.imul(h ^ (h >>> 15), 2246822519);
  h ^= h >>> 13;
  return (h >>> 0) / 4294967296;
}

/* ------------------------------------------------------------------ */
/* 1. Skinning / deformation by joint angle                            */
/* ------------------------------------------------------------------ */

/*
 * Which joint drives which segment's muscle, and how much flexion means
 * full contraction. Flexion ranges are the anatomical ones from human.js
 * JOINT_LIMITS; contraction saturates before the hard limit because a
 * muscle at end-range is stretched thin on the antagonist side.
 *   agonist: the muscle group that bulges when the joint flexes
 *   antagonist bulges on extension (triceps, hamstrings, glute max...)
 */
const MUSCLE_DRIVE = {
  upperArm: { joint: 'forearm', flexFull: 130, agonist: 'biceps brachii', antagonist: 'triceps brachii', bulgeMax: 0.16 },
  forearm:  { joint: 'hand', flexFull: 70, agonist: 'wrist flexors', antagonist: 'wrist extensors', bulgeMax: 0.10 },
  thigh:    { joint: 'shin', flexFull: 120, agonist: 'hamstrings', antagonist: 'quadriceps', bulgeMax: 0.12 },
  shin:     { joint: 'foot', flexFull: 45, agonist: 'tibialis anterior', antagonist: 'gastrocnemius/soleus', bulgeMax: 0.14 },
  chest:    { joint: 'spine', flexFull: 40, agonist: 'rectus abdominis', antagonist: 'erector spinae', bulgeMax: 0.05 },
  neck:     { joint: 'head', flexFull: 45, agonist: 'sternocleidomastoid', antagonist: 'trapezius', bulgeMax: 0.08 },
};

/*
 * Volume-preserving muscle bulge. A contracting muscle shortens; flesh is
 * ~incompressible, so cross-section area grows as 1/(1-shortening) and
 * radius as its square root. shortening = maxShorten * activation, with
 * activation from joint flexion (0 at neutral, 1 at flexFull) unless the
 * caller supplies an explicit activation (load/strain beats).
 *
 * Returns radius factor at the belly, belly position shift (belly migrates
 * toward the origin/proximal end as it contracts), and the fat response:
 * fat does not contract, it is displaced and lags, so its radius factor is
 * smaller and its peak sits distal of the muscle peak.
 */
function muscleBulge(segment, jointFlexDeg, opts) {
  opts = opts || {};
  const drive = MUSCLE_DRIVE[segment];
  const flex = Math.abs(jointFlexDeg || 0);
  const activation = opts.activation !== undefined
    ? clamp(opts.activation, 0, 1)
    : drive ? smoothstep(0, drive.flexFull, flex) : 0;
  const bulgeMax = drive ? drive.bulgeMax : 0.06;
  const maxShorten = clamp(bulgeMax * 1.6, 0.02, 0.30);
  const shortening = maxShorten * activation;
  /* isochoric: area * length = const -> r factor = 1/sqrt(1-shortening),
   * capped at 1+bulgeMax so end-range poses never balloon. */
  const muscleRadius = Math.min(1 / Math.sqrt(1 - shortening), 1 + bulgeMax);
  const fatShare = clamp(opts.fatShare !== undefined ? opts.fatShare : 0.25, 0, 0.85);
  const muscleShare = clamp(opts.muscleShare !== undefined ? opts.muscleShare : 0.6, 0, 1);
  /* Blended skin-surface radius factor: muscle pushes out, fat mostly
   * redistributes (small net gain, peak shifted distally = lag). */
  const skinRadius = 1 + (muscleRadius - 1) * muscleShare + (muscleRadius - 1) * fatShare * 0.35;
  return {
    segment,
    agonist: drive ? drive.agonist : null,
    activation,
    shortening,
    muscleRadius,
    skinRadius,
    bellyShift: -0.06 * activation,      // fraction of segment length, toward proximal
    fatPeakShift: 0.05 * activation,      // fat peak lags distally
    volumeError: Math.abs((muscleRadius * muscleRadius) * (1 - shortening) - 1),
  };
}

/*
 * Skin sliding + wrinkle/stretch at a flexing joint. Skin is not glued to
 * bone: on flexion it slides toward the joint on the stretched (outer)
 * side and bunches on the compressed (inner) side. Magnitudes are mm-scale
 * truth (elbow/knee skin excursion is ~10-20 mm at full flexion), scaled
 * by joint size.
 */
function skinSlide(joint, jointFlexDeg, opts) {
  opts = opts || {};
  const size = { elbow: 1.0, knee: 1.35, shoulder: 1.5, hip: 1.6, wrist: 0.6, ankle: 0.8, neck: 1.1, finger: 0.35 }[joint] || 1.0;
  const flex01 = clamp(Math.abs(jointFlexDeg || 0) / 130, 0, 1);
  const slide = 0.016 * size * flex01;              // metres of axial skin excursion
  return {
    joint,
    flex01,
    slideM: slide,
    innerWrinkleDepthM: 0.0045 * size * flex01 * flex01,  // crease deepens quadratically
    innerWrinkleCount: Math.round(1 + 3 * flex01),
    outerStretch: 1 + 0.22 * flex01,                // skin area stretch on outer side
    outerThinning: 1 - 0.10 * flex01,               // stretched skin reads thinner/shinier
    blanch: clamp(0.5 * flex01 * flex01, 0, 0.5),   // knuckle/joint blanching amount
  };
}

/*
 * Deformed radius profile along one limb segment, ready to drive a Bob
 * tube() or a skinning weight solve. t in [0,1] proximal->distal.
 * Combines: base taper (from human.js bodyVolumes), belly gaussian whose
 * height/position come from muscleBulge, joint-end compression (candy-
 * wrapper guard: radius never collapses below 82% at the joint), and a
 * wrinkle ripple near the distal joint on flexion.
 */
function limbProfile(human, boneName, jointFlexDeg, opts) {
  opts = opts || {};
  const vols = H.bodyVolumes(human);
  const v = vols[boneName];
  if (!v) throw new Error('no body volume for bone "' + boneName + '"');
  const base = boneName.replace(/\.[LR]$/, '');
  const bulge = muscleBulge(base, jointFlexDeg, { fatShare: v.fatShare, muscleShare: v.muscleShare, activation: opts.activation });
  const slide = skinSlide(opts.joint || 'elbow', jointFlexDeg);
  const n = opts.samples || 13;
  const bellyAt = clamp(v.bulgeAt + bulge.bellyShift, 0.08, 0.85);
  const out = [];
  for (let i = 0; i < n; i++) {
    const t = i / (n - 1);
    /* base radius: proximal -> belly -> distal, smooth */
    const baseR = t < v.bulgeAt
      ? lerp(v.radii.proximal[0], v.radii.belly[0], smoothstep(0, v.bulgeAt, t))
      : lerp(v.radii.belly[0], v.radii.distal[0], smoothstep(v.bulgeAt, 1, t));
    const g = Math.exp(-Math.pow((t - bellyAt) / 0.30, 2));
    let r = baseR * (1 + (bulge.skinRadius - 1) * g);
    /* candy-wrapper guard near joints */
    const jointGuard = 0.82 + 0.18 * smoothstep(0, 0.18, Math.min(t, 1 - t));
    r = Math.max(r, v.radii.distal[0] * jointGuard);
    /* wrinkle ripple approaching the distal joint when flexed */
    const wrinkle = slide.innerWrinkleDepthM * Math.exp(-Math.pow((t - 0.94) / 0.07, 2)) *
      Math.sin(t * Math.PI * 2 * slide.innerWrinkleCount);
    out.push({
      t,
      radius: r,
      radiusY: r * (v.radii.proximal[1] / v.radii.proximal[0]),
      slideM: slide.slideM * Math.sin(Math.PI * t),
      wrinkleM: wrinkle,
    });
  }
  return { bone: boneName, bulge, slide, bellyAt, profile: out };
}

/* Bob tube() radius list string from a limb profile (clothing adds offset). */
function bobTubeRadii(profile, offset) {
  const o = offset || 0;
  return '[' + profile.profile.map(p => (p.radius + o).toFixed(4)).join(', ') + ']';
}

/* ------------------------------------------------------------------ */
/* 2. Skin optics                                                      */
/* ------------------------------------------------------------------ */

/*
 * Zone optics. Albedo is expressed as a multiplier on the base tone plus a
 * redness shift, so one parameterisation covers all skin tones: melanin
 * (0..1) darkens base albedo and shortens visible SSS radius (melanin
 * absorbs the scattered light), haemoglobin visibility drives the red
 * zones (nose, ears, lips, knuckles) and is strongest where skin is thin
 * and vascular. Roughness: oily T-zone/nose glossier, cheeks matte,
 * lips semi-gloss with clearcoat, palms/soles thick and matte.
 * Pore scale is in Bob noise-shader units (higher = finer); bump is small:
 * pores break the specular, they are not craters. v0.2's plastic read came
 * from uniform roughness + saturated albedo + strong red SSS everywhere.
 */
const SKIN_ZONES = {
  forehead: { albedoMul: 1.00, red: 0.04, roughness: 0.44, roughVar: 0.50, sss: 0.62, sssR: [0.009, 0.004, 0.002], poreScale: 950, poreBump: 0.10, thickness: 1.0 },
  tZone:    { albedoMul: 0.99, red: 0.07, roughness: 0.36, roughVar: 0.55, sss: 0.60, sssR: [0.008, 0.0035, 0.0018], poreScale: 1150, poreBump: 0.09, thickness: 0.9 },
  nose:     { albedoMul: 0.98, red: 0.14, roughness: 0.38, roughVar: 0.50, sss: 0.78, sssR: [0.011, 0.005, 0.0025], poreScale: 1200, poreBump: 0.12, thickness: 0.7 },
  cheek:    { albedoMul: 1.01, red: 0.06, roughness: 0.52, roughVar: 0.45, sss: 0.70, sssR: [0.010, 0.0045, 0.002], poreScale: 820, poreBump: 0.11, thickness: 1.1 },
  underEye: { albedoMul: 0.94, red: 0.02, roughness: 0.48, roughVar: 0.35, sss: 0.66, sssR: [0.009, 0.004, 0.002], poreScale: 1000, poreBump: 0.06, thickness: 0.45 },
  lips:     { albedoMul: 0.82, red: 0.30, roughness: 0.40, roughVar: 0.30, sss: 0.72, sssR: [0.007, 0.0035, 0.0018], poreScale: 1500, poreBump: 0.05, thickness: 0.55, clearcoat: 0.35 },
  ears:     { albedoMul: 0.97, red: 0.18, roughness: 0.50, roughVar: 0.45, sss: 0.92, sssR: [0.014, 0.006, 0.003], poreScale: 750, poreBump: 0.09, thickness: 0.35 },
  chinJaw:  { albedoMul: 0.99, red: 0.05, roughness: 0.50, roughVar: 0.50, sss: 0.64, sssR: [0.009, 0.004, 0.002], poreScale: 900, poreBump: 0.10, thickness: 1.0 },
  neck:     { albedoMul: 0.96, red: 0.03, roughness: 0.54, roughVar: 0.45, sss: 0.58, sssR: [0.009, 0.004, 0.002], poreScale: 700, poreBump: 0.11, thickness: 1.0 },
  body:     { albedoMul: 1.00, red: 0.03, roughness: 0.56, roughVar: 0.45, sss: 0.56, sssR: [0.008, 0.0035, 0.0018], poreScale: 650, poreBump: 0.12, thickness: 1.15 },
  hands:    { albedoMul: 0.95, red: 0.06, roughness: 0.54, roughVar: 0.50, sss: 0.52, sssR: [0.008, 0.0035, 0.0018], poreScale: 800, poreBump: 0.12, thickness: 0.9 },
  knuckles: { albedoMul: 0.92, red: 0.12, roughness: 0.58, roughVar: 0.55, sss: 0.48, sssR: [0.007, 0.003, 0.0015], poreScale: 850, poreBump: 0.16, thickness: 0.8 },
  palms:    { albedoMul: 1.10, red: 0.08, roughness: 0.68, roughVar: 0.40, sss: 0.38, sssR: [0.006, 0.003, 0.0015], poreScale: 520, poreBump: 0.18, thickness: 1.6 },
  soles:    { albedoMul: 1.08, red: 0.05, roughness: 0.74, roughVar: 0.40, sss: 0.30, sssR: [0.005, 0.0025, 0.0012], poreScale: 440, poreBump: 0.22, thickness: 1.9 },
};

function skinOptics(human, opts) {
  opts = opts || {};
  const melanin = clamp(opts.melanin !== undefined ? opts.melanin : 0.72, 0, 1);
  /* Base albedo (sRGB-ish, Bob mat() colours): deep brown at melanin .72.
   * Interpolated from a pale reference so the parameter is continuous. */
  const pale = [0.86, 0.68, 0.56], deep = [0.30, 0.185, 0.125];
  const base = opts.tone || pale.map((p, i) => lerp(p, deep[i], Math.pow(melanin, 0.85)));
  const sssScale = lerp(1.25, 0.62, melanin);       // melanin absorbs scatter
  const redVis = lerp(1.0, 0.45, melanin);          // haemoglobin shows less through melanin
  const zones = {};
  for (const [name, z] of Object.entries(SKIN_ZONES)) {
    const red = z.red * redVis;
    const albedo = [
      clamp(base[0] * z.albedoMul * (1 + red * 0.55), 0, 1),
      clamp(base[1] * z.albedoMul * (1 - red * 0.18), 0, 1),
      clamp(base[2] * z.albedoMul * (1 - red * 0.30), 0, 1),
    ];
    zones[name] = Object.assign({}, z, {
      albedo,
      /* thin zones scatter wider, but radius stays mm-scale (cap 16 mm) */
      sssRadius: z.sssR.map(r => Math.min(0.016, r * sssScale * (1.35 - 0.35 * z.thickness))),
      sssColor: [clamp(0.55 + 0.25 * redVis, 0, 1), 0.24, 0.16],
    });
  }
  const fmt = v => '(' + v.map(x => +x.toFixed(4)).join(', ') + ')';
  function bobMat(zone) {
    const z = zones[zone] || zones.body;
    let s = 'mat("skin", color=' + fmt(z.albedo) +
      ', roughness=' + z.roughness + ', rough_var=' + z.roughVar + ', wear=0.12' +
      ', subsurface=' + z.sss + ', sss_radius=' + fmt(z.sssRadius) +
      ', sss_color=' + fmt(z.sssColor) +
      ', shader="noise", color2=' + fmt(z.albedo.map(c => c * 0.88)) +
      ', scale=' + z.poreScale + ', bump=' + z.poreBump;
    if (z.clearcoat) s += ', clearcoat=' + z.clearcoat;
    return s + ')';
  }
  return {
    melanin, baseTone: base, zones, bobMat,
    bob: Object.fromEntries(Object.keys(zones).map(k => [k, bobMat(k)])),
    truth: 'zone albedo/roughness/SSS variation, never one uniform skin material; ' +
      'ears and nose scatter most (thin + vascular), palms/soles least (thick)',
  };
}

/* ------------------------------------------------------------------ */
/* 3. Face structure                                                   */
/* ------------------------------------------------------------------ */

/*
 * Numbers for the sculpt, from human.js faceLandmarks plus the structure
 * v0.2 lacked. The googly-eye failure, named: eyeball whites too large,
 * too far forward, no upper-lid coverage, iris too small relative to the
 * opening, sclera paper-white. Real: iris diameter ~12 mm, palpebral
 * fissure ~10 mm tall so the lids always crop the iris top and bottom,
 * eyeball centre ~7-8 mm behind the orbital rim plane, sclera warm
 * off-white with vessels, wet tear line along the lower lid.
 */
function faceStructure(human, opts) {
  opts = opts || {};
  const seed = opts.seed !== undefined ? opts.seed : 7;
  const lm = H.faceLandmarks(human);
  const k = human.height / 1.75;
  const asym = {
    browHeightL: (hash01(seed, 1) - 0.5) * 0.0022 * k,
    browHeightR: (hash01(seed, 2) - 0.5) * 0.0022 * k,
    lidFoldL: 0.0035 * k + (hash01(seed, 3) - 0.5) * 0.0012 * k,
    lidFoldR: 0.0035 * k + (hash01(seed, 4) - 0.5) * 0.0012 * k,
    lipVolume: 1 + (hash01(seed, 5) - 0.5) * 0.10,
    cheekL: 1 + (hash01(seed, 6) - 0.5) * 0.06,
    cheekR: 1 + (hash01(seed, 7) - 0.5) * 0.06,
  };
  return {
    landmarks: lm,
    asymmetry: asym,
    eye: {
      eyeballRadius: 0.012 * k,
      irisDiameter: 0.012 * k,
      pupilDiameter: 0.0042 * k,
      socketDepth: 0.008 * k,          // eyeball centre behind rim plane
      fissureHeight: 0.010 * k,        // lid opening; crops iris top/bottom
      fissureWidth: 0.030 * k,
      upperLidCover: 0.0022 * k,       // mm of iris under upper lid at rest
      lowerLidCover: 0.0008 * k,
      lidThickness: 0.0025 * k,
      canthalTiltDeg: 4,               // outer corner slightly higher
      scleraColor: [0.88, 0.85, 0.80], // warm off-white, never paper white
      irisColor: opts.irisColor || [0.14, 0.08, 0.04],
      limbusRing: true,                // dark ring at iris edge
      tearMeniscus: 0.0006 * k,        // wet line, clearcoat
      gaze: opts.gaze || [0, 0],       // yaw/pitch degrees, saccade layer drives it
    },
    nose: {
      bridgeWidth: 0.014 * k,
      tipProjection: 0.022 * k,        // from face plane at nose base
      alarWidth: lm.noseWidth * 1.12,  // nostril wings slightly wider than intercanthal
      nostrilSize: [0.009 * k, 0.006 * k],
      columella: 0.004 * k,
      dorsumCurve: 'straight-to-slightly-concave',
    },
    lips: {
      mouthWidth: lm.mouthWidth,
      upperVolume: 0.0075 * k * asym.lipVolume,
      lowerVolume: 0.0095 * k * asym.lipVolume,  // lower lip fuller
      vermilionBorder: 0.0012 * k,
      philtrum: 0.012 * k,
      cornerLift: 0.0015 * k,          // neutral, not a painted smile
      mouthLineDepth: 0.0022 * k,
    },
    ear: {
      height: 0.062 * k,
      width: 0.034 * k,
      helixRim: 0.0035 * k,
      lobeLength: 0.016 * k,
      protrusionDeg: 22,               // ears stand off the skull, not painted on
      conchaDepth: 0.008 * k,
    },
    brow: { ridgeProjection: 0.006 * k, browHairLength: 0.008 * k, glabellaDepth: 0.004 * k },
    jaw: { angleWidth: 0.124 * k, chinProjection: 0.010 * k, masseterBulge: 0.004 * k },
    truth: 'lids crop the iris, eyeball sits in a socket, sclera is warm; ' +
      'features are modelled volumes on landmarks, not decals on an egg',
  };
}

/* ------------------------------------------------------------------ */
/* 4. Hair groom                                                       */
/* ------------------------------------------------------------------ */

/*
 * Guide-clump groom spec. Bob fur() grows strands on a cap; the mannequin
 * tell is the hard cap edge and uniform length. Fix: clump guides with
 * length/curl variation, hairline as a density falloff with temple
 * recession and sideburns, flyaway fraction, root->tip colour shift.
 */
function hairGroom(human, opts) {
  opts = opts || {};
  const spec = H.hairSpec(human, opts);
  const seed = opts.seed !== undefined ? opts.seed : 11;
  const clumps = [];
  const nClump = opts.clumps || 90;
  for (let i = 0; i < nClump; i++) {
    const u = hash01(seed, i * 3), v = hash01(seed, i * 3 + 1), w = hash01(seed, i * 3 + 2);
    clumps.push({
      /* scalp spherical coords: theta around, phi from crown */
      theta: u * Math.PI * 2,
      phi: Math.acos(1 - v * 0.92),                    // biased to crown/back
      lengthMul: 0.75 + w * 0.6,                       // uneven length, no helmet
      curlMul: 0.8 + hash01(seed, i * 5 + 1) * 0.45,
      flyaway: hash01(seed, i * 7 + 2) > 0.93,
    });
  }
  const p = spec.params;
  return {
    style: spec.style,
    strandCount: spec.strandCount,
    clumps,
    hairline: Object.assign({}, spec.hairline, {
      falloffM: 0.012,               // density fades over 12 mm, no hard edge
      sideburnLength: 0.028,
      napeTaper: 0.02,
      edgeIrregularity: 0.004,       // hairline is not a drawn arc
    }),
    bobFur: p.length > 0
      ? 'fur(length=' + (p.length * 1.15).toFixed(4) + ', density=' + (p.density * 1.9).toFixed(2) +
        ', thick=' + p.thick + ', lift=' + p.lift + ', clump=' + Math.min(0.92, p.clump + 0.18) +
        ', curl=' + p.curl + ', jitter=0.85, lie=(0, 0.3, -1), color=' +
        '(' + spec.color.join(', ') + '), tip=(' + spec.color.map(c => Math.min(1, c * 1.8 + 0.015).toFixed(4)).join(', ') + '))'
      : null,
    truth: 'clumped guides, uneven length, falloff hairline; a uniform fur cap is a helmet',
  };
}

/* ------------------------------------------------------------------ */
/* 5. Hands                                                            */
/* ------------------------------------------------------------------ */

function handSurface(human, side, curl01) {
  const hs = H.handSpec(human, side);
  const curl = clamp(curl01 || 0, 0, 1);
  const k = human.height / 1.75;
  const fingers = {};
  for (const f of H.FINGERS) {
    const segs = hs.fingerLengths[f];
    fingers[f] = {
      lengths: segs,
      total: segs.reduce((a, b) => a + b, 0),
      baseRadius: (f === 'thumb' ? 0.0105 : 0.0092) * k,
      tipRadius: (f === 'thumb' ? 0.0080 : 0.0068) * k,
      knuckleBulge: 1 + 0.16 * curl,              // knuckles emerge on curl
      knuckleBlanch: 0.45 * curl * curl,
      nail: { length: 0.011 * k, width: 0.009 * k, thickness: 0.0006 * k, color: [0.72, 0.58, 0.52], roughness: 0.32, clearcoat: 0.6 },
      webbingDepth: 0.012 * k,                    // fingers join at webs, not sticks from a slab
    };
  }
  return {
    side: side || 'L', curl,
    palm: { length: hs.palmLength, width: hs.palmWidth, thickness: hs.palmThickness, thenarBulge: 0.012 * k, hypothenarBulge: 0.008 * k },
    fingers,
    truth: 'varied finger lengths (middle longest), knuckle bulge + blanch on curl, nails, webbing; ' +
      'equal red sticks are the v0.2 failure',
  };
}

/* ------------------------------------------------------------------ */
/* 6. Clothing folds                                                   */
/* ------------------------------------------------------------------ */

/*
 * Fold formation at a flexing joint: compression folds bunch on the inner
 * side with wavelength set by fabric bending stiffness vs weight (stiff
 * denim = few deep folds, soft jersey = many shallow), amplitude grows
 * with flexion; tension lines radiate on the outer side. This is the
 * cheap analytic stand-in until XPBD cloth (HUMAN-SYSTEM H5) lands; it
 * drives fold rings/creases in the Bob scene so sleeves and jeans stop
 * reading as smooth tubes.
 */
const FABRICS = {
  denim:  { bending: 0.13, density: 0.38, foldWaveM: 0.045, foldAmpM: 0.0075, creaseSharpness: 0.7 },
  jacket: { bending: 0.16, density: 0.42, foldWaveM: 0.055, foldAmpM: 0.0085, creaseSharpness: 0.6 },
  jersey: { bending: 0.02, density: 0.18, foldWaveM: 0.026, foldAmpM: 0.0040, creaseSharpness: 0.35 },
  canvas: { bending: 0.20, density: 0.45, foldWaveM: 0.060, foldAmpM: 0.0090, creaseSharpness: 0.65 },
};

function clothingFolds(fabric, jointFlexDeg, opts) {
  opts = opts || {};
  const f = FABRICS[fabric] || FABRICS.jersey;
  const flex01 = clamp(Math.abs(jointFlexDeg || 0) / 130, 0, 1);
  const zoneM = opts.zoneM || 0.16;                       // fold zone length along limb
  const count = Math.max(0, Math.round((zoneM / f.foldWaveM) * (0.35 + 0.65 * flex01)));
  const folds = [];
  for (let i = 0; i < count; i++) {
    const t = count === 1 ? 0.5 : i / (count - 1);
    folds.push({
      offsetM: (t - 0.5) * zoneM,                          // from joint centre, along limb
      amplitudeM: f.foldAmpM * flex01 * Math.sin(Math.PI * (0.15 + 0.7 * t)),
      innerSide: true,
    });
  }
  return {
    fabric, flex01, folds,
    tensionLines: Math.round(2 + 4 * flex01),              // outer-side radiating creases
    hemSwingM: 0.012 * flex01,                             // loose hems lag the limb
    truth: 'folds bunch inside the joint, wavelength from fabric stiffness; smooth tubes are not clothes',
  };
}

/* ------------------------------------------------------------------ */
/* 7. CC0 seed route assessment (recorded decision)                    */
/* ------------------------------------------------------------------ */

/*
 * Checked 2027-01-01 against MPFB2's LICENSE.md (primary source):
 * bundled assets (base mesh, targets, rigs, poses, expressions, textures,
 * clothes) are CC0 1.0; add-on code is GPLv3 and is never vendored; output
 * carries no claim. MakeHuman standalone is NOT used: its grant carves
 * out automated/mass export, which is exactly FORGE's architecture.
 *
 * Sizes (GitHub contents, verified in research): base.obj 1,749,303 B
 * (19,158 verts with helper shell; 13,380 verts / 13,378 quads clean),
 * game_engine rig JSON 40,936 B (53 bones), its weights 3,026,778 B.
 * Macro targets are the trap: ~30 MB young-adult subset, ~110 MB full
 * set; the makehuman_system_assets pack is ~281 MB. None of those are
 * vendored whole: targets get distilled (PCA / curated subset) at build
 * time, assets fetched into a pinned, hash-checked cache, never into core.
 *
 * This lane does not download the seed: file scope is new surface files
 * only, and embedding 13k verts as a Bob mesh() literal would produce a
 * multi-MB recipe, defeating the small-recipe contract. The integration
 * step is a build-time fetcher + OBJ/target parser + retarget of the
 * 53-bone rig onto human.js's 65 bones. Until then: procedural surface.
 */
function cc0SeedAssessment() {
  return {
    verdict: 'adopt-mpfb2-assets-cc0, build-time fetch, never vendor code',
    licence: {
      assets: 'CC0 1.0 Universal (MPFB2 LICENSE.md section C)',
      code: 'GPLv3 (build-time tool only, never vendored into FORGE core)',
      output: 'no claim by MakeHuman team (LICENSE.md section D)',
      avoid: 'MakeHuman standalone (automated/mass-export carve-out); SMPL/AMASS (non-commercial); Mixamo raw files (no redistribution)',
    },
    assets: [
      { name: 'base.obj', bytes: 1749303, vertsWithHelpers: 19158, vertsClean: 13380, quadsClean: 13378, use: 'body/face topology seed; strip helper shell' },
      { name: 'rig.game_engine.json', bytes: 40936, bones: 53, use: 'starting weights/rig; retarget to FORGE 65-bone anatomy' },
      { name: 'weights.game_engine.json', bytes: 3026778, use: 'skin weights seed for deformation layer' },
      { name: 'macro targets (young adult subset)', bytes: 30416872, files: 96, use: 'distill only; do not vendor whole' },
      { name: 'macro targets (full set)', bytes: 110317300, files: 348, use: 'reject as vendored data; PCA/curated subset at build time' },
      { name: 'makehuman_system_assets pack', bytes: 280737770, use: 'reject whole-pack; cherry-pick CC0 items with per-file check' },
    ],
    integration: [
      'pinned fetch (commit + sha256) into assets cache outside core, licence file kept beside it',
      'OBJ + target (.target delta) parser in FORGE, clean-room; no MPFB2/MakeHuman code copied',
      'strip helper shell (19158 -> 13380 verts), keep quad topology loops at eyes/mouth/joints',
      'retarget 53-bone game_engine rig onto human.js 65 bones; re-derive weights where anatomy differs',
      'distill macro targets to FORGE identity parameters (age/weight/muscle/height) via sampled PCA',
      'skin/hair/eye/cloth systems stay FORGE-built (this module) on top of the seed topology',
    ],
    downloadedThisLane: false,
    reasonNotDownloaded: 'lane file scope (new surface files only) + recipe-size contract; ' +
      'a 13k-vert mesh() literal in a .pipe is not a small recipe. Fetcher is the next step.',
    sources: [
      'https://github.com/makehumancommunity/mpfb2/blob/master/LICENSE.md',
    ],
  };
}

/* ------------------------------------------------------------------ */
/* 8. Surface audit                                                    */
/* ------------------------------------------------------------------ */

function surfaceAudit(human, opts) {
  opts = opts || {};
  const defects = [];
  const flex = opts.elbowFlexDeg !== undefined ? opts.elbowFlexDeg : 90;
  const prof = limbProfile(human, 'upperArm.L', flex, { joint: 'elbow' });
  if (prof.bulge.volumeError > 0.02 && prof.bulge.skinRadius < 1 + (MUSCLE_DRIVE.upperArm.bulgeMax)) {
    defects.push({ code: 'VOLUME_LOSS', detail: 'muscle bulge not volume-preserving', value: prof.bulge.volumeError });
  }
  const minR = Math.min(...prof.profile.map(p => p.radius));
  if (minR < 0.030) defects.push({ code: 'CANDY_WRAPPER', detail: 'limb radius collapses at joint', value: minR });
  const face = faceStructure(human, opts);
  if (face.eye.upperLidCover <= 0) defects.push({ code: 'GOOGLY_EYE', detail: 'upper lid does not crop iris' });
  if (face.eye.scleraColor[0] > 0.93) defects.push({ code: 'PAPER_SCLERA', detail: 'sclera too white' });
  const skin = skinOptics(human, opts);
  const roughs = Object.values(skin.zones).map(z => z.roughness);
  if (Math.max(...roughs) - Math.min(...roughs) < 0.15) {
    defects.push({ code: 'UNIFORM_SKIN', detail: 'roughness does not vary by zone (plastic tell)' });
  }
  const asymMag = Math.abs(face.asymmetry.browHeightL - face.asymmetry.browHeightR);
  if (asymMag < 0.0001) defects.push({ code: 'SYMMETRY_TELL', detail: 'face perfectly symmetric' });
  return { defects, ok: defects.length === 0, profile: prof, face, skin };
}

module.exports = {
  MUSCLE_DRIVE, SKIN_ZONES, FABRICS,
  hash01, muscleBulge, skinSlide, limbProfile, bobTubeRadii,
  skinOptics, faceStructure, hairGroom, handSurface, clothingFolds,
  cc0SeedAssessment, surfaceAudit,
};
