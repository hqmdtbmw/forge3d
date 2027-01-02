#!/usr/bin/env node
/* FORGE CLI — the agent interface. Every command returns compact JSON an
 * agent (even a small model) can read, repair from, and re-run. */
'use strict';
const fs = require('fs'), path = require('path');
const FORGE = require('./forge.js');
const adapters = require('./adapters.js');
const director = require('./director.js');
const materials = require('./materials.js');
const hyperreal = require('./hyperreal.js');
const oneshot = require('./oneshot.js');
const perfection = require('./perfection.js');
const frontier = require('./frontier-benchmark.js');
const semanticParts = require('./semantic-parts.js');
const antiboxy = require('./antiboxy.js');
const scale = require('./scale.js');
const alive = require('./alive.js');
const zoom = require('./zoom.js');
const kernel = require('./reality-kernel.js');
const kernelBeauty = require('./kernel-beauty.js');

function loadScene(file) { return JSON.parse(fs.readFileSync(file, 'utf8')); }
function arg(name, dflt) { const i = process.argv.indexOf('--' + name);
  return i >= 0 ? process.argv[i + 1] : dflt; }
function main() {
  const cmd = process.argv[2], file = process.argv[3];
  const t0 = Date.now();
  if (cmd === 'spec') { console.log(FORGE.SPEC); return; }
  if (cmd === 'materials') { console.log(JSON.stringify({ materials: materials.names(),
    validation: materials.validate() }, null, 1)); return; }
  if (cmd === 'hyperreal') { // forge hyperreal <spec.json> [--out render.png] [--pipe scene.pipe]
    const spec = loadScene(file);
    const pipeFile = arg('pipe', 'scene.pipe');
    fs.writeFileSync(pipeFile, hyperreal.compile(spec));
    const r = hyperreal.renderPipe(pipeFile, arg('out', 'hyperreal.png'),
      { spp: arg('spp', '') ? +arg('spp') : undefined });
    console.log(JSON.stringify({ pipe: pipeFile, recipeBytes: fs.statSync(file).size,
      pipeBytes: fs.statSync(pipeFile).size, renderSeconds: r.seconds, out: r.out, log: r.log }, null, 1));
    return; }
  if (cmd === 'perfect') { // forge perfect <spec.json> [--pipe scene.pipe] : naive intent in, engine arranges/lights/cameras/materials itself
    const spec = loadScene(file);
    const r = perfection.direct(spec);
    const pipeFile = arg('pipe', '');
    if (pipeFile) fs.writeFileSync(pipeFile, perfection.compileAfter(r.spec));
    console.log(JSON.stringify({ defectsBefore: r.report.before.counts, defectsAfter: r.report.after.counts,
      scoreBefore: r.report.before.scores.overall, scoreAfter: r.report.after.scores.overall,
      rounds: r.report.rounds, gate: r.report.gate, pipe: pipeFile || undefined }, null, 1));
    return; }
  if (cmd === 'oneshot') { // forge oneshot <reference.json> [--say "red hat, jump"] [--export glb --out c.glb]
    const ref = loadScene(file);
    const r = oneshot.expandSpec({ ref: 'upload:cli', want: arg('want', 'alive'),
      say: arg('say', '') }, ref);
    const out = { identity: r.identity, timeToAliveMs: r.timeToAliveMs,
      specBytes: r.specBytes, checks: r.checks,
      identityScore: oneshot.identityScore(r.session.char, r.session.analysis),
      colors: r.session.char.colors, action: r.session.action };
    const fmt = arg('export', '');
    if (fmt) { const ex = oneshot.exportCharacter(r.session.char, fmt);
      const outFile = arg('out', 'character.' + fmt);
      fs.writeFileSync(outFile, Buffer.isBuffer(ex.data) || ex.data instanceof Uint8Array
        ? Buffer.from(ex.data) : ex.data);
      out.exported = { file: outFile, format: fmt, bytes: fs.statSync(outFile).size }; }
    console.log(JSON.stringify(out, null, 1)); return; }
  if (cmd === 'frontier') { // forge frontier [--repeats 3] : vs largest AI, seconds gates
    const r = frontier.runBenchmark({ repeats: +arg('repeats', '3') });
    console.log(arg('format', '') === 'md' ? frontier.formatReport(r)
      : JSON.stringify(r, null, 1)); return; }
  if (cmd === 'parts') { // forge parts chair|character : semantic separability proof
    const a = file === 'character' ? semanticParts.characterAssembly()
      : semanticParts.chairAssembly();
    const dis = semanticParts.disassemble(a);
    const out = { assembly: a.id, validate: semanticParts.validate(a),
      disassemblyOrder: dis.order,
      reassemblyExact: semanticParts.reassemble(dis).hash === semanticParts.assemblyHash(a) };
    if (file === 'character') out.outfitSwap = (() => {
      const s = semanticParts.swapOutfit(a, 'redCap');
      return { outfit: s.outfit, bodyUnchanged: s.bodyUnchanged, ms: s.ms }; })();
    console.log(JSON.stringify(out, null, 1)); return; }
  if (cmd === 'game') { // forge game "make me a game" : anti-boxy one-shot production game
    const scene = antiboxy.directGame(file || 'make me a game');
    const out = arg('out', ''); if (out) fs.writeFileSync(out, JSON.stringify(scene, null, 1));
    console.log(JSON.stringify({ title: scene.game.title, audit: scene.audit,
      naiveBoxyScore: antiboxy.audit(antiboxy.naiveBoxyGame()).score,
      bot: antiboxy.botPlaythrough(scene), ms: Date.now() - t0, out: out || undefined }, null, 1));
    return; }
  if (cmd === 'scale') { // forge scale [--format md] : reinvented scale, measured live
    const m = scale.measure();
    console.log(arg('format', '') === 'md' ? scale.formatReport(m)
      : JSON.stringify(m, null, 1)); return; }
  if (cmd === 'audit') { // forge audit : adversarial expert audit, receipts or it fails
    const a = scale.expertAudit();
    console.log(JSON.stringify(a, null, 1));
    process.exit(a.verdict.startsWith('PASS') ? 0 : 2); }
  if (cmd === 'make') { // forge make "anything" : single command, alive by default, bare minimum
    const scene = alive.make(file || 'a living valley');
    const out = arg('out', ''); if (out) fs.writeFileSync(out, JSON.stringify(scene, null, 1));
    console.log(JSON.stringify({ prompt: file || 'a living valley', name: scene.name,
      alive: scene.aliveAudit, deadDefaultScore: alive.audit(alive.deadScene()).score,
      gust: alive.interact(scene, { type: 'gust', strength: 1 }).changedNodes,
      rain: alive.interact(scene, { type: 'rain', strength: 1 }).changedNodes,
      ms: Date.now() - t0, out: out || undefined }, null, 1));
    process.exit(scene.aliveAudit.gate ? 0 : 2); }
  if (cmd === 'alive') { // forge alive <scene.json> [--out f] : enliven anything, gate rejects dead
    const scene = alive.enliven(loadScene(file));
    const out = arg('out', ''); if (out) fs.writeFileSync(out, JSON.stringify(scene, null, 1));
    console.log(JSON.stringify({ name: scene.name, alive: scene.aliveAudit, ms: Date.now() - t0,
      out: out || undefined }, null, 1));
    process.exit(scene.aliveAudit.gate ? 0 : 2); }
  if (cmd === 'zoom') { // forge zoom : whole-reality orbit + infinite zoom + instant live
    const a = zoom.audit(), live = zoom.liveProof();
    console.log(JSON.stringify({ gate: a.gate && live.gate,
      ordersOfMagnitude: a.ordersOfMagnitude, totalMagnification: a.totalMagnification,
      rungs: a.rungs, whole: a.whole,
      live: { createToFirstFrameMs: live.createToFirstFrameMs, orbitMs: live.orbit90.ms,
        topMs: live.top.ms, zoomOutMs: live.zoomOut.ms, editMs: live.editRed.ms,
        animateUnique: live.animate.uniqueHashes, screenshot: live.screenshot },
      ms: Date.now() - t0 }, null, 1));
    process.exit(a.gate && live.gate ? 0 : 2); }
  if (cmd === 'reality') { // forge reality "<any noun>" : universal kernel, no per-thing code
    const a = kernel.audit(file || 'zorblax');
    const out = arg('out', ''); if (out) fs.writeFileSync(out, JSON.stringify(a.scene, null, 1));
    const { scene, entity, ...row } = a;
    console.log(JSON.stringify({ ...row, ms: Date.now() - t0, out: out || undefined }, null, 1));
    process.exit(a.gate ? 0 : 2); }
  if (cmd === 'surprise') { // forge surprise : unseen-noun suite, anti-fragmentation gate
    const suite = kernel.surpriseSuite(['skyscraper', 'submarine', 'bakery interior',
      'elephant', 'wristwatch interior', 'coral reef', 'airport', 'violin',
      'glacier', 'robot hand', 'floating glass library', 'underwater bakery',
      'zorblax', 'ancient clockwork lighthouse', 'tiny desert observatory',
      'singing crystal cave']);
    console.log(JSON.stringify({ gate: suite.gate, passed: suite.passed,
      count: suite.count, topologies: suite.topologies, ms: suite.ms,
      rows: suite.rows.map(r => ({ prompt: r.prompt, gate: r.gate,
        topology: r.features.topology, parts: r.parts, alive: r.alive.score,
        massKg: r.physics.massKg, zoomOrders: r.zoom.ordersOfMagnitude,
        buildMs: r.instant.buildMs, firstFrameMs: r.instant.firstFrameMs })) }, null, 1));
    process.exit(suite.gate ? 0 : 2); }
  if (cmd === 'beauty') { // forge beauty "<any noun>" [--tier instant|draft|final] [--angle deg] [--out f.png]
    const prompt = file || 'zorblax';
    const tier = arg('tier', 'draft');
    const out = arg('out', 'proofs/kernel-beauty/' +
      prompt.replace(/[^a-z0-9]+/gi, '-').toLowerCase() + '-' + tier + '.png');
    const r = kernelBeauty.renderBeauty(prompt, out,
      { tier, angleDeg: parseFloat(arg('angle', '28')) });
    console.log(JSON.stringify(r, null, 1));
    process.exit(r.bytes > 8000 ? 0 : 2); }
  if (cmd === 'adapters') { console.log(JSON.stringify(adapters.detect(), null, 1)); return; }
  if (cmd === 'direct') { // forge direct "<idea>" [--duration 5]
    console.log(JSON.stringify(director.shotList(file || 'untitled', parseFloat(arg('duration', '5'))), null, 1)); return; }
  if (cmd === 'moods') { console.log(JSON.stringify(Object.keys(director.MOODS))); return; }
  if (!cmd || !file) {
    console.log('FORGE v' + FORGE.VERSION + '\nusage: forge spec | adapters | check|build|render|export|frames|critique|mood <scene.json> [--out f] [--width 1920 --height 1080] [--time s] [--format obj|glb] [--fps 30 --duration 4 --dir frames/]');
    process.exit(cmd ? 1 : 0);
  }
  const scene = loadScene(file);
  if (cmd === 'critique') { console.log(JSON.stringify(director.critique(scene, parseFloat(arg('time', '0'))), null, 1)); return; }
  if (cmd === 'mood') { const out = arg('out', 'scene-mood.json');
    fs.writeFileSync(out, JSON.stringify(director.applyMood(scene, arg('name', 'studioHero')), null, 1));
    console.log(JSON.stringify({ out, mood: arg('name', 'studioHero') })); return; }
  const recipeBytes = fs.statSync(file).size;
  if (cmd === 'check') {
    const r = FORGE.checkScene(scene);
    console.log(JSON.stringify(Object.assign({ scene: scene.name, recipeBytes, ms: Date.now() - t0 }, r), null, 1));
    process.exit(r.ok ? 0 : 2);
  }
  if (cmd === 'build') {
    const ev = FORGE.evaluateScene(scene, parseFloat(arg('time', '0')));
    const chk = FORGE.checkScene(scene, ev);
    console.log(JSON.stringify({ scene: scene.name, recipeBytes, ms: Date.now() - t0,
      instances: ev.instances, triangles: Math.round(ev.triangles), vertices: Math.round(ev.vertices),
      meshes: ev.meshes.length, score: chk.score, warnings: chk.warnings, errors: chk.errors }, null, 1));
    return;
  }
  if (cmd === 'render') {
    const out = arg('out', 'render.png');
    const img = FORGE.renderScene(scene, { width: +arg('width', '1280'), height: +arg('height', '720'),
      time: parseFloat(arg('time', '0')), supersample: +arg('ss', '1') });
    if (arg('evidence', '') === 'depth') { // A4 evidence: depth mask for defect attribution
      const dimg = { width: img.width, height: img.height, data: new Uint8ClampedArray(img.width * img.height * 4) };
      let mn = 1e9, mx = 0;
      for (const v of img.depth) if (v < 1e8) { mn = Math.min(mn, v); mx = Math.max(mx, v); }
      for (let y = 0; y < img.height; y++) for (let x = 0; x < img.width; x++) {
        const d = img.depth[(y * img.supersample) * img.depthW + x * img.supersample];
        const g = d > 1e8 ? 0 : Math.round(255 * (1 - (d - mn) / Math.max(1e-6, mx - mn)));
        const oi = (y * img.width + x) * 4;
        dimg.data[oi] = dimg.data[oi+1] = dimg.data[oi+2] = g; dimg.data[oi+3] = 255; }
      fs.writeFileSync(out, FORGE.encodePNG(dimg));
    } else fs.writeFileSync(out, FORGE.encodePNG(img));
    console.log(JSON.stringify({ out, width: img.width, height: img.height, recipeBytes,
      triangles: Math.round(img.evaluated.triangles), instances: img.evaluated.instances, ms: Date.now() - t0 }));
    return;
  }
  if (cmd === 'export') {
    const fmt = arg('format', 'glb'), out = arg('out', 'scene.' + fmt);
    const ev = FORGE.evaluateScene(scene, parseFloat(arg('time', '0')));
    if (fmt === 'obj') fs.writeFileSync(out, FORGE.exportOBJ(ev));
    else fs.writeFileSync(out, Buffer.from(FORGE.exportGLB(ev)));
    console.log(JSON.stringify({ out, format: fmt, bytes: fs.statSync(out).size, recipeBytes,
      triangles: Math.round(ev.triangles), ms: Date.now() - t0 }));
    return;
  }
  if (cmd === 'frames') { // frame sequence for ffmpeg: native 1080 default
    const dir = arg('dir', 'frames'); fs.mkdirSync(dir, { recursive: true });
    const fps = +arg('fps', String((scene.animation || {}).fps || 30));
    const dur = +arg('duration', String((scene.animation || {}).duration || 4));
    const W = +arg('width', '1920'), H = +arg('height', '1080');
    const n = Math.round(fps * dur);
    for (let i = 0; i < n; i++) {
      const img = FORGE.renderScene(scene, { width: W, height: H, time: i / fps });
      fs.writeFileSync(path.join(dir, 'f' + String(i).padStart(4, '0') + '.png'), FORGE.encodePNG(img));
      if (i % 10 === 0) process.stderr.write('\rframe ' + i + '/' + n);
    }
    process.stderr.write('\r');
    console.log(JSON.stringify({ dir, frames: n, fps, duration: dur, width: W, height: H, ms: Date.now() - t0 }));
    return;
  }
  console.error('unknown command ' + cmd); process.exit(1);
}
main();
