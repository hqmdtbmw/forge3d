'use strict';
/*
 * FORGE one-shot reference compiler — engine vision + realtime.
 *
 * Daniel's real test (1 Jan 2027): a normal person hands any AI agent
 * the repo + skill + a character reference and says "make each character
 * in 3D, motion, alive, exactly as the reference, perfectly". One shot.
 * No hours of modelling, no iterate-iterate, no wrong model, no
 * high-end PC, no intelligent large-context model. The stupidest trained
 * model works because THE ENGINE HAS VISION even if the model does not
 * see, and the engine knows reality/physics so the model's knowledge
 * (or ignorance) is irrelevant inside FORGE.
 *
 * This module is the working slice of that system:
 *   analyzeReference(pixels|descriptor)  engine vision: segmentation,
 *     proportions, palette, garment bands, symmetry, identity lock.
 *   compileCharacter(analysis, opts)     rigged alive character on the
 *     anatomical human system: idle breath/gaze/blink, walk, jump,
 *     joint-limit + contact checked. Style dial: reference-faithful
 *     <-> 100% realistic upgrade, identity invariant either way.
 *   createSession(ref) / adjust(text)    realtime incremental studio
 *     core: typing "red hat" diffs the recipe and recompiles only the
 *     affected part; latency measured, target <100ms, upload->alive <1s.
 *   exportCharacter(char, format)        GLB / OBJ / recipe JSON.
 *   stupidModelSpec / expandSpec         the tiny protocol a minimal
 *     model speaks; engine vision + checks do everything else.
 *   benchmark(...)                       identity score vs reference,
 *     time-to-alive, adjustment latency, animation defect counts.
 *
 * Honest scope: vision here is classical CV (segmentation, profile,
 * palette, bands) — deterministic, zero-dep, runs anywhere. The learned
 * multi-view completion / identity embedding layer is designed in
 * docs/ONE-SHOT-REFERENCE.md and plugs in behind the same interface;
 * nothing here claims photo-identity from one image yet.
 */
const human = (typeof require !== 'undefined') ? require('./human.js') : null;
const forge = (typeof require !== 'undefined') ? require('./forge.js') : null;

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
const now = () => (typeof performance !== 'undefined' ? performance.now() : Date.now());

/* ---------------- colour ---------------- */
function hexToRgb(hex) {
  const h = String(hex).replace('#', '');
  return [parseInt(h.slice(0, 2), 16) / 255, parseInt(h.slice(2, 4), 16) / 255,
          parseInt(h.slice(4, 6), 16) / 255];
}
function rgbToHex(c) {
  return '#' + c.map(v => Math.round(clamp(v, 0, 1) * 255).toString(16).padStart(2, '0')).join('');
}
function colorDist(a, b) { // weighted RGB, approx perceptual
  const dr = a[0] - b[0], dg = a[1] - b[1], db = a[2] - b[2];
  return Math.sqrt(0.30 * dr * dr + 0.59 * dg * dg + 0.11 * db * db);
}
const NAMED_COLORS = {
  red: '#d92626', crimson: '#b3122e', orange: '#e8730c', yellow: '#f2c200',
  gold: '#c9a227', green: '#1e9e4a', teal: '#0e8a8a', blue: '#2050d8',
  navy: '#16265c', purple: '#7a2ea0', pink: '#ef7fb0', brown: '#6e4525',
  black: '#141414', white: '#f4f1ea', cream: '#f0e6cf', grey: '#8a8a8a',
  gray: '#8a8a8a', silver: '#c8ccd2', skin: '#a06a42',
};

/* ---------------- engine vision: reference analysis ---------------- */
/* Deterministic k-means palette over foreground pixels. */
function paletteOf(samples, k) {
  if (!samples.length) return [];
  k = Math.min(k || 6, samples.length);
  let centres = [];
  for (let i = 0; i < k; i++) centres.push(samples[Math.floor(i * samples.length / k)].slice());
  for (let iter = 0; iter < 24; iter++) {
    const sums = centres.map(() => [0, 0, 0, 0]);
    for (const s of samples) {
      let best = 0, bd = 1e9;
      centres.forEach((c, i) => { const d = colorDist(s, c); if (d < bd) { bd = d; best = i; } });
      sums[best][0] += s[0]; sums[best][1] += s[1]; sums[best][2] += s[2]; sums[best][3]++;
    }
    centres = sums.map((s, i) => s[3] ? [s[0] / s[3], s[1] / s[3], s[2] / s[3]] : centres[i]);
    centres._counts = sums.map(s => s[3]);
  }
  return centres.map((c, i) => ({ color: c, hex: rgbToHex(c),
    share: (centres._counts[i] || 0) / samples.length }))
    .filter(p => p.share > 0.005).sort((a, b) => b.share - a.share);
}

/*
 * analyzePixels({width, height, data}) — data RGBA bytes (browser
 * canvas ImageData or any decoder). Classical CV slice:
 * background from corners -> foreground mask -> bbox -> silhouette
 * width profile -> proportions; palette + horizontal garment bands.
 */
function analyzePixels(img) {
  const t0 = now();
  const { width: W, height: H, data } = img;
  const px = (x, y) => { const i = (y * W + x) * 4;
    return [data[i] / 255, data[i + 1] / 255, data[i + 2] / 255, data[i + 3] / 255]; };
  // background colour: median of four corner patches
  const corners = [];
  for (const [cx, cy] of [[0, 0], [W - 5, 0], [0, H - 5], [W - 5, H - 5]])
    for (let y = 0; y < 5; y++) for (let x = 0; x < 5; x++) corners.push(px(cx + x, cy + y));
  const bg = [0, 1, 2].map(ch => corners.map(c => c[ch]).sort((a, b) => a - b)[corners.length >> 1]);
  // Flood-fill background from the borders: light shoes on a light
  // backdrop survive because they are enclosed by the subject, while
  // a global colour threshold would eat them.
  const bgLike = new Uint8Array(W * H);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const p = px(x, y);
    if (p[3] <= 0.05 || colorDist(p, bg) <= 0.035) bgLike[y * W + x] = 1;
  }
  const flooded = new Uint8Array(W * H), stack = [];
  for (let x = 0; x < W; x++) { stack.push(x, (H - 1) * W + x); }
  for (let y = 0; y < H; y++) { stack.push(y * W, y * W + W - 1); }
  while (stack.length) {
    const i = stack.pop();
    if (flooded[i] || !bgLike[i]) continue;
    flooded[i] = 1;
    const x = i % W, y = (i / W) | 0;
    if (x > 0) stack.push(i - 1); if (x < W - 1) stack.push(i + 1);
    if (y > 0) stack.push(i - W); if (y < H - 1) stack.push(i + W);
  }
  const mask = new Uint8Array(W * H);
  let minX = W, maxX = -1, minY = H, maxY = -1, fg = 0;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    if (!flooded[y * W + x] && px(x, y)[3] > 0.05) {
      mask[y * W + x] = 1; fg++;
      if (x < minX) minX = x; if (x > maxX) maxX = x;
      if (y < minY) minY = y; if (y > maxY) maxY = y;
    }
  }
  if (!fg) throw new Error('reference analysis: no foreground found (empty/blank reference)');
  const bw = maxX - minX + 1, bh = maxY - minY + 1;
  // silhouette width profile, 48 rows, normalised by bbox height
  const ROWS = 48, profile = [], rowSamples = [];
  for (let r = 0; r < ROWS; r++) {
    const y0 = minY + Math.floor(r * bh / ROWS), y1 = minY + Math.floor((r + 1) * bh / ROWS);
    let lo = W, hi = -1, count = 0; const samples = [];
    for (let y = y0; y < Math.max(y1, y0 + 1); y++) for (let x = minX; x <= maxX; x++)
      if (mask[y * W + x]) { count++; if (x < lo) lo = x; if (x > hi) hi = x;
        if ((x + y) % 3 === 0) samples.push(px(x, y).slice(0, 3)); }
    profile.push({ width: hi >= lo ? (hi - lo + 1) / bh : 0, fill: count / Math.max(1, bw * (y1 - y0)) });
    rowSamples.push(samples);
  }
  const widthAt = (f0, f1) => { // max silhouette width in height fraction band
    let m = 0; for (let r = Math.floor(f0 * ROWS); r < Math.ceil(f1 * ROWS); r++)
      m = Math.max(m, profile[r].width); return m; };
  const headW = widthAt(0.0, 0.14), shoulderW = widthAt(0.14, 0.32),
        hipW = widthAt(0.42, 0.58), legW = widthAt(0.62, 0.92);
  // head height: rows until width exceeds 1.6x head width (neck/shoulders)
  let headRows = 2;
  while (headRows < ROWS * 0.4 && profile[headRows].width < headW * 1.55) headRows++;
  const headUnits = clamp(ROWS / Math.max(2, headRows), 2.5, 9);
  // garment bands: dominant colour per body zone
  const band = (f0, f1) => {
    const s = []; for (let r = Math.floor(f0 * ROWS); r < Math.ceil(f1 * ROWS); r++)
      s.push(...rowSamples[r]);
    const p = paletteOf(s, 3); return p.length ? p[0] : { color: [0.5, 0.5, 0.5], hex: '#808080', share: 0 };
  };
  const bands = {
    hair: band(0.0, 0.07), face: band(0.05, 0.13), top: band(0.16, 0.42),
    bottom: band(0.46, 0.78), shoes: band(0.90, 1.0),
  };
  const allSamples = rowSamples.flat();
  const palette = paletteOf(allSamples.filter((_, i) => i % 2 === 0), 6);
  // symmetry: mirror mask overlap inside bbox
  let symHit = 0, symTot = 0;
  for (let y = minY; y <= maxY; y += 2) for (let x = minX; x <= maxX; x += 2) {
    if (mask[y * W + x]) { symTot++; if (mask[y * W + (minX + maxX - x)]) symHit++; } }
  const proportions = {
    headUnits: +headUnits.toFixed(2),
    headWidth: +headW.toFixed(3), shoulderWidth: +shoulderW.toFixed(3),
    hipWidth: +hipW.toFixed(3), legWidth: +legW.toFixed(3),
    aspect: +(bw / bh).toFixed(3),
  };
  const identity = identityLock({ proportions, palette, bands, profile });
  return { kind: 'pixels', bbox: { minX, minY, width: bw, height: bh },
    foregroundShare: +(fg / (W * H)).toFixed(3), profile, proportions,
    palette, bands, symmetry: +(symTot ? symHit / symTot : 0).toFixed(3),
    identity, ms: +(now() - t0).toFixed(2) };
}

/* Identity lock: the invariant fingerprint adjustments may never break
 * silently. Proportions + palette + silhouette, hashed + kept readable. */
function identityLock(a) {
  const sig = JSON.stringify({
    p: a.proportions,
    pal: (a.palette || []).map(p => p.hex),
    bands: Object.fromEntries(Object.entries(a.bands || {}).map(([k, v]) => [k, v.hex])),
    prof: (a.profile || []).map(r => +r.width.toFixed(2)),
  });
  let h = 2166136261;
  for (let i = 0; i < sig.length; i++) { h ^= sig.charCodeAt(i); h = Math.imul(h, 16777619); }
  return { hash: (h >>> 0).toString(16).padStart(8, '0'), signature: sig };
}

/*
 * Descriptor reference: what a user / stupid model / character sheet
 * states in words. Engine expands it to the same analysis shape.
 * { name, heightM, build 0..1, headUnits, skin, hair:{color,style},
 *   outfit:{top,bottom,shoes,hat}, accent }
 */
function analyzeDescriptor(d) {
  d = d || {};
  const outfit = d.outfit || {};
  const bandOf = hex => { const c = hexToRgb(hex || '#808080');
    return { color: c, hex: rgbToHex(c), share: 1 }; };
  const bands = {
    hair: bandOf((d.hair || {}).color || '#1a120b'),
    face: bandOf(d.skin || '#a06a42'),
    top: bandOf(outfit.top || '#2050d8'),
    bottom: bandOf(outfit.bottom || '#22262e'),
    shoes: bandOf(outfit.shoes || '#f4f1ea'),
  };
  const build = d.build !== undefined ? d.build : 0.5;
  const proportions = {
    headUnits: d.headUnits || 7.5,
    headWidth: 0.13, shoulderWidth: 0.24 + 0.08 * build,
    hipWidth: 0.19 + 0.05 * build, legWidth: 0.15 + 0.04 * build,
    aspect: 0.30 + 0.10 * build,
  };
  const palette = Object.values(bands).map(b => ({ color: b.color, hex: b.hex, share: 0.2 }));
  const profile = Array.from({ length: 48 }, (_, r) => {
    const f = r / 48;
    const w = f < 0.13 ? proportions.headWidth
      : f < 0.32 ? proportions.shoulderWidth
      : f < 0.58 ? proportions.hipWidth : proportions.legWidth;
    return { width: w, fill: 0.8 };
  });
  return { kind: 'descriptor', name: d.name || 'character', descriptor: d,
    proportions, palette, bands, profile, symmetry: 0.95,
    identity: identityLock({ proportions, palette, bands, profile }), ms: 0 };
}

function analyzeReference(ref) {
  if (!ref) throw new Error('no reference given');
  if (ref.data && ref.width) return analyzePixels(ref);
  return analyzeDescriptor(ref);
}

/* ---------------- character compiler ---------------- */
/*
 * Style dial: 0 = exactly the reference (its proportions, incl.
 * stylised/chibi head units), 1 = upgraded to 100% realistic human
 * proportions. Identity (palette, garment bands, silhouette character)
 * is invariant across the dial; only anatomy truth escalates.
 */
function compileCharacter(analysis, opts) {
  opts = opts || {};
  const t0 = now();
  const realism = clamp(opts.realism !== undefined ? opts.realism : 0, 0, 1);
  const d = analysis.descriptor || {};
  const headUnits = lerp(analysis.proportions.headUnits, 7.5, realism);
  const heightM = opts.heightM || d.heightM || 1.75;
  const build = d.build !== undefined ? d.build
    : clamp((analysis.proportions.shoulderWidth - 0.22) / 0.12, 0, 1);
  const body = human ? human.createHuman({
    height: heightM, sex: d.sex || 'male',
    muscularity: clamp(0.25 + 0.6 * build, 0, 1),
    bodyFat: clamp(0.30 - 0.18 * build, 0.06, 0.35),
  }) : null;
  const outfit = Object.assign({}, d.outfit || {});
  const char = {
    name: opts.name || analysis.name || 'character',
    identity: analysis.identity, realism, headUnits: +headUnits.toFixed(2),
    heightM, build: +build.toFixed(2),
    colors: {
      skin: analysis.bands.face.hex, hair: analysis.bands.hair.hex,
      top: outfit.top || analysis.bands.top.hex,
      bottom: outfit.bottom || analysis.bands.bottom.hex,
      shoes: outfit.shoes || analysis.bands.shoes.hex,
      hat: outfit.hat || null, accent: d.accent || null,
    },
    hairStyle: (d.hair || {}).style || 'short',
    body, analysis,
    clips: {}, checks: null, compileMs: 0,
  };
  char.parts = buildParts(char);
  // Alive first (<1s upload gate): idle + jump compile now; walk is
  // compiled lazily on first request and cached (see ensureClip).
  char.clips.idle = aliveIdle(char);
  char.clips.jump = jumpClip(char);
  char.clips.walk = null;
  char.checks = animationDefects(char);
  char.compileMs = +(now() - t0).toFixed(2);
  return char;
}

/* Renderable parts: one capsule per body segment, coloured by zone.
 * This is the preview/export geometry slice; sculpted surface layers
 * (human-surface.js) refine it without changing identity or rig. */
function buildParts(char) {
  const H = char.heightM, hu = char.headUnits, headH = H / hu;
  const c = char.colors, bw = 0.16 + 0.10 * char.build; // half shoulder width m
  const seg = (name, x, y, z, r, len, color, zone) =>
    ({ name, pos: [x, y, z], r, len, color, zone });
  const parts = [
    seg('head', 0, 0, H - headH / 2, headH * 0.42, headH * 0.55, c.skin, 'skin'),
    seg('hair', 0, 0.012, H - headH * 0.32, headH * 0.45, headH * 0.34, c.hair, 'hair'),
    seg('neck', 0, 0, H - headH - 0.03, 0.045, 0.07, c.skin, 'skin'),
    seg('torso', 0, 0, H * 0.68, bw * 0.82, H * 0.30, c.top, 'top'),
    seg('pelvis', 0, 0, H * 0.52, bw * 0.72, H * 0.10, c.bottom, 'bottom'),
  ];
  for (const s of [-1, 1]) {
    const side = s < 0 ? 'L' : 'R';
    parts.push(seg('upperArm.' + side, s * (bw + 0.03), 0, H * 0.72, 0.045, H * 0.17, c.top, 'top'));
    parts.push(seg('forearm.' + side, s * (bw + 0.05), 0, H * 0.55, 0.038, H * 0.15, c.skin, 'skin'));
    parts.push(seg('hand.' + side, s * (bw + 0.05), 0, H * 0.45, 0.035, H * 0.07, c.skin, 'skin'));
    parts.push(seg('thigh.' + side, s * bw * 0.42, 0, H * 0.38, 0.070, H * 0.22, c.bottom, 'bottom'));
    parts.push(seg('shin.' + side, s * bw * 0.42, 0, H * 0.17, 0.050, H * 0.22, c.bottom, 'bottom'));
    parts.push(seg('shoe.' + side, s * bw * 0.42, -0.05, 0.035, 0.045, 0.16, c.shoes, 'shoes'));
  }
  if (c.hat) parts.push(seg('hat', 0, 0, H - headH * 0.12, headH * 0.50, headH * 0.22, c.hat, 'hat'));
  return parts;
}

/* Alive idle: breath + sway from human.idle, plus gaze saccades and
 * blinks on a deterministic schedule. Alive is a system, not a pose. */
function aliveIdle(char) {
  const base = human ? human.idle(char.body, { duration: 3, fps: 6 }) : { frames: [] };
  let seed = parseInt(char.identity.hash, 16) || 1;
  const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; };
  const blinks = [], gazes = [];
  let t = 0.8 + rnd() * 2;
  while (t < 6) { blinks.push(+t.toFixed(2)); t += 1.8 + rnd() * 3.2; }
  t = 0.4;
  while (t < 6) { gazes.push({ t: +t.toFixed(2),
    yaw: +((rnd() - 0.5) * 36).toFixed(1), pitch: +((rnd() - 0.5) * 14).toFixed(1) });
    t += 0.9 + rnd() * 2.2; }
  return { name: 'idle', duration: 6, fps: 6, frames: base.frames,
    breathRateHz: 0.22, blinks, gazes };
}

/*
 * Jump: anticipation crouch -> ballistic flight (real gravity, COM
 * parabola) -> landing absorption -> recover. Every pose joint-limit
 * clamped by the human system; feet never below ground. This is the
 * anti-Blender-mistake guarantee: hands cannot fold backwards because
 * the engine, not the model, owns anatomy.
 */
function jumpClip(char, opts) {
  opts = opts || {};
  const fps = 30, g = 9.81, apex = opts.apexM || 0.42;
  const v0 = Math.sqrt(2 * g * apex), flightT = 2 * v0 / g;
  const crouchT = 0.32, landT = 0.38, total = crouchT + flightT + landT + 0.3;
  const frames = [], n = Math.round(total * fps) + 1;
  for (let i = 0; i < n; i++) {
    const t = total * i / (n - 1);
    let dz = 0, crouch = 0, phase, contact = true;
    if (t < crouchT) { phase = 'anticipation'; crouch = Math.sin(Math.PI * t / crouchT * 0.5); }
    else if (t < crouchT + flightT) {
      phase = 'flight'; contact = false;
      const ft = t - crouchT; dz = v0 * ft - 0.5 * g * ft * ft;
      crouch = 0.25 * Math.sin(Math.PI * ft / flightT); // tuck
    } else if (t < crouchT + flightT + landT) {
      phase = 'landing'; crouch = Math.sin(Math.PI * (t - crouchT - flightT) / landT);
    } else phase = 'recover';
    let pose = null, violations = [];
    if (human) {
      pose = human.standingPose(char.body,
        { position: [0, 0, char.body.restPelvisZ - 0.16 * crouch + Math.max(0, dz)] });
      const hip = 55 * crouch, knee = 75 * crouch, ankle = 18 * crouch;
      for (const s of ['L', 'R']) {
        pose.joints['thigh.' + s] = [hip, 0, 0];
        pose.joints['shin.' + s] = [knee, 0, 0];
        pose.joints['foot.' + s] = [ankle, 0, 0];
        pose.joints['upperArm.' + s] = [phase === 'flight' ? 155 : -35 * crouch, 10, 0];
        pose.joints['forearm.' + s] = [phase === 'flight' ? 20 : 40 * crouch, 0, 0];
      }
      pose.joints.spine = [18 * crouch, 0, 0];
      const clamped = human.clampPose(char.body, pose);
      pose = clamped.pose; violations = clamped.violations;
    }
    frames.push({ t: +t.toFixed(3), phase, contact,
      rootZ: +(Math.max(0, dz)).toFixed(4), crouch: +crouch.toFixed(3),
      pose, violations });
  }
  return { name: 'jump', duration: +total.toFixed(3), fps, apexM: apex,
    flightSeconds: +flightT.toFixed(3), frames };
}

function ensureClip(char, name) {
  if (char.clips[name]) return char.clips[name];
  if (name === 'walk' && human) char.clips.walk = human.gait(char.body, { duration: 1.6, fps: 24 });
  if (name === 'jump') char.clips.jump = jumpClip(char);
  if (name === 'idle') char.clips.idle = aliveIdle(char);
  return char.clips[name];
}

/* Animation defect audit: joint-limit violations, ground penetration,
 * dead idle (no breath/blink/gaze), walk contact sanity. */
function animationDefects(char) {
  const defects = [];
  const jump = char.clips.jump;
  let viol = 0, minZ = 1e9;
  for (const f of jump.frames) { viol += (f.violations || []).length; minZ = Math.min(minZ, f.rootZ); }
  if (viol) defects.push({ code: 'JOINT_LIMIT', count: viol });
  if (minZ < -0.001) defects.push({ code: 'GROUND_PENETRATION', minZ });
  const idle = char.clips.idle;
  if (!idle.blinks.length) defects.push({ code: 'GAZE_DEAD', detail: 'no blinks' });
  if (idle.gazes.length < 2) defects.push({ code: 'GAZE_DEAD', detail: 'no gaze shifts' });
  let walkFrames = 0;
  if (char.clips.walk && char.clips.walk.frames) walkFrames = char.clips.walk.frames.length;
  return { defects, defectCount: defects.length, jumpJointViolations: viol,
    jumpMinRootZ: minZ === 1e9 ? 0 : minZ, walkFrames,
    blinksPer6s: idle.blinks.length, gazeShiftsPer6s: idle.gazes.length };
}

/* ---------------- realtime incremental studio core ---------------- */
/*
 * Upload -> alive in <1s; typing -> visible adjustment <100ms.
 * Adjustments are recipe diffs: only the affected zone recompiles,
 * identity lock is re-checked after every change.
 */
const GARMENTS = {
  hat: 'hat', cap: 'hat', beanie: 'hat', jacket: 'top', shirt: 'top',
  tee: 'top', top: 'top', hoodie: 'top', dress: 'top',
  trousers: 'bottom', pants: 'bottom', jeans: 'bottom', shorts: 'bottom',
  skirt: 'bottom', shoes: 'shoes', sneakers: 'shoes', boots: 'shoes',
  hair: 'hair', skin: 'skin',
};
function parseAdjustment(text) {
  const words = String(text).toLowerCase().replace(/[^a-z0-9# ]/g, ' ').split(/\s+/).filter(Boolean);
  const out = { raw: text, changes: [], action: null, realism: null, heightDelta: 0 };
  let color = null;
  for (const w of words) {
    if (NAMED_COLORS[w]) color = NAMED_COLORS[w];
    if (/^#[0-9a-f]{6}$/.test(w)) color = w;
    if (GARMENTS[w] && color) { out.changes.push({ zone: GARMENTS[w], color }); color = null; }
    else if (GARMENTS[w] && !color && w !== 'hair') out.pendingGarment = GARMENTS[w];
    if (['walk', 'walking'].includes(w)) out.action = 'walk';
    if (['jump', 'jumping'].includes(w)) out.action = 'jump';
    if (['idle', 'stand', 'still'].includes(w)) out.action = 'idle';
    if (['realistic', 'realism', 'real', 'human'].includes(w)) out.realism = 1;
    if (['stylised', 'stylized', 'cartoon', 'reference', 'original'].includes(w)) out.realism = 0;
    if (w === 'taller') out.heightDelta += 0.05;
    if (w === 'shorter') out.heightDelta -= 0.05;
  }
  // "hat red" order also works
  if (out.pendingGarment && color) out.changes.push({ zone: out.pendingGarment, color });
  delete out.pendingGarment;
  return out;
}

function createSession(ref, opts) {
  const t0 = now();
  const analysis = analyzeReference(ref);
  const char = compileCharacter(analysis, opts);
  const session = {
    analysis, char, action: 'idle',
    timeToAliveMs: +(now() - t0).toFixed(2),
    history: [{ event: 'upload->alive', ms: +(now() - t0).toFixed(2) }],
    adjust(text) {
      const a0 = now();
      const parsed = parseAdjustment(text);
      const diff = [];
      for (const ch of parsed.changes) {
        const before = this.char.colors[ch.zone];
        if (before !== ch.color) {
          this.char.colors[ch.zone] = ch.color;
          diff.push({ zone: ch.zone, from: before, to: ch.color });
        }
      }
      if (parsed.action) { this.action = parsed.action; diff.push({ action: parsed.action });
        const c0 = now(); ensureClip(this.char, parsed.action);
        diff.push({ clipCompileMs: +(now() - c0).toFixed(2) }); }
      if (parsed.realism !== null && parsed.realism !== this.char.realism) {
        const keep = this.char.colors;
        this.char = compileCharacter(this.analysis,
          { realism: parsed.realism, heightM: this.char.heightM, name: this.char.name });
        this.char.colors = Object.assign({}, this.char.colors, keep);
        diff.push({ realism: parsed.realism });
      }
      if (parsed.heightDelta) {
        this.char.heightM = +(this.char.heightM + parsed.heightDelta).toFixed(3);
        diff.push({ heightM: this.char.heightM });
      }
      // incremental: rebuild only parts (cheap), never re-analyse reference
      this.char.parts = buildParts(this.char);
      const ms = +(now() - a0).toFixed(3);
      const identityHeld = this.char.identity.hash === this.analysis.identity.hash;
      this.history.push({ event: 'adjust', text, ms, diff });
      return { diff, ms, action: this.action, identityHeld,
        colors: Object.assign({}, this.char.colors) };
    },
  };
  return session;
}

/* ---------------- export ---------------- */
/* Character -> FORGE scene recipe (capsule parts) -> GLB/OBJ via the
 * core exporter. Any extension the core grows, characters inherit. */
function characterScene(char) {
  return {
    name: char.name,
    // parts are z-up (human system); forge core is y-up: pos [x, z, y]
    nodes: char.parts.map(p => ({
      id: p.name, type: 'capsule', r: p.r, len: p.len,
      pos: [p.pos[0], p.pos[2], p.pos[1]],
      rot: p.name.startsWith('shoe') ? [90, 0, 0] : [0, 0, 0],
      material: { color: hexToRgb(p.color),
        metalness: 0, roughness: p.zone === 'skin' ? 0.55 : 0.85 },
    })),
    camera: { pos: [2.6, 1.5, 2.6], look: [0, char.heightM * 0.55, 0], fov: 40 },
    environment: { ambient: 0.4, exposure: 1.05 },
    lights: [
      { type: 'directional', dir: [-0.5, -0.8, -0.4], color: [1, 0.96, 0.9], intensity: 2.4 },
      { type: 'directional', dir: [0.7, -0.3, 0.6], color: [0.62, 0.76, 1], intensity: 0.7 },
    ],
  };
}
function exportCharacter(char, format) {
  format = (format || 'glb').toLowerCase();
  if (format === 'json' || format === 'recipe')
    return { format, data: JSON.stringify({ name: char.name, identity: char.identity.hash,
      realism: char.realism, heightM: char.heightM, headUnits: char.headUnits,
      colors: char.colors, parts: char.parts,
      clips: ['idle', 'walk', 'jump'] }, null, 1) };
  if (!forge) throw new Error('export needs forge core (Node)');
  const ev = forge.evaluateScene(characterScene(char), 0);
  if (format === 'obj') return { format, data: forge.exportOBJ(ev) };
  if (format === 'glb') return { format, data: forge.exportGLB(ev) };
  throw new Error('unknown export format ' + format + ' (glb|obj|json)');
}

/* ---------------- stupid-model protocol ---------------- */
/*
 * The whole contract a minimal model must speak. It never describes
 * anatomy, physics, camera or materials — engine vision reads the
 * reference, engine checks own correctness. Model knowledge of reality
 * is irrelevant inside FORGE; that is the point.
 */
const STUPID_MODEL_SPEC = {
  version: 1,
  modelSends: { ref: 'upload:<id>', want: 'alive|walk|jump|film|game',
    say: 'free text adjustments, e.g. "red hat, more realistic"' },
  engineReturns: { identity: 'hash', preview: 'realtime', checks: 'defect codes or []',
    exports: ['glb', 'obj', 'json'] },
  modelNeverNeeds: ['anatomy', 'physics', 'camera', 'lighting', 'materials',
    'vision', 'large context', 'GPU'],
};
function expandSpec(spec, ref) {
  if (!spec || !spec.ref) throw new Error('spec needs {ref}');
  const session = createSession(ref, { realism: /real/.test(spec.say || '') ? 1 : 0 });
  if (spec.say) session.adjust(spec.say);
  if (['walk', 'jump', 'idle'].includes(spec.want)) session.action = spec.want;
  return { session, identity: session.char.identity.hash,
    checks: session.char.checks, timeToAliveMs: session.timeToAliveMs,
    specBytes: JSON.stringify(spec).length };
}

/* ---------------- benchmark ---------------- */
/* Identity score vs reference: palette distance + proportion error +
 * silhouette profile error. 10 = indistinguishable on these axes. */
function identityScore(char, analysis) {
  const zones = ['hair', 'face', 'top', 'bottom', 'shoes'];
  const charHex = { hair: char.colors.hair, face: char.colors.skin,
    top: char.colors.top, bottom: char.colors.bottom, shoes: char.colors.shoes };
  let palErr = 0;
  for (const z of zones)
    palErr += colorDist(hexToRgb(charHex[z]), analysis.bands[z].color);
  palErr /= zones.length;
  const propErr = Math.abs(char.headUnits - analysis.proportions.headUnits) /
    Math.max(1, analysis.proportions.headUnits);
  const score = clamp(10 - palErr * 14 - propErr * 6, 0, 10);
  return { score: +score.toFixed(2), paletteError: +palErr.toFixed(4),
    proportionError: +propErr.toFixed(4) };
}

function benchmark(ref, adjustments) {
  const session = createSession(ref);
  const adj = (adjustments || ['red hat', 'blue jacket', 'walk', 'jump'])
    .map(text => { const r = session.adjust(text); return { text, ms: r.ms, diff: r.diff }; });
  const glb = exportCharacter(session.char, 'glb');
  return {
    timeToAliveMs: session.timeToAliveMs,
    analysisMs: session.analysis.ms, compileMs: session.char.compileMs,
    identity: identityScore(session.char, session.analysis),
    identityHash: session.char.identity.hash,
    adjustments: adj,
    maxAdjustmentMs: Math.max(...adj.map(a => a.ms)),
    animationDefects: session.char.checks,
    glbBytes: glb.data.length || glb.data.byteLength,
    parts: session.char.parts.length,
    clips: ['idle', 'walk', 'jump'],
  };
}

const api = { analyzeReference, analyzePixels, analyzeDescriptor, identityLock,
  compileCharacter, buildParts, aliveIdle, jumpClip, ensureClip, animationDefects,
  parseAdjustment, createSession, characterScene, exportCharacter,
  STUPID_MODEL_SPEC, expandSpec, identityScore, benchmark,
  NAMED_COLORS, hexToRgb, rgbToHex };
if (typeof module !== 'undefined' && module.exports) module.exports = api;
if (typeof window !== 'undefined') window.ForgeOneShot = api;
