/* FORGE hyperreal compiler v0.2 — small model selects, engine enforces.
 * A semantic spec (names, places, materials by name, mood by name) compiles
 * to a Bob .pipe path-traced scene with realism defaults a small model
 * cannot forget: bevelled edges, wear/dirt materials, physical sky or
 * motivated practicals, DOF camera, ACES, grain. Bob is MIT upstream run
 * as a separate process; FORGE owns the semantics, checks and direction. */
'use strict';
const fs = require('fs'), path = require('path');
const { execFileSync } = require('child_process');
const materials = require('./materials.js');

const BOB_CANDIDATES = [
  process.env.FORGE_BOB,
  path.join(__dirname, '..', 'upstream', 'bob', 'dist', 'bob-linux-x86_64'),
  'bob',
].filter(Boolean);
function bobPath() {
  for (const c of BOB_CANDIDATES) {
    try { fs.accessSync(c, fs.constants.X_OK); return c; } catch (e) { /* next */ }
  }
  return null;
}

/* Lighting rigs: motivated, physical. name -> bob lines */
const RIGS = {
  duskRainStreet: [
    'world(physical=4, sun=(-0.6, 0.35, 0.12), fog=0.018, fog_color="#2a3140", glow=(0.35,0.30,0.38))',
    'light("point", at=(2.6, -1.8, 4.6), color="#ffb45e", power=900)',
    'light("point", at=(-4.5, 2.5, 3.4), color="#ffd9a0", power=500)',
    'light("area", at=(0, 6, 5), look=(0,0,0), color="#8fb0d8", power=260, size=(6,3))',
  ],
  studioMacro: [ // values proven in Bob kit_real example, scaled to subject
    'world(top=(0.767,0.827,0.931), horizon=(0.955,0.955,0.964), bottom=(0.485,0.485,0.485), strength=0.6)',
    'light("area", at=(-2.5, -3.0, 3.5), look=(0,0,0.4), size=2.0, power=250)',
    'light("area", at=(3.0, 2.0, 2.0), look=(0,0,0.5), size=1.0, power=80, color=(0.906,0.945,1))',
  ],
  goldenHour: [
    'world(physical=2, sun=(-0.85, -0.35, 0.22), fog=0.006)',
  ],
  interiorWindow: [
    'world(physical=3, sun=(0.7, -0.5, 0.55), fog=0.002)',
    'light("area", at=(2.4, -1.0, 1.9), look=(0,0,0.8), color="#ffe8c8", power=320, size=(1.8,2.2))',
  ],
};

/* Camera presets: lens truth, not game FOV. */
const CAMERAS = {
  // aperture is lens diameter in METRES in Bob (0.025 in character_real)
  macro:    { fov: 32, aperture: 0.018 },
  streetLow:{ fov: 46, aperture: 0.012 },
  portrait: { fov: 36, aperture: 0.028 },
  wide:     { fov: 58, aperture: 0.008 },
};

function num(v) { return Math.round(v * 10000) / 10000; }
function vec(v) { return '(' + v.map(num).join(', ') + ')'; }

/* Compile one semantic part. Every hard part gets bevel + material by name;
 * raw primitives never reach the render un-bevelled (v0.1 toy cause #3). */
function compilePart(p) {
  const mat = ' | ' + materials.bobMat(p.material || 'concreteCurb');
  const at = p.at ? ' | move' + vec(p.at) : '';
  const rot = p.rot ? ' | rot' + vec(p.rot) : '';
  const bev = p.bevel === 0 ? '' : ' | bevel(all, ' + num(p.bevel || 0.008) + ', segs=3)';
  let shape;
  switch (p.type) {
    case 'box': shape = 'box' + vec(p.size); break;
    case 'cylinder': shape = 'cyl(' + num(p.r) + ', ' + num(p.h) + ', segs=' + (p.segs || 64) + ')'; break;
    case 'sphere': shape = 'sphere(' + num(p.r) + ', segs=64)'; break;
    case 'plane': shape = 'plane(' + num(p.size[0]) + ', ' + num(p.size[1]) + ')'; break;
    case 'torus': shape = 'torus(' + num(p.R) + ', ' + num(p.r) + ', segs=72)'; break;
    case 'pipe': shape = 'pipe(' + num(p.ro) + ', ' + num(p.ri) + ', ' + num(p.h) + ', segs=64)'; break;
    case 'raw': return p.pipe; // authored escape hatch, still checked by bob
    default: throw new Error('hyperreal: unknown part type ' + p.type);
  }
  return p.id + ' = ' + shape + (p.type === 'plane' ? '' : bev) + rot + at + mat;
}

/* spec: {name, rig, camera:{preset, at, look}, parts:[...], extra:[pipe lines],
 *        render:{size:[w,h], spp, bounces}} -> .pipe text */
function compile(spec) {
  const lines = ['# FORGE hyperreal compile: ' + (spec.name || 'scene'),
    '# small model selected semantics; engine enforced bevels/materials/light/camera'];
  for (const l of (RIGS[spec.rig || 'studioMacro'] || [])) lines.push(l);
  for (const p of spec.parts || []) lines.push(compilePart(p));
  for (const l of spec.extra || []) lines.push(l);
  const cam = spec.camera || {};
  const preset = CAMERAS[cam.preset || 'macro'];
  const at = cam.at || [2.4, -2.8, 1.6], look = cam.look || [0, 0, 0.3];
  const focus = Math.hypot(at[0]-look[0], at[1]-look[1], at[2]-look[2]);
  lines.push('camera(' + vec(at) + ', ' + vec(look) +
    ', fov=' + (cam.fov || preset.fov) + ', aperture=' + (cam.aperture || preset.aperture) +
    ', focus=' + num(cam.focus || focus) + ')');
  const r = spec.render || {};
  lines.push('render(size=(' + (r.size || [1920, 1080]).join(', ') + '), spp=' + (r.spp || 32) +
    ', bounces=' + (r.bounces || 8) + ', denoise=true, tonemap="aces", lens=0.35, ground=false)');
  return lines.join('\n') + '\n';
}

/* Render a .pipe via Bob, measuring wall time. Adaptive: spp by budget. */
function renderPipe(pipeFile, outPng, opts) {
  opts = opts || {};
  const bob = bobPath();
  if (!bob) throw new Error('Bob binary not found (set FORGE_BOB)');
  const args = ['eval', '--render', outPng];
  if (opts.size) args.push('--size', opts.size.join('x'));
  if (opts.spp) args.push('--spp', String(opts.spp));
  if (opts.fast) args.push('--fast');
  args.push(pipeFile);
  const t0 = Date.now();
  const log = execFileSync(bob, args, { encoding: 'utf8', timeout: opts.timeoutMs || 1800000 });
  return { out: outPng, seconds: (Date.now() - t0) / 1000, log: log.trim().split('\n').slice(-4) };
}

module.exports = { compile, compilePart, renderPipe, bobPath, RIGS, CAMERAS };
