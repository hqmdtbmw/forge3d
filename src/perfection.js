/* FORGE Perfection Director v0.3 — Daniel's law: absolute realism, and the
 * ENGINE knows how to put things together itself. The user / small model
 * supplies semantic intent only ("a bolt, nut threaded on it, wrench gripping
 * the nut, dramatic studio product photo") — never arranging, lighting,
 * camera or material skill. This module is the missing craft:
 *
 *   intent -> defect detection -> auto-arrangement/composition solver
 *          -> auto camera (hero-angle search) -> auto lighting (one light
 *             story, exposure solved) -> auto material/detail escalation
 *          -> defect detection + auto-repair loop until gate / max rounds
 *          -> structured report (before/after defects + category scores)
 *          -> Bob .pipe compile (hyperreal path tracer) for the proof frame
 *
 * Coordinates: director-internal is Y-up metres (physics.js convention,
 * x right, y up, z toward viewer). Bob is Z-up: bob = (x, -z, y).
 * Deterministic: same spec in = same directed scene, camera and report out.
 * Zero dependencies beyond FORGE's own physics / materials / hyperreal.
 */
'use strict';
const fs = require('fs'), os = require('os'), path = require('path');
const physics = require('./physics.js');
const materials = require('./materials.js');
const hyperreal = require('./hyperreal.js');

const VERSION = '0.3.0';
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const r4 = v => Math.round(v * 10000) / 10000;
const r3 = v => Math.round(v * 1000) / 1000;
const deg = d => d * Math.PI / 180;
const v3 = a => a ? [a[0] || 0, a[1] || 0, a[2] || 0] : [0, 0, 0];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const scale3 = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const len = a => Math.hypot(a[0], a[1], a[2]);
const norm = a => { const l = len(a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
const toBob = p => [r4(p[0]), r4(-p[2]), r4(p[1])];           // Y-up -> Bob Z-up
const clone = o => JSON.parse(JSON.stringify(o));

/* ------------------------------------------------------------------ *
 * Canonical real proportions. A small model guesses sizes; reality has
 * ratios. Everything is keyed to the hero length L (the bolt), so the
 * assembly is machinable at any subject scale. Ratios from real M-series
 * hardware: hex across-corners ~1.85x nominal diameter, nut height
 * ~0.9x diameter, washer OD ~2x diameter, ring spanner ~13x diameter.
 * ------------------------------------------------------------------ */
const CANON = {
  bolt:   { headR: 0.160, headH: 0.115, shankR: 0.090, threadPitch: 0.022 },
  nut:    { r: 0.165, h: 0.140, holeR: 0.093 },
  washer: { r: 0.170, holeR: 0.095, h: 0.024 },
  wrench: { length: 1.02, ringR: 0.22, ringTube: 0.045, smallRingR: 0.125 },
  gear:   { r: 0.175, h: 0.062, teeth: 18 },
  plate:  { w: 2.60, d: 1.90, h: 0.115 },
};
const HARDWARE = ['bolt', 'nut', 'washer', 'wrench', 'gear', 'plate'];

/* Material escalation targets. Library names first (materials.js enforces
 * micro-detail); two library-pattern extensions live here because v0.3
 * lane A may not edit materials.js — same validation rule applies. */
const EXTENDED_MATERIALS = {
  brassGear: 'mat("steel", color="#6b552c", roughness=0.56, aniso=0.6, rough_var=0.55, wear=0.65, dirt=0.5, edge=(0.82,0.68,0.4))',
  scarredPlate: 'mat("brushed_steel", color=(0.28,0.29,0.32), roughness=0.42, aniso=0.95, rough_var=0.28, wear=0.3, dirt=0.18, shader="noise", color2=(0.26,0.27,0.30), scale=1600, bump=0.012)',
  oilSheen: 'mat("oil", color=(0.08,0.08,0.09), roughness=0.12, clearcoat=0.9, metallic=0.1, rough_var=0.5, alpha=0.32)',
  backdropCharcoal: 'mat(color=(0.075,0.08,0.095), roughness=0.88, rough_var=0.4)',
  backdropBright: 'mat(color=(0.62,0.63,0.65), roughness=0.85, rough_var=0.3)',
};
function bobMaterial(name) {
  if (EXTENDED_MATERIALS[name]) return EXTENDED_MATERIALS[name];
  return materials.bobMat(name);
}
/* Bare colour / naive word -> real material. The small model says "grey";
 * the engine knows grey metal is anisotropic, worn and dirty in crevices. */
function escalateMaterial(part) {
  const kind = part.kind, word = String(part.material || '').toLowerCase();
  const colour = String(part.color || '').toLowerCase();
  if (materials.names().includes(part.material)) return { name: part.material, why: 'already a FORGE material' };
  if (EXTENDED_MATERIALS[part.material]) return { name: part.material, why: 'already an extended FORGE material' };
  if (kind === 'plate') return { name: 'scarredPlate', why: 'support plate: scarred brushed steel, noise bump, oil-darkened' };
  if (kind === 'wrench') return { name: 'chromeVanadium', why: 'spanner chrome: near-mirror, fingerprint roughness patches' };
  if (kind === 'bolt') return { name: 'machinedSteel', why: 'machined shank/head: anisotropic brushing, bright worn edges' };
  if (kind === 'nut') return { name: 'zincBolt', why: 'galvanised nut: spangle, grime in thread roots, crest wear' };
  if (kind === 'washer') return { name: 'zincBolt', why: 'stamped washer: galvanised faces, edge wear, never mirror' };
  if (kind === 'gear' || /gold|brass/.test(word + colour)) return { name: 'brassGear', why: 'brass gear: warm metal, tooth-flank wear, dirt in roots' };
  if (/rubber|tyre|tire/.test(word)) return { name: 'rubberTyre', why: 'rubber is never pure black; dust lightens it' };
  if (/wood/.test(word)) return { name: 'woodPlankWet', why: 'wood grain direction + wet sheen' };
  if (/marble|stone|counter/.test(word)) return { name: 'marbleCounter', why: 'polished stone, veins under surface' };
  if (/concrete|cement/.test(word)) return { name: 'concreteCurb', why: 'aggregate pores, grime, chipped arrises' };
  if (/yellow|paint/.test(word + colour)) return { name: 'paintedMetalYellow', why: 'paint chips to primer at edges' };
  if (/chrome|shiny/.test(word)) return { name: 'chromeVanadium', why: '"shiny" means chrome with rough_var, not a mirror ball' };
  if (/dark|iron|cast/.test(word)) return { name: 'castIronDrain', why: 'cast texture, rust bloom in recesses' };
  return { name: 'machinedSteel', why: 'bare colour "' + (part.color || word || 'none') + '" escalated to machined steel PBR' };
}

/* ------------------------- spec normalising ------------------------- */
function partSize(p, L) {
  // full extents [x,y,z] in director space, from whatever the spec gave
  const c = CANON[p.kind];
  switch (p.kind) {
    case 'plate': return p.size ? v3(p.size) : [CANON.plate.w * L, CANON.plate.h * L, CANON.plate.d * L];
    case 'bolt': { const r = (p.headR || (p.r ? p.r * 1.8 : c.headR * L)); return [p.length || L, 2 * r, 2 * r]; }
    case 'nut': return [2 * (p.r || c.r * L), p.h || c.h * L, 2 * (p.r || c.r * L)];
    case 'washer': return [2 * (p.r || c.r * L), p.h || c.h * L, 2 * (p.r || c.r * L)];
    case 'gear': return [2 * (p.r || c.r * L), p.h || c.h * L, 2 * (p.r || c.r * L)];
    case 'wrench': return [p.length || c.length * L, 0.07 * L, 2 * (p.ringR || c.ringR * L)];
    case 'sphere': { const r = p.r || 0.1; return [2 * r, 2 * r, 2 * r]; }
    case 'cylinder': case 'pipe': { const r = p.r || p.ro || 0.08; return [2 * r, p.h || 0.16, 2 * r]; }
    case 'torus': { const r = (p.R || 0.1) + (p.r || 0.03); return [2 * r, 2 * (p.r || 0.03), 2 * r]; }
    default: return p.size ? v3(p.size) : [0.15, 0.15, 0.15];
  }
}
function heroLength(spec) {
  const bolt = (spec.parts || []).find(p => p.kind === 'bolt');
  const raw = bolt && bolt.length ? bolt.length : (spec.subjectLength || 0.3);
  return clamp(raw, 0.16, 0.45);   // macro hardware subject, metres
}
function normalize(spec) {
  const s = clone(spec || {});
  s.name = s.name || 'untitled-intent';
  s.intent = s.intent || '';
  s.mood = s.mood || 'studio hero';
  s.parts = (s.parts || []).map((p, i) => Object.assign({}, p, {
    id: p.id || ('part' + i), kind: p.kind || p.type || 'box',
    role: p.role || (p.kind === 'plate' ? 'surface' : 'prop'),
    at: v3(p.at || p.pos), rot: v3(p.rot),
  }));
  if (!s.parts.some(p => p.role === 'surface'))
    s.parts.unshift({ id: 'plate', kind: 'plate', role: 'surface', at: [0, -0.02, 0], rot: [0, 0, 0], addedByDirector: true });
  s.camera = s.camera || { at: [1, 0.6, 1], look: [0, 0.1, 0], fov: 50 };
  s.lights = s.lights || [];
  return s;
}
const joinedPairs = spec => {
  const pairs = new Set();
  for (const p of spec.parts) {
    const m = /^(threadedOn|grips|joinedTo|on):(.+)$/.exec(p.relation || '');
    if (m && m[1] !== 'on') pairs.add([p.id, m[2]].sort().join('|'));
  }
  // transitive closure: wrench grips nut + nut threaded on bolt means the
  // ring also legitimately surrounds the shank — one assembly, not a defect
  let grew = true;
  while (grew) { grew = false;
    for (const a of [...pairs]) for (const b of [...pairs]) {
      const [a1, a2] = a.split('|'), [b1, b2] = b.split('|');
      const shared = [a1, a2].filter(x => x === b1 || x === b2);
      if (shared.length === 1) {
        const key = [a1, a2, b1, b2].filter(x => x !== shared[0]).sort().join('|');
        if (!pairs.has(key)) { pairs.add(key); grew = true; }
      }
    } }
  return pairs;
};

/* Physics bodies for a spec. Joined parts (nut on bolt, wrench on nut) are
 * one assembly: they may touch/overlap by design and are exempt from
 * floating; loose parts and the hero must rest on the support surface. */
function bodiesFor(spec, L) {
  const plate = spec.parts.find(p => p.role === 'surface');
  const plateTop = plate.at[1] + partSize(plate, L)[1] / 2;
  const bodies = spec.parts.map(p => {
    const size = partSize(p, L);
    if (p.kind === 'bolt' && p.axis) size[1] = 2 * Math.max(0.01, p.at[1] - plateTop);
    const joined = /^(threadedOn|grips|joinedTo):/.test(p.relation || '');
    return physics.createBody({
      id: p.id, shape: p.kind === 'sphere' ? 'sphere' : 'box',
      pos: p.at.slice(), size, r: size[0] / 2,
      static: p.role === 'surface', allowFloating: joined,
    });
  });
  return { bodies, plateTop, plateBottom: plate.at[1] - partSize(plate, L)[1] / 2 };
}

/* ------------------------- camera mathematics ------------------------- */
function cameraBasis(cam) {
  const fwd = norm(sub(cam.look, cam.at));
  const right = norm(cross(fwd, [0, 1, 0]).some(v => Math.abs(v) > 1e-6) ? cross(fwd, [0, 1, 0]) : [1, 0, 0]);
  const up = cross(right, fwd);
  return { fwd, right, up };
}
/* Project a point to NDC-ish frame coords: x,y in [-1,1] = inside frame. */
const _basisCache = new WeakMap();
function project(cam, pt, aspect) {
  let basis = _basisCache.get(cam);
  if (!basis) { basis = cameraBasis(cam); _basisCache.set(cam, basis); }
  const { fwd, right, up } = basis;
  const d = sub(pt, cam.at), depth = dot(d, fwd);
  if (depth <= 1e-6) return { x: 99, y: 99, depth, behind: true };
  const t = Math.tan(deg(cam.fov || 40) / 2);
  return { x: dot(d, right) / (depth * t * (aspect || 16 / 9)), y: dot(d, up) / (depth * t), depth };
}
function partCorners(p, L) {
  if (p.kind === 'bolt' && p.axis) {
    const r = (p.headR || 0.16 * L), out = [];
    for (const c of [p.axis.head, p.axis.tip]) for (const dy of [-r, r]) for (const dz of [-r, r])
      out.push([c[0], c[1] + dy * 0.87, c[2] + dz]);
    return out;
  }
  if (p.kind === 'wrench' && p.handleEnd) {
    const r = p.ringR || 0.19 * L;
    return [p.at, p.handleEnd, add(p.at, scale3(sub(p.handleEnd, p.at), 0.55)),
      [p.at[0] - r, p.at[1] - r, p.at[2]], [p.at[0] + r, p.at[1] + r, p.at[2]],
      [p.handleEnd[0], p.handleEnd[1] + 0.12 * L, p.handleEnd[2]]];
  }
  const s = partSize(p, L), out = [];
  for (const sx of [-1, 1]) for (const sy of [-1, 1]) for (const sz of [-1, 1])
    out.push([p.at[0] + sx * s[0] / 2, p.at[1] + sy * s[1] / 2, p.at[2] + sz * s[2] / 2]);
  if (p.extentPoints) out.push(...p.extentPoints);   // e.g. wrench handle end
  return out;
}
function frameStats(spec, cam, L) {
  const hero = spec.parts.filter(p => p.role === 'hero');
  const props = spec.parts.filter(p => p.role === 'prop');
  const surf = spec.parts.filter(p => p.role === 'surface');
  const bounds = pts => {
    let minX = 9, maxX = -9, minY = 9, maxY = -9, behind = 0;
    for (const pt of pts) { const q = project(cam, pt); if (q.behind) behind++;
      minX = Math.min(minX, q.x); maxX = Math.max(maxX, q.x);
      minY = Math.min(minY, q.y); maxY = Math.max(maxY, q.y); }
    return { minX, maxX, minY, maxY, w: maxX - minX, h: maxY - minY,
      cx: (minX + maxX) / 2, cy: (minY + maxY) / 2, behind };
  };
  const cc = spec._corners || (spec._corners = {
    hero: hero.flatMap(p => partCorners(p, L)), props: props.flatMap(p => partCorners(p, L)),
    surf: surf.flatMap(p => partCorners(p, L)),
    propList: props.map(p => partCorners(p, L)) });
  const hb = bounds(cc.hero);
  const pb = props.length ? bounds(cc.props) : null;
  const sb = bounds(cc.surf);
  // occlusion: projected-AABB overlap of props over the hero box
  let occlusion = 0;
  for (const corners of cc.propList) {
    const b = bounds(corners);
    const ox = Math.max(0, Math.min(b.maxX, hb.maxX) - Math.max(b.minX, hb.minX));
    const oy = Math.max(0, Math.min(b.maxY, hb.maxY) - Math.max(b.minY, hb.minY));
    occlusion += (ox * oy) / Math.max(1e-6, hb.w * hb.h);
  }
  return { hero: hb, props: pb, surface: sb, occlusion: r4(occlusion) };
}

/* ------------------------- defect detection -------------------------
 * One detector, run identically before and after. Categories mirror the
 * reality rubric: contact/physics, scale/geometry, material, camera,
 * lighting, composition. Severity: critical breaks reality (float, sink,
 * interpenetration, hero cropped), major reads as CG, minor is polish. */
function detectDefects(specIn) {
  const spec = normalize(specIn), L = heroLength(spec);
  const defects = [];
  const add = (category, severity, id, detail, fix) =>
    defects.push({ category, severity, id, detail, fix });
  const { bodies, plateBottom } = bodiesFor(spec, L);
  const joined = joinedPairs(spec);

  // contact / physics truth (physics.js analyze is the authority)
  const phys = physics.analyze(bodies, { groundY: plateBottom, floatingTolerance: 0.004 });
  for (const e of phys.contactErrors) {
    if (e.code === 'INTERPENETRATION' && joined.has([e.a, e.b].sort().join('|'))) continue;
    if (e.code === 'FLOATING') add('contact', 'critical', e.id,
      'floats ' + Math.round(e.gap * 1000) + 'mm above its support', 'drop onto support surface (arrangement solver)');
    else if (e.code === 'SUNK_IN_GROUND') add('contact', 'critical', e.id,
      'sunk ' + Math.round(e.depth * 1000) + 'mm into the support surface', 'raise to exact contact');
    else add('contact', 'critical', e.a + '/' + e.b,
      'interpenetrates by ' + Math.round(e.depth * 1000) + 'mm', 'separate to contact, never overlap');
  }
  // tilted resting parts: a washer/nut resting on a face must be flat
  for (const p of spec.parts) {
    if (['washer', 'gear'].includes(p.kind) && p.role === 'prop' &&
        (Math.abs(p.rot[0]) > 3 || Math.abs(p.rot[2]) > 3))
      add('contact', 'major', p.id, 'resting part tilted ' + p.rot.join('/') + 'deg — no stable face contact', 'snap to resting orientation');
    if (p.kind === 'bolt' && Math.abs(p.rot[2]) > 3)
      add('contact', 'major', p.id, 'bolt axis tilted ' + p.rot[2] + 'deg off the surface — it would roll/fall', 'lay axis parallel to surface, hex flat down');
  }
  // scale / geometry truth vs canonical ratios
  for (const p of spec.parts) {
    const c = CANON[p.kind]; if (!c) continue;
    const checks = [];
    if (p.kind === 'nut' && p.r) checks.push(['nut radius', p.r, c.r * L]);
    if (p.kind === 'washer' && p.r) checks.push(['washer radius', p.r, c.r * L]);
    if (p.kind === 'gear' && p.r) checks.push(['gear radius', p.r, c.r * L]);
    if (p.kind === 'wrench' && p.length) checks.push(['wrench length', p.length, c.length * L]);
    if (p.kind === 'bolt' && p.r) checks.push(['shank radius', p.r, c.shankR * L]);
    for (const [label, got, want] of checks) {
      const ratio = got / want;
      if (ratio < 0.72 || ratio > 1.38) add('scale', ratio < 0.5 || ratio > 2 ? 'critical' : 'major', p.id,
        label + ' ' + r4(got) + 'm is ' + r3(ratio) + 'x the real proportion (' + r4(want) + 'm for this hero)',
        'rescale to canonical hardware ratio');
    }
    // joined alignment: nut must sit ON the bolt axis, wrench ring on the nut
    if (/^threadedOn:/.test(p.relation || '')) {
      const bolt = spec.parts.find(q => q.id === p.relation.split(':')[1]);
      if (bolt) {
        const off = Math.hypot(p.at[1] - bolt.at[1], p.at[2] - bolt.at[2]);
        if (off > 0.25 * L) add('scale', 'critical', p.id,
          'nut axis misses the bolt axis by ' + Math.round(off * 1000) + 'mm — it cannot be threaded on',
          'place nut coaxially on the threaded section');
      }
    }
    if (/^grips:/.test(p.relation || '')) {
      const nut = spec.parts.find(q => q.id === p.relation.split(':')[1]);
      if (nut && len(sub(p.at, nut.at)) > 0.3 * L) add('scale', 'critical', p.id,
        'wrench ring is ' + Math.round(len(sub(p.at, nut.at)) * 1000) + 'mm from the nut it supposedly grips',
        'centre the ring on the nut flats');
      // steep unsupported handle = vertical slab tell (physics truth)
      const elev = p.handleDir ? Math.asin(Math.max(-1, Math.min(1, p.handleDir[1]))) * 180 / Math.PI : null;
      if (elev !== null && elev > 35) add('contact', 'major', p.id,
        'wrench handle rises ' + Math.round(elev) + 'deg unsupported — vertical slab, no hand holds it there',
        'solve handle to a shallow ~24deg action diagonal');
    }
  }
  // material truth: bare colour / naive word / no bevel = toy
  for (const p of spec.parts) {
    const known = materials.names().includes(p.material) || EXTENDED_MATERIALS[p.material];
    if (!known) add('material', 'major', p.id,
      'flat colour ' + (p.color || '(none)') + ' / "' + (p.material || 'no material') + '" — no roughness variation, wear or dirt',
      'escalate to ' + escalateMaterial(p).name + ' PBR');
    if (p.kind !== 'plate' && !(p.bevel > 0)) add('material', 'minor', p.id,
      'sharp un-bevelled edges catch no light and read as CG', 'bevel ~5% of smallest dimension');
    if (p.kind === 'bolt' && !p.detail) add('material', 'major', p.id,
      'smooth shank — no thread, no washer face, no chamfer', 'real helical thread geometry + machined detail');
    if (p.kind === 'nut' && !p.detail) add('material', 'major', p.id,
      'solid hex — no through-hole, no chamfered faces', 'cut bore + countersink chamfers');
  }
  // camera truth
  const cam = spec.camera, fs = frameStats(spec, cam, L);
  if (fs.hero.behind || fs.hero.minX < -1 || fs.hero.maxX > 1 || fs.hero.minY < -1 || fs.hero.maxY > 1)
    add('camera', 'critical', 'camera', 'hero assembly is cropped by the frame', 'hero-angle search: fit with margin');
  if (fs.hero.h < 1.1) add('camera', 'major', 'camera',
    'hero fills only ' + Math.round(fs.hero.h * 50) + '% of frame height — subject lost', 'push in: hero 55-85% of frame height');
  if (Math.abs(fs.hero.cx) > 0.45 || Math.abs(fs.hero.cy) > 0.45)
    add('camera', 'major', 'camera', 'hero centre at (' + r3(fs.hero.cx) + ', ' + r3(fs.hero.cy) + ') NDC — off-composition',
      'rule-of-thirds placement');
  if ((cam.fov || 40) > 55 || (cam.fov || 40) < 24) add('camera', 'major', 'camera',
    'fov ' + cam.fov + 'deg is not a product/macro lens', '32-46deg with real aperture + focus');
  if (!cam.aperture) add('camera', 'minor', 'camera', 'no aperture/focus — infinite CG sharpness', 'macro DOF, focus on hero');
  // lighting truth: one light story or none
  const lights = spec.lights || [];
  const area = lights.filter(l => l.type === 'area').length;
  if (lights.length < 3) add('lighting', 'major', 'lights',
    lights.length + ' light(s) — flat, no key/fill/rim story', 'motivated softbox rig by mood');
  if (!area) add('lighting', 'major', 'lights',
    'no area/softbox source — metal has nothing to reflect', 'softbox key + strip rim (reflections ARE the product shot)');
  const exposure = estimateExposure(spec);
  if (exposure < 8 || exposure > 160) add('lighting', 'major', 'lights',
    'estimated exposure ' + r3(exposure) + ' is far from a photographic range', 'solve light power by subject scale + mood');
  // composition truth
  if (fs.occlusion > 0.18) add('composition', 'major', 'props',
    'props occlude ' + Math.round(fs.occlusion * 100) + '% of the hero box', 're-slot props to depth layers, clear of hero');
  const counts = { critical: 0, major: 0, minor: 0 };
  const byCategory = {};
  for (const d of defects) { counts[d.severity]++; byCategory[d.category] = (byCategory[d.category] || 0) + 1; }
  const catScore = cat => {
    let s = 100;
    for (const d of defects) if (d.category === cat)
      s -= d.severity === 'critical' ? 34 : d.severity === 'major' ? 16 : 6;
    return clamp(Math.round(s), 0, 100);
  };
  const scores = { contact: catScore('contact'), scale: catScore('scale'), material: catScore('material'),
    camera: catScore('camera'), lighting: catScore('lighting'), composition: catScore('composition') };
  scores.overall = Math.round(scores.contact * 0.26 + scores.scale * 0.16 + scores.material * 0.20 +
    scores.camera * 0.16 + scores.lighting * 0.14 + scores.composition * 0.08);
  return { defects, counts, byCategory, scores, physics: { ok: phys.ok, score: phys.score,
    maxPenetration: phys.maxPenetration, floating: phys.floating.length,
    interpenetrations: phys.interpenetrations.length }, frame: fs, exposure: r3(exposure) };
}
/* Crude photographic exposure estimate: sum of power/d^2 at the subject,
 * area lights weighted by size. Only used to catch orders-of-magnitude
 * errors and to solve rig power — the path tracer does the real thing. */
function estimateExposure(spec) {
  const hero = spec.parts.find(p => p.role === 'hero') || spec.parts[0];
  const c = hero ? hero.at : [0, 0, 0];
  let e = (spec.environment && spec.environment.ambient ? spec.environment.ambient * 6 : 0);
  for (const l of spec.lights || []) {
    const d = Math.max(0.05, len(sub(v3(l.at || l.pos), c)));
    e += (l.power || l.intensity || 0) / (d * d);
  }
  return e;
}

/* ------------------- auto-arrangement / composition -------------------
 * The solver owns placement. Rules it enforces:
 *  - support surface re-datumed: plate top is y=0, sized to the subject
 *  - canonical hardware ratios (scale corrections logged)
 *  - hero assembly built as a mechanism: bolt axis parallel to the plate,
 *    hex flats down (axis height = nut apothem, exact contact), nut
 *    coaxial on the threaded section, wrench ring centred on the nut,
 *    handle angle chosen by candidate scoring
 *  - loose props slotted by candidate search: separation from the hero
 *    segment and each other, plate edge margin, depth layering
 *    (foreground/background), left/right balance; washers stack
 *  - physics.autoRepair as the safety net on plate+bolt+props, then
 *    physics.analyze must prove contact before the scene may proceed */
function segDistXZ(pt, a, b) {
  const ab = [b[0] - a[0], b[2] - a[2]], ap = [pt[0] - a[0], pt[2] - a[2]];
  const t = clamp((ap[0] * ab[0] + ap[1] * ab[1]) / Math.max(1e-9, ab[0] * ab[0] + ab[1] * ab[1]), 0, 1);
  return Math.hypot(ap[0] - ab[0] * t, ap[1] - ab[1] * t);
}
function wrenchHandleDir(alphaDeg, yawDeg) {
  const a = deg(alphaDeg), y = deg(yawDeg);
  return [Math.sin(a) * Math.sin(y), -Math.cos(a), -Math.sin(a) * Math.cos(y)];
}
function arrange(specIn, opts) {
  opts = opts || {};
  const spec = normalize(specIn), L = heroLength(spec), log = [], scaleCorrections = [];
  const plate = spec.parts.find(p => p.role === 'surface');
  const bolt = spec.parts.find(p => p.kind === 'bolt');
  // canonical rescale + plate datum
  for (const p of spec.parts) {
    const c = CANON[p.kind]; if (!c) continue;
    const before = { r: p.r, h: p.h, length: p.length, size: p.size && p.size.slice() };
    if (p.kind === 'nut') { p.r = c.r * L; p.h = c.h * L; p.holeR = c.holeR * L; }
    if (p.kind === 'washer') { p.r = c.r * L; p.h = c.h * L; p.holeR = c.holeR * L; }
    if (p.kind === 'gear') { p.r = c.r * L; p.h = c.h * L; p.teeth = c.teeth; }
    if (p.kind === 'wrench') { p.length = c.length * L; p.ringR = c.ringR * L; }
    if (p.kind === 'bolt') { p.length = L; p.r = c.shankR * L; p.headR = c.headR * L; }
    if (p.kind === 'plate') p.size = [c.w * L, c.h * L, c.d * L];
    const changed = JSON.stringify(before) !== JSON.stringify({ r: p.r, h: p.h, length: p.length, size: p.size });
    if (changed) scaleCorrections.push({ id: p.id, from: before,
      to: { r: p.r && r4(p.r), h: p.h && r4(p.h), length: p.length && r4(p.length), size: p.size && p.size.map(r4) } });
  }
  plate.at = [0, -plate.size[1] / 2, 0]; plate.rot = [0, 0, 0];
  log.push('support surface re-datumed: plate ' + plate.size.map(v => Math.round(v * 1000)).join('x') +
    'mm, top at y=0 (exact contact datum)');

  let heroSeg = null;
  if (bolt) {
    // bolt yaw by candidate scoring: strong screen diagonal, tip front-right
    const provCam = { at: [1.9 * L, 1.15 * L, 2.6 * L], look: [0, 0.12 * L, 0], fov: 38 };
    let bestYaw = 18, bestYawScore = -1e9;
    for (const yaw of [-26, -20, -14, 14, 18, 22, 26]) {
      const d = [Math.cos(deg(yaw)), 0, Math.sin(deg(yaw))];
      const head = [-0.44 * L, 0.14 * L, -0.16 * L], tip = add(head, scale3(d, L));
      const ph = project(provCam, head), pt = project(provCam, tip);
      const ang = Math.atan2(pt.y - ph.y, pt.x - ph.x) * 180 / Math.PI;
      const screenLen = Math.hypot(pt.x - ph.x, pt.y - ph.y);
      const score = screenLen * 2 - Math.abs(ang - (-14)) / 40 + (pt.x > ph.x ? 0.3 : -0.6) + (tip[2] > head[2] ? 0.55 : -0.25);
      if (score > bestYawScore) { bestYawScore = score; bestYaw = yaw; }
    }
    const yaw = bestYaw, d = [Math.cos(deg(yaw)), 0, Math.sin(deg(yaw))];
    const axisY = CANON.nut.r * L * Math.cos(deg(30));   // nut hex flat exactly on plate
    const headC = [-0.44 * L, axisY, -0.16 * L];
    const tip = add(headC, scale3(d, L));
    bolt.at = add(headC, scale3(d, L / 2)); bolt.rot = [0, -yaw, 0];
    bolt.axis = { head: headC.map(r4), tip: tip.map(r4), dir: d.map(r4), yawDeg: yaw, height: r4(axisY) };
    heroSeg = [headC, tip];
    log.push('bolt laid axis-parallel, yaw ' + yaw + 'deg (candidate-scored diagonal), axis height ' +
      Math.round(axisY * 1000) + 'mm = nut apothem, hex flats in exact contact');
    const nut = spec.parts.find(p => /^threadedOn:/.test(p.relation || ''));
    if (nut) {
      nut.at = add(headC, scale3(d, 0.68 * L)); nut.rot = [0, -yaw, 0];
      log.push('nut placed coaxially at 68% of bolt length, on the threaded section');
    }
    const wrench = spec.parts.find(p => /^grips:/.test(p.relation || ''));
    if (wrench && nut) {
      let best = null;
      for (let alpha = 96; alpha <= 264; alpha += 6) {
        const dir = wrenchHandleDir(alpha, yaw);
        // Believable action pose: handle rises on a shallow diagonal
        // (~24deg elevation). Steeper reads as a vertical slab / lollipop
        // and no hand is holding it there — penalise, never reward, rise.
        if (dir[1] < 0.18 || dir[1] > 0.57) continue;
        const end = add(nut.at, scale3(dir, wrench.length));
        const diag = Math.abs(dir[0]) + Math.abs(dir[2]);  // not straight up
        const inPlate = Math.abs(end[0]) < plate.size[0] / 2 && Math.abs(end[2]) < plate.size[2] / 2 + 0.3 * L;
        const score = -Math.abs(dir[1] - 0.41) * 2.4 + diag * 0.9 - Math.abs(alpha - 114) / 90 + (inPlate ? 0.35 : -0.5)
          - segDistXZ(end, headC, tip) * 0.4;
        if (!best || score > best.score) best = { alpha, dir, end, score: r4(score) };
      }
      wrench.at = nut.at.slice(); wrench.rot = [0, -yaw, best.alpha];
      wrench.handleDir = best.dir.map(r4); wrench.handleEnd = best.end.map(r4);
      wrench.extentPoints = [best.end, add(nut.at, scale3(best.dir, wrench.length * 0.82))];
      log.push('wrench ring centred on nut; handle angle ' + best.alpha +
        'deg chosen from scored candidates (rise + diagonal + in-frame)');
    }
  } else {
    const hero = spec.parts.find(p => p.role === 'hero') || spec.parts.find(p => p.role !== 'surface');
    if (hero) { const s = partSize(hero, L); hero.at = [0, s[1] / 2, 0]; hero.rot = [0, hero.rot[1] || 0, 0];
      heroSeg = [[-s[0] / 2, 0, 0], [s[0] / 2, 0, 0]]; log.push('hero centred on support, resting exactly'); }
  }

  // loose-prop slot search
  const props = spec.parts.filter(p => p.role === 'prop')
    .sort((a, b) => partSize(b, L)[0] - partSize(a, L)[0]);
  const placed = [], slotLog = [];
  let washerStack = null;
  for (const p of props) {
    const s = partSize(p, L), rad = Math.max(s[0], s[2]) / 2;
    if (p.kind === 'washer' && washerStack) {   // second washer stacks, offset
      p.at = [washerStack.at[0] + rad * 0.55, washerStack.at[1] + s[1], washerStack.at[2] + rad * 0.3];
      p.rot = [0, 24, 0]; placed.push(p);
      slotLog.push({ id: p.id, slot: 'stacked on ' + washerStack.id, at: p.at.map(r4) });
      continue;
    }
    let best = null;
    const layerPref = placed.length % 2 === 0 ? 1 : -1;   // alternate fore/background
    for (let gx = -1.45; gx <= 1.451; gx += 0.16) for (let gz = -0.95; gz <= 0.951; gz += 0.16) {
      const x = gx * L, z = gz * L;
      if (Math.abs(x) + rad > plate.size[0] / 2 - 0.06 * L) continue;
      if (Math.abs(z) + rad > plate.size[2] / 2 - 0.06 * L) continue;
      const heroClear = heroSeg ? segDistXZ([x, 0, z], heroSeg[0], heroSeg[1]) - rad - 0.17 * L : 1;
      if (heroClear < 0.05 * L) continue;
      let clear = 1e9;
      for (const q of placed) clear = Math.min(clear,
        Math.hypot(x - q.at[0], z - q.at[2]) - rad - Math.max(...partSize(q, L).filter((_, i) => i !== 1)) / 2);
      if (clear < 0.04 * L) continue;
      const balance = -Math.abs(x + (placed.reduce((t, q) => t + q.at[0], 0) || 0));
      const thirds = -Math.min(Math.abs(Math.abs(x) - 0.85 * L), Math.abs(Math.abs(z) - 0.55 * L));
      const quadCount = placed.filter(q => Math.sign(q.at[0] || 1) === Math.sign(x || 1) &&
        Math.sign(q.at[2] || 1) === Math.sign(z || 1)).length;
      const frontRightEmpty = x > 0 && z > 0 && !placed.some(q => q.at[0] > 0 && q.at[2] > 0);
      const score = Math.min(heroClear, 0.42 * L) * 2.2 + Math.min(clear, 0.5 * L) * 1.6
        + (z > 0 ? 0.55 * L : -0.12 * L) - quadCount * 0.42 * L + (frontRightEmpty ? 0.3 * L : 0)
        + balance * 0.25 + thirds * 0.4 - Math.hypot(x, z) * 0.3;
      if (!best || score > best.score) best = { x, z, score: r4(score), heroClear: r4(heroClear) };
    }
    if (!best) throw new Error('arrangement solver: no legal slot for ' + p.id);
    p.at = [best.x, s[1] / 2, best.z];               // exact resting contact
    p.rot = [0, (placed.length * 137.5) % 360, 0];   // golden-angle yaw, flat
    placed.push(p);
    if (p.kind === 'washer') washerStack = p;
    slotLog.push({ id: p.id, at: p.at.map(r4), score: best.score, heroClearanceMm: Math.round(best.heroClear * 1000) });
  }
  log.push(props.length + ' loose props slotted by candidate search (hero clearance, separation, depth layers, balance)');

  // physics safety net: plate + bolt + props (joined nut/wrench ride the bolt)
  const netParts = spec.parts.filter(p => p.role !== 'hero' || p.kind === 'bolt');
  const { bodies } = bodiesFor(Object.assign({}, spec, { parts: netParts }), L);
  const repair = physics.autoRepair(bodies, { groundY: -plate.size[1] });
  const boltBefore = bolt && bolt.at.slice();
  for (const b of repair.bodies) {
    const p = spec.parts.find(q => q.id === b.id);
    if (p && p.role !== 'surface') p.at = b.pos.slice();
  }
  if (bolt && boltBefore && len(sub(bolt.at, boltBefore)) > 1e-6) {
    const delta = sub(bolt.at, boltBefore);
    for (const p of spec.parts) if (/^(threadedOn|grips):/.test(p.relation || '')) {
      p.at = add(p.at, delta);
      if (p.extentPoints) p.extentPoints = p.extentPoints.map(pt => add(pt, delta));
      if (p.handleEnd) p.handleEnd = add(p.handleEnd, delta);
    }
    log.push('physics autoRepair nudged the assembly; joined parts rode along rigidly');
  }
  const proof = physics.analyze(repair.bodies, { groundY: -plate.size[1], floatingTolerance: 0.004 });
  log.push('physics proof after arrangement: score ' + proof.score + ', floating ' + proof.floating.length +
    ', interpenetrations ' + proof.interpenetrations.length + ', maxPenetration ' + proof.maxPenetration + 'm');
  return { spec, log, scaleCorrections, slots: slotLog,
    physics: { before: repair.before, after: proof, moved: repair.moved } };
}

/* ------------------------- auto camera -------------------------
 * Hero-angle search over azimuth x elevation x focal x distance x
 * look-offset x aperture. Every candidate is scored on measured
 * projection: hero fill, frame margins (nothing cropped), rule-of-thirds,
 * prop occlusion of the hero, bolt-axis screen length (no foreshortened
 * hero), elevation sanity, and DOF depth spread. The small model never
 * picks a camera again. */
function solveCamera(specIn) {
  const spec = normalize(specIn), L = heroLength(spec);
  const hero = spec.parts.filter(p => p.role === 'hero');
  const centroid = hero.length
    ? scale3(hero.reduce((t, p) => add(t, p.at), [0, 0, 0]), 1 / hero.length) : [0, 0.1 * L, 0];
  const pts = spec.parts.filter(p => p.role !== 'surface').flatMap(p => partCorners(p, L));
  const R = Math.max(...pts.map(pt => len(sub(pt, centroid))), 0.2 * L);
  const bolt = spec.parts.find(p => p.kind === 'bolt');
  let best = null, evaluated = 0;
  const results = [];
  for (let az = -8; az <= 48; az += 4) for (let el = 14; el <= 46; el += 4)
  for (const fov of [32, 36, 40, 44]) for (const distMul of [0.6, 0.68, 0.76, 0.84, 0.93])
  for (const lookOff of [[0, 0], [-0.10, 0.05], [0.10, -0.03], [-0.05, -0.06]]) {
    const hfov = 2 * Math.atan(Math.tan(deg(fov) / 2) * 16 / 9);
    const D = R / Math.tan(Math.min(deg(fov), hfov) / 2) * distMul;
    const dir = [Math.sin(deg(az)) * Math.cos(deg(el)), Math.sin(deg(el)), Math.cos(deg(az)) * Math.cos(deg(el))];
    const look = add(centroid, [lookOff[0] * L, lookOff[1] * L, 0]);
    const cam = { at: add(look, scale3(dir, D)), look, fov };
    const fs = frameStats(spec, cam, L);
    evaluated++;
    // hard reject: hero cropped or behind camera
    if (fs.hero.behind || fs.hero.minX < -0.97 || fs.hero.maxX > 0.97 ||
        fs.hero.minY < -0.97 || fs.hero.maxY > 0.97) continue;
    const fill = fs.hero.h / 2;                       // fraction of frame height
    const fillScore = 1 - Math.min(1, Math.abs(fill - 0.74) / 0.3);
    const margin = Math.min(1 - Math.abs(fs.hero.minX), 1 - Math.abs(fs.hero.maxX),
      1 - Math.abs(fs.hero.minY), 1 - Math.abs(fs.hero.maxY));
    const marginScore = clamp(margin / 0.09, 0, 1);
    const thirdsD = Math.min(...[[1/3,1/3],[-1/3,1/3],[1/3,-1/3],[-1/3,-1/3],[0,0.08]]
      .map(([tx, ty]) => Math.hypot(fs.hero.cx - tx, fs.hero.cy - ty)));
    const thirdsScore = 1 - Math.min(1, thirdsD / 0.55);
    const occScore = 1 - Math.min(1, fs.occlusion / 0.30);
    let axisScore = 0.7;
    if (bolt && bolt.axis) {
      const ph = project(cam, bolt.axis.head), pt = project(cam, bolt.axis.tip);
      axisScore = clamp(Math.hypot(pt.x - ph.x, pt.y - ph.y) / 1.35, 0, 1);
    }
    const elScore = 1 - Math.min(1, Math.abs(el - 30) / 16);
    const propCrop = fs.props && (fs.props.minX < -1 || fs.props.maxX > 1 ||
      fs.props.minY < -1 || fs.props.maxY > 1) ? 0.78 : 1;
    const azScore = 1 - Math.min(1, Math.abs(az - 24) / 26); // off-axis: handle faces + modelling, never flat-on
    const score = (fillScore * 0.28 + marginScore * 0.1 + thirdsScore * 0.1 +
      occScore * 0.12 + axisScore * 0.16 + elScore * 0.12 + azScore * 0.12) * propCrop;
    results.push({ az, el, fov, D: r4(D), lookOff, score: r4(score),
      breakdown: { fill: r3(fill), margin: r3(margin), thirds: r3(thirdsScore),
        occlusion: fs.occlusion, axis: r3(axisScore) }, cam });
  }
  results.sort((a, b) => b.score - a.score);
  best = results[0];
  if (!best) throw new Error('camera solver: no uncropped candidate');
  // aperture by subject scale + measured depth spread: foreground props
  // should soften, hero stays tack sharp. Aperture is lens diameter (m).
  const focus = len(sub(best.cam.at, best.cam.look));
  const depths = pts.map(pt => project(best.cam, pt).depth);
  const spread = Math.max(...depths) - Math.min(...depths);
  let aperture = clamp(0.052 * L, 0.007, 0.018);
  const blur = aperture * spread / Math.max(1e-6, focus * focus) * 90;
  if (blur > 1.9) aperture *= 1.9 / blur;
  const cam = { at: best.cam.at.map(r4), look: best.cam.look.map(r4), fov: best.fov,
    aperture: r4(aperture), focus: r4(focus), azimuthDeg: best.az, elevationDeg: best.el,
    distance: best.D, score: best.score, breakdown: best.breakdown,
    candidatesEvaluated: evaluated, candidatesKept: results.length,
    runnerUp: results[1] ? { az: results[1].az, el: results[1].el, fov: results[1].fov, score: results[1].score } : null };
  return cam;
}

/* ------------------------- auto lighting -------------------------
 * One light story per scene, chosen by mood, built around the solved
 * camera so modelling always works: softbox key, strip rim (the long
 * reflection that makes metal read as metal), top fill, warm practical.
 * Power is solved from subject scale to a photographic exposure target;
 * contrast ratio is a mood decision, not an accident. */
const RIGS = {
  dramaticStudio: { story: 'dark cyclorama, big softbox key upper-left, cool strip rim, faint warm practical — product-macro drama',
    backdrop: 'backdropCharcoal', world: { color: [0.13, 0.14, 0.17], strength: 0.55 },
    exposureTarget: 44, contrast: 4.2, lights: [
      { role: 'key', type: 'area', azOff: -52, el: 52, distMul: 3.4, size: [2.6, 1.3], share: 1.0, color: [1, 0.96, 0.90] },
      { role: 'rim', type: 'area', azOff: 68, el: 30, distMul: 3.0, size: [0.28, 2.4], share: 0.55, color: [0.85, 0.92, 1] },
      { role: 'top', type: 'area', azOff: 6, el: 78, distMul: 3.2, size: [1.8, 1.8], share: 0.38, color: [0.95, 0.97, 1] },
      { role: 'practical', type: 'point', azOff: -115, el: 16, distMul: 2.6, share: 0.10, color: [1, 0.78, 0.52], radius: 0.06 },
    ] },
  brightProduct: { story: 'bright seamless, huge soft key, gentle fill, clean catalogue light',
    backdrop: 'backdropBright', world: { color: [0.75, 0.78, 0.82], strength: 0.8 },
    exposureTarget: 58, contrast: 2.0, lights: [
      { role: 'key', type: 'area', azOff: -38, el: 55, distMul: 3.6, size: [3.2, 2.0], share: 1.0, color: [1, 0.98, 0.94] },
      { role: 'fill', type: 'area', azOff: 45, el: 35, distMul: 3.4, size: [2.2, 1.6], share: 0.5, color: [0.92, 0.95, 1] },
      { role: 'top', type: 'area', azOff: 0, el: 80, distMul: 3.4, size: [2.4, 2.4], share: 0.45, color: [1, 1, 1] },
      { role: 'rim', type: 'area', azOff: 95, el: 40, distMul: 3.0, size: [0.4, 2.2], share: 0.35, color: [0.9, 0.94, 1] },
    ] },
  goldenWorkshop: { story: 'low warm window sun, cool bounce, dust-in-the-light workshop',
    backdrop: 'backdropCharcoal', world: { color: [0.22, 0.19, 0.16], strength: 0.6 },
    exposureTarget: 48, contrast: 3.4, lights: [
      { role: 'key', type: 'area', azOff: -64, el: 26, distMul: 3.8, size: [2.0, 1.4], share: 1.0, color: [1, 0.80, 0.55] },
      { role: 'fill', type: 'area', azOff: 50, el: 42, distMul: 3.4, size: [2.0, 1.6], share: 0.30, color: [0.75, 0.85, 1] },
      { role: 'top', type: 'area', azOff: -10, el: 72, distMul: 3.4, size: [1.6, 1.6], share: 0.28, color: [1, 0.92, 0.82] },
      { role: 'practical', type: 'point', azOff: 120, el: 20, distMul: 2.8, share: 0.12, color: [1, 0.70, 0.42], radius: 0.05 },
    ] },
  studioHero: { story: 'neutral three-point studio hero: warm key, cool fill, rim',
    backdrop: 'backdropCharcoal', world: { color: [0.20, 0.22, 0.26], strength: 0.65 },
    exposureTarget: 50, contrast: 2.8, lights: [
      { role: 'key', type: 'area', azOff: -45, el: 50, distMul: 3.5, size: [2.6, 1.6], share: 1.0, color: [1, 0.95, 0.88] },
      { role: 'fill', type: 'area', azOff: 48, el: 34, distMul: 3.4, size: [2.0, 1.6], share: 0.36, color: [0.82, 0.90, 1] },
      { role: 'rim', type: 'area', azOff: 105, el: 44, distMul: 3.1, size: [0.35, 2.4], share: 0.5, color: [0.9, 0.94, 1] },
      { role: 'top', type: 'area', azOff: 0, el: 78, distMul: 3.3, size: [1.8, 1.8], share: 0.34, color: [0.96, 0.97, 1] },
    ] },
};
function selectRig(mood, intent) {
  const t = (String(mood || '') + ' ' + String(intent || '')).toLowerCase();
  if (/noir|dramatic|dark|moody|cinematic/.test(t)) return 'dramaticStudio';
  if (/bright|clean|catalogue|catalog|daylight|white/.test(t)) return 'brightProduct';
  if (/golden|warm|sunset|workshop|window/.test(t)) return 'goldenWorkshop';
  return 'studioHero';
}
function solveLighting(specIn, cam) {
  const spec = normalize(specIn), L = heroLength(spec);
  const rigName = selectRig(spec.mood, spec.intent), rig = RIGS[rigName];
  const hero = spec.parts.filter(p => p.role === 'hero');
  const centroid = hero.length ? scale3(hero.reduce((t, p) => add(t, p.at), [0, 0, 0]), 1 / hero.length) : [0, 0, 0];
  const R = Math.max(0.55 * L, ...spec.parts.filter(p => p.role !== 'surface')
    .flatMap(p => partCorners(p, L)).map(pt => len(sub(pt, centroid))));
  const camAz = cam && cam.azimuthDeg !== undefined ? cam.azimuthDeg : 24;
  const lights = rig.lights.map(l => {
    const az = deg(camAz + l.azOff), el = deg(l.el), D = l.distMul * R;
    const at = add(centroid, [Math.sin(az) * Math.cos(el) * D, Math.sin(el) * D, Math.cos(az) * Math.cos(el) * D]);
    return { role: l.role, type: l.type, at: at.map(r4), look: centroid.map(r4),
      size: l.size ? l.size.map(s => r4(s * R)) : undefined,
      color: l.color, share: l.share, radius: l.radius ? r4(l.radius * R) : undefined, power: 0 };
  });
  // solve absolute power: exposure = sum(power/d^2) hits the mood target
  let denom = 0;
  for (const l of lights) { const d = len(sub(l.at, centroid)); denom += l.share / (d * d); }
  const scale = rig.exposureTarget / denom;
  for (const l of lights) { l.power = r3(l.share * scale); delete l.share; }
  const key = lights.find(l => l.role === 'key'), fill = lights.find(l => l.role === 'fill' || l.role === 'top');
  return { rig: rigName, story: rig.story, backdrop: rig.backdrop, world: rig.world,
    lights, exposureTarget: rig.exposureTarget,
    contrastKeyFill: fill ? r3(key.power / fill.power) : null, subjectRadius: r4(R) };
}

/* ----------------- auto material / detail escalation ----------------- */
function escalateMaterials(specIn) {
  const spec = normalize(specIn), L = heroLength(spec), log = [];
  for (const p of spec.parts) {
    const esc = escalateMaterial(p);
    if (p.material !== esc.name) log.push({ id: p.id, from: p.material || p.color || 'bare colour', to: esc.name, why: esc.why });
    p.material = esc.name;
    const s = partSize(p, L);
    const bev = physics.autoBevelParams({ size: s });
    p.bevel = clamp(bev.bevelRadius, 0.0006, 0.012);
    if (HARDWARE.includes(p.kind)) p.detail = true;
  }
  // micro-detail props the engine adds because reality has them
  spec.addedDetail = [
    'counterbored mounting holes in the plate corners',
    'oil sheen patches where the assembly was worked on',
    'curled metal shavings near the nut',
    'engraved size marking on the wrench handle',
    'real helical V-thread, washer face and chamfered tip on the bolt',
    'through-bore with countersink chamfers on every nut',
    'cyclorama backdrop (no void gradient, no floating plate)',
  ];
  return { spec, log };
}

/* ------------------------- the director loop -------------------------
 * Detect -> repair one stage -> re-detect, until the gate passes or
 * maxRounds. Stages are ordered by dependency: arrangement (contact,
 * scale, composition) -> materials -> camera -> lighting -> verify.
 * A stage only runs if its defect categories are still open. */
function direct(specIn, opts) {
  opts = opts || {};
  const maxRounds = opts.maxRounds || 5;
  const gateScore = opts.gateScore || 92;
  let spec = normalize(specIn);
  const before = detectDefects(spec);
  const rounds = [], stages = {};
  let current = before, round = 0;
  const gate = d => d.scores.overall >= gateScore && d.counts.critical === 0 && d.counts.major === 0;
  const runStage = (name, fn) => {
    round++;
    const pre = current;
    const out = fn(spec);
    spec = out.spec || spec;
    if (out.record) stages[name] = out.record;
    current = detectDefects(spec);
    rounds.push({ round, stage: name,
      defectsBefore: pre.defects.length, defectsAfter: current.defects.length,
      criticalBefore: pre.counts.critical, criticalAfter: current.counts.critical,
      scoreBefore: pre.scores.overall, scoreAfter: current.scores.overall });
  };
  if (!gate(current) && round < maxRounds) runStage('arrangement', s => {
    const r = arrange(s); return { spec: r.spec, record: { log: r.log, scaleCorrections: r.scaleCorrections,
      slots: r.slots, physicsAfter: { score: r.physics.after.score, ok: r.physics.after.ok,
        floating: r.physics.after.floating.length, interpenetrations: r.physics.after.interpenetrations.length,
        maxPenetration: r.physics.after.maxPenetration }, movedByPhysics: r.physics.moved } };
  });
  if (!gate(current) && round < maxRounds) runStage('materials', s => {
    const r = escalateMaterials(s); return { spec: r.spec, record: { escalations: r.log, addedDetail: r.spec.addedDetail } };
  });
  if (!gate(current) && round < maxRounds) runStage('camera', s => {
    const cam = solveCamera(s); const sp = clone(s); sp.camera = cam;
    return { spec: sp, record: cam };
  });
  if (!gate(current) && round < maxRounds) runStage('lighting', s => {
    const rig = solveLighting(s, s.camera); const sp = clone(s);
    sp.lights = rig.lights; sp.backdrop = rig.backdrop; sp.world = rig.world;
    sp.environment = { ambient: 0.12 };
    return { spec: sp, record: rig };
  });
  // verify / micro-repair rounds: re-slot + re-search if anything remains
  while (!gate(current) && round < maxRounds) {
    const pre = current;
    const r = arrange(spec); spec = r.spec;
    const m = escalateMaterials(spec); spec = m.spec;
    spec.camera = solveCamera(spec);
    const rig = solveLighting(spec, spec.camera);
    spec.lights = rig.lights; spec.backdrop = rig.backdrop; spec.world = rig.world;
    current = detectDefects(spec); round++;
    rounds.push({ round, stage: 'verify-repair', defectsBefore: pre.defects.length,
      defectsAfter: current.defects.length, criticalBefore: pre.counts.critical,
      criticalAfter: current.counts.critical, scoreBefore: pre.scores.overall, scoreAfter: current.scores.overall });
    if (current.defects.length >= pre.defects.length) break;   // no progress: report honestly
  }
  const report = {
    director: 'FORGE Perfection Director v' + VERSION, scene: spec.name, intent: spec.intent,
    mood: spec.mood, heroLengthM: heroLength(spec),
    before: { defects: before.defects, counts: before.counts, byCategory: before.byCategory,
      scores: before.scores, physics: before.physics, exposure: before.exposure },
    after: { defects: current.defects, counts: current.counts, byCategory: current.byCategory,
      scores: current.scores, physics: current.physics, exposure: current.exposure },
    rounds, stages, gate: { score: gateScore, passed: gate(current),
      rule: 'overall >= ' + gateScore + ' and zero critical and zero major defects' },
    directedParts: spec.parts.map(p => ({ id: p.id, kind: p.kind, role: p.role, at: p.at.map(r4),
      rot: p.rot, material: p.material, bevel: p.bevel && r4(p.bevel),
      r: p.r && r4(p.r), length: p.length && r4(p.length), size: p.size && p.size.map(r4) })),
  };
  return { spec, report };
}

/* ------------------------- Bob compile: AFTER -------------------------
 * Detailed generators per kind: the detail a small model cannot author
 * (helical thread, countersunk bore, lofted spanner, counterbored plate,
 * oil, shavings, engraving, cyclorama) is emitted by the engine from the
 * arranged transforms. Generic parts go through hyperreal.compilePart. */
const bv = p => '(' + toBob(p).join(', ') + ')';
const tup = a => '(' + a.map(r4).join(', ') + ')';
function compileAfter(specIn, opts) {
  opts = opts || {};
  const spec = normalize(specIn), L = heroLength(spec);
  const plate = spec.parts.find(p => p.role === 'surface');
  const bolt = spec.parts.find(p => p.kind === 'bolt');
  const yaw = bolt && bolt.axis ? bolt.axis.yawDeg : 18;
  const lines = ['# FORGE Perfection Director v' + VERSION + ' compile: ' + spec.name,
    '# intent in, craft out: arrangement/camera/lighting/materials solved by the engine',
    'smooth(35)', ''];
  const nutDef = (name, r, h, holeR) => [
    name + ' = polygon(6, ' + r4(r) + ', ' + r4(h) + ') | bevel(all, ' + r4(0.016 * L) + ', segs=2)',
    name + ' = ' + name + ' | cut(cyl(' + r4(holeR) + ', ' + r4(h * 1.7) + ', segs=48))',
    name + ' = ' + name + ' | cut(cone(' + r4(holeR) + ', ' + r4(holeR + 0.034 * L) + ', ' + r4(0.034 * L) + ', segs=48) | move(0, 0, ' + r4(h / 2 - 0.017 * L) + '))',
    name + ' = ' + name + ' | cut(cone(' + r4(holeR + 0.034 * L) + ', ' + r4(holeR) + ', ' + r4(0.034 * L) + ', segs=48) | move(0, 0, ' + r4(-h / 2 + 0.017 * L) + '))',
  ];
  // plate with counterbored holes + oil
  const pw = plate.size[0], pd = plate.size[2], ph = plate.size[1];
  const hx = pw / 2 - 0.42 * L, hy = pd / 2 - 0.34 * L;
  lines.push('_holes = [(x, y) for x in (' + r4(-hx) + ', ' + r4(hx) + ') for y in (' + r4(-hy) + ', ' + r4(hy) + ')]');
  lines.push('_plate = box(' + r4(pw) + ', ' + r4(pd) + ', ' + r4(ph) + ', z0=' + r4(-ph) + ') | bevel(all, ' + r4(0.018 * L) + ', segs=2)');
  lines.push('_plate = _plate | cut(join([cyl(' + r4(0.05 * L) + ', ' + r4(ph * 2) + ', segs=32, at=(x, y, 0)) for (x, y) in _holes]))');
  lines.push('_plate = _plate | cut(join([cone(' + r4(0.05 * L) + ', ' + r4(0.088 * L) + ', ' + r4(0.045 * L) + ', segs=32) | move(x, y, ' + r4(-0.028 * L) + ') for (x, y) in _holes]))');
  lines.push('plate = _plate | ' + bobMaterial(plate.material || 'scarredPlate'));
  const nutPart = spec.parts.find(p => /^threadedOn:/.test(p.relation || ''));
  if (nutPart) {
    const nb = toBob(nutPart.at);
    const lobes = [[0.13, 1.7, 0.7, 18, -0.24, 0.22], [0.09, 1.3, 0.9, -24, -0.1, 0.3],
      [0.08, 1.5, 0.65, 42, 0.3, -0.16], [0.055, 1.2, 0.85, 8, 0.42, -0.05], [0.05, 1.4, 0.7, -38, -0.38, 0.12]];
    lines.push('oil = join([' + lobes.map(q => 'cyl(' + r4(q[0] * L) + ', 0.0011, segs=36) | scale(' + q[1] + ', ' + q[2] +
      ', 1) | rot(0, 0, ' + q[3] + ') | move(' + r4(nb[0] + q[4] * L) + ', ' + r4(nb[1] + q[5] * L) + ', 0.0004)').join(', ') +
      ']) | ' + EXTENDED_MATERIALS.oilSheen);
  }
  for (const p of spec.parts) {
    if (p.role === 'surface') continue;
    const mat = ' | ' + bobMaterial(p.material || escalateMaterial(p).name);
    if (p.kind === 'bolt') {
      const c = CANON.bolt, headH = c.headH * L, pitch = c.threadPitch * L;
      const turns = Math.floor(0.60 * L / pitch);
      const headBack = sub(p.axis.head, scale3(p.axis.dir, headH / 2));
      lines.push('_head = polygon(6, ' + r4(p.headR) + ', ' + r4(headH) + ') | bevel(all, ' + r4(0.016 * L) + ', segs=2) | move(0, 0, ' + r4(headH / 2) + ')');
      lines.push('_wface = cyl(' + r4(p.headR * 0.88) + ', ' + r4(0.02 * L) + ', segs=48) | move(0, 0, ' + r4(headH + 0.01 * L) + ')');
      lines.push('_shank = cyl(' + r4(p.r) + ', ' + r4(L - headH) + ', segs=64) | move(0, 0, ' + r4(headH + (L - headH) / 2) + ')');
      lines.push('_thread = thread(' + r4(p.r * 0.86) + ', ' + r4(p.r * 1.07) + ', pitch=' + r4(pitch) + ', turns=' + turns + ', segs=56) | align_z0(' + r4(headH + 0.32 * L) + ')');
      lines.push('_tip = cone(' + r4(p.r) + ', ' + r4(p.r * 0.25) + ', ' + r4(0.07 * L) + ', segs=48) | move(0, 0, ' + r4(L - 0.035 * L) + ')');
      lines.push(p.id + ' = join(_head, _wface, _shank, _thread, _tip) | rot(0, 0, 30) | rot(0, 90, 0) | rot(0, 0, ' + r4(-yaw) + ') | move' + bv(headBack) + mat);
    } else if (p.kind === 'nut' && /^threadedOn:/.test(p.relation || '')) {
      lines.push(...nutDef('_nut', p.r, p.h, p.holeR || CANON.nut.holeR * L));
      lines.push(p.id + ' = _nut | rot(0, 0, 30) | rot(0, 90, 0) | rot(0, 0, ' + r4(-yaw) + ') | move' + bv(p.at) + mat);
    } else if (p.kind === 'nut') {
      lines.push(...nutDef('_' + p.id, p.r, p.h, p.holeR || CANON.nut.holeR * L));
      lines.push(p.id + ' = _' + p.id + ' | rot(0, 0, ' + r4(p.rot[1]) + ') | move' + bv(p.at) + mat);
    } else if (p.kind === 'wrench') {
      const c = CANON.wrench, alpha = p.rot[2], lenW = p.length;
      lines.push('_ring = cyl(' + r4(p.ringR) + ', ' + r4(0.135 * L) + ', segs=72) | bevel(all, ' + r4(0.02 * L) + ', segs=3) | cut(polygon(12, ' + r4(CANON.nut.r * L * 1.04) + ', ' + r4(0.2 * L) + ') | rot(0, 0, 15))');
      const sec = (z, hw, ht) => '(' + r4(z) + ', [(-' + r4(hw) + ', -' + r4(ht * 0.55) + '), (-' + r4(hw * 0.55) + ', -' + r4(ht) + '), (' + r4(hw * 0.55) + ', -' + r4(ht) + '), (' + r4(hw) + ', -' + r4(ht * 0.55) + '), (' + r4(hw) + ', ' + r4(ht * 0.55) + '), (' + r4(hw * 0.55) + ', ' + r4(ht) + '), (-' + r4(hw * 0.55) + ', ' + r4(ht) + '), (-' + r4(hw) + ', ' + r4(ht * 0.55) + ')])';
      lines.push('_handle = loft([' + sec(0.04 * L, 0.105 * L, 0.045 * L) + ', ' + sec(0.3 * lenW, 0.075 * L, 0.036 * L) + ', ' + sec(0.62 * lenW, 0.064 * L, 0.033 * L) + ', ' + sec(0.9 * lenW, 0.078 * L, 0.036 * L) + ', ' + sec(0.98 * lenW, 0.09 * L, 0.038 * L) + '], segs=8) | rot(0, 90, 0)');
      lines.push('_panel = box(' + r4(0.42 * lenW) + ', ' + r4(0.008 * L) + ', ' + r4(0.085 * L) + ') | move(' + r4(0.6 * lenW) + ', ' + r4(0.036 * L) + ', 0)');
      lines.push('_small = torus(' + r4(c.smallRingR * L) + ', ' + r4(c.ringTube * 0.72 * L) + ', segs=56, rings=16) | scale(1.12, 0.9, 0.55) | move(' + r4(lenW) + ', 0, 0)');
      lines.push('_wrench = join(_ring, _handle, _small)');
      const wAt = bolt && bolt.axis ? add(p.at, scale3(bolt.axis.dir, 0.035 * L)) : p.at;
      lines.push(p.id + ' = _wrench | rot(0, 0, ' + r4(alpha) + ') | rot(0, 90, 0) | rot(0, 0, ' + r4(-yaw) + ') | move' + bv(wAt) + mat);
      lines.push('marking = text3d("24", size=' + r4(0.11 * L) + ', depth=' + r4(0.006 * L) + ') | rot(0, 0, -90) | move(' +
        r4(0.60 * lenW) + ', 0, ' + r4(0.040 * L) + ') | rot(0, 0, ' + r4(alpha) + ') | rot(0, 90, 0) | rot(0, 0, ' + r4(-yaw) +
        ') | move' + bv(wAt) + ' | mat("engrave", color=(0.22, 0.23, 0.25), metallic=0.9, roughness=0.5)');
    } else if (p.kind === 'washer') {
      lines.push(p.id + ' = pipe(' + r4(p.r) + ', ' + r4(p.holeR || CANON.washer.holeR * L) + ', ' + r4(p.h) +
        ', segs=64) | bevel(all, ' + r4(0.008 * L) + ', segs=2) | rot(0, 0, ' + r4(p.rot[1]) + ') | move' + bv(p.at) + mat);
    } else if (p.kind === 'gear') {
      lines.push('_' + p.id + ' = join(gear(' + (p.teeth || CANON.gear.teeth) + ', module=' + r4(2 * p.r / (p.teeth || 18) * 0.94) +
        ', h=' + r4(p.h) + ', bore=' + r4(p.r * 0.42) + '), pipe(' + r4(p.r * 0.62) + ', ' + r4(p.r * 0.42) + ', ' + r4(p.h * 1.45) + ', segs=48) | bevel(all, ' + r4(0.008 * L) + ', segs=2))');
      lines.push(p.id + ' = _' + p.id + ' | rot(0, 0, ' + r4(p.rot[1]) + ') | move' + bv(p.at) + mat);
    } else {
      const s = partSize(p, L);
      lines.push(hyperreal.compilePart({ id: p.id, type: p.kind === 'cylinder' ? 'cylinder' : p.kind,
        size: [s[0], s[2], s[1]], r: p.r, h: p.h || s[1], R: p.R, ro: p.ro, ri: p.ri,
        at: toBob(p.at), rot: [0, 0, p.rot[1]], bevel: p.bevel, material: p.material }));
    }
  }
  if (nutPart) {
    const nb = toBob(nutPart.at);
    lines.push('shavings = join([arc_tube((0, 0, 0), ' + r4(0.020 * L) + ' + ' + r4(0.010 * L) + ' * rand(i), start=0, end=200 + 120 * rand(i, seed=2), r=' + r4(0.0032 * L) + ') |');
    lines.push('  rot(90 * rand(i, seed=3), 0, 360 * rand(i, seed=4)) | move(' + r4(nb[0] - 0.55 * L) + ' + ' + r4(1.15 * L) +
      ' * rand(i, seed=5), ' + r4(nb[1] - 0.45 * L) + ' + ' + r4(0.85 * L) + ' * rand(i, seed=6), ' + r4(0.004 * L) + ')');
    lines.push('  for i in range(8)]) | ' + bobMaterial('zincBolt'));
  }
  // cyclorama: floor meets the plate bottom exactly, curve rises behind
  const floorZ = -ph - 0.001, curveY = pd / 2 + 0.55 * L, rad = 0.95 * L + 0.25;
  const prof = [[-3.2, 0], [curveY, 0]];
  for (let a = 5; a <= 90; a += 5) prof.push([curveY + rad * Math.sin(deg(a)), rad - rad * Math.cos(deg(a))]);
  prof.push([curveY + rad, 2.4], [curveY + rad + 0.06, 2.4], [curveY + rad + 0.06, rad]);
  for (let a = 85; a >= 0; a -= 5) prof.push([curveY + (rad + 0.06) * Math.sin(deg(a)), (rad + 0.06) - (rad + 0.06) * Math.cos(deg(a)) - 0.06]);
  prof.push([-3.2, -0.06]);
  lines.push('_prof = [' + prof.map(q => '(' + r4(q[0]) + ', ' + r4(q[1]) + ')').join(', ') + ']');
  lines.push('backdrop = extrude2d(_prof, -3.2, 3.2) | rot(90, 0, 90) | move(0, 0, ' + r4(floorZ) + ') | ' +
    bobMaterial(spec.backdrop || 'backdropCharcoal'));
  for (const l of spec.lights || []) {
    if (l.type === 'area') lines.push('light("area", at=' + bv(l.at) + ', look=' + bv(l.look) +
      ', size=' + tup(l.size) + ', power=' + l.power + ', color=' + tup(l.color) + ')');
    else lines.push('light("point", at=' + bv(l.at) + ', power=' + l.power + ', color=' + tup(l.color) +
      (l.radius ? ', radius=' + l.radius : '') + ')');
  }
  const w = spec.world || { color: [0.16, 0.17, 0.2], strength: 0.6 };
  lines.push('world(color=' + tup(w.color) + ', strength=' + w.strength + ')');
  const cam = spec.camera;
  lines.push('camera(' + bv(cam.at) + ', ' + bv(cam.look) + ', fov=' + cam.fov +
    ', aperture=' + cam.aperture + ', focus=' + cam.focus + ')');
  lines.push('render(size=(' + (opts.size || [1920, 1080]).join(', ') + '), spp=' + (opts.spp || 28) +
    ', bounces=' + (opts.bounces || 7) + ', denoise=true, tonemap="aces", lens=0.45, bloom=0.18, ground=false)');
  return lines.join('\n') + '\n';
}

/* ------------------------- Bob compile: BEFORE -------------------------
 * The naive spec compiled literally: flat colours, solid nut, smooth
 * shank, no bevels, naive camera, one dim point light. Nothing fixed,
 * nothing hidden — this is what the small model actually asked for. */
function compileBefore(specIn, opts) {
  opts = opts || {};
  const spec = normalize(specIn), L = heroLength(spec);
  const lines = ['# naive spec as-is: flat colour, no bevel, no detail, naive camera/light', 'smooth(35)'];
  const flat = p => ' | mat(color="' + (p.color || '#999999') + '", roughness=0.95)';
  for (const p of spec.parts) {
    const s = partSize(p, L);
    if (p.kind === 'plate') lines.push(p.id + ' = box(' + r4(s[0]) + ', ' + r4(s[2]) + ', ' + r4(s[1]) + ') | move' + bv(p.at) + flat(p));
    else if (p.kind === 'bolt') lines.push(p.id + ' = join(polygon(6, ' + r4((p.r || 0.02) * 1.7) + ', ' + r4(0.035) +
      '), cyl(' + r4(p.r || 0.02) + ', ' + r4(p.length || L) + ', segs=32) | move(0, 0, ' + r4((p.length || L) / 2) +
      ')) | rot(0, ' + r4(90 - (p.rot[2] || 0)) + ', 0) | rot(0, 0, ' + r4(-(p.rot[1] || 0)) + ') | move' + bv(p.at) + flat(p));
    else if (p.kind === 'nut') lines.push(p.id + ' = polygon(6, ' + r4(p.r || 0.04) + ', ' + r4(p.h || 0.03) +
      ') | rot(' + r4(p.rot[0]) + ', 0, ' + r4(p.rot[2]) + ') | move' + bv(p.at) + flat(p));
    else if (p.kind === 'wrench') lines.push(p.id + ' = join(torus(' + r4(0.045) + ', 0.012, segs=32) | scale(1, 1, 0.6), box(' +
      r4(p.length || 0.16) + ', 0.035, 0.012) | move(' + r4((p.length || 0.16) / 2) + ', 0, 0)) | rot(0, 0, ' +
      r4(p.rot[1]) + ') | move' + bv(p.at) + flat(p));
    else if (p.kind === 'washer') lines.push(p.id + ' = pipe(' + r4(p.r || 0.035) + ', ' + r4((p.r || 0.035) * 0.55) + ', ' +
      r4(p.h || 0.006) + ', segs=40) | rot(' + r4(p.rot[0]) + ', 0, 0) | move' + bv(p.at) + flat(p));
    else if (p.kind === 'gear') lines.push(p.id + ' = cyl(' + r4(p.r || 0.05) + ', ' + r4(p.h || 0.018) + ', segs=36) | move' + bv(p.at) + flat(p));
    else lines.push(p.id + ' = box(' + r4(s[0]) + ', ' + r4(s[2]) + ', ' + r4(s[1]) + ') | move' + bv(p.at) + flat(p));
  }
  for (const l of spec.lights || [])
    lines.push('light("point", at=' + bv(v3(l.at || l.pos)) + ', power=' + (l.power || 5) + ', color=(1, 1, 1))');
  lines.push('world(color=(0.45, 0.45, 0.45), strength=0.9)');
  const cam = spec.camera;
  lines.push('camera(' + bv(cam.at) + ', ' + bv(cam.look) + ', fov=' + (cam.fov || 50) +
    ', aperture=0.001, focus=' + r4(len(sub(cam.at, cam.look))) + ')');
  lines.push('render(size=(' + (opts.size || [1920, 1080]).join(', ') + '), spp=' + (opts.spp || 4) +
    ', bounces=4, denoise=true, tonemap="aces", ground=false)');
  return lines.join('\n') + '\n';
}

/* ------------------------- proof runner + CLI ------------------------- */
function proof(specFile, outDir, opts) {
  opts = opts || {};
  const raw = fs.readFileSync(specFile, 'utf8');
  const spec = JSON.parse(raw);
  const t0 = Date.now();
  const { spec: directed, report } = direct(spec, opts);
  const directSeconds = (Date.now() - t0) / 1000;
  fs.mkdirSync(outDir, { recursive: true });
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'forge-perfection-'));
  const beforePipe = path.join(tmp, 'before.pipe'), afterPipe = path.join(tmp, 'after.pipe');
  fs.writeFileSync(beforePipe, compileBefore(spec, { size: [1920, 1080], spp: 4 }));
  fs.writeFileSync(afterPipe, compileAfter(directed, { size: [1920, 1080], spp: opts.spp || 28 }));
  const beforePng = path.join(outDir, 'director-before.png');
  const afterPng = path.join(outDir, 'director-after.png');
  const rb = hyperreal.renderPipe(beforePipe, beforePng, { size: [1920, 1080], spp: 4 });
  const ra = hyperreal.renderPipe(afterPipe, afterPng, { size: [1920, 1080], spp: opts.spp || 28 });
  report.proof = {
    recipeBytes: Buffer.byteLength(raw), directedRecipeBytes: Buffer.byteLength(JSON.stringify(directed)),
    directSeconds: r3(directSeconds),
    before: { png: beforePng, size: '1920x1080', spp: 4, renderSeconds: r3(rb.seconds), log: rb.log },
    after: { png: afterPng, size: '1920x1080', spp: opts.spp || 28, renderSeconds: r3(ra.seconds), log: ra.log },
  };
  return report;
}
const SPEC_TEXT = [
  'FORGE Perfection Director v' + VERSION + ' — semantic intent in, directed realism out.',
  'const D = require("./src/perfection.js");',
  'spec = {name, intent, mood, hero, parts:[{id, kind: bolt|nut|washer|wrench|gear|plate|box|sphere|cylinder,',
  '  role: hero|prop|surface, at:[x,y,z] (Y-up m), length|r|h|size, color, material (naive words ok),',
  '  relation: "threadedOn:bolt" | "grips:nut" | "on:plate"}], camera:{at,look,fov}, lights:[...]}',
  'D.direct(spec) -> {spec: directed, report:{before/after defects+scores, rounds, stages, gate}}',
  'D.detectDefects(spec) / D.arrange(spec) / D.solveCamera(spec) / D.solveLighting(spec, cam)',
  'D.escalateMaterials(spec) / D.compileBefore(spec) / D.compileAfter(directed) -> Bob .pipe text',
  'D.proof("scenes/naive-bad.json", "proofs/v03") -> renders director-before/after.png (1920x1080)',
  'Law: the model supplies intent; the engine arranges, lights, frames, materials and repairs.',
].join('\n');
module.exports = { VERSION, CANON, RIGS, EXTENDED_MATERIALS, normalize, heroLength, partSize,
  detectDefects, estimateExposure, arrange, solveCamera, solveLighting, selectRig,
  escalateMaterial, escalateMaterials, direct, compileBefore, compileAfter, proof, SPEC: SPEC_TEXT };

if (require.main === module) {
  const [cmd, file, outDir] = process.argv.slice(2);
  if (cmd === 'spec') console.log(SPEC_TEXT);
  else if (cmd === 'direct' || cmd === 'check') {
    const spec = JSON.parse(fs.readFileSync(file, 'utf8'));
    const out = cmd === 'check' ? detectDefects(spec) : direct(spec).report;
    console.log(JSON.stringify(out, null, 1));
  } else if (cmd === 'proof') {
    const report = proof(file, outDir || 'proofs/v03');
    console.log(JSON.stringify(report, null, 1));
  } else { console.error('usage: node src/perfection.js spec|check <spec.json>|direct <spec.json>|proof <spec.json> <outDir>'); process.exit(2); }
}
