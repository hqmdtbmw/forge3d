'use strict';
/* Beauty tier anti-fragmentation gate: any kernel entity renders beauty
 * through ONE generic compiler. No noun branches, micro-detail enforced,
 * instant tier exists at creation, orbit changes the frame. */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const kb = require('../src/kernel-beauty.js');
const kernel = require('../src/reality-kernel.js');

/* source assertion: no per-noun construction branches */
const src = fs.readFileSync(path.join(__dirname, '..', 'src', 'kernel-beauty.js'), 'utf8');
for (const noun of ['skyscraper', 'elephant', 'submarine', 'bakery', 'zorblax',
  'violin', 'glacier', 'airport', 'coral', 'watch', 'hand', 'mountain'])
  assert.ok(!new RegExp("['\"]" + noun + "['\"]\\s*[:=]|case\\s+['\"]" + noun).test(src),
    'no noun-keyed branch for ' + noun);

/* every kernel node type has generic beauty geometry */
const types = new Set();
for (const p of ['skyscraper', 'submarine', 'bakery interior', 'elephant',
  'wristwatch interior', 'coral reef', 'airport', 'violin', 'glacier',
  'robot hand', 'zorblax', 'underwater bakery'])
  for (const n of kernel.build(p).scene.nodes) types.add(n.type);
for (const t of types) {
  const shape = kb._internals.shapeOf({ type: t, r: 0.5, h: 1, R: 1, size: 20,
    profile: [[0.01, 0], [1, 1]], points: [[0, 0, 0], [0, 1, 0]],
    count: 40, radius: 4, height: 3, teeth: 12, sides: 6, w: 1, len: 1 }, 'draft');
  assert.ok(shape && shape.length > 8, 'beauty geometry for node type ' + t);
}

/* compile is fast, micro-detailed, orbit-real for unseen nouns */
for (const p of ['zorblax', 'haunted elevator', 'quantum teapot']) {
  const t0 = Date.now();
  const { pipe } = kb.compileBeauty(p, { tier: 'draft' });
  assert.ok(Date.now() - t0 < 1000, p + ' beauty compile instant');
  const micro = (pipe.match(/wear=|dirt=|rough_var=|bump=|sheen=|subsurface=|aniso=|grime=/g) || []).length;
  assert.ok(micro >= 20, p + ' micro-detail terms ' + micro);
  assert.ok(/world\(|light\(/.test(pipe) && /camera\(/.test(pipe) &&
    /tonemap="aces"/.test(pipe), p + ' motivated light + camera + ACES');
  const back = kb.compileBeauty(p, { tier: 'draft', angleDeg: 208 }).pipe;
  assert.notStrictEqual(back, pipe, p + ' orbit changes frame');
  const top = kb.compileBeauty(p, { tier: 'draft', elevationDeg: 84 }).pipe;
  assert.notStrictEqual(top, pipe, p + ' top view exists');
}

/* instant tier renders a real frame for an invented noun */
const out = path.join(__dirname, '..', 'proofs', 'kernel-beauty', 'test-zorblax-instant.png');
const r = kb.renderBeauty('zorblax', out, { tier: 'instant' });
assert.ok(r.bytes > 8000, 'instant beauty frame bytes ' + r.bytes);
assert.ok(r.compileMs < 5000, 'compile fast under load ' + r.compileMs + 'ms');
const tris = +(r.log.join(' ').match(/tris=(\d+)/) || [])[1];
assert.ok(tris > 0 && tris < 60000, 'instant LOD triangles ' + tris);
/* climb gate: sky/ground truth, plinth-free, attached detail, instant LOD */
{
  const built = kernel.build('elephant');
  const prepared = kb._internals.prepareNodes(built.scene, built.entity);
  assert.ok(!prepared.some(n => n.role === 'interior'), 'interior hidden inside living body');
  assert.ok(!prepared.some(n => n.role === 'circulation'), 'circulation inside living body');
  const patch = prepared.find(n => n._groundPatch);
  assert.ok(patch && patch.pos[1] < 0, 'support disc dissolved into ground patch');
  const detail = prepared.filter(n => ['surface', 'microstructure'].includes(n.role));
  assert.ok(detail.length && detail.every(n => n._attached), 'detail attached to host surface');
  const { pipe } = kb.compileBeauty('elephant', { tier: 'draft' });
  assert.ok(/physical=1\.5/.test(pipe), 'clear-air sky, not haze wash');
  assert.ok(/grassfield_diffuse/.test(pipe), 'photo-mapped ground');
  assert.ok(/hill0 =/.test(pipe) && /far_tree0 =/.test(pipe), 'horizon hills + tree line');
  assert.ok(/leaves\("grass"/.test(pipe), 'ground cover');
  const tower = kb.compileBeauty('skyscraper', { tier: 'draft' }).pipe;
  assert.ok(/mat\("windows"/.test(tower), 'vertical-stack facade is a window wall');
  const inst = kb.compileBeauty('elephant', { tier: 'instant' }).pipe;
  assert.ok(/_canopy =/.test(inst) && !/leaves=\d{3,}/.test(inst),
    'instant tier uses cheap silhouette trees');
}
console.log('kernel-beauty PASS types=' + [...types].join(',') +
  ' instantMs=' + r.totalMs + ' bytes=' + r.bytes);
