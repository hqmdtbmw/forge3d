/* FORGE Perfection Director tests — node tests/perfection.test.js
 * Intent in, craft out: the naive spec must be detected as broken in every
 * category, directed to zero critical/major defects, and compiled to a
 * detailed Bob pipe; the before pipe must stay honestly naive. */
'use strict';
const fs = require('fs'), path = require('path'), assert = require('assert');
const D = require('../src/perfection.js');
const physics = require('../src/physics.js');
const materials = require('../src/materials.js');
const root = path.join(__dirname, '..');
const naive = JSON.parse(fs.readFileSync(path.join(root, 'scenes/naive-bad.json'), 'utf8'));

/* 1. defect detection sees the naive spec for what it is */
const before = D.detectDefects(naive);
assert.ok(before.counts.critical >= 8, 'naive critical defects: ' + before.counts.critical);
for (const cat of ['contact', 'scale', 'material', 'camera', 'lighting'])
  assert.ok(before.byCategory[cat] > 0, 'naive defects in category ' + cat);
assert.ok(before.scores.overall < 40, 'naive overall score low: ' + before.scores.overall);
assert.strictEqual(before.physics.ok, false, 'naive physics not ok');
console.log('detect: naive =', before.defects.length, 'defects', JSON.stringify(before.counts),
  'score', before.scores.overall);

/* 2. arrangement: exact contact, canonical scale, coaxial assembly */
const arr = D.arrange(naive);
const L = D.heroLength(naive);
const part = id => arr.spec.parts.find(p => p.id === id);
const plate = part('plate');
assert.strictEqual(plate.at[1] + plate.size[1] / 2, 0, 'plate top datum y=0');
for (const p of arr.spec.parts.filter(p => p.role === 'prop' && p.id !== 'washerBig')) {
  const s = D.partSize(p, L);
  assert.ok(Math.abs(p.at[1] - s[1] / 2) < 1e-9, p.id + ' rests exactly on plate');
}
assert.ok(Math.abs(part('nut').r - D.CANON.nut.r * L) < 1e-9, 'nut rescaled canonical');
assert.ok(Math.abs(part('washerBig').r - D.CANON.washer.r * L) < 1e-9, 'giant washer rescaled');
assert.ok(arr.scaleCorrections.length >= 4, 'scale corrections logged');
const bolt = part('bolt'), nut = part('nut'), wrench = part('wrench');
assert.ok(Math.abs(nut.at[1] - bolt.at[1]) < 1e-9, 'nut coaxial with bolt (height)');
assert.deepStrictEqual(wrench.at, nut.at, 'wrench ring centred on nut');
assert.ok(wrench.handleEnd[1] > nut.at[1] + 0.4 * L, 'wrench handle rises');
const handleElev = Math.asin(wrench.handleDir[1]) * 180 / Math.PI;
assert.ok(handleElev >= 10 && handleElev <= 35,
  'wrench handle believable shallow diagonal, not vertical slab: ' + handleElev + 'deg');
assert.strictEqual(arr.physics.after.ok, true, 'physics proof ok after arrangement');
assert.strictEqual(arr.physics.after.floating.length, 0, 'nothing floats');
assert.strictEqual(arr.physics.after.interpenetrations.length, 0, 'nothing interpenetrates');
console.log('arrange: physics score', arr.physics.after.score, '| slots', arr.slots.length,
  '| scale corrections', arr.scaleCorrections.length);

/* 3. camera search: thousands of candidates, hero framed with margin */
const cam = D.solveCamera(arr.spec);
assert.ok(cam.candidatesEvaluated > 5000, 'camera candidates: ' + cam.candidatesEvaluated);
assert.ok(cam.breakdown.fill >= 0.55 && cam.breakdown.fill <= 0.9, 'hero fill ' + cam.breakdown.fill);
assert.ok(cam.breakdown.margin > 0.02, 'hero margin ' + cam.breakdown.margin);
assert.ok(cam.fov >= 30 && cam.fov <= 46, 'product lens fov ' + cam.fov);
assert.ok(cam.aperture > 0.005 && cam.focus > 0, 'real aperture + focus');
console.log('camera: az', cam.azimuthDeg, 'el', cam.elevationDeg, 'fov', cam.fov,
  'fill', cam.breakdown.fill, 'of', cam.candidatesEvaluated, 'candidates');

/* 4. lighting: mood selects the story, power solves exposure */
assert.strictEqual(D.selectRig('dramatic studio', ''), 'dramaticStudio');
assert.strictEqual(D.selectRig('bright clean catalogue', ''), 'brightProduct');
assert.strictEqual(D.selectRig('golden workshop window', ''), 'goldenWorkshop');
assert.strictEqual(D.selectRig('whatever', ''), 'studioHero');
const rig = D.solveLighting(arr.spec, cam);
assert.strictEqual(rig.rig, 'dramaticStudio');
assert.ok(rig.lights.filter(l => l.type === 'area').length >= 3, 'softbox rig');
const litSpec = Object.assign({}, arr.spec, { lights: rig.lights, environment: { ambient: 0.12 } });
const exposure = D.estimateExposure(litSpec);
assert.ok(Math.abs(exposure - rig.exposureTarget) / rig.exposureTarget < 0.25,
  'exposure solved: ' + exposure + ' vs target ' + rig.exposureTarget);
assert.ok(rig.contrastKeyFill > 1.5, 'contrast ratio ' + rig.contrastKeyFill);
console.log('lighting:', rig.rig, '| exposure', Math.round(exposure), '| key/fill', rig.contrastKeyFill);

/* 5. material escalation: bare colour never survives */
assert.strictEqual(D.escalateMaterial({ kind: 'wrench', material: 'shiny' }).name, 'chromeVanadium');
assert.strictEqual(D.escalateMaterial({ kind: 'gear', material: 'gold' }).name, 'brassGear');
assert.strictEqual(D.escalateMaterial({ kind: 'box', color: '#888888' }).name, 'machinedSteel');
const esc = D.escalateMaterials(arr.spec);
for (const p of esc.spec.parts) {
  assert.ok(materials.names().includes(p.material) || D.EXTENDED_MATERIALS[p.material],
    p.id + ' material escalated: ' + p.material);
  assert.ok(p.bevel > 0, p.id + ' bevelled');
}
assert.ok(esc.log.length >= 6, 'escalations logged: ' + esc.log.length);
console.log('materials:', esc.log.length, 'escalations, all bevelled');

/* 6. full director loop: gate passes, report is structured + honest */
const { spec: directed, report } = D.direct(naive);
assert.strictEqual(report.gate.passed, true, 'gate passes');
assert.strictEqual(report.after.counts.critical, 0, 'zero critical after');
assert.strictEqual(report.after.counts.major, 0, 'zero major after');
assert.ok(report.after.scores.overall >= 92, 'after score ' + report.after.scores.overall);
assert.ok(report.before.defects.length > report.after.defects.length, 'defects reduced');
assert.ok(report.rounds.length >= 3 && report.rounds.length <= 5, 'repair rounds ' + report.rounds.length);
for (let i = 1; i < report.rounds.length; i++)
  assert.ok(report.rounds[i].defectsAfter <= report.rounds[i - 1].defectsAfter, 'defects never grow');
console.log('direct:', report.before.defects.length, '->', report.after.defects.length, 'defects,',
  report.before.scores.overall, '->', report.after.scores.overall, 'in', report.rounds.length, 'rounds');

/* 7. determinism: same intent, same directed scene */
const again = D.direct(naive);
assert.deepStrictEqual(again.report.directedParts, report.directedParts, 'deterministic arrangement');
assert.deepStrictEqual(again.report.stages.camera, report.stages.camera, 'deterministic camera');
console.log('determinism OK');

/* 8. compile: after = detailed flagship pipe, before = honest naive */
const afterPipe = D.compileAfter(directed, { size: [1920, 1080], spp: 28 });
for (const needle of ['thread(', 'bevel(all', 'text3d(', 'gear(', 'backdrop', 'light("area"',
  'render(size=(1920, 1080), spp=28', 'camera('])
  assert.ok(afterPipe.includes(needle), 'after pipe contains ' + needle);
assert.ok(!/roughness=0\.95/.test(afterPipe), 'no flat material in after pipe');
const beforePipe = D.compileBefore(naive, { size: [1920, 1080], spp: 4 });
assert.ok(beforePipe.includes('roughness=0.95'), 'before pipe is flat colour');
assert.ok(!beforePipe.includes('thread('), 'before pipe has no thread detail');
assert.ok(beforePipe.includes('fov=70'), 'before pipe keeps naive camera');
console.log('compile: after pipe', afterPipe.length, 'chars | before pipe', beforePipe.length, 'chars');

/* 9. generic intent (no hardware): director still arranges + frames */
const generic = { name: 'generic-product', intent: 'a marble block and steel ball, bright clean product photo',
  mood: 'bright clean', parts: [
    { id: 'block', kind: 'box', role: 'hero', at: [0.4, 0.5, 0], size: [0.24, 0.24, 0.24], color: '#dddddd', material: 'marble' },
    { id: 'ball', kind: 'sphere', role: 'prop', at: [0.42, 0.02, 0.3], r: 0.09, color: '#999999', material: 'shiny' },
    { id: 'can', kind: 'cylinder', role: 'prop', at: [-0.3, 0.4, -0.2], r: 0.07, h: 0.2, color: '#777777', material: 'grey' }],
  camera: { at: [2, 0.2, 0.2], look: [0.8, 0.8, 0], fov: 65 }, lights: [] };
const g = D.direct(generic);
assert.strictEqual(g.report.after.counts.critical, 0, 'generic zero critical: ' +
  JSON.stringify(g.report.after.defects));
assert.strictEqual(g.report.stages.lighting.rig, 'brightProduct', 'generic mood rig');
assert.ok(D.compileAfter(g.spec).includes('mat("marble"'), 'generic material escalated');
console.log('generic:', g.report.before.defects.length, '->', g.report.after.defects.length,
  'defects, rig', g.report.stages.lighting.rig);

/* 10. physics cross-check on the directed scene (independent authority) */
const net = directed.parts.filter(p => p.role !== 'hero' || p.kind === 'bolt');
const bodies = net.map(p => {
  const size = D.partSize(p, L);
  // a hex head resting on a flat: body height is 2x axis height (apothem),
  // not the across-corners diameter — the AABB must model the resting face
  if (p.kind === 'bolt') size[1] = 2 * p.at[1];
  return physics.createBody({ id: p.id, shape: 'box', pos: p.at.slice(),
    size, static: p.role === 'surface' });
});
const proof = physics.analyze(bodies, { groundY: -plate.size[1], floatingTolerance: 0.004 });
assert.strictEqual(proof.floating.length, 0, 'independent physics: nothing floats');
assert.strictEqual(proof.interpenetrations.length, 0, 'independent physics: nothing interpenetrates');
assert.strictEqual(proof.ok, true, 'independent physics proof ok');
console.log('physics cross-check: floating', proof.floating.length,
  'interpenetrations', proof.interpenetrations.length);

console.log('ALL PERFECTION DIRECTOR TESTS PASS');
