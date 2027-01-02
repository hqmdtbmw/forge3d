'use strict';
/* PR #42 review threads: authored motion survives life tracks, GLB keeps
 * vertex colours, cached material edits keep generator material semantics. */
const assert = require('assert');
const F = require('../src/forge.js');
const A = require('../src/alive.js');
const { InstantPipeline } = require('../src/instant.js');

const translation = ev => { const m = ev.meshes.find(x => x.nodeId === 'hero'); return [m.matrix[12], m.matrix[13], m.matrix[14]]; };
const near = (a, b, eps, msg) => a.forEach((v, i) => assert.ok(Math.abs(v - b[i]) <= eps, msg + ' [' + a + '] vs [' + b + ']'));

// ---- Thread 1: src/alive.js authored motion is preserved ----
const authored = {
  name: 'walk',
  nodes: [{ id: 'hero', type: 'character', height: 1.8, pos: [0, 0, 0], rot: [0, 0, 0] },
          { id: 'crate', type: 'box', size: [1, 1, 1], pos: [3, 0.5, 0] }],
  animation: { duration: 4, fps: 30, tracks: [
    { target: 'hero', prop: 'pos', keys: [[0, [0, 0, 0]], [4, [8, 0, 0]]] },
    { target: 'hero', property: 'rotation', keys: [[0, [0, 0, 0]], [4, [0, 180, 0]]] },
  ] },
};
const live = A.enliven(authored);
assert.ok(live.animation.tracks.some(t => t.target === 'hero' && !t.life), 'authored tracks kept');
assert.ok(live.animation.tracks.some(t => t.target === 'hero' && t.aliveTrack && Array.isArray(t.base)), 'life tracks carry their base');
// tracks authored elsewhere but flagged life: true (reality kernel articulation) are kept and composed, not dropped
const kernelFlagged = JSON.parse(JSON.stringify(authored));
kernelFlagged.animation.tracks[1] = { target: 'hero', prop: 'rot', life: true, keys: [[0, [0, 0, 0]], [2, [0, 40, 0]], [4, [0, 0, 0]]] };
const kf = A.enliven(kernelFlagged);
assert.ok(kf.animation.tracks.some(t => t.target === 'hero' && t.life && !t.aliveTrack), 'kernel life-flagged track kept');
const yaw = (scene, time) => F.evaluateScene(scene, time, { local: true }).meshes.find(x => x.nodeId === 'hero').matrix;
assert.ok(Math.abs(yaw(kf, 2)[0] - yaw(kf, 0)[0]) > 0.1, 'kernel articulation still turns the hero');
const K = require('../src/reality-kernel.js');
const watch = K.surpriseSuite(['wristwatch interior']).rows[0];
assert.strictEqual(watch.gate, true, 'reality kernel wristwatch gate ' + JSON.stringify(watch.defects));
const plain = A.enliven({ name: 'still', nodes: authored.nodes });
for (const t of [0, 1, 2, 3.3, 4]) {
  const a = F.evaluateScene(authored, t, { local: true });
  const b = F.evaluateScene(live, t, { local: true });
  const p = F.evaluateScene(plain, t, { local: true });
  const heroNode = plain.nodes.find(n => n.id === 'hero');
  const offset = translation(p).map((v, i) => v - (heroNode.pos || [0, 0, 0])[i]);
  const expected = translation(a).map((v, i) => v + offset[i]);
  near(translation(b), expected, 2e-3, 'alive hero = authored position + life offset at t=' + t);
}
const moved = translation(F.evaluateScene(live, 4, { local: true }))[0] - translation(F.evaluateScene(live, 0, { local: true }))[0];
assert.ok(moved > 7.5, 'authored walk of 8 m survives enliven, moved ' + moved);
// rotation: authored yaw must still be present
const rotDelta = (() => { const m0 = F.evaluateScene(live, 0, { local: true }).meshes.find(x => x.nodeId === 'hero').matrix;
  const m4 = F.evaluateScene(live, 4, { local: true }).meshes.find(x => x.nodeId === 'hero').matrix; return Math.abs(m0[0] - m4[0]) + Math.abs(m0[2] - m4[2]); })();
assert.ok(rotDelta > 1, 'authored 180 degree turn survives enliven');
// a scene without authored tracks evaluates exactly as its life tracks say
for (const t of [0.7, 2.2]) {
  const p = F.evaluateScene(plain, t, { local: true });
  const hero = plain.nodes.find(n => n.id === 'hero');
  const tr = plain.animation.tracks.find(x => x.target === 'hero' && x.prop === 'pos');
  near(translation(p), F.sampleTrack(tr.keys, t), 1e-6, 'life-only scene unchanged at t=' + t);
  assert.ok(hero);
}
// re-enliven does not stack life tracks
const twice = A.enliven(live);
assert.strictEqual(twice.animation.tracks.filter(t => t.aliveTrack).length, live.animation.tracks.filter(t => t.aliveTrack).length, 're-enliven idempotent');
near(translation(F.evaluateScene(twice, 2, { local: true })), translation(F.evaluateScene(live, 2, { local: true })), 1e-6, 're-enliven same motion');
assert.strictEqual(live.aliveAudit.gate, true, 'alive gate still passes');

// ---- Thread 2: src/forge.js GLB export includes COLOR_0 ----
function parseGLB(buf) {
  const b = Buffer.from(buf.buffer, buf.byteOffset, buf.byteLength);
  assert.strictEqual(b.readUInt32LE(0), 0x46546C67);
  const jsonLen = b.readUInt32LE(12);
  const json = JSON.parse(b.slice(20, 20 + jsonLen).toString('utf8'));
  const bin = b.slice(20 + jsonLen + 8);
  return { json, bin };
}
const city = F.evaluateScene({ nodes: [{ id: 'city', type: 'city', seed: 3 }] }, 0);
const coloured = city.meshes.filter(m => m.geo.col);
assert.ok(coloured.length > 0, 'city geometry has vertex colours');
const glb = parseGLB(F.exportGLB(city));
city.meshes.forEach((m, i) => {
  const prim = glb.json.meshes[i].primitives[0];
  if (m.geo.col) {
    assert.ok(prim.attributes.COLOR_0 !== undefined, m.name + ' exports COLOR_0');
    const acc = glb.json.accessors[prim.attributes.COLOR_0];
    assert.strictEqual(acc.type, 'VEC3'); assert.strictEqual(acc.count, m.geo.pos.length / 3);
    const bv = glb.json.bufferViews[acc.bufferView];
    for (let k = 0; k < acc.count * 3; k++) {
      const v = glb.bin.readFloatLE(bv.byteOffset + k * 4);
      assert.ok(Math.abs(v - Math.min(1, Math.max(0, m.geo.col[k]))) < 1e-6, m.name + ' colour ' + k);
    }
    const ia = glb.json.accessors[prim.indices];
    assert.strictEqual(ia.count, m.geo.idx.length, 'indices accessor still points at indices');
  } else assert.strictEqual(prim.attributes.COLOR_0, undefined, m.name + ' has no COLOR_0');
});
const box = F.evaluateScene({ nodes: [{ id: 'b', type: 'box' }] }, 0);
assert.ok(parseGLB(F.exportGLB(box)).json.meshes.every(m => m.primitives[0].attributes.COLOR_0 === undefined), 'no COLOR_0 without vertex colours');

// ---- Thread 3: src/instant.js cached material edits match fresh evaluation ----
const mats = ev => ev.meshes.map(m => m.name + '=' + JSON.stringify(m.material));
const scene = { nodes: [
  { id: 'hero', type: 'character', height: 1.8, pos: [0, 0, 0] },
  { id: 'b', type: 'box', pos: [3, 0.5, 0], material: { color: [0.2, 0.2, 0.2] } },
  { id: 'town', type: 'city', seed: 2, pos: [0, 0, -20] },
] };
for (const [nodeId, material] of [['hero', { color: [1, 0, 0] }], ['town', { color: [0, 1, 0] }], ['b', { color: [0, 0, 1], roughness: 0.1 }]]) {
  const pipe = new InstantPipeline(scene);
  pipe.evaluate(0); pipe.evaluate(0.5);
  const r = pipe.edit({ nodeId, set: { material } });
  assert.strictEqual(r.materialOnly, true);
  for (const t of [0, 0.5]) {
    const cached = pipe.evaluate(t);
    const fresh = new InstantPipeline(pipe.scene).evaluate(t);
    assert.deepStrictEqual(mats(cached), mats(fresh), nodeId + ' cached materials equal fresh evaluation at t=' + t);
  }
}
// simple node still takes the new material
const pipe = new InstantPipeline(scene); pipe.evaluate(0);
pipe.edit({ nodeId: 'b', set: { material: { color: [0, 0, 1], roughness: 0.1 } } });
const bm = pipe.evaluate(0).meshes.find(m => m.nodeId === 'b').material;
assert.deepStrictEqual(bm.color, [0, 0, 1], 'box material updated');
// character keeps distinct part materials
const cp = new InstantPipeline(scene); cp.evaluate(0);
cp.edit({ nodeId: 'hero', set: { material: { color: [1, 0, 0] } } });
const distinct = new Set(cp.evaluate(0).meshes.filter(m => m.nodeId === 'hero').map(m => JSON.stringify(m.material.color)));
assert.ok(distinct.size > 1, 'character keeps its per-part materials');

console.log('pr42-review.test.js PASS authored motion preserved, COLOR_0 exported, cached material edits match fresh evaluation');
