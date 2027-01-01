'use strict';
/* Surprise suite: nouns the kernel was NOT built for. If any of these needed
 * new code, the anti-fragmentation law is broken. Examples are probes,
 * never scope — cloth/mountain/zoom lessons live in the shared grammar. */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const k = require('../src/reality-kernel.js');

const SURPRISES = ['skyscraper', 'submarine', 'bakery interior', 'elephant',
  'wristwatch interior', 'coral reef', 'airport', 'violin', 'glacier',
  'robot hand'];
const UNSEEN = ['floating glass library', 'underwater bakery', 'zorblax',
  'ancient clockwork lighthouse', 'tiny desert observatory',
  'singing crystal cave', 'quantum teapot', 'haunted elevator'];

const suite = k.surpriseSuite([...SURPRISES, ...UNSEEN]);
for (const r of suite.rows) {
  assert.strictEqual(r.gate, true, r.prompt + ' ' + JSON.stringify(r.defects));
  assert.deepStrictEqual(r.roles.slice().sort(), k.ROLES.slice().sort(),
    r.prompt + ' carries the full universal part grammar');
  assert.ok(r.parts >= 24 && r.boxes === 0, r.prompt + ' parts/no boxes');
  assert.ok(r.alive.gate && r.alive.coverage === 1, r.prompt + ' alive');
  assert.ok(r.physics.massKg > 0 && r.physics.joints >= 1 &&
    r.physics.failureModes.length >= 2, r.prompt + ' physics/material truth');
  assert.ok(r.zoom.ordersOfMagnitude >= 8 && r.zoom.allSharpAlive,
    r.prompt + ' zoom ladder sharp+alive');
  assert.strictEqual(r.orbit.distinctHashes, 3, r.prompt + ' orbit is real');
  assert.ok(r.instant.editChanged && r.instant.animatedChanged,
    r.prompt + ' edit/animate live');
  assert.ok(r.instant.buildMs < 1000, r.prompt + ' build instant ' + r.instant.buildMs);
}
assert.ok(suite.topologies.length >= 8,
  'shared topologies cover the suite: ' + suite.topologies.join(','));

/* Semantic sanity: inference refines, from morphology/fields only. */
const byPrompt = Object.fromEntries(suite.rows.map(r => [r.prompt, r]));
assert.strictEqual(byPrompt['submarine'].features.medium, 'water');
assert.strictEqual(byPrompt['submarine'].features.support, 'buoyant');
assert.strictEqual(byPrompt['elephant'].features.agency, 'living');
assert.strictEqual(byPrompt['bakery interior'].features.viewpoint, 'interior');
assert.strictEqual(byPrompt['wristwatch interior'].features.topology, 'radial-mechanism');
assert.ok(byPrompt['skyscraper'].features.sizeM > 100);
assert.ok(byPrompt['glacier'].physics.failureModes.includes('calve'));
assert.strictEqual(byPrompt['zorblax'].known, false, 'invented noun is unknown, still built');

/* No per-item code: no conditional branch in the kernel is keyed to a
 * surprise noun, and with the lexicon disabled the same nouns still pass
 * the full structural audit — knowledge refines, grammar carries. */
const src = fs.readFileSync(path.join(__dirname, '..', 'src', 'reality-kernel.js'), 'utf8');
for (const noun of ['skyscraper', 'submarine', 'bakery', 'elephant',
  'wristwatch', 'airport', 'violin', 'glacier']) {
  assert.ok(!new RegExp("(if|case|===|==)[^\\n]*" + noun).test(src),
    'no builder branch keyed to ' + noun);
  const blind = k.audit(noun, { noLexicon: true });
  assert.strictEqual(blind.gate, true,
    noun + ' passes with lexicon disabled ' + JSON.stringify(blind.defects));
  assert.strictEqual(blind.known, false);
}

const builds = suite.rows.map(r => r.instant.buildMs).sort((a, b) => a - b);
const frames = suite.rows.map(r => r.instant.firstFrameMs).sort((a, b) => a - b);
console.log('reality-kernel.test.js PASS ' + suite.passed + '/' + suite.count +
  ' surprises, topologies=' + suite.topologies.length +
  ' medianBuildMs=' + builds[builds.length >> 1] +
  ' medianFirstFrameMs=' + frames[frames.length >> 1] +
  ' suiteMs=' + suite.ms);
