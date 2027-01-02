#!/usr/bin/env node
/* FORGE v0.4 film lane — one recipe, a short film in seconds.
 *
 * A directed 8s native-1080p short built only from existing FORGE parts
 * (mechanism bolt/nut/wrench/gear + rain-drain street/rain + parametric
 * visor engineer), animated procedurally per frame: walk in, idle alive,
 * jump, grip the wrench, push the nut tight around its arc, triumph.
 * Camera is a directed dolly/orbit. Sound is synthesised (rain, steps,
 * clanks, ratchet, gear, pad) — no samples, no external assets.
 *
 * Renderer: film tier of the instant path. Same evaluated scene graph,
 * scanline rasteriser, per-vertex (Gouraud) lighting with the scene's
 * real lights, vertex colours, fog, transparent pass (rain/puddles),
 * ACES + vignette + deterministic grain. Deterministic: same t, same
 * pixels. Beauty/path-traced stills remain the Bob pipe's job; this tier
 * exists so a film exports in seconds on a small machine.
 *
 *   node src/film.js [--out proofs/v04/forge-film.mp4] [--fps 24]
 *                    [--duration 8] [--width 1920 --height 1080]
 * Writes the mp4 (H.264+AAC), beat stills, a contact sheet, the t=0
 * recipe and measurements.json next to it. Timings are measured, and
 * build / preview / export are reported separately.
 */
'use strict';
const fs = require('fs'), path = require('path'), cp = require('child_process');
const FORGE = require('./forge.js');

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
const seg = (t, a, b) => clamp((t - a) / (b - a), 0, 1);
const smooth = t => t * t * (3 - 2 * t);
const easeIO = t => t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
const easeOut = t => 1 - Math.pow(1 - t, 3);
const D2R = Math.PI / 180;

/* Film-tier bolt: the core bolt's thread is a Catmull-Rom tube sweep
 * (26,856 tris — most of the frame budget, invisible at film distance).
 * Same silhouette/materials, direct helix: ~2.6k tris. Registered through
 * FORGE's public plugin API; recipes using it need this module loaded. */
FORGE.registerNodeType('filmBolt', p => {
  const r = p.r || 0.42, len = p.len || 2.6, pitch = p.pitch || 0.24;
  const steel = { color: [0.48, 0.51, 0.55], metalness: 0.9, roughness: 0.32 };
  const brushed = { color: [0.42, 0.45, 0.49], metalness: 0.9, roughness: 0.48 };
  const mk = () => ({ pos: [], norm: [], idx: [], col: null, closed: true });
  const vert = (g, x, y, z, nx, ny, nz) => { g.pos.push(x, y, z); g.norm.push(nx, ny, nz); return g.pos.length / 3 - 1; };
  const shaft = mk(), SEG = 28;
  for (let i = 0; i <= SEG; i++) { const a = i / SEG * Math.PI * 2, co = Math.cos(a), si = Math.sin(a);
    vert(shaft, r * 0.92 * co, -len / 2, r * 0.92 * si, co, 0, si);
    vert(shaft, r * 0.92 * co, len / 2, r * 0.92 * si, co, 0, si); }
  for (let i = 0; i < SEG; i++) { const a = i * 2; shaft.idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3); }
  const thread = mk(), turns = len / pitch, rings = Math.round(turns * 18), TS = 6, tr = pitch * 0.25;
  for (let i = 0; i <= rings; i++) {
    const u = i / rings, a = u * turns * Math.PI * 2;
    const cx = r * 0.95 * Math.cos(a), cz = r * 0.95 * Math.sin(a), cy = -len / 2 + pitch / 2 + u * (len - pitch);
    for (let j = 0; j <= TS; j++) { const b = j / TS * Math.PI * 2;
      const nx = Math.cos(b) * Math.cos(a), ny = Math.sin(b), nz = Math.cos(b) * Math.sin(a);
      vert(thread, cx + tr * nx, cy + tr * ny, cz + tr * nz, nx, ny, nz); } }
  for (let i = 0; i < rings; i++) for (let j = 0; j < TS; j++) {
    const a = i * (TS + 1) + j, b = a + TS + 1; thread.idx.push(a, b, a + 1, a + 1, b, b + 1); }
  const head = mk(), hr = r * 1.75, hh = r * 1.1, hy = len / 2 + r * 0.55;
  for (let i = 0; i < 6; i++) {
    const a0 = i / 6 * Math.PI * 2 + Math.PI / 6, a1 = (i + 1) / 6 * Math.PI * 2 + Math.PI / 6;
    const p0 = [hr * Math.cos(a0), hr * Math.sin(a0)], p1 = [hr * Math.cos(a1), hr * Math.sin(a1)];
    const mx = (p0[0] + p1[0]) / 2, mz = (p0[1] + p1[1]) / 2, ml = Math.hypot(mx, mz) || 1;
    const i0 = vert(head, p0[0], hy - hh / 2, p0[1], mx / ml, 0, mz / ml);
    const i1 = vert(head, p1[0], hy - hh / 2, p1[1], mx / ml, 0, mz / ml);
    const i2 = vert(head, p1[0], hy + hh / 2, p1[1], mx / ml, 0, mz / ml);
    const i3 = vert(head, p0[0], hy + hh / 2, p0[1], mx / ml, 0, mz / ml);
    head.idx.push(i0, i1, i2, i0, i2, i3);
    const c0 = vert(head, 0, hy + hh / 2, 0, 0, 1, 0);
    const t0 = vert(head, p0[0], hy + hh / 2, p0[1], 0, 1, 0);
    const t1 = vert(head, p1[0], hy + hh / 2, p1[1], 0, 1, 0);
    head.idx.push(c0, t1, t0); }
  const washer = mk(), wr = r * 1.45, wy = len / 2 + r * 0.12;
  for (let i = 0; i <= SEG; i++) { const a = i / SEG * Math.PI * 2, co = Math.cos(a), si = Math.sin(a);
    vert(washer, wr * co, wy - r * 0.14, wr * si, co, 0, si);
    vert(washer, wr * co, wy + r * 0.14, wr * si, co, 0, si); }
  for (let i = 0; i < SEG; i++) { const a = i * 2; washer.idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3); }
  return [{ geo: shaft, material: steel, name: 'shaft' }, { geo: thread, material: steel, name: 'thread' },
          { geo: head, material: steel, name: 'head' }, { geo: washer, material: brushed, name: 'washerFace' }];
});

/* ---------------- story state: every beat is a function of t ----------------
 * 0.0-1.9 walk in through rain   1.9-2.6 idle alive, point at the bolt
 * 2.6-3.4 jump onto the disc    3.4-4.1 land, grip, strain anticipation
 * 4.1-6.6 push: wrench+nut arc  6.6-7.0 release, step back
 * 7.0-8.0 triumph idle, camera hero push-in                        */
const BOLT = [0.55, -0.55];          // bolt axis x,z on the disc
const DISC_Y = 0.14;                 // disc top height
const WRENCH_LEN = 2.7, WRENCH_JAW = 1.02;
const RING_OFF = WRENCH_LEN * 0.8 + WRENCH_JAW * 0.5; // handle end -> ring centre
const PHI0 = 150, PHI1 = 38;         // wrench-end angle (deg, XZ, +z = camera)

function mechState(t) {
  const rock = -4 * Math.sin(seg(t, 3.55, 4.1) * Math.PI);       // anticipation
  const u = seg(t, 4.1, 6.6);
  const judder = Math.sin(u * Math.PI * 7) * 1.1 * (1 - u) * seg(u, 0, 0.15);
  const phi = PHI0 + rock - (PHI0 - PHI1) * easeIO(u) + judder;
  const settle = t > 6.6 ? Math.sin((t - 6.6) * 14) * 0.012 * Math.exp(-(t - 6.6) * 4) : 0;
  const nutY = 0.95 + 0.40 * easeIO(u) + settle;
  const gear = 560 * u * u + (t > 6.6 ? 130 * (1 - Math.exp(-(t - 6.6) * 1.6)) : 0);
  const burst = c => Math.exp(-Math.pow((t - c) / 0.16, 2));
  const sparks = Math.max(burst(4.18), burst(6.5), 0.35 * burst(5.35));
  return { phi, nutY, nutRot: PHI0 - phi, gear, sparks, pushU: u };
}
const gripPoint = phi => { const a = phi * D2R;
  const end = [BOLT[0] + RING_OFF * Math.cos(a), BOLT[1] + RING_OFF * Math.sin(a)];
  const tang = [Math.sin(a), -Math.cos(a)]; // direction of travel as phi falls
  return [end[0] - tang[0] * 0.46 + Math.cos(a) * 0.06,
          end[1] - tang[1] * 0.46 + Math.sin(a) * 0.06]; };

function lerpPose(a, b, f) {
  const o = {};
  for (const k of Object.keys(b)) {
    o[k] = Array.isArray(b[k]) ? b[k].map((v, i) => lerp((a[k] || b[k])[i], v, f))
                               : lerp(a[k] === undefined ? b[k] : a[k], b[k], f);
  }
  return o;
}
const POSE = {
  idle:    { legL: [-6, 8], legR: [7, 6], armL: [6, -16, 13], armR: [-6, -18, 13], lean: 3, crouch: 0.02, twist: 0, headPitch: -4, headYaw: 0 },
  point:   { legL: [-8, 9], legR: [9, 7], armL: [10, -14, 14], armR: [-96, -6, 16], lean: 5, crouch: 0.03, twist: -10, headPitch: -14, headYaw: 18 },
  crouch:  { legL: [-42, 58], legR: [18, 64], armL: [-38, -30, 18], armR: [-44, -26, 18], lean: 20, crouch: 0.24, twist: 0, headPitch: -8, headYaw: 0 },
  jump:    { legL: [-58, 74], legR: [-24, 88], armL: [-148, -24, 28], armR: [-126, -36, 26], lean: 13, crouch: 0.05, twist: -6, headPitch: -12, headYaw: 8 },
  grip:    { legL: [-16, 14], legR: [16, 12], armL: [-64, -14, 17], armR: [-58, -18, 17], lean: 19, crouch: 0.09, twist: 0, headPitch: -16, headYaw: 0 },
  triumph: { legL: [-11, 9], legR: [12, 8], armL: [14, -18, 16], armR: [-168, -10, 22], lean: -3, crouch: 0.01, twist: 8, headPitch: -10, headYaw: -24 },
};
function walkPose(ph, amp, lean) {
  const s = Math.sin(ph), c = Math.cos(ph);
  return { legL: [-40 * amp * s, 10 + 30 * amp * Math.max(0, -c)],
           legR: [40 * amp * s, 10 + 30 * amp * Math.max(0, c)],
           armL: [34 * amp * s - 4, -22, 13], armR: [-34 * amp * s - 4, -22, 13],
           lean, crouch: 0.03, twist: 7 * s, headPitch: -5, headYaw: 4 * s };
}

function charState(t) {
  const land = gripPoint(PHI0);                       // [-2.07, 0.96]
  const tang = [Math.sin(PHI0 * D2R), -Math.cos(PHI0 * D2R)]; // push direction
  const stage = [land[0] - tang[0] * 1.25, land[1] - tang[1] * 1.25];
  const start = [-4.55, 2.75];
  let pos, rotY, pose, groundY = 0, airH = 0;
  if (t < 1.9) {                                      // walk in
    const u = easeIO(seg(t, 0, 1.9)) * 0.25 + seg(t, 0, 1.9) * 0.75;
    pos = [lerp(start[0], stage[0], u), lerp(start[1], stage[1], u)];
    rotY = Math.atan2(stage[0] - start[0], stage[1] - start[1]) / D2R;
    const ph = t * Math.PI * 2 * 1.85;
    pose = walkPose(ph, 1, 8);
    pose.crouch += 0.02 * Math.abs(Math.sin(ph));
    if (t > 1.62) pose = lerpPose(pose, POSE.idle, seg(t, 1.62, 1.9));
  } else if (t < 2.6) {                               // idle alive + point
    pos = stage; rotY = Math.atan2(BOLT[0] - stage[0], BOLT[1] - stage[1]) / D2R;
    const breathe = Math.sin((t - 1.9) * Math.PI * 2 * 0.55);
    pose = lerpPose(POSE.idle, POSE.point, smooth(seg(t, 2.05, 2.35)));
    pose.crouch += 0.012 * breathe; pose.lean += 1.2 * breathe;
    pose.headYaw += 7 * Math.sin((t - 1.9) * 2.4);
    if (t > 2.42) pose = lerpPose(pose, POSE.crouch, seg(t, 2.42, 2.6));
  } else if (t < 3.4) {                               // jump onto the disc
    const u = seg(t, 2.6, 3.4);
    pos = [lerp(stage[0], land[0], u), lerp(stage[1], land[1], u)];
    airH = Math.sin(u * Math.PI) * 0.92;
    groundY = lerp(0, DISC_Y, u);
    rotY = Math.atan2(tang[0], tang[1]) / D2R;
    pose = u < 0.22 ? lerpPose(POSE.crouch, POSE.jump, seg(u, 0, 0.22))
         : u > 0.8 ? lerpPose(POSE.jump, POSE.crouch, seg(u, 0.8, 1)) : POSE.jump;
  } else if (t < 4.1) {                               // land, grip, strain
    pos = land; groundY = DISC_Y; rotY = 180 - PHI0;
    pose = t < 3.72 ? lerpPose(POSE.crouch, POSE.grip, seg(t, 3.45, 3.72))
                    : Object.assign({}, POSE.grip);
    if (t >= 3.72) { const s = seg(t, 3.72, 4.1);
      pose.lean += 7 * s; pose.crouch += 0.05 * s;
      pose.lean += Math.sin(t * 47) * 0.7 * s; }      // tremble under load
  } else if (t < 6.6) {                               // push the arc
    const m = mechState(t);
    pos = gripPoint(m.phi); groundY = DISC_Y; rotY = 180 - m.phi;
    const ph = (PHI0 - m.phi) * D2R * (RING_OFF + 0.38) / 0.62 * Math.PI;
    const w = walkPose(ph, 0.92, 21);
    pose = lerpPose(w, POSE.grip, 0.62);
    pose.armL = POSE.grip.armL.slice(); pose.armR = POSE.grip.armR.slice();
    pose.lean += Math.sin(m.pushU * Math.PI * 7) * 1.6;  // effort pulses
    pose.headPitch = -18;
  } else if (t < 7.0) {                               // release, step back
    const u = smooth(seg(t, 6.6, 7.0)), m = mechState(6.6);
    const g = gripPoint(m.phi), a = m.phi * D2R;
    pos = [g[0] + Math.cos(a) * 0.55 * u, g[1] + Math.sin(a) * 0.55 * u];
    groundY = DISC_Y; rotY = lerp(180 - m.phi, 44, u);
    pose = lerpPose(POSE.grip, POSE.idle, u);
    pose.crouch += 0.16 * Math.sin(u * Math.PI);
  } else {                                            // triumph idle
    const m = mechState(6.6), g = gripPoint(m.phi), a = m.phi * D2R;
    pos = [g[0] + Math.cos(a) * 0.55, g[1] + Math.sin(a) * 0.55];
    groundY = DISC_Y; rotY = 44;
    pose = lerpPose(POSE.idle, POSE.triumph, smooth(seg(t, 7.0, 7.32)));
    const hop = Math.exp(-Math.pow((t - 7.45) / 0.13, 2));
    airH = hop * 0.16;
    pose.crouch += 0.012 * Math.sin((t - 7) * Math.PI * 2 * 0.6) + 0.1 * Math.exp(-Math.pow((t - 7.68) / 0.1, 2));
    pose.headYaw += 5 * Math.sin((t - 7) * 3.1);
  }
  const bob = (t < 1.9) ? Math.abs(Math.sin(t * Math.PI * 2 * 1.85)) * 0.045 : 0;
  return { pos: [pos[0], groundY + airH + bob, pos[1]], rotY, pose, airH, groundY };
}

const CAM_KEYS = [ // [t, pos, look, fov]
  [0.0, [-5.9, 3.15, 9.0], [-0.7, 1.25, 0.1], 42],
  [1.9, [-4.7, 2.55, 8.4], [-0.5, 1.3, -0.1], 41],
  [3.4, [-3.5, 2.25, 8.0], [-0.1, 1.35, -0.2], 40],
  [5.3, [0.4, 2.7, 8.9], [0.45, 1.3, 0.15], 39],
  [6.6, [3.7, 2.45, 7.9], [0.7, 1.35, 0.0], 38],
  [8.0, [4.5, 2.05, 6.5], [0.85, 1.4, 0.1], 36],
];
function camState(t) {
  for (let i = 0; i < CAM_KEYS.length - 1; i++) {
    const a = CAM_KEYS[i], b = CAM_KEYS[i + 1];
    if (t >= a[0] && t <= b[0]) { const u = smooth(seg(t, a[0], b[0]));
      return { pos: a[1].map((v, k) => lerp(v, b[1][k], u)),
               look: a[2].map((v, k) => lerp(v, b[2][k], u)),
               fov: lerp(a[3], b[3], u) }; }
  }
  const l = CAM_KEYS[CAM_KEYS.length - 1];
  return { pos: l[1], look: l[2], fov: l[3] };
}

/* ---------------- the scene: existing parts, one set ---------------- */
function filmScene(t) {
  const m = mechState(t), c = charState(t), cam = camState(t);
  const a = m.phi * D2R;
  const wrenchEnd = [BOLT[0] + RING_OFF * Math.cos(a), m.nutY, BOLT[1] + RING_OFF * Math.sin(a)];
  const shadowScale = clamp(1 - c.airH * 0.45, 0.45, 1);
  return {
    name: 'forge-v04-film', version: '0.4',
    camera: { pos: cam.pos, look: cam.look, fov: cam.fov },
    environment: { skyTop: '#131f36', skyBottom: '#454a63', fog: 0.011, fogColor: '#232839', ambient: 0.17, exposure: 1.16 },
    lights: [
      { type: 'directional', dir: [0.45, -1, -0.35], color: [0.55, 0.68, 1], intensity: 0.95 },
      { type: 'point', pos: [-3.9, 4.55, -2.5], color: [1, 0.62, 0.28], intensity: 46 },
      { type: 'point', pos: [-4.4, 3.4, -6.5], color: [1, 0.78, 0.25], intensity: 30 },
      { type: 'point', pos: [4.6, 3.6, 3.8], color: [0.55, 0.7, 1], intensity: 20 },
    ],
    animation: { duration: 8, fps: 24, tracks: [] },
    nodes: [
      { id: 'street', type: 'plane', size: 46, background: true,
        material: { color: [0.028, 0.032, 0.042], metalness: 0.04, roughness: 0.5 } },
      { id: 'sidewalk', type: 'box', pos: [0, 0.14, -5.4], size: [28, 0.28, 3.6], background: true,
        material: { color: [0.07, 0.07, 0.085], metalness: 0.04, roughness: 0.55 } },
      { id: 'curbLine', type: 'box', pos: [0, 0.3, -3.75], size: [28, 0.05, 0.22], material: 'yellowPaint', background: true },
      { id: 'buildingA', type: 'building', pos: [-7, 0, -13.5], w: 7, d: 6, h: 15, seed: 3, background: true,
        material: { color: [0.1, 0.11, 0.15], roughness: 0.7 } },
      { id: 'buildingB', type: 'building', pos: [2.5, 0, -14.5], w: 8, d: 6, h: 19, seed: 8, background: true,
        material: { color: [0.085, 0.1, 0.14], roughness: 0.7 } },
      { id: 'buildingC', type: 'building', pos: [10, 0, -13], w: 6, d: 6, h: 12, seed: 15, background: true,
        material: { color: [0.11, 0.1, 0.12], roughness: 0.7 } },
      { id: 'shopSign', type: 'box', pos: [-4.4, 3.4, -9.9], size: [3.4, 0.85, 0.18], background: true,
        material: { color: [1, 0.78, 0.2], emissive: [1, 0.66, 0.1], emissiveIntensity: 2.2 } },
      { id: 'signBar1', type: 'box', pos: [-5.35, 3.4, -9.78], size: [0.55, 0.42, 0.06], background: true, material: 'inkPaint', joins: ['shopSign'] },
      { id: 'signBar2', type: 'box', pos: [-4.55, 3.4, -9.78], size: [0.4, 0.42, 0.06], background: true, material: 'inkPaint', joins: ['shopSign'] },
      { id: 'signBar3', type: 'box', pos: [-3.8, 3.4, -9.78], size: [0.62, 0.42, 0.06], background: true, material: 'inkPaint', joins: ['shopSign'] },
      { id: 'lampPole', type: 'cylinder', pos: [-3.9, 2.3, -2.5], r: 0.07, h: 4.6, seg: 10, material: 'darkSteel', background: true },
      { id: 'lampArm', type: 'tube', points: [[-3.9, 4.55, -2.5], [-3.85, 4.78, -2.5], [-3.9, 4.62, -2.5]], r: 0.045, material: 'darkSteel', background: true },
      { id: 'lampHead', type: 'sphere', pos: [-3.9, 4.55, -2.5], r: 0.23, background: true,
        material: { color: [1, 0.72, 0.4], emissive: [1, 0.58, 0.22], emissiveIntensity: 3.4 }, joins: ['lampArm'] },
      // wet street dressing
      { id: 'puddleA', type: 'cylinder', pos: [-1.9, 0.015, 3.6], r: 1.55, h: 0.025, seg: 32, scale: [1, 1, 0.6], background: true,
        material: { color: [0.055, 0.09, 0.16], metalness: 0.25, opacity: 0.42, roughness: 0.04 } },
      { id: 'puddleB', type: 'cylinder', pos: [2.9, 0.015, 4.1], r: 1.1, h: 0.025, seg: 28, scale: [1, 1, 0.66], background: true,
        material: { color: [0.055, 0.09, 0.16], metalness: 0.25, opacity: 0.38, roughness: 0.04 } },
      { id: 'lampStreak', type: 'box', pos: [-3.75, 0.03, 0.9], size: [0.26, 0.02, 4.6], background: true,
        material: { color: [1, 0.6, 0.25], emissive: [1, 0.5, 0.16], emissiveIntensity: 1.5, opacity: 0.22, roughness: 0.2 } },
      { id: 'signStreak', type: 'box', pos: [-4.3, 0.03, -1.2], size: [0.24, 0.02, 3.2], background: true,
        material: { color: [1, 0.78, 0.25], emissive: [1, 0.68, 0.12], emissiveIntensity: 1.3, opacity: 0.2, roughness: 0.2 } },
      { id: 'gutter', type: 'box', pos: [0, 0.035, 3.15], size: [17, 0.05, 0.5], background: true,
        material: { color: [0.04, 0.08, 0.15], metalness: 0.2, opacity: 0.8, roughness: 0.05 } },
      { id: 'flow', type: 'particles', kind: 'flow', count: 72, height: 15, radius: 0.4, seed: 4, size: 0.38,
        pos: [0, 0.07, 3.15], background: true },
      { id: 'drainFrame', type: 'box', pos: [3.6, 0.045, 3.15], size: [1.7, 0.09, 1.05], material: 'darkSteel' },
      { id: 'drainSlots', type: 'box', pos: [3.02, 0.1, 3.15], repeat: { count: 7, offset: [0.2, 0, 0] },
        size: [0.12, 0.05, 0.8], material: { color: [0.02, 0.02, 0.025], roughness: 0.9 } },
      // the disc + mechanism
      { id: 'disc', type: 'cylinder', pos: [BOLT[0], DISC_Y / 2, BOLT[1]], r: 3.55, h: DISC_Y, seg: 56,
        material: { color: [0.15, 0.16, 0.19], metalness: 0.85, roughness: 0.3 } },
      { id: 'discRing', type: 'torus', pos: [BOLT[0], DISC_Y + 0.012, BOLT[1]], R: 3.42, r: 0.035, seg: 64, tubeSeg: 8, material: 'yellowPaint', joins: ['disc'] },
      { id: 'discRing2', type: 'torus', pos: [BOLT[0], DISC_Y + 0.01, BOLT[1]], R: 1.55, r: 0.022, seg: 56, tubeSeg: 8, material: 'brushedSteel' },
      { id: 'bolt', type: 'filmBolt', pos: [BOLT[0], DISC_Y + 1.3, BOLT[1]], r: 0.46, len: 2.6, pitch: 0.22, material: 'steel', joins: ['nut', 'disc'] },
      { id: 'nut', type: 'nut', pos: [BOLT[0], m.nutY, BOLT[1]], rot: [0, m.nutRot, 0], r: 0.78, h: 0.66, hole: 0.5,
        material: 'brushedSteel', joins: ['bolt', 'wrench'] },
      { id: 'wrench', type: 'wrench', pos: wrenchEnd, rot: [0, 180 - m.phi, 0], len: WRENCH_LEN, jawR: WRENCH_JAW,
        material: 'chrome', scale: [1, 1.5, 0.78], joins: ['nut'] },
      { id: 'washer', type: 'torus', pos: [-1.75, DISC_Y + 0.06, -1.75], R: 0.55, r: 0.075, seg: 36, tubeSeg: 10,
        scale: [1, 0.55, 1], material: 'steel' },
      { id: 'looseNut', type: 'nut', pos: [-2.35, DISC_Y + 0.24, -0.55], rot: [0, 24, 0], r: 0.5, h: 0.44, hole: 0.3, material: 'steel' },
      { id: 'gearStand', type: 'box', pos: [3.35, 0.36, -2.6], size: [0.36, 0.72, 0.32], material: 'darkSteel', background: true },
      { id: 'gear', type: 'gear', pos: [3.35, 0.82, -2.6], rot: [0, m.gear, 0], r: 0.95, h: 0.2, teeth: 14, material: 'gold', background: true },
      { id: 'gearSmall', type: 'gear', pos: [2.02, 0.82, -2.32], rot: [0, -m.gear * 1.9, 0], r: 0.5, h: 0.18, teeth: 10, material: 'copper', background: true },
      { id: 'barrel', type: 'cylinder', pos: [-3.35, 0.48, -2.9], r: 0.42, h: 0.96, seg: 20, material: 'darkSteel', background: true },
      { id: 'crate', type: 'box', pos: [4.9, 0.36, -3.3], size: [0.85, 0.72, 0.85], rot: [0, 18, 0], material: 'wood', background: true },
      { id: 'bollardL', type: 'cylinder', pos: [-4.9, 0.42, 1.7], r: 0.13, h: 0.84, seg: 14, material: 'yellowPaint', background: true },
      { id: 'bollardR', type: 'cylinder', pos: [5.15, 0.42, 1.5], r: 0.13, h: 0.84, seg: 14, material: 'yellowPaint', background: true },
      // character + contact shadow + wet reflection streak
      { id: 'charShadow', type: 'cylinder', pos: [c.pos[0], c.groundY + 0.012, c.pos[2]], r: 0.52 * shadowScale, h: 0.012, seg: 24,
        scale: [1, 1, 0.72], material: { color: [0.01, 0.01, 0.015], opacity: 0.42 + 0.2 * shadowScale, roughness: 1 }, joins: ['engineer'] },
      { id: 'charStreak', type: 'box', pos: [c.pos[0], 0.025, c.pos[2] + 0.85], size: [0.26, 0.015, 1.5],
        material: { color: [0.96, 0.72, 0.1], emissive: [0.9, 0.62, 0.06], emissiveIntensity: 0.9, opacity: 0.1, roughness: 0.2 } },
      { id: 'engineer', type: 'character', pos: c.pos, rot: [0, c.rotY, 0], height: 1.8,
        suit: 'yellowPaint', accent: 'clothBlack', pose: c.pose },
      // weather + fx
      { id: 'rain', type: 'particles', kind: 'rain', count: 560, height: 9.5, radius: 2.3, seed: 6, speed: 1.55,
        pos: [0, 0, 0.6], background: true },
      { id: 'splashes', type: 'particles', kind: 'water', count: 42, height: 0.26, radius: 2.6, seed: 19, size: 0.3, speed: 1.4,
        pos: [0.3, 0.16, 0.4] },
      { id: 'sparks', type: 'particles', kind: 'sparks', count: 50, height: 1.15, radius: 0.85, seed: 8, speed: 2.6,
        pos: [BOLT[0], m.nutY, BOLT[1]], scale: Math.max(0.001, m.sparks) },
    ],
  };
}

/* ---------------- film-tier renderer (scanline, Gouraud) ---------------- */
const hexRgb = c => Array.isArray(c) ? c
  : [parseInt(c.slice(1, 3), 16) / 255, parseInt(c.slice(3, 5), 16) / 255, parseInt(c.slice(5, 7), 16) / 255];
const aces = x => clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0, 1);

function renderFilmFrame(scene, t, W, H) {
  const ev = FORGE.evaluateScene(scene, t, { local: true, skipBounds: true });
  const env = ev.environment, cam = ev.camera;
  const data = new Uint8ClampedArray(W * H * 4);
  const invDepth = new Float32Array(W * H); // larger = closer
  const top = hexRgb(env.skyTop || '#33507a'), bot = hexRgb(env.skyBottom || '#8a8478');
  const fogC = hexRgb(env.fogColor || env.skyBottom || '#8a8478');
  const fogD = env.fog !== undefined ? env.fog : 0.004;
  const exposure = env.exposure || 1.05, ambient = env.ambient !== undefined ? env.ambient : 0.34;
  const row = new Uint8ClampedArray(W * 4);
  for (let y = 0; y < H; y++) {
    const f = Math.pow(y / H, 0.72);
    const r = aces(lerp(top[0], bot[0], f) * exposure) * 255;
    const g = aces(lerp(top[1], bot[1], f) * exposure) * 255;
    const b = aces(lerp(top[2], bot[2], f) * exposure) * 255;
    for (let x = 0, i = 0; x < W; x++, i += 4) { row[i] = r; row[i + 1] = g; row[i + 2] = b; row[i + 3] = 255; }
    data.set(row, y * W * 4);
  }
  // camera basis
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = a => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
  const fwd = norm(sub(cam.look, cam.pos));
  const right = norm(cross(fwd, [0, 1, 0])), up = cross(right, fwd);
  const focal = 1 / Math.tan((cam.fov || 42) * D2R / 2), aspect = W / H;
  const lights = ev.lights.map(L => ({ type: L.type, pos: L.pos,
    dir: L.dir ? norm([-L.dir[0], -L.dir[1], -L.dir[2]]) : null,
    color: hexRgb(L.color || [1, 1, 1]), intensity: L.intensity || 1 }));

  const opaque = [], alpha = [];
  for (const mesh of ev.meshes)
    ((mesh.material.opacity !== undefined && mesh.material.opacity < 0.999) ? alpha : opaque).push(mesh);
  // transparent far -> near by node origin (matrix translation)
  const dist2 = m => { const dx = m.matrix[12] - cam.pos[0], dy = m.matrix[13] - cam.pos[1], dz = m.matrix[14] - cam.pos[2];
    return dx * dx + dy * dy + dz * dz; };
  alpha.sort((a, b) => dist2(b) - dist2(a));

  function drawMesh(mesh, isAlpha) {
    const g = mesh.geo, mat = mesh.material, m = mesh.matrix;
    const nv = g.pos.length / 3;
    const sx = new Float32Array(nv), sy = new Float32Array(nv), iz = new Float32Array(nv);
    const cr = new Float32Array(nv), cg = new Float32Array(nv), cb = new Float32Array(nv);
    const ccx = new Float32Array(nv), ccy = new Float32Array(nv), ccz = new Float32Array(nv);
    const behind = new Uint8Array(nv);
    const base = mat.color, rough = mat.roughness !== undefined ? mat.roughness : 0.6;
    const metal = mat.metalness || 0;
    const specPow = lerp(180, 10, rough * rough), specAmp = lerp(0.05, 0.95, metal) * (1 - rough * 0.5);
    const emis = mat.emissive, ei = mat.emissiveIntensity || 1;
    for (let vi = 0; vi < nv; vi++) {
      const lx = g.pos[vi * 3], ly = g.pos[vi * 3 + 1], lz = g.pos[vi * 3 + 2];
      const wx = m[0] * lx + m[4] * ly + m[8] * lz + m[12];
      const wy = m[1] * lx + m[5] * ly + m[9] * lz + m[13];
      const wz = m[2] * lx + m[6] * ly + m[10] * lz + m[14];
      const dx = wx - cam.pos[0], dy = wy - cam.pos[1], dz = wz - cam.pos[2];
      const z = dx * fwd[0] + dy * fwd[1] + dz * fwd[2];
      ccx[vi] = dx * right[0] + dy * right[1] + dz * right[2];
      ccy[vi] = dx * up[0] + dy * up[1] + dz * up[2];
      ccz[vi] = z;
      if (z < 0.12) { behind[vi] = 1; }
      const zp = Math.max(z, 0.12);
      sx[vi] = (ccx[vi] / zp * focal / aspect * 0.5 + 0.5) * W;
      sy[vi] = (0.5 - ccy[vi] / zp * focal * 0.5) * H;
      iz[vi] = 1 / z;
      // normal (rotation part, renormalised) flipped to face camera
      let nx = m[0] * g.norm[vi * 3] + m[4] * g.norm[vi * 3 + 1] + m[8] * g.norm[vi * 3 + 2];
      let ny = m[1] * g.norm[vi * 3] + m[5] * g.norm[vi * 3 + 1] + m[9] * g.norm[vi * 3 + 2];
      let nz = m[2] * g.norm[vi * 3] + m[6] * g.norm[vi * 3 + 1] + m[10] * g.norm[vi * 3 + 2];
      const nl = Math.hypot(nx, ny, nz) || 1; nx /= nl; ny /= nl; nz /= nl;
      const vl = Math.hypot(dx, dy, dz) || 1;
      const vx = -dx / vl, vy = -dy / vl, vz = -dz / vl;
      if (nx * vx + ny * vy + nz * vz < 0) { nx = -nx; ny = -ny; nz = -nz; }
      const vc = g.col ? [g.col[vi * 3], g.col[vi * 3 + 1], g.col[vi * 3 + 2]] : null;
      const br = base[0] * (vc ? vc[0] : 1), bg = base[1] * (vc ? vc[1] : 1), bb = base[2] * (vc ? vc[2] : 1);
      const amb = ambient * (0.55 + 0.45 * (0.5 + 0.5 * ny));
      let r = br * amb, gg = bg * amb, b = bb * amb * 1.08;
      for (const L of lights) {
        let lx2, ly2, lz2, inten;
        if (L.type === 'directional') { lx2 = L.dir[0]; ly2 = L.dir[1]; lz2 = L.dir[2]; inten = L.intensity; }
        else { const px = L.pos[0] - wx, py = L.pos[1] - wy, pz = L.pos[2] - wz;
          const d2 = px * px + py * py + pz * pz, d = Math.sqrt(d2) || 1;
          lx2 = px / d; ly2 = py / d; lz2 = pz / d; inten = L.intensity / (1 + d2 * 0.55); }
        const ndl = nx * lx2 + ny * ly2 + nz * lz2;
        if (ndl <= 0 && metal < 0.5) continue;
        let hx = lx2 + vx, hy = ly2 + vy, hz = lz2 + vz;
        const hl = Math.hypot(hx, hy, hz) || 1; hx /= hl; hy /= hl; hz /= hl;
        const ndh = Math.max(0, nx * hx + ny * hy + nz * hz);
        let sp = ndh * ndh; sp *= sp; sp *= sp; if (specPow > 24) sp *= sp; if (specPow > 64) { sp *= sp; sp *= sp; }
        const spec = sp * specAmp * Math.max(ndl, 0.1);
        const diff = Math.max(ndl, 0) * (1 - metal * 0.82);
        r += L.color[0] * inten * (br * diff + lerp(1, br * 1.6, metal) * spec);
        gg += L.color[1] * inten * (bg * diff + lerp(1, bg * 1.6, metal) * spec);
        b += L.color[2] * inten * (bb * diff + lerp(1, bb * 1.6, metal) * spec);
      }
      if (emis) { r += emis[0] * ei * (0.35 + 0.65 * Math.max(br, 0.25));
                  gg += emis[1] * ei * (0.35 + 0.65 * Math.max(bg, 0.25));
                  b += emis[2] * ei * (0.35 + 0.65 * Math.max(bb, 0.25)); }
      const fogF = clamp(1 - Math.exp(-fogD * z), 0, 0.92);
      cr[vi] = aces(lerp(r, fogC[0], fogF) * exposure) * 255;
      cg[vi] = aces(lerp(gg, fogC[1], fogF) * exposure) * 255;
      cb[vi] = aces(lerp(b, fogC[2], fogF) * exposure) * 255;
    }
    const opacity = isAlpha ? (mat.opacity !== undefined ? mat.opacity : 1) : 1;
    function rasterTri(xA, yA, zA, rA, gA, bA, xB, yB, zB, rB, gB, bB, xC, yC, zC, rC, gC, bC) {
      const minY = Math.max(0, Math.floor(Math.min(yA, yB, yC)));
      const maxY = Math.min(H - 1, Math.ceil(Math.max(yA, yB, yC)));
      if (maxY < minY) return;
      for (let y = minY; y <= maxY; y++) {
        let x0 = 1e9, x1 = -1e9, z0 = 0, z1 = 0, r0 = 0, r1 = 0, g0 = 0, g1 = 0, b0 = 0, b1 = 0;
        // three edges, unrolled, scalar interpolation (no per-tri allocation)
        if ((yA <= y && yB > y) || (yB <= y && yA > y)) {
          const f = (y - yA) / (yB - yA), x = xA + (xB - xA) * f;
          const zz = zA + (zB - zA) * f, rr = rA + (rB - rA) * f,
                gg = gA + (gB - gA) * f, bb = bA + (bB - bA) * f;
          if (x < x0) { x0 = x; z0 = zz; r0 = rr; g0 = gg; b0 = bb; }
          if (x > x1) { x1 = x; z1 = zz; r1 = rr; g1 = gg; b1 = bb; } }
        if ((yB <= y && yC > y) || (yC <= y && yB > y)) {
          const f = (y - yB) / (yC - yB), x = xB + (xC - xB) * f;
          const zz = zB + (zC - zB) * f, rr = rB + (rC - rB) * f,
                gg = gB + (gC - gB) * f, bb = bB + (bC - bB) * f;
          if (x < x0) { x0 = x; z0 = zz; r0 = rr; g0 = gg; b0 = bb; }
          if (x > x1) { x1 = x; z1 = zz; r1 = rr; g1 = gg; b1 = bb; } }
        if ((yC <= y && yA > y) || (yA <= y && yC > y)) {
          const f = (y - yC) / (yA - yC), x = xC + (xA - xC) * f;
          const zz = zC + (zA - zC) * f, rr = rC + (rA - rC) * f,
                gg = gC + (gA - gC) * f, bb = bC + (bA - bC) * f;
          if (x < x0) { x0 = x; z0 = zz; r0 = rr; g0 = gg; b0 = bb; }
          if (x > x1) { x1 = x; z1 = zz; r1 = rr; g1 = gg; b1 = bb; } }
        if (x1 < x0) continue;
        const px0 = Math.max(0, Math.ceil(x0)), px1 = Math.min(W - 1, Math.floor(x1));
        if (px1 < px0) continue;
        const span = Math.max(1e-6, x1 - x0);
        const dz = (z1 - z0) / span, dr = (r1 - r0) / span, dg = (g1 - g0) / span, db = (b1 - b0) / span;
        let zz = z0 + dz * (px0 - x0), rr = r0 + dr * (px0 - x0),
            gg2 = g0 + dg * (px0 - x0), bb2 = b0 + db * (px0 - x0);
        let di = y * W + px0;
        if (!isAlpha) {
          for (let x = px0; x <= px1; x++, di++, zz += dz, rr += dr, gg2 += dg, bb2 += db) {
            if (zz <= invDepth[di]) continue;
            invDepth[di] = zz;
            const oi = di * 4; data[oi] = rr; data[oi + 1] = gg2; data[oi + 2] = bb2; data[oi + 3] = 255;
          }
        } else {
          const inv = 1 - opacity;
          for (let x = px0; x <= px1; x++, di++, zz += dz, rr += dr, gg2 += dg, bb2 += db) {
            if (zz <= invDepth[di] * 0.999) continue;
            const oi = di * 4;
            data[oi] = data[oi] * inv + rr * opacity;
            data[oi + 1] = data[oi + 1] * inv + gg2 * opacity;
            data[oi + 2] = data[oi + 2] * inv + bb2 * opacity;
          }
        }
      }
    }
    const idx = g.idx;
    for (let ti = 0; ti < idx.length; ti += 3) {
      const i0 = idx[ti], i1 = idx[ti + 1], i2 = idx[ti + 2];
      if (!behind[i0] && !behind[i1] && !behind[i2]) {
        rasterTri(sx[i0], sy[i0], iz[i0], cr[i0], cg[i0], cb[i0],
                  sx[i1], sy[i1], iz[i1], cr[i1], cg[i1], cb[i1],
                  sx[i2], sy[i2], iz[i2], cr[i2], cg[i2], cb[i2]);
        continue;
      }
      // near-plane clip (Sutherland-Hodgman, cz >= 0.12): without this a
      // ground plane whose corners pass behind the camera vanishes whole.
      let poly = [[ccx[i0], ccy[i0], ccz[i0], cr[i0], cg[i0], cb[i0]],
                  [ccx[i1], ccy[i1], ccz[i1], cr[i1], cg[i1], cb[i1]],
                  [ccx[i2], ccy[i2], ccz[i2], cr[i2], cg[i2], cb[i2]]];
      const clipped = [];
      for (let e = 0; e < poly.length; e++) {
        const cur = poly[e], nxt = poly[(e + 1) % poly.length];
        const curIn = cur[2] >= 0.12, nxtIn = nxt[2] >= 0.12;
        if (curIn) clipped.push(cur);
        if (curIn !== nxtIn) {
          const f = (0.12 - cur[2]) / (nxt[2] - cur[2]);
          clipped.push(cur.map((v, k) => v + (nxt[k] - v) * f));
        }
      }
      poly = clipped;
      const proj = poly.map(p => [(p[0] / p[2] * focal / aspect * 0.5 + 0.5) * W,
                                  (0.5 - p[1] / p[2] * focal * 0.5) * H,
                                  1 / p[2], p[3], p[4], p[5]]);
      for (let k = 1; k + 1 < proj.length; k++)
        rasterTri(...proj[0], ...proj[k], ...proj[k + 1]);
    }
  }
  for (const mesh of opaque) drawMesh(mesh, false);
  for (const mesh of alpha) drawMesh(mesh, true);
  // vignette + deterministic grain (seeded by frame time)
  let seed = (Math.round(t * 24000) + 12345) >>> 0;
  const vx = new Float32Array(W);
  for (let x = 0; x < W; x++) { const d = (x - W / 2) / (W * 0.72); vx[x] = 1 - 0.2 * d * d * d * d; }
  for (let y = 0; y < H; y++) {
    const dy = (y - H / 2) / (H * 0.72), vy = 1 - 0.2 * dy * dy * dy * dy;
    let i = y * W * 4;
    for (let x = 0; x < W; x++, i += 4) {
      const v = vx[x] * vy;
      seed = (seed * 1664525 + 1013904223) >>> 0;
      const grain = ((seed >>> 24) / 255 - 0.5) * 7;
      data[i] = data[i] * v + grain; data[i + 1] = data[i + 1] * v + grain; data[i + 2] = data[i + 2] * v + grain;
    }
  }
  return { width: W, height: H, data, triangles: Math.round(ev.triangles), meshes: ev.meshes.length };
}

/* ---------------- synthesised sound (no samples) ---------------- */
function synthAudio(duration) {
  const SR = 44100, n = Math.round(duration * SR);
  const L = new Float32Array(n), R = new Float32Array(n);
  let seed = 987654321;
  const rand = () => { seed ^= seed << 13; seed ^= seed >>> 17; seed ^= seed << 5; seed >>>= 0; return seed / 4294967296 * 2 - 1; };
  // rain bed: filtered noise, stereo-decorrelated, gentle swell
  let lpL = 0, lpR = 0, hpL = 0, hpR = 0;
  for (let i = 0; i < n; i++) {
    const t = i / SR;
    const swell = 0.85 + 0.15 * Math.sin(t * 0.9) + 0.1 * seg(t, 6.6, 8);
    lpL += 0.16 * (rand() - lpL); lpR += 0.16 * (rand() - lpR);
    hpL += 0.012 * (lpL - hpL); hpR += 0.012 * (lpR - hpR);
    const fade = Math.min(1, t / 0.25, (duration - t) / 0.4);
    L[i] += (lpL - hpL) * 0.34 * swell * fade;
    R[i] += (lpR - hpR) * 0.34 * swell * fade;
    // low city rumble
    const rum = Math.sin(t * Math.PI * 2 * 47) * 0.012 + Math.sin(t * Math.PI * 2 * 71 + 1.3) * 0.008;
    L[i] += rum * fade; R[i] += rum * fade;
  }
  const add = (t0, dur, fn, pan) => {
    const s = Math.round(t0 * SR), e = Math.min(n, s + Math.round(dur * SR));
    for (let i = s; i < e; i++) { const v = fn((i - s) / SR);
      L[i] += v * (1 - Math.max(0, pan) * 0.6); R[i] += v * (1 - Math.max(0, -pan) * 0.6); }
  };
  const thud = (t0, amp, pan) => add(t0, 0.16, x =>
    Math.sin(x * Math.PI * 2 * (74 - 130 * x)) * amp * Math.exp(-x * 26) +
    rand() * amp * 0.25 * Math.exp(-x * 60), pan || 0);
  const clank = (t0, amp, base, pan) => add(t0, 0.55, x => {
    let v = 0; for (const [m, a, d] of [[1, 1, 9], [2.76, 0.55, 14], [5.4, 0.3, 22], [8.9, 0.16, 34]])
      v += Math.sin(x * Math.PI * 2 * base * m + m) * a * Math.exp(-x * d);
    return v * amp + rand() * amp * 0.7 * Math.exp(-x * 90);
  }, pan || 0);
  // footsteps: walk-in cadence, push-arc cadence
  for (let k = 0; k < 7; k++) thud(0.14 + k / 1.85, 0.16, -0.35 + k * 0.08);
  for (let k = 0; k < 9; k++) thud(4.28 + k * 0.27, 0.13, -0.3 + k * 0.09);
  thud(2.58, 0.1, -0.2);                       // crouch shift
  add(2.62, 0.75, x => {                        // jump whoosh
    const f = 320 + 900 * Math.sin(x / 0.75 * Math.PI);
    return Math.sin(x * Math.PI * 2 * f * 0.12) * 0.02 * Math.sin(x / 0.75 * Math.PI) +
           rand() * 0.05 * Math.sin(x / 0.75 * Math.PI);
  }, -0.15);
  thud(3.4, 0.42, -0.1); clank(3.42, 0.1, 190, -0.1);   // landing on steel disc
  clank(3.78, 0.22, 240, -0.15);                        // grip the wrench
  clank(4.16, 0.3, 175, -0.1);                          // nut breaks free
  for (let k = 0; k < 14; k++)                          // ratchet clicks while pushing
    add(4.3 + k * 0.165, 0.05, x => rand() * 0.11 * Math.exp(-x * 130) +
      Math.sin(x * Math.PI * 2 * 1250) * 0.035 * Math.exp(-x * 90), -0.25 + k * 0.04);
  add(4.1, 2.5, x => {                                  // gear whir rising with effort
    const f = 90 + 210 * easeIO(clamp(x / 2.5, 0, 1));
    return (Math.sin(x * Math.PI * 2 * f) * 0.016 + Math.sin(x * Math.PI * 2 * f * 2.02) * 0.008) *
           Math.sin(clamp(x / 2.5, 0, 1) * Math.PI);
  }, 0.35);
  clank(6.55, 0.34, 150, 0.25);                         // seated: final clank
  thud(6.85, 0.14, 0.3); thud(7.62, 0.18, 0.3);         // step back, hop land
  add(7.05, 0.95, x => {                                // triumph pad (D major add9)
    let v = 0; for (const f of [146.83, 220, 293.66, 369.99, 440])
      v += Math.sin(x * Math.PI * 2 * f) * 0.028;
    return v * Math.sin(clamp(x / 0.95, 0, 1) * Math.PI) ** 0.7;
  }, 0);
  // soft limiter + 16-bit stereo WAV
  const buf = Buffer.alloc(44 + n * 4);
  buf.write('RIFF', 0); buf.writeUInt32LE(36 + n * 4, 4); buf.write('WAVEfmt ', 8);
  buf.writeUInt32LE(16, 16); buf.writeUInt16LE(1, 20); buf.writeUInt16LE(2, 22);
  buf.writeUInt32LE(SR, 24); buf.writeUInt32LE(SR * 4, 28);
  buf.writeUInt16LE(4, 32); buf.writeUInt16LE(16, 34);
  buf.write('data', 36); buf.writeUInt32LE(n * 4, 40);
  let peak = 0;
  for (let i = 0; i < n; i++) peak = Math.max(peak, Math.abs(L[i]), Math.abs(R[i]));
  const gain = peak > 0.92 ? 0.92 / peak : 1;
  for (let i = 0; i < n; i++) {
    buf.writeInt16LE(Math.round(clamp(L[i] * gain, -1, 1) * 32767), 44 + i * 4);
    buf.writeInt16LE(Math.round(clamp(R[i] * gain, -1, 1) * 32767), 46 + i * 4);
  }
  return { wav: buf, peak: +peak.toFixed(3), sampleRate: SR };
}

/* ---------------- export pipeline, timed in seconds ---------------- */
const now = () => Number(process.hrtime.bigint()) / 1e9;
const BEATS = [0.9, 2.3, 3.0, 4.6, 5.6, 7.5]; // walk, point, jump, push, push, triumph

function buildFilm(opts) {
  opts = Object.assign({ out: 'proofs/v04/forge-film.mp4', fps: 24, duration: 8,
                         width: 1920, height: 1080 }, opts || {});
  const dir = path.dirname(opts.out);
  fs.mkdirSync(dir, { recursive: true });
  const total0 = now(), cpu0 = process.cpuUsage(), M = { width: opts.width, height: opts.height, fps: opts.fps,
    duration: opts.duration, frames: Math.round(opts.fps * opts.duration) };

  // 1) build: recipe + evaluate + checks (the "modelling" a frontier AI spends hours on)
  let t0 = now();
  const scene0 = filmScene(0);
  const recipe = JSON.stringify(scene0);
  const ev0 = FORGE.evaluateScene(scene0, 0, { local: true, skipBounds: true });
  const chk = FORGE.checkScene(scene0);
  M.buildSeconds = +(now() - t0).toFixed(3);
  M.recipeBytes = Buffer.byteLength(recipe);
  M.triangles = Math.round(ev0.triangles); M.meshes = ev0.meshes.length;
  M.checkScore = chk.score; M.checkWarnings = chk.warnings.length; M.checkErrors = chk.errors.length;
  fs.writeFileSync(path.join(dir, 'film-scene.json'), JSON.stringify(scene0, null, 1));

  // 2) preview: first frame at preview size + one full-res hero frame
  t0 = now();
  const prev = renderFilmFrame(filmScene(5.6), 5.6, 480, 270);
  M.previewSeconds = +(now() - t0).toFixed(3);
  fs.writeFileSync(path.join(dir, 'preview-480.png'), FORGE.encodePNG(prev));

  // 3) export: render every frame native res, pipe rawvideo to ffmpeg,
  //    synth audio, mux H.264+AAC. Beat stills captured from the same frames.
  const audio = synthAudio(opts.duration);
  const wavPath = path.join(dir, 'forge-film.wav');
  fs.writeFileSync(wavPath, audio.wav);
  M.audioPeak = audio.peak;
  const stillAt = new Map(BEATS.map(b => [Math.round(b * opts.fps), b]));
  const stills = [];
  return { opts, M, dir, stillAt, stills, wavPath, total0, cpu0 };
}

function exportFilm(opts) {
  const ctx = buildFilm(opts);
  const { M, dir, stillAt, stills } = ctx;
  const t0 = now();
  return new Promise((resolve, reject) => {
    const ff = cp.spawn('ffmpeg', ['-y', '-f', 'rawvideo', '-pix_fmt', 'rgba',
      '-s', ctx.opts.width + 'x' + ctx.opts.height, '-r', String(ctx.opts.fps), '-i', '-',
      '-i', ctx.wavPath, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19',
      '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-shortest',
      '-movflags', '+faststart', ctx.opts.out], { stdio: ['pipe', 'ignore', 'pipe'] });
    let err = '';
    ff.stderr.on('data', d => { err += d; });
    ff.on('error', reject);
    ff.on('close', code => {
      if (code !== 0) return reject(new Error('ffmpeg exit ' + code + '\n' + err.slice(-2000)));
      M.exportSeconds = +(now() - t0).toFixed(3);
      M.renderSeconds = +(M._renderMs / 1000).toFixed(3);
      delete M._renderMs;
      M.msPerFrame = +(M.renderSeconds * 1000 / M.frames).toFixed(1);
      M.realtimeFactor = +(M.duration / M.exportSeconds).toFixed(2);
      for (const s of stills) fs.writeFileSync(path.join(dir, s.file), FORGE.encodePNG(s.frame));
      // contact sheet from beat stills (3x2, each 640x360)
      const sheet = contactSheet(stills, 640, 360, 3);
      fs.writeFileSync(path.join(dir, 'contact-sheet.png'), FORGE.encodePNG(sheet));
      M.fileBytes = fs.statSync(ctx.opts.out).size;
      M.totalSeconds = +(now() - ctx.total0).toFixed(3);
      const cpu = process.cpuUsage(ctx.cpu0);
      M.userCpuSeconds = +(cpu.user / 1e6).toFixed(2);
      M.sysCpuSeconds = +(cpu.system / 1e6).toFixed(2);
      M.loadavg = require('os').loadavg().map(v => +v.toFixed(1));
      M.stills = stills.map(s => s.file);
      fs.writeFileSync(path.join(dir, 'measurements.json'), JSON.stringify(M, null, 1));
      resolve(M);
    });
    (async () => {
      let renderMs = 0;
      for (let i = 0; i < M.frames; i++) {
        const t = i / ctx.opts.fps, r0 = now();
        const frame = renderFilmFrame(filmScene(t), t, ctx.opts.width, ctx.opts.height);
        renderMs += (now() - r0) * 1000;
        if (stillAt.has(i))
          stills.push({ t: stillAt.get(i), file: 'frame-' + stillAt.get(i).toFixed(1) + 's.png', frame });
        if (!ff.stdin.write(Buffer.from(frame.data.buffer, frame.data.byteOffset, frame.data.byteLength)))
          await new Promise(r => ff.stdin.once('drain', r));
      }
      M._renderMs = renderMs;
      ff.stdin.end();
    })().catch(reject);
  });
}

function contactSheet(stills, w, h, cols) {
  const rows = Math.ceil(stills.length / cols);
  const out = { width: w * cols, height: h * rows, data: new Uint8ClampedArray(w * cols * h * rows * 4) };
  stills.forEach((s, si) => {
    const f = s.frame, ox = (si % cols) * w, oy = Math.floor(si / cols) * h;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const src = (Math.floor(y / h * f.height) * f.width + Math.floor(x / w * f.width)) * 4;
      const dst = ((oy + y) * out.width + ox + x) * 4;
      out.data[dst] = f.data[src]; out.data[dst + 1] = f.data[src + 1];
      out.data[dst + 2] = f.data[src + 2]; out.data[dst + 3] = 255;
    }
  });
  return out;
}

module.exports = { filmScene, renderFilmFrame, synthAudio, exportFilm, mechState, charState, camState, BEATS };

if (require.main === module) {
  const arg = (n, d) => { const i = process.argv.indexOf('--' + n); return i >= 0 ? process.argv[i + 1] : d; };
  exportFilm({ out: arg('out', 'proofs/v04/forge-film.mp4'),
    fps: +arg('fps', '24'), duration: +arg('duration', '8'),
    width: +arg('width', '1920'), height: +arg('height', '1080') })
    .then(M => console.log(JSON.stringify(M, null, 1)))
    .catch(e => { console.error(e.message); process.exit(1); });
}
