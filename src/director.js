/* FORGE Creative Director — the system directs, Daniel gives the idea.
 * Idea -> logline -> shot list -> mood/lighting -> camera language -> pacing
 * -> build -> critique -> revision. Deterministic rules a small model can
 * follow; every decision is inspectable JSON, never vibes. */
'use strict';
const FORGE = require('./forge.js');

const MOODS = {
  noirRain: { label: 'Noir rain — wet street, sodium lamp, blue night',
    environment: { skyTop: '#16233c', skyBottom: '#4a4a5e', fog: 0.016, fogColor: '#33354a', ambient: 0.22, exposure: 1.14 },
    lights: [ { type: 'directional', dir: [0.45, -1, -0.35], color: [0.55, 0.68, 1], intensity: 0.9 },
              { type: 'point', pos: [3, 4.6, -1.6], color: [1, 0.62, 0.28], intensity: 42 } ],
    camera: { fov: 42, move: 'slow dolly-in, low angle', easing: 'easeInOut' },
    palette: ['ink blue', 'sodium orange', 'one yellow accent'] },
  studioHero: { label: 'Studio hero — seamless backdrop, three-point, product/mechanism',
    environment: { skyTop: '#46586e', skyBottom: '#d8d0bf', fog: 0.006, ambient: 0.3, exposure: 1.12 },
    lights: [ { type: 'directional', dir: [-0.55, -1, -0.3], color: [1, 0.95, 0.88], intensity: 2.9 },
              { type: 'directional', dir: [0.8, -0.3, 0.6], color: [0.6, 0.75, 1], intensity: 0.8 },
              { type: 'point', pos: [-3.5, 4.5, 3.5], color: [1, 0.82, 0.55], intensity: 16 } ],
    camera: { fov: 38, move: 'push-in on action, settle hold', easing: 'easeOut' },
    palette: ['steel grey', 'warm key', 'yellow accent'] },
  goldenCity: { label: 'Golden city — dusk skyline, lit windows, aerial reveal',
    environment: { skyTop: '#2c4a7c', skyBottom: '#e8a56b', fog: 0.0035, fogColor: '#c98d63', ambient: 0.3, exposure: 1.08 },
    lights: [ { type: 'directional', dir: [-0.75, -0.42, -0.3], color: [1, 0.72, 0.45], intensity: 2.7 },
              { type: 'directional', dir: [0.6, -0.5, 0.7], color: [0.5, 0.65, 1], intensity: 0.55 } ],
    camera: { fov: 40, move: 'aerial descend + push', easing: 'easeInOut' },
    palette: ['dusk blue', 'amber windows', 'warm fog'] },
  nightElements: { label: 'Night elements — fire vs water, emissive-led',
    environment: { skyTop: '#101c33', skyBottom: '#3c3350', fog: 0.01, fogColor: '#2c2740', ambient: 0.2, exposure: 1.12 },
    lights: [ { type: 'directional', dir: [0.5, -1, -0.4], color: [0.55, 0.68, 1], intensity: 0.85 },
              { type: 'point', pos: [-1.7, 1.5, 0.4], color: [1, 0.52, 0.18], intensity: 30 } ],
    camera: { fov: 42, move: 'orbit drift, embers foreground', easing: 'easeInOut' },
    palette: ['deep blue', 'fire orange', 'water cyan'] }
};
function applyMood(scene, moodName) {
  const m = MOODS[moodName]; if (!m) throw new Error('unknown mood ' + moodName + '; moods: ' + Object.keys(MOODS).join(', '));
  const out = JSON.parse(JSON.stringify(scene));
  out.environment = Object.assign({}, out.environment, m.environment);
  out.lights = JSON.parse(JSON.stringify(m.lights));
  out.camera = Object.assign({}, out.camera, { fov: m.camera.fov });
  out.director = { mood: moodName, label: m.label, cameraMove: m.camera.move, palette: m.palette };
  return out;
}
/* Shot list from an idea: the director's plan before any modelling. */
function shotList(idea, duration) {
  const d = duration || 5;
  return { idea, duration: d, shots: [
    { beat: 'hook', t: [0, d * 0.18], shot: 'extreme close detail / impossible scale', camera: 'static then push', purpose: 'earn the next second — outcome first, no logo intro' },
    { beat: 'establish', t: [d * 0.18, d * 0.42], shot: 'wide establishing', camera: 'slow dolly/orbit, eye-trace to hero', purpose: 'world, scale, where the hero lives' },
    { beat: 'action', t: [d * 0.42, d * 0.78], shot: 'hero medium, mechanism/performance working', camera: 'push-in overlapping the action, anticipation 80-150ms', purpose: 'the thing visibly does its job; weight and timing sell it' },
    { beat: 'payoff', t: [d * 0.78, d], shot: 'hero frame, settle hold 300-600ms', camera: 'easeOut settle, hold', purpose: 'final frame is the thumbnail; loop point if Short' }
  ], rules: ['one idea per shot', 'silhouette readable in every still', 'subject 55-85% frame height',
    'never linear easing for living things', 'stagger secondary motion 30-80ms', 'sound hits land on settle/contact'] };
}
/* Critique: numeric rubric + repair orders. Run after every build. */
function critique(scene, time) {
  const ev = FORGE.evaluateScene(scene, time || 0);
  const chk = FORGE.checkScene(scene, ev);
  const notes = [];
  const fill = chk.stats.frameFill;
  if (fill.y < 0.5) notes.push({ area: 'composition', verdict: 'subject small', fix: 'push camera in until hero fills 55-85% of frame height' });
  if (fill.y > 1.0) notes.push({ area: 'composition', verdict: 'subject cropped', fix: 'pull back or widen fov unless crop is the shot' });
  const types = new Set(); (function walk(ns) { for (const n of ns || []) { types.add(n.type); walk(n.children); } })(scene.nodes);
  if (!types.has('particles') && !types.has('cloth') && !types.has('water'))
    notes.push({ area: 'life', verdict: 'static world', fix: 'add one living system: particles, cloth, water, or secondary motion' });
  if (!(scene.animation && (scene.animation.tracks || []).length) && !(scene.animation && scene.animation.camera))
    notes.push({ area: 'motion', verdict: 'no animation', fix: 'add camera move + one hero action with anticipation/easeOut/settle' });
  const lights = scene.lights || [];
  if (lights.length < 2) notes.push({ area: 'lighting', verdict: 'flat single source', fix: 'three-point: warm key, cool fill, rim/practical point' });
  const score = Math.max(0, chk.score - notes.length * 4);
  return { directorScore: score, engineScore: chk.score, frameFill: fill,
    warnings: chk.warnings, errors: chk.errors, notes,
    verdict: score >= 85 ? 'ship after full-size frame inspection' : score >= 65 ? 'revise listed areas, re-critique' : 'reblock: composition/light before detail' };
}
module.exports = { MOODS, applyMood, shotList, critique };
