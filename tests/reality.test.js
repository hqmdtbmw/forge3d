'use strict';
/* Reality benchmark harness tests. Run: node tests/reality.test.js
 * Plain-assert style, matching tests/smoke.js. No test framework. */
const assert = require('assert');
const path = require('path');
const R = require('../src/reality.js');
const root = path.join(__dirname, '..');

let checks = 0;
function ok(cond, msg) { assert.ok(cond, msg); checks++; }
function throws(fn, pattern, msg) {
  assert.throws(fn, pattern, msg); checks++;
}

/* ---- registry: exactly the 8 reality tests, fully specified ---- */
const EXPECTED_IDS = ['rain-drain-street', 'mechanism-macro', 'human-portrait-action',
  'water-pouring', 'fire', 'cloth-drape', 'city-street', 'interior-light'];
assert.deepStrictEqual(R.TESTS.map(t => t.id), EXPECTED_IDS, 'the 8 reality tests, in order');
checks++;
ok(new Set(R.TESTS.map(t => t.id)).size === 8, 'test ids unique');
assert.deepStrictEqual(R.CATEGORY_IDS, ['geometry', 'material', 'light', 'physics', 'camera'],
  'five rubric categories');
checks++;
for (const t of R.TESTS) {
  ok(t.title && t.reference.frame.length > 40, t.id + ' describes its real reference frame');
  ok(t.reference.truthCues.length >= 4, t.id + ' lists reference truth cues');
  for (const c of R.CATEGORY_IDS) {
    ok(Array.isArray(t.cues[c]) && t.cues[c].length >= 2, t.id + ' has ' + c + ' rubric cues');
    const v = t.v01.categoryScores[c];
    ok(v >= 0 && v <= 2, t.id + ' v0.1 ' + c + ' within 0-2');
  }
  const sum = R.CATEGORY_IDS.reduce((s, c) => s + t.v01.categoryScores[c], 0);
  ok(Math.abs(sum - t.v01.total) < 1e-9, t.id + ' v0.1 total is the category sum');
  ok(t.v01.justification.length > 60, t.id + ' v0.1 score is justified from the proof');
  ok(t.v02Target.total > t.v01.total, t.id + ' v0.2 target beats v0.1 baseline');
  ok(t.recipeBudgetBytes > 0 && t.renderBudgetSec > 0, t.id + ' has cost budgets');
  ok(t.motion.durationSec > 0 && t.motion.beats.length >= 2, t.id + ' is a motion test, not just a still');
}

/* ---- baseline honesty: Daniel called v0.1 "2%" ---- */
const byId = Object.fromEntries(R.BASELINE_V01.map(r => [r.testId, r.total]));
ok(byId['rain-drain-street'] === 2, 'rain-drain baseline is 2/10 reality (Daniel: 2%)');
ok(Math.max(...Object.values(byId)) <= 2, 'no v0.1 test scores above 2/10 reality');
ok(byId['interior-light'] === 0, 'unattempted interior scores 0, not an extrapolation');
const mean = xs => xs.reduce((s, x) => s + x, 0) / xs.length;
ok(Math.abs(mean(R.BASELINE_V01.map(r => r.total)) - 1.375) < 1e-9, 'v0.1 mean reality 1.38/10');
ok(Math.abs(mean(R.TARGET_V02.map(r => r.total)) - 4.875) < 1e-9, 'v0.2 target mean reality 4.88/10');

/* ---- scoreRender: happy path (the real v0.1 rain-drain numbers) ---- */
const rainCost = {
  recipeBytes: R.measureRecipe(path.join(root, 'scenes/rain-drain.json')).bytes,
  buildSeconds: 1.9, renderSeconds: 11, machineClass: 'shared-vm-cpu',
};
ok(rainCost.recipeBytes === 5589, 'measureRecipe reads the real rain-drain recipe size');
const rain = R.scoreRender({
  testId: 'rain-drain-street',
  categoryScores: { geometry: 0.5, material: 0, light: 0.5, physics: 0.5, camera: 0.5 },
  defects: {
    geometry: ['buildings hover above pavement'],
    material: ['no wet darkening; puddles are blue discs'],
    light: ['no lamp reflection in puddles'],
    physics: ['gutter flow is a bubble pile'],
    camera: ['uniform rain dashes at all depths'],
  },
  cost: rainCost, scorer: 'test', seed: 7,
});
ok(rain.total === 2, 'total is the category sum');
ok(rain.defectCount === 5, 'defects counted');
ok(rain.cost.normalisedRenderSeconds === 5.5, 'shared-vm-cpu normalises 11s to 5.5 reference seconds');
ok(rain.costScore > 7 && rain.costScore < 9, 'cheap recipe+render scores high on cost: ' + rain.costScore);
ok(Math.abs(rain.costEfficiency - Math.round(rain.total * rain.costScore / 10 * 100) / 100) < 1e-9,
  'efficiency = reality x cost / 10');
ok(rain.overRecipeBudget === false && rain.overRenderBudget === false, 'within budgets');
ok(rain.variant === 'public' && rain.seed === 7 && rain.scorer === 'test', 'provenance recorded');
JSON.parse(JSON.stringify(rain)); checks++; // result must be serialisable into a version table

/* perfect score needs no defects; expensive render costs more */
const perfect = R.scoreRender({
  testId: 'mechanism-macro',
  categoryScores: { geometry: 2, material: 2, light: 2, physics: 2, camera: 2 },
  defects: {},
  cost: { recipeBytes: 2048, buildSeconds: 0.5, renderSeconds: 30, machineClass: 'laptop-cpu', width: 1080, height: 1920 },
});
ok(perfect.total === 10, 'indistinguishable = 10/10');
const pricey = R.scoreRender({
  testId: 'mechanism-macro',
  categoryScores: { geometry: 2, material: 2, light: 2, physics: 2, camera: 2 },
  cost: { recipeBytes: 5 * 1024 * 1024, buildSeconds: 120, renderSeconds: 3600, machineClass: 'cloud-gpu' },
});
ok(pricey.costScore < perfect.costScore - 3, 'a 5 MB recipe + hour on a cloud GPU is not cheap');
ok(pricey.overRecipeBudget === true && pricey.overRenderBudget === true, 'budget overruns flagged, not hidden');

/* ---- scoreRender: validation / anti-inflation ---- */
const base = () => ({
  testId: 'fire',
  categoryScores: { geometry: 1, material: 1, light: 1, physics: 1, camera: 1 },
  defects: { geometry: ['x'], material: ['x'], light: ['x'], physics: ['x'], camera: ['x'] },
  cost: { recipeBytes: 1000, buildSeconds: 1, renderSeconds: 10, machineClass: 'laptop-cpu' },
});
throws(() => R.scoreRender({ ...base(), testId: 'stylised-scene' }), /unknown testId/, 'unknown test rejected');
throws(() => { const b = base(); delete b.categoryScores.light; R.scoreRender(b); },
  /categoryScores\.light/, 'missing category rejected');
throws(() => { const b = base(); b.categoryScores.light = 2.5; R.scoreRender(b); },
  /outside 0-2/, 'score above 2 rejected');
throws(() => { const b = base(); b.categoryScores.light = 1.1; R.scoreRender(b); },
  /quarter step/, 'non-quarter step rejected');
throws(() => { const b = base(); b.categoryScores.vibes = 2; R.scoreRender(b); },
  /unknown category/, 'invented category rejected');
throws(() => { const b = base(); b.defects.light = []; R.scoreRender(b); },
  /no defects listed/, 'sub-2 score without named defects rejected (anti-inflation)');
throws(() => { const b = base(); b.categoryScores.light = 2; R.scoreRender(b); },
  /defects are listed/, '2/2 with defects listed rejected');
throws(() => { const b = base(); b.cost.machineClass = 'supercomputer'; R.scoreRender(b); },
  /unknown machineClass/, 'unknown machine class rejected');
throws(() => { const b = base(); b.cost.width = 1280; b.cost.height = 720; R.scoreRender(b); },
  /1920x1080 or 1080x1920/, '720p render rejected — reality is judged at 1080');
throws(() => { const b = base(); b.cost.recipeBytes = 0; R.scoreRender(b); },
  /recipeBytes/, 'zero recipe rejected');
throws(() => { const b = base(); b.variant = 'cherry-picked'; R.scoreRender(b); },
  /variant/, 'only public/hidden variants exist');

/* ---- compareVersions ---- */
const cmp = R.compareVersions({ 'v0.1': R.BASELINE_V01, 'v0.2 target': R.TARGET_V02 });
ok(cmp.overall.pairedCount === 8, 'all 8 tests paired');
ok(cmp.overall.meanBefore === 1.38 && cmp.overall.meanAfter === 4.88, 'means diffed');
ok(cmp.overall.meanDelta === 3.5, 'mean delta +3.5');
ok(cmp.overall.gate.pass === true, 'target table passes the gate');
ok(cmp.overall.rows.find(r => r.testId === 'interior-light').delta === 5.5, 'per-test delta');

const regressed = R.TARGET_V02.map(r => r.testId === 'fire' ? { ...r, total: 0.5 } : r);
const cmpBad = R.compareVersions(R.BASELINE_V01, regressed);
ok(cmpBad.overall.gate.pass === false, 'a >0.25 regression fails the gate even if the mean rises');
ok(cmpBad.overall.regressions.includes('fire'), 'regression named');

const churn = R.BASELINE_V01.map(r => ({ ...r }));
ok(R.compareVersions(R.BASELINE_V01, churn).overall.gate.pass === false,
  'identical scores = churn, gate fails (change must move reality or cut cost)');
const cheaper = R.BASELINE_V01.map(r => ({ ...r, costScore: 9 }));
const pricier = R.BASELINE_V01.map(r => ({ ...r, costScore: 7 }));
ok(R.compareVersions(pricier, cheaper).overall.gate.pass === true,
  'same reality at lower cost passes the gate');

const partial = R.compareVersions({ a: [rain], b: [{ testId: 'rain-drain-street', total: 5 }] });
ok(partial.overall.pairedCount === 1 && partial.overall.missing.length === 7,
  'unscored tests reported missing, never silently dropped');
throws(() => R.compareVersions({ a: [rain, rain], b: [rain] }), /duplicate/,
  'two renders for one test rejected — no cherry-picking');
throws(() => R.compareVersions({ only: [rain] }), /at least two/, 'one version is not a comparison');
const three = R.compareVersions({ 'v0.1': R.BASELINE_V01, 'v0.2': R.TARGET_V02, 'v0.3': R.TARGET_V02 });
ok(three.pairs.length === 2 && three.overall.beforeLabel === 'v0.1' && three.overall.afterLabel === 'v0.3',
  'multi-version table diffs consecutive pairs and first-vs-last');

/* ---- formatReport ---- */
const report = R.formatReport([rain, perfect], { title: 'v0.2 reality run' });
ok(report.includes('## v0.2 reality run'), 'report title');
ok(report.includes('| Rain-drain street | 0.5 | 0 | 0.5 | 0.5 | 0.5 | **2** |'), 'rain row with category scores');
ok(report.includes('| Mechanism macro | 2 | 2 | 2 | 2 | 2 | **10** |'), 'perfect row');
ok(report.includes('not scored'), 'unscored tests shown, not omitted');
ok(report.includes('**Mean (2/8 scored)**'), 'mean row counts scored tests');
ok(report.includes('indistinguishable from a real photo/video frame'), 'report states what 10 means');
throws(() => R.formatReport([rain, rain]), /duplicate/, 'report rejects duplicate tests');

/* ---- measureRecipe ---- */
const m = R.measureRecipe(path.join(root, 'scenes/city.json'));
ok(m.bytes === 1359 && m.kib === 1.33, 'city recipe measured: ' + JSON.stringify(m));
throws(() => R.measureRecipe(path.join(root, 'scenes/nope.json')), /cannot stat/, 'missing recipe errors clearly');
throws(() => R.measureRecipe(path.join(root, 'scenes')), /not a file/, 'directory rejected');

console.log('reality benchmark: ' + checks + ' checks passed');
console.log('v0.1 mean reality ' + mean(R.BASELINE_V01.map(r => r.total)).toFixed(2) +
  '/10 -> v0.2 target ' + mean(R.TARGET_V02.map(r => r.total)).toFixed(2) + '/10');
console.log('ALL REALITY TESTS PASS');
