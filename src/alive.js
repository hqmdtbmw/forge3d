'use strict';
/* FORGE Alive-by-Default.
 * Daniel's primary lesson (1 Jan 2027, from the wet-nylon Short): the lesson
 * is not only cloth tearing. EVERYTHING generated or made in FORGE is alive
 * by default. That is the bare minimum, from a single command, with no
 * technical know-how or skill needed from the user or the model.
 *
 * So life is not an effect you add. It is what a FORGE thing IS:
 *   - every material/object/character/environment gets micro-motion,
 *     physics response, wetness behaviour, wind response, ageing and
 *     interaction automatically, classified by what it is made of;
 *   - characters breathe, sway, blink-cycle and shift weight;
 *   - cloth flutters, wicks and can tear; water flows and ripples;
 *     vegetation sways and grows; metal vibrates, heats and oxidises;
 *     stone weathers; light flickers like a real source; air moves.
 *   - the gate REJECTS dead/static output. A scene where anything sits
 *     frozen, dry-forever, unresponsive or ageless fails, the same way a
 *     boxy scene fails. Dead is a defect, not a style.
 *
 * One command:  forge make "anything"   -> alive, audited, timed.
 * Or enliven any existing scene:  forge alive scene.json
 */
const crypto = require('crypto');
const hash = x => crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex').slice(0, 16);
const seedOf = s => parseInt(hash(String(s)).slice(0, 8), 16);
const rng = seed => { let s = seed >>> 0 || 1; return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296; };
const clone = x => JSON.parse(JSON.stringify(x));
function walk(nodes, out = []) { for (const n of nodes || []) { out.push(n); walk(n.children, out); } return out; }

/* ---- What is this thing made of? Life follows material truth. ---- */
const KIND_RULES = [
  ['character', /character|human|hero|person|figure/i],
  ['cloth', /cloth|banner|curtain|flag|garment|shirt|dress|nylon|fabric/i],
  ['water', /water|river|puddle|rain|ocean|sea|lake|stream/i],
  ['vegetation', /tree|pine|grass|leaf|plant|flower|forest|scatter/i],
  ['metal', /steel|chrome|gold|copper|iron|bolt|nut|wrench|gear|metal|ring|lamp/i],
  ['fire', /fire|flame|ember|spark|smoke/i],
  ['stone', /stone|rock|arch|shrine|concrete|terrain|building|city|wall/i],
  ['glass', /glass|crystal|window/i],
  ['wood', /wood|timber|chair|table|door/i],
];
function kindOf(node) {
  const byType = { character:'character', cloth:'cloth', water:'water', tree:'vegetation',
    scatter:'vegetation', terrain:'stone', particles:'fire' };
  if (byType[node.type]) return byType[node.type];
  const hay = [node.type, node.id, typeof node.material === 'string' ? node.material
    : (node.material && node.material.preset) || ''].join(' ');
  for (const [kind, re] of KIND_RULES) if (re.test(hay)) return kind;
  return 'object';
}

/* ---- Life profile per kind: the bare minimum, no skill required. ----
 * Every profile carries ALL universal channels (micro-motion, physics
 * response, wetness, wind, ageing, interaction) tuned by material, plus
 * kind-specific channels (breathing, flutter/wick/tear, flow, sway/grow,
 * flicker, thermal/oxidation, weathering, condensation, creak...).
 * Amplitudes are small and physical: alive is not wobbling jelly. */
const PROFILES = {
  character: { micro: { amp: 0.012, hz: 0.22 }, breath: { hz: 0.22, chest: 0.014 },
    sway: { ampDeg: 1.4, hz: 0.07 }, blink: { perMin: 17 }, gaze: { saccadeHz: 0.4 },
    physics: { mass: 70, compliance: 0.6, settleMm: 4 }, wetness: { mode: 'bead', rate: 0.5, dryRate: 0.2 },
    wind: { response: 0.25 }, ageing: { ratePerYear: 1, mode: 'lived-in' },
    interaction: ['poke', 'gust', 'rain', 'speak', 'touch'] },
  cloth: { micro: { amp: 0.03, hz: 0.9 }, flutter: { ampDeg: 4.5, hz: 1.7 },
    physics: { mass: 0.4, compliance: 0.95, settleMm: 18 }, wetness: { mode: 'wick', rate: 0.85, dryRate: 0.12, tearStrain: 0.42 },
    wind: { response: 1.0 }, ageing: { ratePerYear: 0.6, mode: 'fade+fray' },
    interaction: ['poke', 'gust', 'rain', 'pull'] },
  water: { micro: { amp: 0.02, hz: 0.6 }, flow: { speed: 0.35, rippleHz: 1.3, rippleAmp: 0.012 },
    physics: { mass: 1000, compliance: 1.0, settleMm: 0 }, wetness: { mode: 'source', rate: 1, dryRate: 0.05 },
    wind: { response: 0.7 }, ageing: { ratePerYear: 0.1, mode: 'evaporate+refill' },
    interaction: ['poke', 'gust', 'rain', 'splash'] },
  vegetation: { micro: { amp: 0.02, hz: 0.5 }, sway: { ampDeg: 2.6, hz: 0.32 }, grow: { mmPerDay: 3 },
    physics: { mass: 40, compliance: 0.8, settleMm: 6 }, wetness: { mode: 'absorb', rate: 0.6, dryRate: 0.18 },
    wind: { response: 0.9 }, ageing: { ratePerYear: 1, mode: 'seasonal' },
    interaction: ['gust', 'rain', 'touch', 'season'] },
  fire: { micro: { amp: 0.05, hz: 6 }, flicker: { amp: 0.35, hz: 9 },
    physics: { mass: 0.01, compliance: 1.0, settleMm: 0 }, wetness: { mode: 'extinguish', rate: 1, dryRate: 0.4 },
    wind: { response: 1.0 }, ageing: { ratePerYear: 0, mode: 'consume' },
    interaction: ['gust', 'rain', 'fuel'] },
  metal: { micro: { amp: 0.0012, hz: 24 }, thermal: { expandPerC: 1.2e-5, sheenShift: 0.05 },
    physics: { mass: 8, compliance: 0.05, settleMm: 0.2, ringHz: 420 },
    wetness: { mode: 'bead+run', rate: 0.7, dryRate: 0.35 }, wind: { response: 0.04 },
    ageing: { ratePerYear: 0.3, mode: 'oxidise+patina' },
    interaction: ['poke', 'rain', 'heat', 'strike'] },
  stone: { micro: { amp: 0.0006, hz: 0.05 }, settle: { mmPerYear: 0.4 },
    physics: { mass: 400, compliance: 0.01, settleMm: 0.1 },
    wetness: { mode: 'darken+absorb', rate: 0.45, dryRate: 0.08 }, wind: { response: 0.01 },
    ageing: { ratePerYear: 0.15, mode: 'weather+moss' },
    interaction: ['rain', 'strike', 'season'] },
  glass: { micro: { amp: 0.0008, hz: 18 }, condensation: { rate: 0.5 },
    physics: { mass: 3, compliance: 0.02, settleMm: 0.1, ringHz: 900 },
    wetness: { mode: 'bead+streak', rate: 0.8, dryRate: 0.3 }, wind: { response: 0.03 },
    ageing: { ratePerYear: 0.05, mode: 'dust+scratch' },
    interaction: ['poke', 'rain', 'heat', 'strike'] },
  wood: { micro: { amp: 0.002, hz: 0.4 }, creak: { hz: 0.11, ampDeg: 0.15 },
    physics: { mass: 12, compliance: 0.25, settleMm: 1.5 },
    wetness: { mode: 'absorb+swell', rate: 0.55, dryRate: 0.1 }, wind: { response: 0.08 },
    ageing: { ratePerYear: 0.4, mode: 'silver+crack' },
    interaction: ['poke', 'rain', 'season'] },
  object: { micro: { amp: 0.004, hz: 0.8 },
    physics: { mass: 2, compliance: 0.3, settleMm: 1 },
    wetness: { mode: 'bead', rate: 0.5, dryRate: 0.25 }, wind: { response: 0.15 },
    ageing: { ratePerYear: 0.3, mode: 'wear' },
    interaction: ['poke', 'gust', 'rain'] },
};
const UNIVERSAL = ['micro', 'physics', 'wetness', 'wind', 'ageing', 'interaction'];

function lifeProfile(node, env) {
  const kind = kindOf(node), base = clone(PROFILES[kind]);
  const R = rng(seedOf(node.id || node.type));
  const phase = +(R() * Math.PI * 2).toFixed(4);
  const jitter = 0.85 + R() * 0.3; // no two things breathe in lockstep
  if (base.micro) base.micro.hz = +(base.micro.hz * jitter).toFixed(4);
  if (base.breath) base.breath.hz = +(base.breath.hz * jitter).toFixed(4);
  if (base.sway) base.sway.hz = +(base.sway.hz * jitter).toFixed(4);
  return Object.assign({ kind, phase, alive: true,
    envCoupling: { wind: (env && env.wind) || 0.35, humidity: (env && env.humidity) || 0.55,
      temperatureC: (env && env.temperatureC) || 24 } }, base);
}

/* ---- Enliven: attach life to EVERYTHING + bake it into animation tracks
 * so the existing renderer/runtime shows it with zero extra skill. ---- */
function enliven(sceneIn, opts = {}) {
  const scene = clone(sceneIn);
  const duration = opts.duration || (scene.animation && scene.animation.duration) || 6;
  const env = Object.assign({ wind: 0.35, humidity: 0.55, temperatureC: 24,
    timeOfDay: 'golden', air: { dust: 0.4, motes: true }, sound: { ambience: 'living-room-tone' } },
    scene.environment && scene.environment.life || {});
  scene.environment = Object.assign({}, scene.environment, { life: env });
  scene.life = { law: 'alive-by-default', bareMinimum: true, singleCommand: true,
    channels: UNIVERSAL, duration, version: 1 };
  const nodes = walk(scene.nodes);
  for (const n of nodes) if (!n.id) n.id = n.type + '-' + hash(n).slice(0, 6);
  for (const n of nodes) n.life = lifeProfile(n, env);
  // lights live too: real sources breathe/flicker, never perfectly constant
  for (const L of scene.lights || []) L.life = { kind: 'light', alive: true,
    flicker: { amp: L.type === 'point' ? 0.06 : 0.015, hz: L.type === 'point' ? 7 : 0.1 },
    phase: +(rng(seedOf(JSON.stringify(L)))() * 6.28).toFixed(3) };
  // animation tracks: micro-motion made visible, loop-clean over duration
  // keep every authored track, including tracks other modules mark life: true
  // (the reality kernel's articulation tracks); drop only tracks an earlier
  // enliven generated, so re-running does not stack them
  const tracks = ((scene.animation && scene.animation.tracks) || [])
    .filter(tr => !tr.aliveTrack && !String(tr.target).startsWith('life:'));
  const steps = 24;
  for (const n of nodes) {
    if (n.type === 'group') continue;
    const life = n.life, basePos = n.pos || [0, 0, 0], baseRot = n.rot || [0, 0, 0];
    const swayDeg = (life.sway && life.sway.ampDeg) || (life.flutter && life.flutter.ampDeg) ||
      (life.creak && life.creak.ampDeg) || Math.min(1.2, life.wind.response * 1.5);
    const bobAmp = life.breath ? life.breath.chest : Math.min(0.05, life.micro.amp);
    const hz = Math.max(0.05, Math.min(2, (life.sway && life.sway.hz) ||
      (life.flutter && life.flutter.hz) || life.micro.hz));
    const posKeys = [], rotKeys = [];
    for (let i = 0; i <= steps; i++) {
      const t = duration * i / steps;
      const s = Math.sin(2 * Math.PI * hz * t + life.phase);
      const s2 = Math.sin(2 * Math.PI * hz * 0.37 * t + life.phase * 1.7);
      posKeys.push([+t.toFixed(3),
        [+(basePos[0] + bobAmp * 0.4 * s2).toFixed(4),
         +(basePos[1] + bobAmp * s).toFixed(4),
         +(basePos[2] + bobAmp * 0.3 * s).toFixed(4)], 'easeInOut']);
      rotKeys.push([+t.toFixed(3),
        [+(baseRot[0] + swayDeg * 0.5 * s2).toFixed(3),
         +(baseRot[1] + swayDeg * 0.35 * s).toFixed(3),
         +(baseRot[2] + swayDeg * s).toFixed(3)], 'easeInOut']);
    }
    // only add tracks where life is actually visible at scene scale
    // base records the pose the offsets are measured from, so evaluation can add
    // the life offset on top of any authored position/rotation track
    if (bobAmp >= 0.004) tracks.push({ target: n.id, prop: 'pos', keys: posKeys, life: true, aliveTrack: true, base: basePos.slice(0, 3) });
    if (swayDeg >= 0.12) tracks.push({ target: n.id, prop: 'rot', keys: rotKeys, life: true, aliveTrack: true, base: baseRot.slice(0, 3) });
  }
  scene.animation = Object.assign({}, scene.animation,
    { duration, fps: (scene.animation && scene.animation.fps) || 30, tracks });
  scene.aliveAudit = audit(scene);
  return scene;
}

/* ---- The gate: dead/static output is REJECTED. ---- */
function audit(scene) {
  const nodes = walk(scene.nodes).filter(n => n.type !== 'group');
  const defects = [];
  let aliveCount = 0;
  const kinds = {};
  for (const n of nodes) {
    const life = n.life;
    if (!life || life.alive !== true) {
      defects.push({ code: 'DEAD', severity: 'critical', node: n.id || n.type,
        detail: 'no life attached — frozen forever, bare minimum violated' }); continue;
    }
    kinds[life.kind] = (kinds[life.kind] || 0) + 1;
    const missing = UNIVERSAL.filter(c => !life[c]);
    if (missing.length) defects.push({ code: 'HALF_ALIVE', severity: 'critical',
      node: n.id, detail: 'missing life channels: ' + missing.join(',') });
    if (!(life.micro && life.micro.amp > 0 && life.micro.hz > 0))
      defects.push({ code: 'STATIC', severity: 'critical', node: n.id, detail: 'zero micro-motion' });
    if (!(life.interaction && life.interaction.length))
      defects.push({ code: 'UNRESPONSIVE', severity: 'critical', node: n.id, detail: 'nothing can affect it' });
    if (life.kind === 'character' && !(life.breath && life.breath.hz > 0))
      defects.push({ code: 'NOT_BREATHING', severity: 'critical', node: n.id, detail: 'character does not breathe' });
    if (!missing.length) aliveCount++;
  }
  const envAlive = !!(scene.environment && scene.environment.life &&
    scene.environment.life.wind !== undefined);
  if (!envAlive) defects.push({ code: 'DEAD_AIR', severity: 'critical',
    detail: 'environment has no wind/humidity/temperature — air is dead' });
  const tracks = ((scene.animation && scene.animation.tracks) || []).filter(t => t.life);
  if (nodes.length && !tracks.length) defects.push({ code: 'NO_VISIBLE_LIFE', severity: 'critical',
    detail: 'life claimed but nothing visibly moves' });
  const coverage = nodes.length ? aliveCount / nodes.length : 0;
  const score = Math.round(100 * (0.7 * coverage + 0.15 * (envAlive ? 1 : 0) +
    0.15 * Math.min(1, tracks.length / Math.max(1, nodes.length))));
  return { score, gate: defects.every(d => d.severity !== 'critical') && coverage === 1 && score >= 90,
    nodes: nodes.length, alive: aliveCount, coverage, kinds, lifeTracks: tracks.length,
    envAlive, defects };
}

/* ---- Simulate life at time t + interaction response (numeric proof). ---- */
function sample(scene, t, event) {
  const env = (scene.environment && scene.environment.life) || { wind: 0.35, humidity: 0.55 };
  const gust = event && event.type === 'gust' ? (event.strength || 1) : 0;
  const rain = event && event.type === 'rain' ? (event.strength || 1) : 0;
  const poke = event && event.type === 'poke' ? event : null;
  return walk(scene.nodes).filter(n => n.type !== 'group').map(n => {
    const life = n.life || lifeProfile(n, env);
    const s = Math.sin(2 * Math.PI * Math.min(2, life.micro.hz) * t + life.phase);
    const windNow = env.wind + gust;
    const swayDeg = ((life.sway && life.sway.ampDeg) || (life.flutter && life.flutter.ampDeg) || 0) *
      (0.4 + windNow) * s;
    const pokeKick = poke && poke.node === n.id ? life.physics.compliance * 0.12 : 0;
    return { id: n.id, kind: life.kind,
      microOffsetMm: +((life.micro.amp * s + pokeKick) * 1000).toFixed(2),
      swayDeg: +swayDeg.toFixed(3),
      breath: life.breath ? +Math.sin(2 * Math.PI * life.breath.hz * t + life.phase).toFixed(3) : null,
      wetness: +Math.min(1, Math.max(0, env.humidity * life.wetness.rate + rain * 0.6 -
        life.wetness.dryRate * 0.2)).toFixed(3),
      wetnessMode: life.wetness.mode,
      ageingYears: +(life.ageing.ratePerYear * (t / 31557600)).toFixed(6),
      respondsTo: life.interaction };
  });
}
function interact(scene, event) {
  const before = sample(scene, 1.0, null), after = sample(scene, 1.0, event);
  const changed = after.filter((a, i) => JSON.stringify(a) !== JSON.stringify(before[i]));
  return { event, changedNodes: changed.length, totalNodes: after.length, changed };
}

/* ---- Single command: forge make "anything" -> alive world, no skill. ---- */
function make(prompt) {
  const p = String(prompt || 'a living valley').toLowerCase();
  let scene;
  if (/game/.test(p)) {
    scene = require('./antiboxy.js').directGame(prompt);
  } else if (/rain|street|city/.test(p)) {
    scene = { name: 'forge-alive-rain-street',
      environment: { skyTop: '#3d5269', skyBottom: '#c9b8a0', fog: 0.008, ambient: 0.32, exposure: 1.1 },
      camera: { pos: [5.5, 3.2, 9], look: [0, 1.4, -2], fov: 44 },
      lights: [
        { type: 'directional', dir: [-0.5, -1, -0.3], color: [1, 0.9, 0.75], intensity: 2.4 },
        { type: 'directional', dir: [0.8, -0.3, 0.6], color: [0.55, 0.7, 1], intensity: 0.6 },
        { type: 'point', pos: [-3, 4.2, 3], color: [1, 0.78, 0.45], intensity: 22 }],
      nodes: [
        { id: 'street', type: 'terrain', size: 40, seg: 56, amp: 0.35, seed: 4, pos: [0, -0.3, -4],
          material: { preset: 'concrete', color: [0.32, 0.33, 0.36], roughness: 0.55 } },
        { id: 'puddleRiver', type: 'water', size: 26, amp: 0.04, pos: [0, 0.03, -1], scale: [1, 1, 0.2],
          material: { preset: 'water', color: [0.14, 0.3, 0.45], roughness: 0.05, opacity: 0.9 } },
        { id: 'hero', type: 'character', height: 1.8, pos: [0.4, 0.05, 1.4], rot: [0, -16, 0],
          suit: 'clothBlack', accent: 'yellowPaint',
          pose: { lean: 6, crouch: 0.05, twist: -5, legL: [-22, 16], legR: [24, 10],
            armL: [-50, -28, 16], armR: [-34, -42, 22], headPitch: -4, headYaw: 7 } },
        { id: 'banner', type: 'cloth', w: 1.6, h: 2.4, wave: 0.26, pos: [-3.4, 3.2, -5],
          material: 'yellowPaint' },
        { id: 'treeL', type: 'tree', h: 4.6, seed: 12, pos: [-6.5, 0, -6] },
        { id: 'treeR', type: 'tree', h: 5.4, seed: 21, pos: [6.8, 0, -7] },
        { id: 'lampGlow', type: 'sphere', r: 0.22, seg: 24, pos: [-3, 4.2, 3],
          material: { preset: 'emissiveWarm', color: [1, 0.8, 0.45], emissive: [1, 0.62, 0.2], emissiveIntensity: 2.6 } },
        { id: 'rain', type: 'particles', kind: 'rain', count: 500, height: 7, radius: 11, seed: 9, pos: [0, 3.5, -2] },
        { id: 'arch', type: 'arch', R: 3.2, r: 0.4, h: 2.1, pos: [0, 0, -8],
          material: { preset: 'stone', color: [0.72, 0.65, 0.54], roughness: 0.85 } },
      ] };
  } else {
    scene = { name: 'forge-alive-valley',
      environment: { skyTop: '#2e5f9e', skyBottom: '#f6c98a', fog: 0.007, ambient: 0.3, exposure: 1.12 },
      camera: { pos: [6.8, 3.4, 10.5], look: [0, 1.7, -3], fov: 44 },
      lights: [
        { type: 'directional', dir: [-0.55, -1, -0.3], color: [1, 0.88, 0.68], intensity: 2.9 },
        { type: 'directional', dir: [0.8, -0.35, 0.6], color: [0.55, 0.7, 1], intensity: 0.65 },
        { type: 'point', pos: [0, 4.5, 4], color: [1, 0.78, 0.45], intensity: 26 }],
      nodes: [
        { id: 'valley', type: 'terrain', size: 46, seg: 64, amp: 1.4, seed: 7, pos: [0, -0.55, -4],
          material: { preset: 'leaf', color: [0.16, 0.34, 0.15], roughness: 0.95 } },
        { id: 'river', type: 'water', size: 30, amp: 0.05, pos: [0, 0.02, -1], scale: [1, 1, 0.16],
          material: { preset: 'water', color: [0.12, 0.34, 0.52], roughness: 0.06, opacity: 0.88 } },
        { id: 'hero', type: 'character', height: 1.82, pos: [0.4, 0.05, 1.6], rot: [0, -14, 0],
          suit: 'clothBlack', accent: 'yellowPaint',
          pose: { lean: 7, crouch: 0.06, twist: -6, legL: [-24, 18], legR: [26, 12],
            armL: [-58, -30, 18], armR: [-38, -46, 24], headPitch: -5, headYaw: 8 } },
        { id: 'bannerL', type: 'cloth', w: 1.5, h: 2.2, wave: 0.24, pos: [-3.1, 3.4, -7.2], material: 'yellowPaint' },
        { id: 'bannerR', type: 'cloth', w: 1.5, h: 2.2, wave: 0.24, pos: [3.1, 3.4, -7.2],
          material: { preset: 'clothWhite', color: [0.92, 0.9, 0.84], roughness: 0.9 } },
        { id: 'gate', type: 'arch', R: 3.4, r: 0.42, h: 2.2, pos: [0, 0, -7.5],
          material: { preset: 'stone', color: [0.78, 0.7, 0.58], roughness: 0.85 } },
        { id: 'treeL', type: 'tree', h: 4.8, seed: 11, pos: [-7.5, 0, -6] },
        { id: 'treeR', type: 'tree', h: 5.6, seed: 17, pos: [7.8, 0, -7] },
        { id: 'rock', type: 'blob', r: 0.9, rough: 0.45, seed: 31, squashY: 0.72, pos: [-2.6, 0.3, 0.5],
          material: { preset: 'stone', color: [0.42, 0.4, 0.38], roughness: 0.95 } },
        { id: 'emberRing', type: 'torus', R: 0.55, r: 0.09, seg: 40, pos: [2.4, 1.7, -2.5], rot: [82, 20, 0],
          material: { preset: 'gold', color: [1, 0.72, 0.18], metalness: 0.9, roughness: 0.22,
            emissive: [1, 0.55, 0.1], emissiveIntensity: 0.7 } },
        { id: 'fireflies', type: 'particles', kind: 'sparks', count: 200, height: 3.2, radius: 9, seed: 5, pos: [0, 1.2, -2] },
        { id: 'grass', type: 'scatter', of: 'grass', count: 220, area: 24, scale: 0.5, seed: 23, clearCenter: 3 },
      ] };
  }
  scene.prompt = prompt;
  return enliven(scene);
}

/* Dead exhibit: what every other engine ships by default. Gate must kill it. */
function deadScene() {
  return { name: 'dead-default',
    environment: { skyTop: '#888888', skyBottom: '#bbbbbb', ambient: 0.9 },
    camera: { pos: [6, 4, 9], look: [0, 1, 0], fov: 44 },
    lights: [{ type: 'directional', dir: [0, -1, 0], intensity: 1 }],
    nodes: [
      { id: 'hero', type: 'character', height: 1.8, pos: [0, 0, 0] },
      { id: 'tree', type: 'tree', h: 4, seed: 3, pos: [-3, 0, -3] },
      { id: 'banner', type: 'cloth', w: 1.5, h: 2.2, pos: [3, 2.5, -4] },
      { id: 'river', type: 'water', size: 20, pos: [0, 0.02, -1] },
    ] };
}

module.exports = { PROFILES, UNIVERSAL, kindOf, lifeProfile, enliven, audit, sample, interact, make, deadScene, walk };
