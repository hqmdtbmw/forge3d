'use strict';
const assert = require('assert');
const a = require('../src/alive.js');
// dead default is rejected hard — bare minimum violated
const dead = a.audit(a.deadScene());
assert.strictEqual(dead.gate, false); assert.strictEqual(dead.score, 0);
assert.ok(dead.defects.some(d => d.code === 'DEAD' && d.severity === 'critical'));
// single command, no skill: alive by default, timed
const t0 = Date.now(); const s = a.make('a living valley'); const ms = Date.now() - t0;
assert.ok(ms < 1000, 'forge make under 1s: ' + ms + 'ms');
assert.strictEqual(s.aliveAudit.gate, true); assert.strictEqual(s.aliveAudit.coverage, 1);
assert.ok(s.aliveAudit.score >= 90);
for (const n of a.walk(s.nodes)) {
  assert.ok(n.life && n.life.alive, n.id + ' alive');
  for (const c of a.UNIVERSAL) assert.ok(n.life[c], n.id + ' has ' + c);
}
const hero = a.walk(s.nodes).find(n => n.id === 'hero');
assert.ok(hero.life.breath.hz > 0 && hero.life.blink.perMin > 0, 'hero breathes+blinks');
const banner = a.walk(s.nodes).find(n => n.id === 'bannerL');
assert.strictEqual(banner.life.wetness.mode, 'wick', 'cloth wicks like the Short');
// enliven any existing scene; idempotent coverage
const e = a.enliven(a.deadScene());
assert.strictEqual(e.aliveAudit.gate, true); assert.strictEqual(e.aliveAudit.coverage, 1);
// life is measurable over time and interaction changes the world
const s1 = a.sample(s, 0.5), s2 = a.sample(s, 2.5);
assert.notStrictEqual(JSON.stringify(s1), JSON.stringify(s2), 'world changes with time');
assert.ok(a.interact(s, { type: 'rain', strength: 1 }).changedNodes >= 10, 'rain wets everything');
assert.ok(a.interact(s, { type: 'gust', strength: 1 }).changedNodes >= 3, 'gust moves living things');
assert.ok(a.interact(s, { type: 'poke', node: 'hero' }).changedNodes >= 1, 'poke answered');
// game prompt also alive by default
const g = a.make('make me a game');
assert.strictEqual(g.aliveAudit.gate, true); assert.strictEqual(g.aliveAudit.coverage, 1);
console.log('alive.test.js PASS dead=0 alive=' + s.aliveAudit.score + ' coverage=1 makeMs=' + ms +
  ' kinds=' + JSON.stringify(s.aliveAudit.kinds));
