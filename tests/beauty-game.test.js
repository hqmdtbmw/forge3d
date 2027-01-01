'use strict';
const assert = require('assert');
const a = require('../src/antiboxy.js');
const b = require('../src/beauty-game.js');
const s = a.directGame('make me a game');
assert.strictEqual(s.audit.score, 100); assert.strictEqual(s.audit.boxes, 0);
assert.strictEqual(a.botPlaythrough(s).state, 'won');
const pipe = b.beautyPipe(s, { width: 1920, height: 1080, spp: 8 });
for (const needle of ['tree(kind=', 'leaves=', 'world(physical=', 'camera(', 'render(size=(1920, 1080)', 'ring7 = torus'])
  assert.ok(pipe.includes(needle), 'beauty pipe has ' + needle);
assert.ok(!pipe.includes('mat("water"'), 'no transmission water (rainbow denoise defect)');
for (const t of ['preview','draft','final']) { const tp=b.beautyPipe(s,{tier:t}); assert.ok(tp.includes('tree(kind='),t); }
assert.ok(b.beautyPipe(s,{tier:'preview'}).includes('fast=true'),'preview is fast tier, same scene');
assert.ok(!b.beautyPipe(s,{tier:'final'}).includes('fast=true'),'final traces');
console.log('beauty-game.test.js PASS audit=100 bot=won pipeBytes=' + pipe.length);
