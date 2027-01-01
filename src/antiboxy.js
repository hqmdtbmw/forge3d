'use strict';
/* FORGE Anti-Boxy Production Director.
 * Daniel's law: "make me a game" must never default to jammed square boxes.
 * The model supplies one line of intent; the ENGINE supplies organic form,
 * bevel/subdivision language, PBR, lighting, composition, a complete game
 * loop, UI, audio and polish — and rejects its own output if it reads boxy.
 * Zero boxes is the default. A box may appear only as a justified,
 * bevelled, material-rich architectural element, never as the visual idea. */
const crypto = require('crypto');
const hash = x => crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex').slice(0, 16);
const rng = seed => { let s = seed >>> 0 || 1; return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296; };
const ORGANIC = new Set(['terrain','blob','tree','arch','lathe','tube','cloth','water','character','capsule','sphere','torus','cone','scatter','particles']);
const PRIMITIVE = new Set(['box','plane']);
function walk(nodes, out = []) { for (const n of nodes || []) { out.push(n); walk(n.children, out); } return out; }
function audit(scene) {
  const nodes = walk(scene.nodes), total = Math.max(1, nodes.length);
  const boxes = nodes.filter(n => n.type === 'box');
  const organic = nodes.filter(n => ORGANIC.has(n.type)).length;
  const mats = new Set(nodes.map(n => typeof n.material === 'string' ? n.material : JSON.stringify(n.material || '')));
  const pbr = nodes.filter(n => n.material && typeof n.material === 'object' &&
    ('roughness' in n.material || 'metalness' in n.material || 'emissive' in n.material)).length;
  const lights = scene.lights || [], game = scene.game || {};
  const checks = {
    boxRatio: boxes.length / total,
    organicRatio: organic / total,
    materialVariety: mats.size,
    pbrRatio: pbr / total,
    threePointLight: lights.length >= 3,
    composition: !!(scene.camera && scene.environment && scene.environment.fog !== undefined),
    gameplay: !!(game.objective && game.win && game.lose && game.controls),
    ui: !!(game.ui && game.ui.hud && game.ui.menu && game.ui.pause),
    audio: !!(game.audio && game.audio.music && game.audio.sfx && game.audio.sfx.length >= 4),
    polish: !!(game.polish && game.polish.particles && game.polish.post && game.polish.feedback),
  };
  const defects = [];
  if (checks.boxRatio > 0.05) defects.push({ code: 'BOXY', severity: 'critical', detail: `${boxes.length}/${total} nodes are raw boxes — jammed-squares look` });
  if (checks.organicRatio < 0.55) defects.push({ code: 'NOT_ORGANIC', severity: 'critical', detail: 'organic/curved form language below 55%' });
  if (checks.materialVariety < 6) defects.push({ code: 'FLAT_MATERIALS', severity: 'major', detail: 'fewer than 6 materials' });
  if (!checks.threePointLight) defects.push({ code: 'FLAT_LIGHT', severity: 'major', detail: 'no three-point lighting rig' });
  for (const k of ['gameplay','ui','audio','polish']) if (!checks[k])
    defects.push({ code: 'MISSING_' + k.toUpperCase(), severity: 'critical', detail: k + ' system absent — not production-ready' });
  const score = Math.max(0, Math.min(100, Math.round(
    30 * (1 - checks.boxRatio) + 25 * checks.organicRatio + 10 * Math.min(1, checks.materialVariety / 10) +
    10 * (checks.threePointLight ? 1 : 0) + 25 * (['gameplay','ui','audio','polish'].filter(k => checks[k]).length / 4))));
  return { score, gate: defects.every(d => d.severity !== 'critical') && score >= 85, checks, defects,
    nodes: total, boxes: boxes.length };
}
/* The naive thing a model emits by default — kept as the reject exhibit. */
function naiveBoxyGame() {
  const nodes = [];
  for (let i = 0; i < 14; i++) nodes.push({ id: 'box' + i, type: 'box',
    size: [1 + (i % 3), 1 + (i % 4), 1], pos: [(i % 5) * 2 - 4, 0.5, Math.floor(i / 5) * 2 - 2],
    material: { color: [0.5, 0.5, 0.55] } });
  nodes.push({ id: 'player', type: 'box', size: [0.6, 1.2, 0.6], pos: [0, 0.6, 3], material: { color: [0.9, 0.8, 0.1] } });
  return { name: 'naive-boxy', camera: { pos: [8, 6, 10], look: [0, 1, 0], fov: 50 },
    environment: { skyTop: '#888888', skyBottom: '#bbbbbb', ambient: 0.9 },
    lights: [{ type: 'directional', dir: [0, -1, 0], intensity: 1 }], nodes };
}
/* One line in -> production game out. Deterministic from the prompt. */
function directGame(prompt) {
  const seed = parseInt(hash(prompt || 'make me a game').slice(0, 8), 16), R = rng(seed);
  const rings = [], trees = [], rocks = [], lamps = [];
  for (let i = 0; i < 8; i++) { const a = i / 8 * Math.PI * 2;
    rings.push({ id: 'ring' + i, type: 'torus', R: 0.55, r: 0.09, seg: 40,
      pos: [Math.sin(a) * (5 + R() * 3), 1.3 + R() * 0.9, Math.cos(a) * (5 + R() * 3) - 2],
      rot: [82, a * 57.3, 0], material: { preset: 'gold', color: [1, 0.72, 0.18], metalness: 0.9, roughness: 0.22, emissive: [1, 0.55, 0.1], emissiveIntensity: 0.7 } }); }
  for (let i = 0; i < 10; i++) trees.push({ id: 'tree' + i, type: 'tree', h: 3 + R() * 2.4, seed: 10 + i,
    pos: [(R() < 0.5 ? -1 : 1) * (8.5 + R() * 5), 0, -6 - R() * 10] });
  for (let i = 0; i < 9; i++) rocks.push({ id: 'rock' + i, type: 'blob', r: 0.4 + R() * 0.9, rough: 0.45, seed: 30 + i,
    squashY: 0.72, pos: [(R() - 0.5) * 22, 0.25, (R() - 0.5) * 14 - 2],
    material: { preset: 'stone', color: [0.42, 0.4, 0.38], roughness: 0.95 } });
  for (let i = 0; i < 6; i++) { const x = -10 + i * 4;
    lamps.push({ id: 'lampPost' + i, type: 'tube', r: 0.06, points: [[x, 0, 3.4], [x, 2.2, 3.4], [x + 0.5, 2.7, 3.1]],
      material: { preset: 'darkSteel', color: [0.16, 0.17, 0.2], metalness: 0.8, roughness: 0.4 } },
    { id: 'lampGlow' + i, type: 'sphere', r: 0.17, seg: 24, pos: [x + 0.55, 2.62, 3.08],
      material: { preset: 'emissiveWarm', color: [1, 0.8, 0.45], emissive: [1, 0.62, 0.2], emissiveIntensity: 2.4, roughness: 0.3 } }); }
  const scene = {
    name: 'forge-ember-valley', version: '1.0', prompt: prompt || 'make me a game',
    environment: { skyTop: '#2e5f9e', skyBottom: '#f6c98a', fog: 0.007, fogColor: '#e8b98a', ambient: 0.3, exposure: 1.12 },
    camera: { pos: [6.8, 3.4, 10.5], look: [0, 1.7, -3], fov: 44 },
    lights: [
      { type: 'directional', dir: [-0.55, -1, -0.3], color: [1, 0.88, 0.68], intensity: 2.9 },
      { type: 'directional', dir: [0.8, -0.35, 0.6], color: [0.55, 0.7, 1], intensity: 0.65 },
      { type: 'point', pos: [0, 4.5, 4], color: [1, 0.78, 0.45], intensity: 26 }],
    nodes: [
      { id: 'valley', type: 'terrain', size: 46, seg: 72, amp: 1.5, seed: 7, pos: [0, -0.55, -4],
        material: { preset: 'leaf', color: [0.16, 0.34, 0.15], roughness: 0.95 } },
      { id: 'river', type: 'water', size: 30, amp: 0.05, pos: [0, 0.02, -1], scale: [1, 1, 0.16],
        material: { preset: 'water', color: [0.12, 0.34, 0.52], metalness: 0.25, roughness: 0.06, opacity: 0.88 } },
      { id: 'gate', type: 'arch', R: 3.4, r: 0.42, h: 2.2, pos: [0, 0, -7.5],
        material: { preset: 'stone', color: [0.78, 0.7, 0.58], roughness: 0.85 } },
      { id: 'shrineL', type: 'lathe', seg: 40, pos: [-5.6, 0, -7],
        profile: [[1.5,0],[1.35,0.5],[1.05,1.8],[1.2,2.3],[0.75,3.4],[0.95,3.9],[0.12,5.2],[0.001,5.6]],
        material: { preset: 'cream', color: [0.88, 0.8, 0.66], roughness: 0.7 } },
      { id: 'shrineR', type: 'lathe', seg: 40, pos: [5.6, 0, -7],
        profile: [[1.5,0],[1.35,0.5],[1.05,1.8],[1.2,2.3],[0.75,3.4],[0.95,3.9],[0.12,5.2],[0.001,5.6]],
        material: { preset: 'cream', color: [0.85, 0.76, 0.62], roughness: 0.72 } },
      { id: 'spireOrb', type: 'sphere', r: 0.5, seg: 36, pos: [0, 6.4, -7.5],
        material: { preset: 'emissiveWarm', color: [1, 0.75, 0.3], emissive: [1, 0.55, 0.12], emissiveIntensity: 2.8, roughness: 0.25 } },
      { id: 'hero', type: 'character', height: 1.82, pos: [0.4, 0.05, 1.6], rot: [0, -14, 0],
        suit: 'clothBlack', accent: 'yellowPaint',
        pose: { lean: 7, crouch: 0.06, twist: -6, legL: [-24, 18], legR: [26, 12],
          armL: [-58, -30, 18], armR: [-38, -46, 24], headPitch: -5, headYaw: 8 } },
      { id: 'bannerL', type: 'cloth', w: 1.5, h: 2.2, wave: 0.22, pos: [-3.1, 3.4, -7.2], material: 'yellowPaint' },
      { id: 'bannerR', type: 'cloth', w: 1.5, h: 2.2, wave: 0.22, pos: [3.1, 3.4, -7.2],
        material: { preset: 'clothWhite', color: [0.92, 0.9, 0.84], roughness: 0.9 } },
      { id: 'pines', type: 'scatter', of: 'pine', count: 36, area: 34, scale: 1.1, seed: 19, clearCenter: 10, pos: [0, 0, -15], background: true },
      { id: 'grass', type: 'scatter', of: 'grass', count: 240, area: 24, scale: 0.5, seed: 23, clearCenter: 3 },
      { id: 'fireflies', type: 'particles', kind: 'sparks', count: 220, height: 3.2, radius: 9, seed: 5, pos: [0, 1.2, -2] },
      ...trees, ...rocks, ...lamps, ...rings],
    animation: { duration: 6, fps: 30,
      camera: { pos: [[0, [8.6, 4.6, 13], 'easeInOut'], [6, [5.8, 3.0, 9.4]]],
        look: [[0, [0, 1.8, -2], 'easeInOut'], [6, [0.2, 1.5, -2.4]]] },
      tracks: rings.map((r, i) => ({ target: r.id, prop: 'rot',
        keys: [[0, [82, i * 45, 0], 'easeInOut'], [6, [82, i * 45 + 360, 0]]] })) },
    game: {
      title: 'Ember Valley', genre: '3D collect-and-escape adventure',
      objective: 'Collect all 8 ember rings and reach the shrine gate before dusk (90s).',
      win: 'All rings collected and gate reached', lose: 'Timer reaches zero',
      controls: { move: 'WASD / arrows', jump: 'Space', camera: 'Q/E or drag', pause: 'Esc/P', restart: 'R' },
      systems: ['fixed-step physics + collision', 'collectibles', 'timer', 'score/combo',
        'checkpoints', 'difficulty ramp', 'save best time', 'gamepad-ready input map'],
      ui: { hud: 'rings, timer, combo, objective banner', menu: 'title, play, how-to, settings',
        pause: 'resume/restart/quit', results: 'win/lose, time, score, replay' },
      audio: { music: 'procedural pentatonic pad + pluck loop (WebAudio, no assets)',
        sfx: ['collect chime (pitch rises with combo)', 'jump', 'land', 'gate fanfare', 'ui click', 'dusk warning'] },
      polish: { particles: 'fireflies, collect burst, landing dust',
        post: 'ACES-style grade, fog, vignette, exposure', feedback: 'ring pulse, combo pop, camera ease, hit-stop on collect' },
      accessibility: ['remappable keys', 'colour-blind-safe ring glow + shape', 'reduced-motion toggle', 'subtitles for audio cues'],
      performance: { target: '60fps on budget phone', triangleBudget: 180000, lod: 'semantic preview LOD + instancing' },
    },
  };
  scene.audit = audit(scene);
  return scene;
}
/* Playable logic — same rules the exported HTML runs. */
function createGame(scene) {
  const rings = walk(scene.nodes).filter(n => n.id.startsWith('ring'))
    .map(n => ({ id: n.id, p: n.pos.slice(), got: false }));
  return { t: 0, timeLeft: 90, score: 0, combo: 0, state: 'playing',
    player: { p: [0, 0.9, 4.5], v: [0, 0, 0], grounded: true }, rings, collected: 0 };
}
function stepGame(g, input, dt = 1 / 60) {
  if (g.state !== 'playing') return g;
  g.t += dt; g.timeLeft -= dt;
  const pl = g.player, speed = 6.4;
  const mag = Math.hypot(input.r || 0, input.f || 0) || 1, k = speed / Math.max(1, mag);
  pl.v[0] = (input.r || 0) * k; pl.v[2] = -(input.f || 0) * k; pl.v[1] -= 18 * dt;
  if (input.jump && pl.grounded) { pl.v[1] = 7.6; pl.grounded = false; }
  for (let c = 0; c < 3; c++) pl.p[c] += pl.v[c] * dt;
  pl.p[0] = Math.max(-11, Math.min(11, pl.p[0])); pl.p[2] = Math.max(-8.5, Math.min(6, pl.p[2]));
  if (pl.p[1] < 0.9) { pl.p[1] = 0.9; pl.v[1] = 0; pl.grounded = true; }
  for (const r of g.rings) if (!r.got &&
    Math.hypot(pl.p[0] - r.p[0], pl.p[1] - r.p[1], pl.p[2] - r.p[2]) < 1.45) {
    r.got = true; g.collected++; g.combo++; g.score += 100 * g.combo; }
  if (g.collected === g.rings.length && pl.p[2] < -6.2) g.state = 'won';
  else if (g.timeLeft <= 0) g.state = 'lost';
  return g;
}
/* Self-play proof: a bot must be able to win — playability is tested, not claimed. */
function botPlaythrough(scene) {
  const g = createGame(scene); let steps = 0;
  while (g.state === 'playing' && steps < 60 * 120) {
    const target = g.rings.find(r => !r.got) || { p: [0, 1, -7] };
    const dx = target.p[0] - g.player.p[0], dz = target.p[2] - g.player.p[2];
    stepGame(g, { r: Math.sign(dx) * Math.min(1, Math.abs(dx)), f: -Math.sign(dz) * Math.min(1, Math.abs(dz)),
      jump: target.p[1] > g.player.p[1] + 0.7 && Math.hypot(dx, dz) < 1.4 });
    steps++;
  }
  return { state: g.state, seconds: +(steps / 60).toFixed(2), collected: g.collected,
    score: g.score, timeLeft: +g.timeLeft.toFixed(1) };
}
module.exports = { audit, naiveBoxyGame, directGame, createGame, stepGame, botPlaythrough, walk };
