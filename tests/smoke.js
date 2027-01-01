'use strict';
const fs = require('fs'), path = require('path'), assert = require('assert');
const FORGE = require('../src/forge.js');
const root = path.join(__dirname, '..');
for (const name of ['city', 'mechanism', 'character', 'elements', 'rain-drain']) {
  const file = path.join(root, 'scenes', name + '.json');
  const scene = JSON.parse(fs.readFileSync(file, 'utf8'));
  const chk = FORGE.checkScene(scene);
  assert.strictEqual(chk.ok, true, name + ' errors: ' + JSON.stringify(chk.errors));
  assert.ok(chk.stats.triangles > 1000, name + ' triangles');
  const ev = FORGE.evaluateScene(scene, 1.5);
  assert.ok(ev.meshes.length > 3, name + ' meshes at t=1.5');
  const glb = FORGE.exportGLB(ev);
  assert.strictEqual(Buffer.from(glb.slice(0, 4)).toString(), 'glTF', name + ' GLB magic');
  assert.ok(FORGE.exportOBJ(ev).includes('\nf '), name + ' OBJ faces');
  console.log(name, 'score', chk.score, 'tris', chk.stats.triangles, 'instances', chk.stats.instances,
    'recipe', fs.statSync(file).size, 'B', 'glb', glb.length, 'B', 'warnings', chk.warnings.map(w => w.code).join(',') || 'none');
}
// determinism: same recipe + time = identical pixels
const scene = JSON.parse(fs.readFileSync(path.join(root, 'scenes/mechanism.json'), 'utf8'));
const a = FORGE.renderScene(scene, { width: 320, height: 180, time: 1 });
const b = FORGE.renderScene(scene, { width: 320, height: 180, time: 1 });
assert.deepStrictEqual(Buffer.from(a.data), Buffer.from(b.data), 'deterministic render');
const png = FORGE.encodePNG(a);
assert.strictEqual(png[1], 0x50, 'PNG signature');
console.log('determinism OK, png', png.length, 'B, spec chars', FORGE.SPEC.length);
console.log('ALL SMOKE TESTS PASS');
