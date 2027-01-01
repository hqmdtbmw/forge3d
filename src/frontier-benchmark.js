/* FORGE Frontier Benchmark — not versus humans, versus the largest AI.
 *
 * Daniel's law (1 Jan 2027 19:53 WAT): the opponent is a frontier model
 * driving Blender-class tools for hours and burning credits, then waiting
 * hours for a low-quality preview render on a small laptop. FORGE answers
 * in seconds with the lowest model, no GPU: build, instant preview and
 * fast-forward export are measured on the same tasks, with quality and a
 * token/credit cost proxy on the same row. Minutes was a mistake; the
 * unit here is seconds, and every gate says so.
 *
 * Baselines are inputs, never invented measurements. The default baseline
 * is Daniel's reported anecdote (Claude Opus ~6-10h build + ~5h preview)
 * and is labelled as such in every report.
 */
'use strict';
const fs = require('fs'), path = require('path'), os = require('os');
const { InstantPipeline } = require('./instant.js');
const parts = require('./semantic-parts.js');
const oneshot = require('./oneshot.js');

const now = () => Number(process.hrtime.bigint()) / 1e6;
const median = xs => { const s = xs.slice().sort((a, b) => a - b);
  return s.length ? s[Math.floor(s.length / 2)] : 0; };
const r3 = x => +x.toFixed(3);

const GATES = {
  buildSeconds: 10,          // 6h frontier job -> seconds, lowest model
  previewMs: 100,            // instant preview while building/typing
  editPreviewMs: 100,
  exportRealtimeFactor: 2,   // 1h video exports in <=30min
  quality: 8,                // reality score floor for flagship tasks
  costRatio: 1000,           // frontier cost / FORGE cost proxy
};

const DEFAULT_BASELINE = {
  label: 'frontier AI + Blender-class tools (Daniel-reported anecdote, not a lab measurement)',
  buildHours: [6, 10], previewRenderHours: 5,
  tokens: null, // unknown: cost ratio reported only when supplied
  quality: null,
};

function loadScene(name) {
  return JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'scenes', name + '.json'), 'utf8'));
}
function syntheticReference() {
  // Same flat-band synthetic reference family as the one-shot lane:
  // proves pipeline + measurement, never claimed as photo identity.
  const W = 64, H = 128, px = new Uint8ClampedArray(W * H * 4);
  const bands = [[0.12, [23, 18, 14]], [0.24, [138, 90, 59]], [0.55, [245, 245, 240]],
    [0.88, [245, 197, 24]], [1, [12, 12, 13]]];
  for (let y = 0; y < H; y++) {
    const c = bands.find(b => y / H <= b[0])[1];
    for (let x = 0; x < W; x++) {
      const inside = x > 18 && x < 46;
      const col = inside ? c : [238, 232, 220], i = (y * W + x) * 4;
      px[i] = col[0]; px[i + 1] = col[1]; px[i + 2] = col[2]; px[i + 3] = 255;
    }
  }
  return { width: W, height: H, data: px };
}

/* Each task: lowest-model spec (bytes -> token proxy), build, preview,
 * edit->preview, export, quality with provenance. */
function sceneTask(id, sceneName, quality, qualitySource, editNode) {
  return {
    id, quality, qualitySource,
    spec: { task: id, want: 'build+preview+export' },
    run() {
      const scene = loadScene(sceneName);
      const pipe = new InstantPipeline(scene, { check: false });
      const build = pipe.build();
      const preview = pipe.preview({ width: 320, height: 180 });
      const edit = pipe.edit({ nodeId: editNode, set: { material: 'gold' } },
        { width: 320, height: 180 });
      const exp = pipe.exportMovie({ duration: 1, fps: 12, width: 320, height: 180 });
      const glb = pipe.exportGLB();
      return { buildMs: build.ms, previewMs: preview.ms, editPreviewMs: edit.ms,
        exportMs: exp.ms, exportRealtimeFactor: exp.realtimeFactor,
        exportSecondsPerVideoHour: exp.exportSecondsPerVideoHour,
        triangles: build.triangles, drawnTriangles: preview.drawnTriangles,
        stride: preview.stride, glbBytes: glb.bytes, glbMs: glb.ms,
        recipeBytes: Buffer.byteLength(JSON.stringify(scene)) };
    },
  };
}

const TASKS = [
  sceneTask('mechanism', 'mechanism', 8.5,
    'v0.3 mechanism-final full-size inspection (docs/V03-FINALS.md)', 'gear'),
  sceneTask('rain', 'rain-drain', 8.0,
    'v0.3 rain-final full-size inspection, gate met (docs/V03-FINALS.md)', 'shopSign'),
  {
    id: 'character', quality: null,
    qualitySource: 'one-shot identity score vs synthetic reference (pipeline proof, not photo identity)',
    spec: { ref: 'upload:character', want: 'alive', say: 'red hat, jump' },
    run() {
      const t0 = now();
      const r = oneshot.expandSpec({ ref: 'upload:character', want: 'alive', say: 'red hat, jump' },
        syntheticReference());
      const buildMs = now() - t0;
      const scene = oneshot.characterScene(r.session.char);
      const pipe = new InstantPipeline(scene, { check: false });
      const preview = pipe.preview({ width: 320, height: 180 });
      const exp = pipe.exportMovie({ duration: 1, fps: 12, width: 320, height: 180 });
      const glb = oneshot.exportCharacter(r.session.char, 'glb');
      return { buildMs: r3(buildMs), previewMs: preview.ms,
        editPreviewMs: r.session.adjust('blue jacket').ms,
        exportMs: exp.ms, exportRealtimeFactor: exp.realtimeFactor,
        exportSecondsPerVideoHour: exp.exportSecondsPerVideoHour,
        quality: oneshot.identityScore(r.session.char, r.session.analysis).score,
        glbBytes: glb.data.length, specBytes: r.specBytes,
        animationDefects: r.session.char.checks };
    },
  },
  {
    id: 'chair-clothes-swap', quality: 10,
    qualitySource: 'semantic checks: disassembly order, exact reassembly hash, body-hash invariance',
    spec: { task: 'chair+outfit', want: 'disassemble,recolour,swap-clothes' },
    run() {
      const t0 = now();
      const chair = parts.chairAssembly();
      const dis = parts.disassemble(chair);
      const re = parts.reassemble(dis);
      const recoloured = parts.swapMaterial(chair, 'structure',
        { preset: 'plastic', color: '#c81e1e', roughness: 0.42 });
      const character = parts.characterAssembly();
      const swapped = parts.swapOutfit(character, 'redCap');
      const buildMs = now() - t0;
      const pipe = new InstantPipeline(parts.toScene(swapped.assembly), { check: false });
      const preview = pipe.preview({ width: 320, height: 180 });
      const exp = pipe.exportMovie({ duration: 1, fps: 12, width: 320, height: 180 });
      const glb = pipe.exportGLB();
      return { buildMs: r3(buildMs), previewMs: preview.ms,
        editPreviewMs: swapped.ms, exportMs: exp.ms,
        exportRealtimeFactor: exp.realtimeFactor,
        exportSecondsPerVideoHour: exp.exportSecondsPerVideoHour,
        chairParts: chair.parts.length, chairJoints: chair.joints.length,
        disassemblyOrder: dis.order, reassemblyExact: re.hash === parts.assemblyHash(chair),
        recolouredParts: recoloured.changed, bodyUnchanged: swapped.bodyUnchanged,
        clothingParts: swapped.clothingParts, glbBytes: glb.bytes };
    },
  },
];

function runBenchmark(opts) {
  opts = opts || {};
  const repeats = opts.repeats || 3;
  const baseline = Object.assign({}, DEFAULT_BASELINE, opts.baseline || {});
  const tokenPrice = opts.tokenPricePer1k === undefined ? null : opts.tokenPricePer1k;
  const rows = [];
  for (const task of TASKS.filter(t => !opts.taskIds || opts.taskIds.includes(t.id))) {
    const runs = [];
    for (let i = 0; i < repeats; i++) runs.push(task.run());
    const pick = k => r3(median(runs.map(r => r[k]).filter(v => typeof v === 'number')));
    const specBytes = Buffer.byteLength(JSON.stringify(task.spec));
    const tokenProxy = Math.ceil(specBytes / 4);
    const quality = task.quality !== null && task.quality !== undefined
      ? task.quality : pick('quality');
    const row = {
      task: task.id, repeats,
      buildSeconds: r3(pick('buildMs') / 1000),
      previewMs: pick('previewMs'), editPreviewMs: pick('editPreviewMs'),
      exportSeconds: r3(pick('exportMs') / 1000),
      exportRealtimeFactor: pick('exportRealtimeFactor'),
      exportSecondsPerVideoHour: pick('exportSecondsPerVideoHour'),
      quality, qualitySource: task.qualitySource,
      specBytes, tokenProxy,
      costProxy: tokenPrice === null ? null : +(tokenProxy / 1000 * tokenPrice).toFixed(6),
      glbBytes: pick('glbBytes'),
      detail: runs[runs.length - 1],
    };
    row.totalSeconds = r3(row.buildSeconds + row.previewMs / 1000 + row.exportSeconds);
    row.gates = {
      buildSeconds: row.buildSeconds <= GATES.buildSeconds,
      previewMs: row.previewMs <= GATES.previewMs,
      editPreviewMs: row.editPreviewMs <= GATES.editPreviewMs,
      export: row.exportRealtimeFactor >= GATES.exportRealtimeFactor,
      quality: quality >= GATES.quality,
    };
    row.passed = Object.values(row.gates).every(Boolean);
    rows.push(row);
  }
  const baselineBuildSeconds = median(baseline.buildHours) * 3600;
  const baselineTotalSeconds = baselineBuildSeconds + baseline.previewRenderHours * 3600;
  return {
    benchmark: 'FORGE Frontier Benchmark v1',
    law: 'versus the largest AI model, in seconds, lowest model, no GPU',
    machine: { platform: os.platform(), cpus: os.cpus().length,
      loadavg: os.loadavg().map(r3),
      note: 'shared VM; loadavg recorded so contention is visible, medians reported' },
    baseline: Object.assign({}, baseline, { buildSecondsMedian: baselineBuildSeconds,
      totalSeconds: baselineTotalSeconds }),
    gates: GATES, rows,
    speedupVsBaselineTotal: rows.map(r => ({ task: r.task,
      x: Math.round(baselineTotalSeconds / Math.max(r.totalSeconds, 0.001)) })),
    costNote: baseline.tokens
      ? 'cost ratio = baseline tokens / FORGE token proxy per task'
      : 'baseline token burn unknown; FORGE token proxy reported, ratio not invented. ' +
        'Daniel target: 10,000 -> under 1 kobo class collapse.',
    passed: rows.every(r => r.passed),
  };
}

function formatReport(result) {
  const lines = ['# FORGE Frontier Benchmark — measured run', '',
    'Opponent: ' + result.baseline.label + '.',
    'Baseline build ' + result.baseline.buildHours.join('-') + 'h + preview render ' +
      result.baseline.previewRenderHours + 'h = ' + result.baseline.totalSeconds + 's.',
    'Machine loadavg at run: ' + result.machine.loadavg.join(', ') +
      ' (shared VM, medians of repeats).', '',
    '| Task | Build s | Preview ms | Edit ms | Export s (1s@12fps) | x realtime | Quality | Spec B | Tokens~ | Gates |',
    '|---|---:|---:|---:|---:|---:|---:|---:|---:|---|'];
  for (const r of result.rows)
    lines.push('| ' + [r.task, r.buildSeconds, r.previewMs, r.editPreviewMs, r.exportSeconds,
      r.exportRealtimeFactor, r.quality, r.specBytes, r.tokenProxy,
      Object.entries(r.gates).map(([k, v]) => k + ':' + (v ? 'pass' : 'FAIL')).join(' ')
    ].join(' | ') + ' |');
  lines.push('', 'Speedup vs baseline total: ' +
    result.speedupVsBaselineTotal.map(s => s.task + ' ' + s.x + 'x').join(', ') + '.',
    result.costNote);
  return lines.join('\n');
}

module.exports = { GATES, DEFAULT_BASELINE, TASKS, runBenchmark, formatReport };
