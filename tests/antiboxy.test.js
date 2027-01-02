'use strict';
const assert = require('assert');
const a = require('../src/antiboxy.js');
const naive = a.audit(a.naiveBoxyGame());
assert.strictEqual(naive.gate, false); assert.ok(naive.score < 20, 'naive boxy rejected hard');
assert.ok(naive.defects.some(d => d.code === 'BOXY' && d.severity === 'critical'));
const t0 = Date.now(); const s = a.directGame('make me a game'); const ms = Date.now() - t0;
assert.ok(ms < 1000, 'one-shot build under 1s: ' + ms + 'ms');
assert.strictEqual(s.audit.boxes, 0, 'zero boxes');
assert.strictEqual(s.audit.gate, true); assert.ok(s.audit.score >= 85);
assert.ok(s.game.ui.hud && s.game.audio.sfx.length >= 4 && s.game.polish.post);
const bot = a.botPlaythrough(s);
assert.strictEqual(bot.state, 'won'); assert.strictEqual(bot.collected, 8);
const s2 = a.directGame('make me a racing game');
assert.notStrictEqual(JSON.stringify(s.nodes), JSON.stringify(s2.nodes), 'prompt seeds world');
console.log('antiboxy.test.js PASS naive=' + naive.score + ' directed=' + s.audit.score +
  ' buildMs=' + ms + ' botWon=' + bot.seconds + 's');
