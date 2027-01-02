'use strict';
const assert = require('assert'), fs = require('fs');
const { distillGLB, distillOBJ, distillProject } = require('../src/distill');
const { plan, compileAll } = require('../src/runtime');
const game = require('../game/forge-game');
const forge = require('../src/forge');

// city GLB from recipe -> distill back
const city = JSON.parse(fs.readFileSync(__dirname + '/../scenes/city.json', 'utf8'));
const ev = forge.evaluateScene(city, 0);
const glb = forge.exportGLB(ev);
const d = distillGLB(Buffer.isBuffer(glb) ? glb : Buffer.from(glb));
assert(d.stats.tris > 1000 && d.bytes < d.source.bytes, 'city distills smaller');
assert(d.quality.geometryErrBoundMM < 2, 'city-scale geometry error <2mm over ~180m span: ' + d.quality.geometryErrBoundMM);
console.log('city GLB', d.source.bytes, '-> recipe', d.bytes, 'ratio', d.ratio, 'tris', d.stats.tris, 'errMM', d.quality.geometryErrBoundMM);

// figure.glb if present
const fig = process.env.HOME + '/workspace/mdtbmw-site/hqmdtbmw-main/public/assets/name-gallery/figure.glb';
if (fs.existsSync(fig)) {
  const f = distillGLB(fs.readFileSync(fig));
  console.log('figure GLB', f.source.bytes, '-> recipe', f.bytes, 'ratio', f.ratio, 'tris', f.stats.tris,
    'verts', f.stats.vertsIn, '->', f.stats.vertsOut, 'joints', f.stats.joints, 'anims', f.quality.animationKeys, 'errMM', f.quality.geometryErrBoundMM);
  assert(f.bytes < f.source.bytes);
}
// OBJ + project semantics
assert(distillOBJ('v 0 0 0\nv 1 0 0\nv 0 1 0\nusemtl steel\nf 1 2 3\n').stats.tris === 1);
assert(distillProject('scene.unity', '%YAML\nm_Name: Hero\n').nodes.length >= 1);
assert(distillProject('level.usda', '#usda 1.0\ndef Mesh "Bolt" {}').nodes[0].name === 'Bolt');
assert(distillProject('game.uproject', JSON.stringify({ Modules: [{ Name: 'Game' }] })).nodes.length === 1);

// runtime: hero identical across tiers, potato game plan exists, deterministic
const recipe = { tris: 500000, heroTris: 200000, physicsBodies: 80, fxParticles: 5000 };
const a = plan(recipe, 'game', 'potato'), b = plan(recipe, 'game', 'desktop');
assert(a.heroTris === b.heroTris && a.drawnTris < b.drawnTris);
assert(JSON.stringify(plan(recipe, 'game', 'potato')) === JSON.stringify(a));
console.log('game potato', a.estFrameMs, 'ms est', a.estFps, 'fps | desktop', b.estFrameMs, 'ms');
console.log('targets x tiers', Object.keys(compileAll(recipe)).length, 'x 5');

// game slice: deterministic, collects, fps headless
function run() { const g = game.createGame();
  for (let i = 0; i < 600; i++) game.step(g, { f: 1, r: i % 120 < 60 ? 1 : -1, jump: i % 90 === 0 });
  return g; }
const g1 = run(), g2 = run();
assert.deepStrictEqual(g1.player.p, g2.player.p);
const t0 = Date.now(); for (let i = 0; i < 6000; i++) { const g = game.createGame(); game.step(g, { f: 1 }); game.project(g, 1280, 720); }
const fps = Math.round(6000 / ((Date.now() - t0) / 1000));
console.log('game headless step+project fps on VM CPU:', fps, '| player', g1.player.p.map(v => +v.toFixed(2)), 'collected', g1.collected);
assert(fps > 60);
console.log('UNIVERSAL TESTS PASS');
