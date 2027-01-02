'use strict';
/* FORGE v0.4: MPFB2 CC0 seed slice + instant gates.
 * No network and no cache dependency here: synthetic OBJ/weights prove
 * the clean-room parsers; the pinned fetch is verified by hash in
 * docs/V04-HUMAN-INSTANT.md and proofs/v04/human.json. Timing gates are
 * measured in proofs/v04/instant.json (medians + loadavg), not asserted
 * absolute under shared-VM contention. */
const assert = require('assert');
const fs = require('fs'), path = require('path');
const M = require('../src/mpfb-seed.js');
const { InstantPipeline, previewScene, renderPreview } = require('../src/instant.js');
const FORGE = require('../src/forge.js');

// --- pinned, never vendored ---
assert.strictEqual(M.PINNED_COMMIT.length, 40);
for (const f of M.FILES) {
  assert.strictEqual(f.sha256.length, 64, f.name);
  assert.ok(f.bytes > 0 && f.repoPath && !f.repoPath.endsWith('.py'), f.name);
}
assert.ok(M.FILES.some(f => f.name === 'base.obj' && f.licence === 'CC0-1.0'));
assert.ok(!M.FILES.some(f => /LICENSE\.CODE|\.py$/.test(f.repoPath)), 'no GPL code fetched');
const cache = M.cacheDir();
assert.ok(!cache.startsWith(path.resolve(__dirname, '..') + path.sep),
  'cache outside repo: ' + cache);
assert.ok(M.LICENCE.assets.includes('CC0') && M.LICENCE.code.includes('GPLv3'));

// --- clean-room OBJ parse: body kept, helpers stripped, pivots exact ---
const obj = [
  'v 0 0 0', 'v 1 0 0', 'v 1 1 0', 'v 0 1 0',
  'v 2 2 2', 'v 3 2 2', 'v 3 3 2', 'v 2 3 2',
  'g body', 'f 1/1 2/2 3/3 4/4',
  'g helper-tights', 'f 5 6 7 8',
  'g joint-head', 'f 5 6 7 8',
].join('\n');
const parsed = M.parseObj(obj);
assert.strictEqual(parsed.bodyFaces.length, 1);
assert.strictEqual(parsed.bodyVertCount, 4);
assert.deepStrictEqual(parsed.pivots.head, [2.5, 2.5, 2]);
assert.ok(parsed.helperGroups.includes('helper-tights'));

// --- weights: body-only, normalised, licence carried ---
const w = M.parseWeights({ license: 'CC0', weights: {
  head: [[0, 0.25], [99, 1]], neck_01: [[0, 0.75], [1, 2]] } }, 4);
assert.strictEqual(w.licence, 'CC0');
assert.strictEqual(w.coveredVerts, 2);
assert.ok(Math.abs(w.perVert.get(0).reduce((s, [, x]) => s + x, 0) - 1) < 1e-9);
assert.strictEqual(w.perVert.get(1)[0][1], 1);

// --- skinning: rotation about the helper pivot moves weighted verts ---
const rig = { Root: { parent: '' }, head: { parent: 'Root' } };
const posed = M.poseBody(parsed,
  M.parseWeights({ weights: { head: [[1, 1]] } }, 4), rig,
  { head: [['z', 90]] });
assert.ok(Math.abs(posed.verts[1][0] - 5) < 1e-9, 'rotated about pivot x');
assert.ok(Math.abs(posed.verts[1][1] - 1) < 1e-9, 'rotated about pivot y');
assert.strictEqual(posed.unweighted, 3);

// --- instant LOD reaches composite generators, authored untouched ---
const mech = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'scenes', 'mechanism.json'), 'utf8'));
const rain = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'scenes', 'rain-drain.json'), 'utf8'));
const mechBefore = JSON.stringify(mech);
const pvMech = previewScene(mech), pvRain = previewScene(rain);
assert.strictEqual(JSON.stringify(mech), mechBefore, 'preview LOD never mutates authored');
const tris = s => FORGE.evaluateScene(s, 0, { local: true, skipBounds: true }).triangles;
assert.ok(tris(pvMech) < tris(mech) / 4, 'mechanism preview tris collapse: ' + tris(pvMech));
assert.ok(tris(pvRain) < tris(rain) / 4, 'rain preview tris collapse: ' + tris(pvRain));
assert.strictEqual(pvRain.nodes.find(n => n.id === 'rain').count, 120);
assert.ok(pvMech.nodes.find(n => n.id === 'bolt').lod > 0);

// --- raster: deterministic, budget-bounded, edit-sensitive ---
const pipe = new InstantPipeline(mech, { check: false });
pipe.build();
const p1 = pipe.preview({ width: 320, height: 180 });
assert.ok(p1.drawnTriangles <= 2000 && p1.hash.length === 16);
const again = renderPreview(mech, { width: 320, height: 180,
  evaluated: pipe.evaluate(0) });
assert.strictEqual(again.hash, p1.hash, 'same recipe+time = same pixels');
const edited = pipe.edit({ nodeId: 'gear', set: { material: { color: [1, 0.1, 0.1], roughness: 0.4 } } },
  { width: 320, height: 180 });
assert.strictEqual(edited.materialOnly, true);
assert.notStrictEqual(edited.previewHash, p1.hash, 'material edit changes preview');
assert.strictEqual(pipe.preview({ width: 320, height: 180 }).cacheHit, true);
const exp = pipe.exportMovie({ duration: 1, fps: 12, width: 320, height: 180 });
assert.strictEqual(exp.frames, 12);
assert.ok(exp.realtimeFactor > 0 && exp.firstHash !== exp.lastHash,
  'export frames advance');

console.log('v04.test.js PASS');
