'use strict';
const assert = require('assert');
const parts = require('../src/semantic-parts.js');
const { InstantPipeline, previewScene } = require('../src/instant.js');
const bench = require('../src/frontier-benchmark.js');

// Semantic chair: separable, exact reassembly, recolour by role/layer.
const chair = parts.chairAssembly();
assert.strictEqual(parts.validate(chair).ok, true);
assert.strictEqual(chair.parts.length, 10);
const dis = parts.disassemble(chair);
assert.strictEqual(dis.order[dis.order.length - 1], 'seat');
assert.ok(dis.assembly.parts.every(p => p.explodedPos));
assert.strictEqual(parts.reassemble(dis).hash, parts.assemblyHash(chair));
assert.strictEqual(parts.swapMaterial(chair, 'leg', 'gold').changed, 4);
assert.strictEqual(parts.swapMaterial(chair, 'structure', 'gold').changed, 10);

// Body never baked into clothes: outfit swap leaves body hash invariant.
const character = parts.characterAssembly();
for (const outfit of ['formal', 'redCap', 'everyday']) {
  const swapped = parts.swapOutfit(character, outfit);
  assert.strictEqual(swapped.bodyUnchanged, true, outfit);
  assert.strictEqual(parts.validate(swapped.assembly).ok, true);
}
assert.throws(() => parts.createAssembly({ parts: [
  { id: 'shirt', role: 'shirt', layer: 'clothing', bakedIntoBody: true,
    node: { type: 'box' } }] }), /baked into body/);

// Instant pipeline: cache, edit invalidation, prewarm, fast-forward manifest.
const pipe = new InstantPipeline(parts.toScene(character), { check: false });
const build = pipe.build();
assert.ok(build.triangles > 0 && build.ms >= 0);
const p1 = pipe.preview({ width: 320, height: 180 });
assert.ok(p1.drawnTriangles <= 4500 && p1.hash);
assert.strictEqual(pipe.preview({ width: 320, height: 180 }).cacheHit, true);
const edited = pipe.edit(s => { s.nodes[0].material = 'gold'; }, { width: 320, height: 180 });
assert.notStrictEqual(edited.previewHash, p1.hash);
const warm = pipe.prewarm({ duration: 1, samples: 3, width: 320, height: 180 });
assert.strictEqual(warm.frames.length, 3);
const exp = pipe.exportMovie({ duration: 1, fps: 12, width: 320, height: 180, manifest: true });
assert.strictEqual(exp.frames, 12);
assert.strictEqual(exp.manifest.length, 12);
assert.ok(exp.realtimeFactor > 0 && exp.exportSecondsPerVideoHour > 0);
assert.ok(pipe.exportGLB().bytes > 1000);
// Preview LOD never mutates the authored recipe.
const authored = { nodes: [{ id: 'r', type: 'particles', kind: 'rain', count: 1000 }] };
assert.strictEqual(previewScene(authored).nodes[0].count, 80);
assert.strictEqual(authored.nodes[0].count, 1000);

// Frontier benchmark structure + seconds gates (timing gates reported,
// not asserted absolute: shared-VM contention is recorded in the report).
const result = bench.runBenchmark({ repeats: 1, taskIds: ['chair-clothes-swap'] });
assert.strictEqual(result.rows.length, 1);
const row = result.rows[0];
assert.strictEqual(row.quality, 10);
assert.ok(row.buildSeconds < bench.GATES.buildSeconds);
assert.ok(row.tokenProxy <= 20);
assert.strictEqual(row.detail.reassemblyExact, true);
assert.strictEqual(row.detail.bodyUnchanged, true);
assert.ok(result.baseline.totalSeconds >= 11 * 3600);
assert.ok(bench.formatReport(result).includes('chair-clothes-swap'));

console.log('frontier.test.js PASS');
