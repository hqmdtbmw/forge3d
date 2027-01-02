'use strict';
const assert = require('assert');
const s = require('../src/scale.js');
assert.ok(s.DIMENSIONS.length >= 24, 'reinvented scale has 24+ dimensions');
const families = new Set(s.DIMENSIONS.map(d => d.family));
for (const f of ['time', 'model', 'reality', 'production', 'collapse', 'evidence'])
  assert.ok(families.has(f), 'family present: ' + f);
for (const d of s.DIMENSIONS) {
  assert.ok(d.old && d.gate !== undefined && d.unit, 'dimension fully specified: ' + d.id);
}
const m = s.measure();
assert.strictEqual(m.dimensions, s.DIMENSIONS.length);
assert.ok(m.scored >= 20, 'most dimensions measured/evidence, declared targets named not claimed');
for (const r of m.rows) {
  if (r.status === 'declared-target') assert.strictEqual(r.value, null, 'no invented number: ' + r.id);
  else assert.strictEqual(typeof r.value, 'number', 'measured value: ' + r.id);
}
const byId = id => m.rows.find(r => r.id === id);
assert.ok(byId('intent-to-production').pass, 'intent->production under 1s gate');
assert.ok(byId('model-independence').pass, 'lowest-model spec tiny');
assert.ok(byId('determinism').value === 1, 'deterministic replay');
assert.ok(byId('adversarial-rejection').value >= 3, 'boxy+baked+tamper rejected');
assert.ok(byId('claim-receipts').value === 1, 'every claim has hashed evidence');
assert.ok(byId('gpu-independence').value === 0, 'no GPU');
const a = s.expertAudit();
assert.ok(a.verdict.startsWith('PASS'), 'expert audit passes: ' + a.verdict);
assert.ok(s.MOAT.length >= 8, 'moat loops named');
console.log('scale.test.js PASS gates=' + m.gatesPassed +
  ' meanOrdersPastGate=' + m.meanOrdersPastGate + ' audit=' + a.verdict);
