'use strict';
/* FORGE beauty tier for the universal reality kernel.
 *
 * Daniel's anti-fragmentation correction applies to rendering too: beauty
 * is not a per-example scene (not "the valley scene", not "the cloth
 * macro"). ANY kernel entity — skyscraper, elephant, zorblax, a noun
 * invented five seconds ago — compiles through ONE generic path:
 *
 *   kernel scene (shared grammar: roles + material truth + environment)
 *     -> generic node-type geometry for the path tracer (Bob, MIT,
 *        separate process; FORGE owns semantics and direction)
 *     -> material micro-detail enforced by preset + role (wear, dirt,
 *        rough_var, bump, sheen, subsurface, aniso — bare colour is the
 *        toy failure and never reaches the render)
 *     -> motivated light by medium/viewpoint (physical sky outdoors,
 *        window practical indoors, blue fog + god-light underwater,
 *        cold sun on ice), practicals matched to emissive parts
 *     -> camera anywhere: orbit angle / elevation / distance, DOF,
 *        ACES, bloom, denoise
 *     -> tiers: instant (fast, exists at creation, nobody waits),
 *        draft, final. Same scene every tier, so instant predicts beauty.
 *
 * There are no noun-keyed branches in this file; the test suite asserts
 * it in source. Topology/role/material/medium are the only inputs.
 */
const fs = require('fs');
const path = require('path');
const kernel = require('./reality-kernel.js');
const hyperreal = require('./hyperreal.js');

const num = v => Math.round((+v || 0) * 10000) / 10000;
const vec = v => '(' + v.map(num).join(', ') + ')';
/* FORGE is y-up, camera at +z. Bob is z-up, camera at -y.
 * (x, y, z) -> (x, -z, y): right stays right, up becomes up, toward
 * camera becomes toward camera. Rotations map by the same axis swap. */
const P = p => [p[0], -p[2], p[1]];
const S = s => [s[0], s[2], s[1]];
const R = r => [r[0] || 0, -(r[2] || 0), r[1] || 0]; // conjugation by axis swap: rx->rx, ry->rz, rz->-ry
const hashSeed = s => { let h = 7; for (const c of String(s)) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h % 997; };

/* ---------- material truth -> beauty material (generic by preset) ---- */
const PRESET = {
  skin:       { bob: 'skin',     extra: 'subsurface=0.65, sss_radius=0.004, rough_var=0.45, wear=0.25, dirt=0.35, shader="noise", scale=6, bump=0.85, vary=0.7' },
  leaf:       { bob: 'leaf',     extra: 'subsurface=0.45, shader="noise", scale=9, bump=0.5, rough_var=0.5, vary=0.7' },
  stone:      { bob: 'concrete', extra: 'shader="noise", scale=8, bump=0.7, dirt=0.8, grime=0.6, wear=0.6, rough_var=0.6, vary=0.7' },
  concrete:   { bob: 'concrete', extra: 'shader="noise", scale=10, bump=0.45, dirt=0.65, grime=0.55, wear=0.5, rough_var=0.55, vary=0.5' },
  steel:      { bob: 'steel',    extra: 'aniso=0.7, rough_var=0.45, wear=0.45, dirt=0.35, bump=0.2, shader="noise", scale=18' },
  wood:       { bob: 'walnut',   extra: 'rough_var=0.5, wear=0.5, dirt=0.45, bump=0.4, shader="noise", scale=6, vary=0.5' },
  glass:      { bob: 'glass',    extra: 'rough_var=0.25, dirt=0.2, wear=0.15' },
  clothWhite: { bob: 'fabric',   extra: 'sheen=0.55, rough_var=0.4, wear=0.35, dirt=0.3, bump=0.25, shader="noise", scale=22' },
  clothBlack: { bob: 'fabric',   extra: 'sheen=0.6, rough_var=0.4, wear=0.3, dirt=0.3, bump=0.25, shader="noise", scale=22' },
  water:      { bob: 'water',    extra: 'shader="ripple", scale=5, bump=0.35, rough_var=0.3' },
  emissiveWarm: { bob: 'glass',  extra: 'rough_var=0.2, dirt=0.1' },
  emissiveCool: { bob: 'glass',  extra: 'rough_var=0.2, dirt=0.1' },
};
/* large ground surfaces get real photo maps when present (bob's own
 * example textures, MIT); procedural noise alone reads as wash */
const GROUND_TEX = {
  leaf: ['grass', 'grassfield'], stone: ['rock', 'rock'],
  concrete: ['concrete', 'flagstone'], wood: ['walnut', 'plaster'],
};
function groundTex(preset, tile) {
  const g = GROUND_TEX[preset];
  if (!g) return null;
  const base = 'upstream/bob/examples/textures/' + g[1];
  const root = path.join(__dirname, '..', base + '_diffuse.hdr');
  if (!fs.existsSync(root)) return null;
  return { bob: g[0], args: 'texture="' + base + '_diffuse.hdr", rough_tex="' +
    base + '_rough.hdr", bump_tex="' + base + '_bump.hdr", tscale=' + (tile || 1.35) + ', bump=9' };
}
function bobMaterial(node, entity) {
  const m = (node.material && typeof node.material === 'object') ? node.material
    : { preset: node.material || 'stone' };
  const p = PRESET[m.preset] || PRESET.stone;
  if (entity && entity.features.topology === 'vertical-stack' &&
      ['body', 'skin'].includes(node.role) && ['concrete', 'steel', 'glass', 'stone'].includes(m.preset))
    return 'mat("windows", scale=2.4, bay=0.85, lit=0.32, color=(0.32, 0.34, 0.38), ' +
      'color2=(0.55, 0.68, 0.82), roughness=0.32, metallic=0.25, grime=0.45, dirt=0.4, rough_var=0.4, wear=0.3)';
  if (node.type === 'tree' && !node.material)
    return 'mat("walnut", color=(0.34, 0.24, 0.16), roughness=0.92, shader="noise", scale=7, bump=0.8, dirt=0.5, rough_var=0.6, vary=0.6)';
  const tex = (node.type === 'terrain' || node._groundPatch) ? groundTex(m.preset, node.type === 'terrain' ? 3.4 : 1.7) : null;
  const args = ['"' + (tex ? tex.bob : p.bob) + '"'];
  if (m.color) {
    /* living flesh: pull generic brown toward grey-brown hide truth */
    const flesh = entity && entity.features.agency === 'living' && m.preset === 'skin';
    const mul = flesh ? [0.78, 0.82, 0.9] : [1, 1, 1];
    const k = node.type === 'terrain' && !tex ? 0.8 : 1;
    /* photo map carries the colour; node colour becomes a pale tint */
    args.push('color=' + vec(m.color.map((c, i) => Math.min(1, Math.max(0,
      tex ? 0.92 + c * 0.3 : c * k * mul[i])))));
  }
  if (tex) args.push(tex.args);
  if (m.roughness !== undefined) args.push('roughness=' + num(m.roughness));
  if (m.metalness !== undefined && m.metalness > 0.1) args.push('metallic=' + num(m.metalness));
  if (m.emissive) {
    args.push('emissive=' + vec(m.emissive));
    args.push('emission=' + num(1.05 * (m.emissiveIntensity || 1)));
  }
  if (m.opacity !== undefined && m.opacity < 1) args.push('alpha=' + num(m.opacity));
  /* bob rejects duplicate kwargs: preset extras yield to explicit args */
  const present = new Set(args.join(',').match(/[a-z_]+=/g) || []);
  args.push(p.extra.split(', ').filter(kv => !present.has(kv.split('=')[0] + '=')).join(', '));
  /* role truth: contents get handled wear, environment weathers hardest.
   * Bob rejects duplicate kwargs, so only add keys the preset lacks. */
  const has = k => args.join(',').includes(k + '=');
  if (node.role === 'environment' && !has('dirt')) args.push('dirt=0.85');
  if (node.role === 'environment' && !has('grime')) args.push('grime=0.7');
  if (node.role === 'contents' && !has('wear')) args.push('wear=0.65');
  if (entity && entity.materialTruth && entity.materialTruth.wetness &&
      /darken|absorb|wick|soak/.test(entity.materialTruth.wetness) &&
      ['body', 'skin', 'support'].includes(node.role) && !has('grime'))
    args.push('grime=0.5'); // wetness darkening lives in crevices first
  return 'mat(' + args.join(', ') + ')';
}

/* ---------- generic geometry: node type -> path-tracer shape --------- */
function shapeOf(node, tier) {
  /* tier LOD: instant is the same scene at a fraction of the triangles,
   * so the first beauty frame exists in well under a second */
  const leafScale = tier === 'instant' ? 0.01 : tier === 'draft' ? 0.6 : 1;
  const L = tier === 'instant' ? 0.3 : tier === 'draft' ? 0.72 : 1;
  const sg = n => Math.max(8, Math.round(n * L));
  switch (node.type) {
    case 'sphere':
      return 'sphere(' + num(node.r || 0.5) + ', segs=' + sg(40) + ', rings=' + sg(26) + ')';
    case 'cylinder':
      return 'cyl(' + num(node.r || 0.5) + ', ' + num(node.h || 1) + ', segs=' + sg(44) + ')';
    case 'prism':
      return 'polygon(' + (node.sides || 6) + ', ' + num(node.r || 1) + ', ' +
        num(node.h || 1) + ') | bevel(vertical, 0.03, segs=2)';
    case 'torus':
      return 'torus(' + num(node.R || 1) + ', ' + num(node.r || 0.1) + ', segs=' + sg(56) + ', rings=' + sg(18) + ')';
    case 'capsule': { // cyl + hemispheric ends, axis up before node rot
      const r = node.r || 0.4, len = node.len || 1;
      return 'join(cyl(' + num(r) + ', ' + num(len) + ', segs=' + sg(36) + '), ' +
        'sphere(' + num(r) + ', segs=' + sg(36) + ', rings=' + sg(22) + ') | move(0, 0, ' + num(len / 2) + '), ' +
        'sphere(' + num(r) + ', segs=' + sg(36) + ', rings=' + sg(22) + ') | move(0, 0, ' + num(-len / 2) + '))';
    }
    case 'lathe':
      return 'revolve([' + (node.profile || [[0.01, 0], [1, 0.5], [0.01, 1]])
        .map(pt => '(' + num(Math.max(0.001, pt[0])) + ', ' + num(pt[1]) + ')').join(', ') +
        '], segs=' + sg(48) + ')';
    case 'blob': // organic truth: displaced icosphere, never a smooth ball
      return 'icosphere(' + num(node.r || 0.8) + ', ' + (tier === 'instant' ? 1 : 3) + ') | deform(noise, amount=' +
        num(0.07 + (node.rough || 0.35) * 0.17) + ', scale=1.7, seed=' +
        (node.seed || 3) + ', octaves=' + (tier === 'instant' ? 2 : 4) + ')';
    case 'tube': {
      const pts = (node.points || [[0, 0, 0], [0, 1, 0]]).map(p => vec(P(p))).join(', ');
      const r0 = node.r || 0.08;
      const radii = node.taper
        ? '[' + (node.points || [0, 1]).map((_, i, a) =>
            num(r0 * (1 - (1 - node.taper) * (a.length > 1 ? i / (a.length - 1) : 0)))).join(', ') + ']'
        : num(r0);
      return 'tube([' + pts + '], ' + radii + ', segs=' + sg(18) + ')';
    }
    case 'arch': { // arc + two legs: an opening you can walk through
      const Rr = node.R || 0.9, r = node.r || 0.14, h = node.h || 1;
      return 'join(arc_tube((0, 0, ' + num(h) + '), ' + num(Rr) + ', ' + num(Rr) +
        ', start=0, end=180, r=' + num(r) + '), ' +
        'cyl(' + num(r) + ', ' + num(h) + ', segs=' + sg(20) + ') | move(' + num(-Rr) + ', 0, ' + num(h / 2) + '), ' +
        'cyl(' + num(r) + ', ' + num(h) + ', segs=' + sg(20) + ') | move(' + num(Rr) + ', 0, ' + num(h / 2) + '))';
    }
    case 'gear': {
      const teeth = node.teeth || 14, r = node.r || 0.5;
      return 'gear(' + teeth + ', module=' + num(2 * r / teeth) + ', h=' +
        num(node.h || 0.16) + ', bore=' + num(r * 0.22) + ')';
    }
    case 'cloth': // woven sheet with fold tubes: cloth is geometry
      return 'join(box(' + num(node.w || 1.2) + ', 0.025, ' + num(node.h || 1.8) +
        ') | bevel(all, 0.012, segs=2), ' +
        '[tube([(' + num(-(node.w || 1.2) / 2 + 0.15) + ' + i * 0.24, ' +
        num((node.wave || 0.2) * 0.5) + ' * sin(i * 2.1), ' + num((node.h || 1.8) / 2) + '), (' +
        num(-(node.w || 1.2) / 2 + 0.15) + ' + i * 0.24, ' +
        num(-(node.wave || 0.2) * 0.5) + ' * sin(i * 2.1), ' + num(-(node.h || 1.8) / 2) +
        ')], 0.035, segs=10) for i in range(5)])';
    case 'terrain':
      return 'terrain(' + num((node.size || 36) * 2.4) + ', ' + num((node.size || 36) * 2.4) + ', ' +
        num((node.amp || 0.6) * 2.2) + ', res=' + (tier === 'instant' ? 16 : tier === 'draft' ? 64 : 96) +
        ', seed=' + (node.seed || 7) + ', falloff=0.34, flat=(0, 0, 7))';
    case 'water':
      return 'cyl(' + num((node.size || 20) / 2) + ', 0.06, segs=' + sg(64) + ')';
    case 'tree': {
      const hgt = node.h || 3;
      if (tier === 'instant') // cheap silhouette twin: trunk + canopy mass
        return 'join(cyl(' + num(0.045 * hgt) + ', ' + num(hgt * 0.58) + ', segs=8) | move(0, 0, ' +
          num(hgt * 0.29) + ') | mat("walnut", color=(0.34, 0.24, 0.16), roughness=0.92), ' +
          'icosphere(' + num(hgt * 0.34) + ', 2) | deform(noise, amount=0.18, scale=1.6, seed=' +
          (node.seed || 3) + ', octaves=2) | scale(1.08, 1.08, 0.85) | move(0, 0, ' + num(hgt * 0.82) +
          ') | mat("leaf", color=(0.2, 0.38, 0.16), roughness=0.95, shader="noise", scale=8, bump=0.7, vary=0.6, subsurface=0.3))';
      const kinds = ['oak', 'beech', 'maple', 'willow', 'spruce'];
      const kind = kinds[(node.seed || 0) % kinds.length];
      return 'tree(kind="' + kind + '", height=' + num(node.h || 3) + ', seed=' +
        (node.seed || 3) + ', leaves=' + Math.round(15000 * leafScale) +
        ', size=' + (tier === 'instant' ? 0.5 : 0.42) + ', trunk=' + num(0.14 + (node.h || 3) * 0.045) + ')';
    }
    case 'particles': { // air/water/snow/sparks: matter in the medium
      const count = Math.max(6, Math.round((node.count || 160) * (tier === 'instant' ? 0.12 : tier === 'draft' ? 0.55 : 1)));
      const warm = node.kind === 'sparks' || node.kind === 'smoke';
      return 'join([sphere(0.014 + 0.02 * rand(i, seed=61), segs=8, rings=6) | move(' +
        '(rand(i, seed=62) - 0.5) * ' + num((node.radius || 6) * 2) + ', ' +
        '(rand(i, seed=63) - 0.5) * ' + num((node.radius || 6) * 2) + ', ' +
        'rand(i, seed=64) * ' + num(node.height || 4) + ') for i in range(' + count + ')])';
    }
    default: // unknown node type still renders: organic solid, never a box
      return 'icosphere(0.7, ' + (tier === 'instant' ? 2 : 3) + ') | deform(noise, amount=0.16, scale=1.8, seed=5, octaves=3)';
  }
}

function nodeLine(node, entity, tier, i) {
  const id = 'n' + i + '_' + String(node.role || 'part').replace(/[^a-z]/g, '');
  if (tier === 'instant' && node.type === 'tree') {
    const hgt = node.h || 3;
    const mv = node.pos ? ' | move' + vec(P(node.pos)) : '';
    return id + '_trunk = cyl(' + num(0.045 * hgt) + ', ' + num(hgt * 0.58) +
      ', segs=8) | move(0, 0, ' + num(hgt * 0.29) + ')' + mv +
      ' | mat("walnut", color=(0.34, 0.24, 0.16), roughness=0.92)\n' +
      id + '_canopy = icosphere(' + num(hgt * 0.34) + ', 2) | deform(noise, amount=0.18, scale=1.6, seed=' +
      (node.seed || 3) + ', octaves=2) | scale(1.08, 1.08, 0.85) | move(0, 0, ' + num(hgt * 0.82) + ')' + mv +
      ' | mat("leaf", color=(0.2, 0.38, 0.16), roughness=0.95, shader="noise", scale=8, bump=0.7, vary=0.6, subsurface=0.3)';
  }
  let line = id + ' = ' + shapeOf(node, tier);
  /* living/plant matter grows surface detail; stone grows ivy in damp air */
  const preset = node.material && node.material.preset;
  if (tier !== 'instant' && node.role === 'environment' && node.type === 'terrain' &&
      entity.features.medium === 'air' && entity.features.viewpoint !== 'interior')
    line += ' | leaves("grass", size=0.085, count=' +
      Math.round((tier === 'draft' ? 15000 : 30000)) +
      ', lift=0.9, droop=0.35, jitter=0.85, color=(0.23, 0.46, 0.15), hue=0.65, seed=31)' +
      ' | leaves("fern", size=0.24, count=' + (tier === 'draft' ? 900 : 2000) +
      ', lift=0.55, droop=0.8, jitter=0.8, color=(0.13, 0.3, 0.12), hue=0.5, seed=47)';
  /* plinth dissolved: the support disc is now a ground patch that meets
   * the terrain, grassed over, its perfect circle broken by deform */
  if (node._groundPatch) {
    line = id + ' = cyl(' + num(node.r || 3) + ', ' + num(node.h || 0.07) +
      ', segs=56) | bevel(all, 0.06, segs=2) | deform(noise, amount=0.05, scale=2.4, seed=9, octaves=3)';
    if (tier !== 'instant' && preset === 'leaf')
      line += ' | leaves("grass", size=0.11, count=' + (tier === 'draft' ? 9000 : 18000) +
        ', lift=0.9, droop=0.4, jitter=0.9, color=(0.23, 0.46, 0.15), hue=0.65, seed=53)';
  }
  if (tier !== 'instant' && node._vegetation)
    line += ' | leaves("ivy", size=0.17, cover=0.92, color=(0.14, 0.32, 0.1), hue=0.6, seed=17)';
  /* living bodies are never perfect primitives: gentle noise deform */
  if (entity.features.agency === 'living' && ['body', 'skin'].includes(node.role) &&
      ['capsule', 'sphere', 'cylinder'].includes(node.type))
    line += ' | deform(noise, amount=0.03, scale=2.1, seed=' + (hashSeed(id) % 89) + ', octaves=3)';
  const roleScale = node.role === 'skin' ? 1.055 : node.role === 'support' ? 0.82 : node.role === 'surface' ? 0.55 : node.role === 'microstructure' ? 0.7 : 1;
  const sc = node.scale ? S(node.scale).map(v => v * roleScale) : [roleScale, roleScale, roleScale];
  if (node.scale || roleScale !== 1) line += ' | scale' + vec(sc);
  if (node.rot && node.type !== 'tube' && node.type !== 'particles')
    line += ' | rot' + vec(R(node.rot));
  if (node.pos && node.type !== 'tube')
    line += ' | move' + vec(P(node.pos));
  if (!(tier === 'instant' && node.type === 'tree')) line += ' | ' + bobMaterial(node, entity);
  return line;
}

/* ---------- motivated light by medium/viewpoint (shared rigs) -------- */
function rigLines(entity, scene) {
  const f = entity.features;
  if (f.viewpoint === 'interior')
    return ['world(physical=3, sun=(0.7, -0.5, 0.55), fog=0.002, glow=(0.4, 0.3, 0.2))',
      'light("area", at=(3.2, -2.2, 4.2), look=(0, 0, 1.2), color="#ffe8c8", power=420, size=(2.2, 2.6))',
      'light("point", at=(-2.6, -1.5, 3.0), color="#ffb45e", power=180, radius=0.4)'];
  if (f.medium === 'water')
    return ['world(color=(0.05, 0.22, 0.38), strength=0.9, fog=0.045, fog_color="#0d3a5c", glow=(0.1, 0.3, 0.45))',
      'light("area", at=(0, 2, 9), look=(0, 0, 1), color="#bfe6ff", power=900, size=(7, 7))',
      'light("point", at=(3.4, -3, 3.2), color="#9fd4ff", power=260, radius=0.6)'];
  /* physical= is haze: high values wash sky and ground to pale grey.
   * Clear air, low warm sun, one faint cool fill — colour truth. */
  if (f.medium === 'frozen')
    return ['world(physical=1.25, sun=(-0.82, -0.3, 0.3), sun_strength=2.4, fog=0.0025, fog_height=10, glow=(0.3, 0.36, 0.46))',
      'light("area", at=(4, -3, 5), look=(0, 0, 1), color="#dfeeff", power=90, size=(4, 3))'];
  if (f.medium === 'arid')
    return ['world(physical=1.7, sun=(-0.85, -0.28, 0.36), sun_strength=3.0, fog=0.002, fog_height=9, glow=(0.42, 0.3, 0.18))'];
  return ['world(physical=1.5, sun=(-0.78, -0.38, 0.42), sun_strength=3.6, fog=0.0016, fog_height=10, glow=(0.2, 0.15, 0.1))',
    'light("area", at=(5, -2.5, 4.5), look=(0, 0, 1.4), color="#b9d2f2", power=130, size=(4, 3))'];
}

/* practicals: emissive parts are real lights, matched in place/colour */
function practicalLines(scene) {
  const out = [];
  for (const n of scene.nodes) {
    if (out.length >= 3) break;
    const m = n.material;
    if (m && m.emissive && n.pos && ['energy', 'opening', 'sensing'].includes(n.role)) {
      const p = P(n.pos);
      out.push('light("point", at=' + vec(p) + ', color=' + vec(m.emissive) +
        ', power=' + Math.round(24 * (m.emissiveIntensity || 1)) + ', radius=0.25)');
    }
  }
  return out;
}


/* ---------- semantic preparation: attached, grounded, no plinth ----- */
/* The kernel grammar names roles; beauty must honour what they mean in
 * a picture: surface/microstructure detail lives ON its host, interior
 * and circulation are inside a living body (invisible, not red blobs
 * poking out), a support disc is the ground the thing stands on, and
 * living energy is food/vegetation at ground level, not a green ball. */
function prepareNodes(scene, entity) {
  const nodes = scene.nodes.map(n => ({ ...n,
    pos: n.pos ? [...n.pos] : n.pos,
    scale: n.scale ? [...n.scale] : n.scale,
    material: n.material && typeof n.material === 'object' ? { ...n.material } : n.material }));
  const anchors = nodes.filter(n => ['body', 'skin'].includes(n.role) && n.pos)
    .map(n => ({ n, c: n.pos, rad: [0, 1, 2].map(i =>
      (n.r || n.h && n.h / 2 || 0.85) * ((n.scale && n.scale[i]) || 1)) }));
  const terrain = nodes.find(n => n.type === 'terrain');
  const attach = node => {
    if (!anchors.length || !node.pos) return null;
    let best = null;
    for (const a of anchors) {
      const d = Math.hypot(node.pos[0] - a.c[0], node.pos[1] - a.c[1], node.pos[2] - a.c[2]);
      if (!best || d < best.d) best = { a, d };
    }
    const dir = node.pos.map((v, i) => v - best.a.c[i]);
    const q = Math.sqrt(dir.reduce((t, v, i) => t + (v / best.a.rad[i]) ** 2, 0)) || 1;
    node.pos = best.a.c.map((v, i) => v + dir[i] / q * 0.97);
    node._attached = true;
    return best.a;
  };
  const out = [];
  for (const node of nodes) {
    const f = entity.features;
    if (node.type === 'terrain') node.pos = [0, -0.02, 0]; // flat basin under the entity
    if (node.type === 'tree' && node.pos) node.pos[1] -= 0.3; // roots in ground, not on it
    if (node.role === 'interior' && f.viewpoint !== 'interior') continue;
    if (node.role === 'circulation' && f.agency === 'living') continue;
    if (node.role === 'contents' && node.pos && anchors.some(a =>
        Math.hypot(node.pos[0] - a.c[0], node.pos[1] - a.c[1], node.pos[2] - a.c[2]) <
          Math.max(...a.rad) * 0.62 && (node.r || 0) < Math.max(...a.rad) * 0.55)) continue;
    if (['surface', 'microstructure'].includes(node.role)) {
      const host = attach(node);
      if (node.r) node.r *= 0.55;
      if (node.type === 'torus' && host) { // ring detail hugs the host, never dangles
        node.R = (node.R || 0.18) * 0.55;
        node.pos = node.pos.map((v, i) => host.c[i] + (v - host.c[i]) * 0.82);
      }
      if (host && host.n.material && typeof host.n.material === 'object' &&
          !(node.material && node.material.emissive)) {
        node.material = { ...host.n.material };
        if (node.material.color) node.material.color = node.material.color.map(c => c * 0.8);
      }
    } else if (node.role === 'opening' && (node.r || 1) <= 0.35) {
      attach(node); // windows/ports sit in the skin, never float off it
      if (node.r) node.r *= 0.82;
    } else if (node.role === 'energy' && f.agency === 'living' && node.pos) {
      node._vegetation = true;
      node.pos[1] = (node.r || 0.4) * 0.3;
      node.scale = [1.5, 0.42, 1.5];
      node.material = { preset: 'leaf', color: [0.17, 0.35, 0.13], roughness: 0.9 };
    } else if (node.role === 'support' && node.type === 'cylinder' &&
        (node.r || 0) >= 1.5 && (node.h || 1) <= 0.25) {
      node._groundPatch = true; // plinth-free: support becomes ground
      node.r *= 1.4; node.h = 0.07;
      if (node.pos) node.pos[1] = -0.055; // top flush with terrain: no step, no plinth
      if (f.viewpoint === 'interior')
        node.material = { preset: 'wood', color: [0.55, 0.4, 0.26], roughness: 0.7 };
      else if (terrain && terrain.material) node.material = { ...terrain.material };
    } else if (node.role === 'support' && node.pos) {
      node.pos[1] -= 0.03; // feet meet ground with contact, no hover gap
    }
    out.push(node);
  }
  return out;
}

/* horizon truth: a ring of hazed hills and a tree line so sky meets
 * land instead of a pale void over a flat slab. Generic by medium. */
function backdropLines(entity, tier) {
  const f = entity.features;
  if (f.viewpoint === 'interior' || f.medium === 'water') return [];
  const hillMat = f.medium === 'frozen'
    ? 'mat("alpine", snow=2.2, color=(0.72, 0.8, 0.9), roughness=0.85, shader="noise", scale=5, bump=0.6, vary=0.5)'
    : f.medium === 'arid'
    ? 'mat("rock", color=(0.52, 0.4, 0.27), roughness=0.95, shader="noise", scale=6, bump=0.8, dirt=0.6, vary=0.6)'
    : 'mat("leaf", color=(0.21, 0.35, 0.21), roughness=0.95, shader="noise", scale=7, bump=0.7, vary=0.65, subsurface=0.25)';
  const lines = [];
  const rnd = (i, k) => { const x = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return x - Math.floor(x); };
  for (let i = 0; i < 11; i++) {
    const a = i / 11 * Math.PI * 2 + rnd(i, 1) * 0.3;
    const d = 40 + rnd(i, 2) * 16;
    const sx = 10 + rnd(i, 3) * 9, sz = 3.6 + rnd(i, 4) * 4.5, sy = 7 + rnd(i, 5) * 6;
    lines.push('hill' + i + ' = icosphere(1, ' + (tier === 'instant' ? 1 : 2) + ')' +
      (tier === 'instant' ? '' : ' | deform(noise, amount=0.22, scale=1.4, seed=' + (i * 7 + 3) + ', octaves=3)') +
      ' | scale(' + num(sx) + ', ' + num(sy) + ', ' + num(sz) + ')' +
      ' | move(' + num(Math.cos(a) * d) + ', ' + num(Math.sin(a) * d) + ', ' + num(-sz * 0.42) + ')' +
      ' | ' + hillMat);
  }
  if (f.medium === 'air') {
    const kinds = ['oak', 'beech', 'maple', 'spruce'];
    const count = tier === 'instant' ? 6 : 14;
    for (let i = 0; i < count; i++) {
      const a = i / count * Math.PI * 2 + rnd(i, 6) * 0.35;
      const d = 24 + rnd(i, 7) * 9;
      if (tier === 'instant') {
        const fh = 4.2 + rnd(i, 8) * 2.4;
        const fm = ' | move(' + num(Math.cos(a) * d) + ', ' + num(Math.sin(a) * d) + ', -0.3)';
        lines.push('far_trunk' + i + ' = cyl(0.2, ' + num(fh * 0.58) + ', segs=6) | move(0, 0, ' +
          num(fh * 0.29) + ')' + fm + ' | mat("walnut", color=(0.34, 0.24, 0.16), roughness=0.92)');
        lines.push('far_canopy' + i + ' = icosphere(' + num(fh * 0.34) +
          ', 1) | scale(1.08, 1.08, 0.85) | move(0, 0, ' + num(fh * 0.82) + ')' + fm +
          ' | mat("leaf", color=(0.2, 0.38, 0.16), roughness=0.95, shader="noise", scale=8, bump=0.7, vary=0.6)');
        continue;
      }
      lines.push('far_tree' + i + ' = tree(kind="' + kinds[i % 4] + '", height=' +
        num(4.2 + rnd(i, 8) * 2.4) + ', seed=' + (i * 13 + 5) + ', leaves=' +
        (tier === 'instant' ? 70 : tier === 'draft' ? 1400 : 3200) +
        ', size=0.5, trunk=0.3) | move(' + num(Math.cos(a) * d) + ', ' +
        num(Math.sin(a) * d) + ', -0.3)');
    }
  }
  return lines;
}

/* ---------- compile any kernel entity to a beauty .pipe -------------- */
const TIERS = {
  instant: { size: [384, 216], spp: 1, bounces: 1, fast: true },
  draft:   { size: [960, 540], spp: 4, bounces: 4 },
  final:   { size: [1920, 1080], spp: 12, bounces: 5 },
};
function compileBeauty(input, opts = {}) {
  const built = typeof input === 'string' ? kernel.build(input, opts)
    : input.entity ? input : kernel.build(input.prompt || 'thing', opts);
  const { entity, scene } = built;
  const tier = opts.tier || 'draft';
  const t = TIERS[tier] || TIERS.draft;
  const angle = opts.angleDeg !== undefined ? opts.angleDeg : 28;
  const maxY = Math.max(2, ...scene.nodes.filter(n => n.role !== 'environment')
    .map(n => (n.pos ? n.pos[1] : 0) + (n.r || n.h || 0.5)));
  /* frame by subject height: vertical coverage ~1.45x the entity, so a
   * tower fills the frame like an animal does — same law, any noun */
  const baseD = Math.hypot(scene.camera.pos[0] - scene.camera.look[0],
    scene.camera.pos[1] - scene.camera.look[1], scene.camera.pos[2] - scene.camera.look[2]) || 13;
  const dist = opts.distanceScale !== undefined ? opts.distanceScale
    : Math.min(1.6, Math.max(0.42, (maxY * 1.45) / (2 * Math.tan((scene.camera.fov || 42) * Math.PI / 360)) / baseD));
  const camPos = kernel.orbitCamera(scene, angle,
    opts.elevationDeg !== undefined ? opts.elevationDeg : 8, dist);
  const look = [scene.camera.look[0], Math.min(maxY * 0.47, 3.4), scene.camera.look[2]];
  const nodes = prepareNodes(scene, entity);
  const focus = Math.hypot(camPos[0] - look[0], camPos[1] - look[1], camPos[2] - look[2]);
  const lines = [
    '# FORGE kernel beauty: "' + entity.features.prompt + '" (' +
      entity.features.topology + ', ' + entity.features.medium + ', tier ' + tier + ')',
    '# one generic compiler for any noun; roles+material truth in, beauty out',
    'smooth(72)',
    ...rigLines(entity, scene),
    ...backdropLines(entity, tier),
    ...nodes.map((n, i) => nodeLine(n, entity, tier, i)),
    ...practicalLines(scene),
    'camera(' + vec(P(camPos)) + ', ' + vec(P(look)) + ', fov=' +
      (scene.camera.fov || 42) + ', aperture=' +
      (tier === 'instant' ? 0.004 : 0.011) + ', focus=' + num(focus) + ')',
    'render(size=(' + (opts.width || t.size[0]) + ', ' + (opts.height || t.size[1]) +
      '), spp=' + (opts.spp || t.spp) + ', bounces=' + t.bounces +
      ', denoise=' + (tier === 'instant' ? 'false' : 'true') +
      ', ground=false, bloom=0.2, exposure=' + (tier === 'instant' ? 0 : -0.06) +
      ', tonemap="aces", clamp=8, lens=0.3' +
      (t.fast ? ', fast=true' : '') + ')',
  ];
  return { pipe: lines.join('\n') + '\n', entity, tier, angleDeg: angle };
}

/* render one entity at one tier, timed; instant must feel instant */
function renderBeauty(input, outPng, opts = {}) {
  const t0 = Date.now();
  const { pipe, entity, tier } = compileBeauty(input, opts);
  const pipeFile = outPng.replace(/\.png$/, '') + '.pipe';
  fs.mkdirSync(path.dirname(outPng), { recursive: true });
  fs.writeFileSync(pipeFile, pipe);
  const compileMs = Date.now() - t0;
  const r = hyperreal.renderPipe(pipeFile, outPng,
    { timeoutMs: opts.timeoutMs || 900000, fast: tier === 'instant' });
  const bytes = fs.existsSync(outPng) ? fs.statSync(outPng).size : 0;
  return { prompt: entity.features.prompt, topology: entity.features.topology,
    medium: entity.features.medium, tier, compileMs,
    renderMs: Math.round(r.seconds * 1000), totalMs: Date.now() - t0,
    bytes, pipeFile, outPng, log: r.log };
}

/* gate: every surprise noun compiles + instant-renders through the same
 * path; no noun branches; micro-detail present; orbit changes the frame */
function beautyGate(prompts, opts = {}) {
  const dir = opts.dir || path.join(__dirname, '..', 'proofs', 'kernel-beauty');
  const rows = [];
  for (const prompt of prompts) {
    const slug = prompt.replace(/[^a-z0-9]+/gi, '-').toLowerCase();
    const instant = renderBeauty(prompt, path.join(dir, slug + '-instant.png'),
      { tier: 'instant', timeoutMs: opts.timeoutMs });
    const pipe = fs.readFileSync(instant.pipeFile, 'utf8');
    const micro = (pipe.match(/wear=|dirt=|rough_var=|bump=|sheen=|subsurface=|aniso=|grime=/g) || []).length;
    const orbitPipe = compileBeauty(prompt, { tier: 'instant', angleDeg: 208 }).pipe;
    rows.push({ prompt, topology: instant.topology, medium: instant.medium,
      compileMs: instant.compileMs, instantMs: instant.totalMs,
      bytes: instant.bytes, microDetailTerms: micro,
      orbitDiffers: orbitPipe !== pipe,
      gate: instant.bytes > 8000 && micro >= 20 && orbitPipe !== pipe });
  }
  return { gate: rows.every(r => r.gate), rows,
    topologies: [...new Set(rows.map(r => r.topology))] };
}

module.exports = { compileBeauty, renderBeauty, beautyGate, TIERS,
  _internals: { shapeOf, bobMaterial, rigLines, prepareNodes, backdropLines, P, R } };
