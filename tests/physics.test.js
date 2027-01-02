'use strict';
/* FORGE v0.2 physics proofs — every claim carries a number.
 * Run: node tests/physics.test.js */
const assert = require('assert');
const P = require('../src/physics.js');
const DT = 1 / 60;
const run = (world, seconds) => { for (let t = 0; t < seconds; t += DT) world.step(DT); };
const mm = m => (m * 1000).toFixed(3) + 'mm';

/* 1 — dropped sphere + box settle without sinking, exact rest height, sleep */
{
  const w = P.createWorld({ groundY: 0 });
  const sphere = w.addBody({ id: 'ball', shape: 'sphere', r: 0.3, pos: [-1, 2.2, 0], restitution: 0.35, friction: 0.5 });
  const box = w.addBody({ id: 'crate', shape: 'box', size: [0.6, 0.6, 0.6], pos: [1, 2.0, 0], restitution: 0.1, friction: 0.7 });
  run(w, 4);
  const spherePen = Math.max(0, 0 - (sphere.pos[1] - sphere.r));
  const boxPen = Math.max(0, 0 - (box.pos[1] - 0.3));
  console.log('1 drop-settle: sphere y=' + sphere.pos[1].toFixed(4) + ' (rest 0.3000) pen=' + mm(spherePen) +
    ' sleeping=' + sphere.sleeping + ' | box y=' + box.pos[1].toFixed(4) + ' (rest 0.3000) pen=' + mm(boxPen) +
    ' sleeping=' + box.sleeping);
  assert.ok(spherePen < 0.001, 'sphere penetration < 1mm, got ' + mm(spherePen));
  assert.ok(boxPen < 0.001, 'box penetration < 1mm, got ' + mm(boxPen));
  assert.ok(Math.abs(sphere.pos[1] - 0.3) < 0.002, 'sphere rest height');
  assert.ok(Math.abs(box.pos[1] - 0.3) < 0.002, 'box rest height');
  assert.ok(sphere.sleeping && box.sleeping, 'both bodies sleep at rest');
  const report = w.analyze();
  console.log('  analyze score=' + report.score + ' maxPenetration=' + mm(report.maxPenetration) +
    ' grounded=' + report.grounded.join(','));
  assert.strictEqual(report.score, 100);
}

/* 2 — stacked crates stay stable (no sink, no creep, no topple) */
{
  const w = P.createWorld({ groundY: 0 });
  const crates = [0, 1, 2].map(i => w.addBody({ id: 'crate' + i, shape: 'box',
    size: [0.5, 0.5, 0.5], pos: [i * 0.03 - 0.03, 0.25 + i * 0.52, (i % 2) * 0.02],
    mass: 2, restitution: 0, friction: 0.85 }));
  run(w, 2);
  const mid = crates.map(c => c.pos.slice());
  run(w, 1.5);
  const drift = Math.max(...crates.map((c, i) =>
    Math.hypot(c.pos[0] - mid[i][0], c.pos[1] - mid[i][1], c.pos[2] - mid[i][2])));
  const heights = crates.map(c => c.pos[1]);
  const report = w.analyze();
  console.log('2 crate-stack: heights=' + heights.map(h => h.toFixed(4)).join('/') +
    ' (expect ~0.25/0.75/1.25) drift(1.5s)=' + mm(drift) +
    ' maxPenetration=' + mm(report.maxPenetration) + ' score=' + report.score +
    ' sleeping=' + crates.map(c => c.sleeping).join(','));
  assert.ok(Math.abs(heights[0] - 0.25) < 0.003 && Math.abs(heights[1] - 0.75) < 0.004 &&
    Math.abs(heights[2] - 1.25) < 0.005, 'stack rest heights');
  assert.ok(drift < 0.001, 'stack drift < 1mm, got ' + mm(drift));
  assert.ok(report.maxPenetration < 0.001, 'stack penetration < 1mm');
  assert.strictEqual(report.score, 100);
}

/* 3 — character capsule feet grounded on uneven ground */
{
  const groundFn = (x, z) => 0.35 + 0.22 * Math.sin(x * 1.4) + 0.13 * Math.cos(z * 1.9) + 0.08 * x;
  const w = P.createWorld({ groundHeightFn: groundFn });
  const hero = w.addBody({ id: 'hero', shape: 'capsule', r: 0.32, halfHeight: 0.55,
    pos: [0.8, groundFn(0.8, 0.3) + 1.6, 0.3], mass: 70, restitution: 0, friction: 0.95 });
  run(w, 3);
  const gh = groundFn(hero.pos[0], hero.pos[2]);
  const gap = (hero.pos[1] - hero.halfExtents[1]) - gh;
  const driftXZ = Math.hypot(hero.pos[0] - 0.8, hero.pos[2] - 0.3);
  console.log('3 capsule-uneven: groundH=' + gh.toFixed(4) + ' feetGap=' + mm(gap) +
    ' grounded=' + hero.grounded + ' driftXZ=' + driftXZ.toFixed(3) + 'm sleeping=' + hero.sleeping);
  assert.ok(Math.abs(gap) < 0.005, 'feet gap < 5mm on uneven ground, got ' + mm(gap));
  assert.ok(hero.grounded, 'capsule reports grounded');
  assert.ok(driftXZ < 0.35, 'capsule does not slide away, drift ' + driftXZ.toFixed(3));
  // groundBody snaps exactly, no simulation needed
  const snapped = P.createBody({ id: 'npc', shape: 'capsule', r: 0.3, halfHeight: 0.5, pos: [-1.4, 5, -0.6] });
  const res = P.groundBody(snapped, groundFn);
  console.log('  groundBody: groundH=' + res.groundHeight.toFixed(4) + ' gap=' + mm(res.gap));
  assert.ok(Math.abs(res.gap) < 1e-9, 'groundBody gap is zero');
}

/* 4 — water flows downhill, >80% reaches the drain sink */
{
  const slope = (x) => 0.9 - 0.28 * x;               // gutter falling toward +X
  const make = () => P.createFluid({ count: 240, origin: [-1.9, 0, 0], spacing: 0.11,
    nx: 12, nz: 8, seed: 7, groundHeightFn: slope,
    drain: { pos: [3.2, slope(3.2), 0], radius: 0.5 },
    bounds: { minX: -2.3, maxX: 3.9, minZ: -0.62, maxZ: 0.62 } });
  const fluid = make();
  const startX = fluid.particles.reduce((s, p) => s + p.pos[0], 0) / fluid.particles.length;
  let stats = P.fluidStats(fluid), t80 = null;
  for (let t = 0; t < 8; t += DT) {
    P.stepFluid(fluid, DT);
    stats = P.fluidStats(fluid);
    if (t80 === null && stats.fraction >= 0.8) t80 = t + DT;
  }
  const live = fluid.particles.filter(p => !p.drained);
  const endX = live.length ? live.reduce((s, p) => s + p.pos[0], 0) / live.length : 3.2;
  console.log('4 fluid-drain: drained=' + stats.drained + '/' + stats.total +
    ' (' + (stats.fraction * 100).toFixed(1) + '%) timeTo80%=' + (t80 ? t80.toFixed(2) + 's' : 'never') +
    ' meanX ' + startX.toFixed(2) + ' -> ' + endX.toFixed(2) + ' (drain x=3.20)');
  assert.ok(stats.fraction > 0.8, '>80% of water reaches drain, got ' + (stats.fraction * 100).toFixed(1) + '%');
  assert.ok(t80 !== null && t80 < 8, 'reaches 80% within 8s');
  // determinism: same seed, same particles, bit for bit
  const again = make();
  for (let t = 0; t < 2; t += DT) P.stepFluid(again, DT);
  const ref = make();
  for (let t = 0; t < 2; t += DT) P.stepFluid(ref, DT);
  assert.deepStrictEqual(again.particles.map(p => p.pos), ref.particles.map(p => p.pos),
    'fluid is deterministic');
  console.log('  determinism: identical particle positions after 2s, seed 7');
}

/* 5 — cloth drapes over a sphere without interpenetration */
{
  const sphere = P.createBody({ id: 'orb', shape: 'sphere', r: 0.5, pos: [0, 0.5, 0], static: true });
  const cloth = P.createCloth({ cols: 13, rows: 13, spacing: 0.12, origin: [0, 1.3, 0] });
  for (let t = 0; t < 3.5; t += DT)
    P.stepCloth(cloth, DT, { colliders: [sphere], ground: 0 });
  const pen = P.clothPenetration(cloth, sphere);
  const centre = cloth.particles[6 * 13 + 6].pos;
  const corner = cloth.particles[0].pos;
  const stretch = P.maxStretch(cloth);
  console.log('5 cloth-drape: maxPenetration=' + mm(pen) + ' centreY=' + centre[1].toFixed(3) +
    ' (sphere top 1.000) cornerY=' + corner[1].toFixed(3) +
    ' drapeDrop=' + (centre[1] - corner[1]).toFixed(3) + 'm maxStretch=' + (stretch * 100).toFixed(2) + '%');
  assert.ok(pen < 0.002, 'cloth penetration < 2mm, got ' + mm(pen));
  assert.ok(Math.abs(centre[1] - 1.005) < 0.05, 'cloth centre rests on sphere top');
  assert.ok(centre[1] - corner[1] > 0.25, 'cloth edges drape down the sphere');
  assert.ok(stretch < 0.08, 'cloth stretch < 8%');
}

/* 6 — hinge pendulum period matches theory */
{
  const L = 1.0, angle = 15 * Math.PI / 180;
  const w = P.createWorld({ groundY: -10 });
  const bob = w.addBody({ id: 'bob', shape: 'sphere', r: 0.08,
    pos: [L * Math.sin(angle), -L * Math.cos(angle), 0], mass: 1, restitution: 0, friction: 0 });
  w.addConstraint({ type: 'hinge', a: bob, anchor: [0, 0, 0], length: L, axis: [0, 0, 1] });
  const crossings = [];
  let prevX = bob.pos[0];
  for (let t = 0; t < 7; t += DT) {
    w.step(DT);
    if (prevX > 0 && bob.pos[0] <= 0 && bob.vel[0] < 0) crossings.push(t + DT);
    prevX = bob.pos[0];
  }
  const periods = crossings.slice(1).map((t, i) => t - crossings[i]);
  const measured = periods.reduce((s, v) => s + v, 0) / periods.length;
  const theory = 2 * Math.PI * Math.sqrt(L / 9.81) * (1 + angle * angle / 16); // amplitude-corrected
  const rodErr = Math.abs(Math.hypot(bob.pos[0], bob.pos[1]) - L);
  console.log('6 pendulum: measuredPeriod=' + measured.toFixed(4) + 's theory=' + theory.toFixed(4) +
    's error=' + (Math.abs(measured - theory) / theory * 100).toFixed(2) + '% rodLengthErr=' + mm(rodErr) +
    ' swings=' + periods.length);
  assert.ok(periods.length >= 2, 'measured at least 2 full periods');
  assert.ok(Math.abs(measured - theory) / theory < 0.03, 'period within 3% of theory');
  assert.ok(rodErr < 0.001, 'hinge keeps rod length < 1mm');
}

/* 7 — analyze finds the sins, autoRepair absolves them */
{
  const bodies = [
    { id: 'sunk', shape: 'box', size: [0.5, 0.5, 0.5], pos: [-1.5, 0.1, 0] },        // 150mm in ground
    { id: 'overlapA', shape: 'box', size: [0.6, 0.6, 0.6], pos: [0, 0.3, 0] },
    { id: 'overlapB', shape: 'box', size: [0.6, 0.6, 0.6], pos: [0.35, 0.3, 0] },    // interpenetrating
    { id: 'floater', shape: 'sphere', r: 0.25, pos: [1.6, 1.4, 0] },                 // floating 1.15m
    { id: 'lamp', shape: 'sphere', r: 0.2, pos: [2.6, 2.2, 0], allowFloating: true }
  ];
  const before = P.analyze(bodies, { groundY: 0 });
  const repaired = P.autoRepair(bodies, { groundY: 0 });
  console.log('7 analyze/repair: before score=' + before.score +
    ' interpenetrations=' + before.interpenetrations.map(p => p.a + '∩' + p.b + ':' + mm(p.depth)).join(' ') +
    ' floating=' + before.floating.map(f => f.id + ':' + f.gap.toFixed(2) + 'm').join(' ') +
    ' | after score=' + repaired.after.score + ' maxPenetration=' + mm(repaired.after.maxPenetration) +
    ' moved=' + repaired.moved.map(m => m.id).join(','));
  assert.ok(before.score < 70, 'broken scene scores low');
  assert.ok(before.interpenetrations.length >= 2, 'finds ground sink + overlap');
  assert.ok(before.floating.some(f => f.id === 'floater'), 'finds the floater');
  assert.ok(!before.floating.some(f => f.id === 'lamp'), 'allowFloating respected');
  assert.strictEqual(repaired.after.score, 100, 'repaired scene scores 100');
  assert.ok(repaired.after.maxPenetration < 0.001, 'repaired penetration < 1mm');
  assert.strictEqual(repaired.after.floating.length, 0, 'nothing floats after repair');
}

/* 8 — sharp edges flagged, bevel params sane */
{
  const report = P.sharpEdgeReport([
    { id: 'rawCrate', size: [0.5, 0.5, 0.5] },
    { id: 'machined', size: [0.5, 0.5, 0.5], bevel: 0.025 },
    { id: 'slab', size: [2.0, 0.08, 1.0] }
  ]);
  const params = P.autoBevelParams({ size: [0.5, 0.5, 0.5] });
  console.log('8 sharp-edges: totalSharp=' + report.totalSharpEdges + ' score=' + report.score +
    ' rawCrate recommendedBevel=' + report.edges[0].recommendedBevel +
    ' machined sharpEdges=' + report.edges[1].sharpEdges +
    ' slab bevel=' + report.edges[2].recommendedBevel + ' (thin dim rules)');
  assert.strictEqual(report.edges[0].sharpEdges, 12);
  assert.strictEqual(report.edges[1].sharpEdges, 0);
  assert.ok(params.bevelRadius >= 0.02 && params.bevelRadius <= 0.03, 'bevel ~5% of 0.5m');
  assert.ok(report.edges[2].recommendedBevel <= 0.01, 'thin slab gets a small bevel');
}

/* 9 — friction stops a sliding box; spring + slider + rope behave */
{
  const w = P.createWorld({ groundY: 0 });
  const sliderBox = w.addBody({ id: 'sled', shape: 'box', size: [0.4, 0.4, 0.4],
    pos: [0, 0.2, 0], vel: [3, 0, 0], friction: 0.6, restitution: 0 });
  run(w, 3);
  // Coulomb: stopping distance v^2/(2*mu_eff*g), mu_eff = sqrt(0.6*0.8)=0.69 -> ~0.66m
  console.log('9 friction: sled stopped at x=' + sliderBox.pos[0].toFixed(3) +
    'm (theory ~0.66m) speed=' + Math.hypot(...sliderBox.vel).toFixed(4) + ' sleeping=' + sliderBox.sleeping);
  assert.ok(sliderBox.pos[0] > 0.4 && sliderBox.pos[0] < 1.0, 'friction stopping distance sane');
  assert.ok(Math.hypot(...sliderBox.vel) < 0.01, 'sled at rest');

  const w2 = P.createWorld({ groundY: -10 });
  const mass = w2.addBody({ id: 'springMass', shape: 'sphere', r: 0.1, pos: [0, -1.6, 0], mass: 1 });
  w2.addConstraint({ type: 'spring', a: mass, anchor: [0, 0, 0], restLength: 1, stiffness: 60, damping: 2.5 });
  run(w2, 4);
  const stretchEq = 9.81 / 60;   // mg/k
  console.log('  spring: equilibrium y=' + mass.pos[1].toFixed(3) +
    ' (theory ' + (-(1 + stretchEq)).toFixed(3) + ')');
  assert.ok(Math.abs(mass.pos[1] + 1 + stretchEq) < 0.08, 'spring equilibrium mg/k');

  const w3 = P.createWorld({ groundY: -10, gravity: [0, 0, 0] });
  const bead = w3.addBody({ id: 'bead', shape: 'sphere', r: 0.1, pos: [0, 0.4, 0.3], vel: [1.2, 0.5, 0.5] });
  w3.addConstraint({ type: 'slider', a: bead, anchor: [0, 0, 0], axis: [1, 0, 0], min: -1, max: 1 });
  run(w3, 2);
  console.log('  slider: bead pos=[' + bead.pos.map(v => v.toFixed(3)).join(',') + '] clamped to rail x∈[-1,1]');
  assert.ok(Math.abs(bead.pos[1]) < 0.001 && Math.abs(bead.pos[2]) < 0.001, 'bead stays on rail');
  assert.ok(bead.pos[0] <= 1.001, 'bead clamped at rail end');

  const rope = P.createRope({ start: [-0.8, 1.6, 0], end: [0.8, 1.6, 0], segments: 20, pinEnd: true, slack: 1.15 });
  for (let t = 0; t < 2.5; t += DT) P.stepRope(rope, DT, { ground: 0 });
  const midY = rope.particles[10].pos[1];
  console.log('  rope: midpoint sag y=' + midY.toFixed(3) + ' (anchors 1.600) maxStretch=' +
    (P.maxStretch(rope) * 100).toFixed(2) + '%');
  assert.ok(midY < 1.45, 'rope sags under gravity');
  assert.ok(P.maxStretch(rope) < 0.05, 'rope length preserved');

  // wind pushes a pinned-top cloth
  const flag = P.createCloth({ cols: 9, rows: 7, spacing: 0.14, origin: [0, 1.8, 0],
    orientation: 'vertical', pin: 'top' });
  for (let t = 0; t < 1.5; t += DT) P.stepCloth(flag, DT, { wind: [0, 0, 4.5], ground: 0 });
  const hemZ = flag.particles[6 * 9 + 4].pos[2];
  console.log('  wind-cloth: hem blown to z=' + hemZ.toFixed(3) + 'm');
  assert.ok(hemZ > 0.15, 'wind displaces cloth hem');
}

console.log('ALL PHYSICS TESTS PASS');
