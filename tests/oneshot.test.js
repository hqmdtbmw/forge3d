'use strict';
/* One-shot reference + engine vision + realtime tests.
 * Synthetic reference character with known colours/proportions:
 * engine vision must recover them, compile alive <1s, adjust <100ms,
 * animate with zero defects, export GLB. No MASKD assets used here. */
const assert = require('assert');
const o = require('../src/oneshot.js');

/* Draw a front-facing character: hair, face, blue top, dark bottom,
 * white shoes on cream background. 240x480. */
function syntheticReference() {
  const W = 240, H = 480, data = new Uint8ClampedArray(W * H * 4);
  const paint = (x0, y0, x1, y1, hex) => {
    const [r, g, b] = o.hexToRgb(hex).map(v => Math.round(v * 255));
    for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) {
      const i = (y * W + x) * 4;
      data[i] = r; data[i + 1] = g; data[i + 2] = b; data[i + 3] = 255;
    }
  };
  paint(0, 0, W, H, '#f0e6cf');            // background
  paint(95, 20, 145, 55, '#14100c');       // hair
  paint(100, 55, 140, 95, '#8a5a34');      // face
  paint(70, 95, 170, 240, '#2050d8');      // top + arms block
  paint(82, 240, 158, 430, '#22262e');     // bottom / legs block
  paint(82, 430, 158, 462, '#f4f1ea');     // shoes
  return { width: W, height: H, data };
}

let passed = 0;
const check = (name, fn) => { fn(); passed++; console.log('ok -', name); };

const ref = syntheticReference();
const analysis = o.analyzeReference(ref);
check('engine vision segments foreground', () => {
  assert(analysis.foregroundShare > 0.1 && analysis.foregroundShare < 0.6);
  assert(analysis.bbox.height > 400);
});
check('engine vision recovers garment bands', () => {
  assert(o.hexToRgb(analysis.bands.top.hex)[2] > 0.6, 'top is blue: ' + analysis.bands.top.hex);
  assert(o.hexToRgb(analysis.bands.hair.hex)[0] < 0.2, 'hair is dark');
  assert(o.hexToRgb(analysis.bands.shoes.hex)[0] > 0.85, 'shoes are light');
});
check('identity lock is stable', () => {
  assert.strictEqual(o.analyzeReference(ref).identity.hash, analysis.identity.hash);
});

const session = o.createSession(ref);
check('upload -> alive under 1s', () => {
  console.log('   timeToAliveMs =', session.timeToAliveMs);
  assert(session.timeToAliveMs < 1000);
  assert(session.char.clips.idle.blinks.length >= 1, 'alive: blinks');
  assert(session.char.clips.idle.gazes.length >= 2, 'alive: gaze shifts');
});
check('identity score vs reference', () => {
  const s = o.identityScore(session.char, analysis);
  console.log('   identity =', JSON.stringify(s));
  assert(s.score >= 8.5);
});
check('typing adjustment is instant (<100ms) and identity holds', () => {
  const r = session.adjust('red hat');
  console.log('   red hat ms =', r.ms, JSON.stringify(r.diff));
  assert(r.ms < 100 && r.identityHeld);
  assert.strictEqual(session.char.colors.hat, '#d92626');
  assert(session.char.parts.some(p => p.name === 'hat'));
});
check('adjustment word order + actions parse', () => {
  assert.strictEqual(o.parseAdjustment('hat red').changes[0].zone, 'hat');
  assert.strictEqual(o.parseAdjustment('make it jump').action, 'jump');
  assert.strictEqual(o.parseAdjustment('walk').action, 'walk');
});
check('jump: ballistic, zero joint violations, no ground penetration', () => {
  const j = session.char.clips.jump;
  assert(j.apexM > 0.3 && j.flightSeconds > 0.4);
  assert.strictEqual(session.char.checks.jumpJointViolations, 0);
  assert(session.char.checks.jumpMinRootZ >= 0);
  assert.strictEqual(session.char.checks.defectCount, 0);
});
check('walk compiles lazily and caches', () => {
  const t0 = Date.now();
  const w = o.ensureClip(session.char, 'walk');
  assert(w.frames.length > 20);
  console.log('   walk compile ms =', Date.now() - t0, 'frames =', w.frames.length);
  assert.strictEqual(o.ensureClip(session.char, 'walk'), w);
});
check('realism dial upgrades anatomy, identity invariant', () => {
  const stylised = o.compileCharacter(o.analyzeDescriptor(
    { name: 'chibi', headUnits: 3.5, outfit: { top: '#d92626' } }), { realism: 0 });
  const real = o.compileCharacter(o.analyzeDescriptor(
    { name: 'chibi', headUnits: 3.5, outfit: { top: '#d92626' } }), { realism: 1 });
  assert(stylised.headUnits < 4 && real.headUnits === 7.5);
  assert.strictEqual(stylised.identity.hash, real.identity.hash);
  assert.strictEqual(real.colors.top, '#d92626');
});
check('export GLB / OBJ / recipe', () => {
  const glb = o.exportCharacter(session.char, 'glb');
  const bytes = Buffer.from(glb.data);
  assert.strictEqual(bytes.toString('ascii', 0, 4), 'glTF');
  assert(o.exportCharacter(session.char, 'obj').data.includes('\nv '));
  assert(JSON.parse(o.exportCharacter(session.char, 'json').data).identity);
  console.log('   glb bytes =', bytes.length);
});
check('stupid-model protocol: tiny spec, engine does everything', () => {
  const r = o.expandSpec({ ref: 'upload:1', want: 'jump', say: 'red cap' }, ref);
  assert(r.specBytes < 80, 'spec bytes ' + r.specBytes);
  assert.strictEqual(r.session.action, 'jump');
  assert.strictEqual(r.session.char.colors.hat, '#d92626');
  assert.strictEqual(r.checks.defectCount, 0);
});
check('benchmark report', () => {
  const b = o.benchmark(ref, ['red hat', 'green cap', 'jump']);
  console.log('   ', JSON.stringify({ timeToAliveMs: b.timeToAliveMs,
    maxAdjustmentMs: b.maxAdjustmentMs, identity: b.identity.score,
    defects: b.animationDefects.defectCount, glbBytes: b.glbBytes }));
  assert(b.timeToAliveMs < 1000 && b.maxAdjustmentMs < 100);
});

console.log('\nALL ' + passed + ' ONE-SHOT TESTS PASS');
