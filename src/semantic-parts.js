/* FORGE semantic parts — reality is separable, never baked by accident.
 *
 * A chair is legs, seat, back, fasteners and joints. A person is a body,
 * hair and clothing layers. FORGE keeps those meanings as a typed part
 * graph so any part can be removed, recoloured, replaced or reassembled
 * without rebuilding the whole asset. Geometry is only a view of a part;
 * identity, role, layer, joint and material live in the graph.
 */
'use strict';
const crypto = require('crypto');

const clone = x => JSON.parse(JSON.stringify(x));
const canonical = x => Array.isArray(x) ? x.map(canonical)
  : x && typeof x === 'object'
    ? Object.keys(x).sort().reduce((o, k) => (o[k] = canonical(x[k]), o), {})
    : x;
const hash = x => crypto.createHash('sha256')
  .update(JSON.stringify(canonical(x))).digest('hex').slice(0, 16);
const now = () => Number(process.hrtime.bigint()) / 1e6;

function createAssembly(spec) {
  if (!spec || !Array.isArray(spec.parts)) throw new Error('assembly needs parts[]');
  const assembly = {
    id: spec.id || 'assembly', name: spec.name || spec.id || 'assembly',
    kind: spec.kind || 'object', version: 1,
    parts: clone(spec.parts), joints: clone(spec.joints || []),
    outfits: clone(spec.outfits || {}), activeOutfit: spec.activeOutfit || null,
  };
  const report = validate(assembly);
  if (!report.ok) throw new Error('invalid assembly: ' + report.errors.join('; '));
  assembly.hash = assemblyHash(assembly);
  return assembly;
}

function partMap(a) { return new Map(a.parts.map(p => [p.id, p])); }

function validate(a) {
  const errors = [], warnings = [], ids = new Set();
  for (const p of a.parts || []) {
    if (!p.id) errors.push('part without id');
    if (ids.has(p.id)) errors.push('duplicate part ' + p.id);
    ids.add(p.id);
    if (!p.role) errors.push(p.id + ' has no semantic role');
    if (!p.layer) errors.push(p.id + ' has no layer');
    if (!p.node || !p.node.type) errors.push(p.id + ' has no geometry recipe');
    if (p.layer === 'clothing' && p.bakedIntoBody)
      errors.push(p.id + ' is baked into body; clothing must remain separable');
    if (p.layer === 'body' && /shirt|jacket|trousers|dress|shoe|hat/i.test(p.role || ''))
      errors.push(p.id + ' mixes clothing into the body layer');
  }
  for (const p of a.parts || [])
    if (p.parent && !ids.has(p.parent)) errors.push(p.id + ' parent missing: ' + p.parent);
  for (const j of a.joints || []) {
    if (!ids.has(j.a) || !ids.has(j.b)) errors.push('joint ' + (j.id || '?') + ' references a missing part');
    if (!j.type) errors.push('joint ' + (j.id || '?') + ' has no type');
    if (j.type === 'fastener' && !j.fastener) warnings.push('fastener joint ' + j.id + ' should name its fastener');
  }
  // Parent cycles would make disassembly order undefined.
  const byId = partMap(a);
  for (const p of a.parts || []) {
    const seen = new Set(); let cur = p;
    while (cur && cur.parent) {
      if (seen.has(cur.parent)) { errors.push('parent cycle at ' + p.id); break; }
      seen.add(cur.parent); cur = byId.get(cur.parent);
    }
  }
  return { ok: errors.length === 0, errors, warnings,
    parts: (a.parts || []).length, joints: (a.joints || []).length,
    layers: [...new Set((a.parts || []).map(p => p.layer))].sort() };
}

function assemblyHash(a, layers) {
  const parts = a.parts.filter(p => !layers || layers.includes(p.layer))
    .map(p => ({ id: p.id, role: p.role, layer: p.layer, parent: p.parent || null,
      node: p.node, material: p.material || null, transform: p.transform || null }))
    .sort((x, y) => x.id.localeCompare(y.id));
  return hash({ kind: a.kind, parts,
    joints: layers ? [] : (a.joints || []).slice().sort((x, y) => String(x.id).localeCompare(String(y.id))) });
}

function childrenFirst(a) {
  const depth = p => { let d = 0, cur = p; const byId = partMap(a);
    while (cur && cur.parent) { d++; cur = byId.get(cur.parent); } return d; };
  return a.parts.slice().sort((x, y) => depth(y) - depth(x) || x.id.localeCompare(y.id));
}

/* Exploded view: every part moves along its joint/parent separation axis.
 * The original assembly is untouched; reassembly is exact by construction. */
function disassemble(a, opts) {
  opts = opts || {}; const distance = opts.distance === undefined ? 0.35 : opts.distance;
  const t0 = now(), out = clone(a), byId = partMap(out);
  const order = childrenFirst(out).map(p => p.id);
  out.parts.forEach((p, i) => {
    const axis = p.separationAxis || [0, 1, 0];
    const base = (p.transform && p.transform.pos) || p.node.pos || [0, 0, 0];
    const ring = (i % 8) / 8 * Math.PI * 2;
    p.explodedPos = base.map((v, k) => +(v + axis[k] * distance * (1 + (i % 3) * 0.35)
      + (k === 0 ? Math.cos(ring) * distance * 0.35 : k === 2 ? Math.sin(ring) * distance * 0.35 : 0)).toFixed(6));
    p.removedJoints = (out.joints || []).filter(j => j.a === p.id || j.b === p.id).map(j => j.id);
  });
  out.state = 'disassembled'; out.disassemblyOrder = order;
  return { assembly: out, order, parts: out.parts.length,
    jointsReleased: (out.joints || []).length, ms: +(now() - t0).toFixed(3),
    originalHash: assemblyHash(a) };
}

function reassemble(disassembled) {
  const t0 = now(), out = clone(disassembled.assembly || disassembled);
  for (const p of out.parts) { delete p.explodedPos; delete p.removedJoints; }
  delete out.state; delete out.disassemblyOrder;
  out.hash = assemblyHash(out);
  return { assembly: out, hash: out.hash, ms: +(now() - t0).toFixed(3) };
}

function swapMaterial(a, selector, material) {
  const t0 = now(), out = clone(a); let changed = 0;
  for (const p of out.parts) {
    const hit = selector === 'all' || p.id === selector || p.role === selector || p.layer === selector;
    if (hit) { p.material = clone(material); if (p.node) p.node.material = clone(material); changed++; }
  }
  if (!changed) throw new Error('material selector matched no parts: ' + selector);
  out.hash = assemblyHash(out);
  return { assembly: out, changed, ms: +(now() - t0).toFixed(3), hash: out.hash };
}

function removeLayer(a, layer) {
  const out = clone(a), before = out.parts.length;
  const removed = new Set(out.parts.filter(p => p.layer === layer).map(p => p.id));
  out.parts = out.parts.filter(p => p.layer !== layer);
  out.joints = (out.joints || []).filter(j => !removed.has(j.a) && !removed.has(j.b));
  out.hash = assemblyHash(out);
  return { assembly: out, removed: before - out.parts.length };
}

/* The anti-baked-clothes operation: body hash must be invariant. */
function swapOutfit(a, outfitName) {
  const outfit = (a.outfits || {})[outfitName];
  if (!outfit) throw new Error('unknown outfit ' + outfitName);
  const t0 = now(), bodyBefore = assemblyHash(a, ['body', 'hair']);
  const stripped = removeLayer(a, 'clothing').assembly;
  stripped.parts.push(...clone(outfit.parts));
  stripped.joints.push(...clone(outfit.joints || []));
  stripped.activeOutfit = outfitName;
  const report = validate(stripped);
  if (!report.ok) throw new Error('outfit swap invalid: ' + report.errors.join('; '));
  stripped.hash = assemblyHash(stripped);
  const bodyAfter = assemblyHash(stripped, ['body', 'hair']);
  return { assembly: stripped, outfit: outfitName, bodyHashBefore: bodyBefore,
    bodyHashAfter: bodyAfter, bodyUnchanged: bodyBefore === bodyAfter,
    clothingParts: outfit.parts.length, ms: +(now() - t0).toFixed(3) };
}

function toScene(a, opts) {
  opts = opts || {};
  const exploded = a.state === 'disassembled';
  return {
    name: a.id, version: '0.1',
    camera: opts.camera || { pos: [3.4, 2.2, 4.2], look: [0, 0.8, 0], fov: 40 },
    environment: { skyTop: '#5b8fd6', skyBottom: '#e8e2d4', fog: 0.004, ambient: 0.36 },
    lights: [
      { type: 'directional', dir: [-0.55, -1, -0.35], color: [1, 0.96, 0.9], intensity: 2.6 },
      { type: 'directional', dir: [0.7, -0.35, 0.5], color: [0.65, 0.78, 1], intensity: 0.7 },
      { type: 'point', pos: [0, 4, 3], color: [1, 0.85, 0.6], intensity: 14 }],
    nodes: a.parts.map(p => Object.assign(clone(p.node), {
      id: p.id, material: p.material || p.node.material,
      pos: exploded && p.explodedPos ? p.explodedPos
        : (p.transform && p.transform.pos) || p.node.pos || [0, 0, 0],
      rot: (p.transform && p.transform.rot) || p.node.rot || [0, 0, 0],
    })),
  };
}

const part = (id, role, layer, node, extra) => Object.assign(
  { id, role, layer, node, material: node.material, transform: { pos: node.pos || [0, 0, 0], rot: node.rot || [0, 0, 0] } }, extra || {});

function chairAssembly(material) {
  material = material || { preset: 'plastic', color: '#2456c8', roughness: 0.42 };
  const leg = (id, x, z) => part(id, 'leg', 'structure',
    { type: 'cylinder', r: 0.035, h: 0.46, pos: [x, 0.23, z], material },
    { parent: 'seat', separationAxis: [Math.sign(x), -1, Math.sign(z)] });
  const parts = [
    part('seat', 'seat', 'structure', { type: 'box', size: [0.52, 0.055, 0.5], pos: [0, 0.49, 0], material }),
    leg('legFL', -0.22, 0.2), leg('legFR', 0.22, 0.2), leg('legBL', -0.22, -0.2), leg('legBR', 0.22, -0.2),
    part('backLeft', 'back-post', 'structure', { type: 'cylinder', r: 0.03, h: 0.58, pos: [-0.22, 0.79, -0.23], rot: [8, 0, 0], material }, { parent: 'seat', separationAxis: [0, 1, -1] }),
    part('backRight', 'back-post', 'structure', { type: 'cylinder', r: 0.03, h: 0.58, pos: [0.22, 0.79, -0.23], rot: [8, 0, 0], material }, { parent: 'seat', separationAxis: [0, 1, -1] }),
    part('backPanel', 'backrest', 'structure', { type: 'box', size: [0.5, 0.3, 0.045], pos: [0, 0.94, -0.27], rot: [8, 0, 0], material }, { parent: 'backLeft', separationAxis: [0, 0.4, -1] }),
    part('braceFront', 'brace', 'structure', { type: 'cylinder', r: 0.018, h: 0.44, pos: [0, 0.18, 0.2], rot: [0, 0, 90], material }, { parent: 'legFL' }),
    part('braceBack', 'brace', 'structure', { type: 'cylinder', r: 0.018, h: 0.44, pos: [0, 0.18, -0.2], rot: [0, 0, 90], material }, { parent: 'legBL' }),
  ];
  const joints = parts.filter(p => p.parent).map((p, i) => ({
    id: 'joint-' + p.id, a: p.id, b: p.parent, type: i % 2 ? 'socket' : 'fastener',
    fastener: i % 2 ? undefined : 'screw-m6', removable: true,
    axis: p.separationAxis || [0, 1, 0] }));
  return createAssembly({ id: 'semantic-chair', kind: 'furniture', parts, joints });
}

function outfit(name, top, bottom, shoes, hat) {
  const cloth = (id, role, node) => part(id, role, 'clothing', node, { parent: 'torso', separationAxis: [0, 0.3, 1] });
  const parts = [
    cloth('top', 'shirt', { type: 'capsule', r: 0.21, len: 0.42, pos: [0, 1.22, 0], material: top }),
    cloth('sleeveL', 'sleeve', { type: 'capsule', r: 0.075, len: 0.42, pos: [-0.34, 1.2, 0], rot: [0, 0, 14], material: top }),
    cloth('sleeveR', 'sleeve', { type: 'capsule', r: 0.075, len: 0.42, pos: [0.34, 1.2, 0], rot: [0, 0, -14], material: top }),
    cloth('trousersL', 'trousers', { type: 'capsule', r: 0.105, len: 0.62, pos: [-0.13, 0.58, 0], material: bottom }),
    cloth('trousersR', 'trousers', { type: 'capsule', r: 0.105, len: 0.62, pos: [0.13, 0.58, 0], material: bottom }),
    cloth('shoeL', 'shoe', { type: 'box', size: [0.13, 0.08, 0.29], pos: [-0.13, 0.04, 0.05], material: shoes }),
    cloth('shoeR', 'shoe', { type: 'box', size: [0.13, 0.08, 0.29], pos: [0.13, 0.04, 0.05], material: shoes }),
  ];
  if (hat) parts.push(cloth('hat', 'hat',
    { type: 'cylinder', r: 0.17, h: 0.11, pos: [0, 1.86, 0], material: hat }));
  return { name, parts, joints: parts.map(p => ({ id: 'wear-' + p.id, a: p.id, b: 'torso',
    type: 'garment-fit', removable: true, axis: [0, 0.3, 1] })) };
}

function characterAssembly() {
  const skin = { preset: 'skin', color: '#8a5a3b' };
  const body = (id, role, node, extra) => part(id, role, 'body', node, extra);
  const parts = [
    body('torso', 'torso', { type: 'capsule', r: 0.19, len: 0.46, pos: [0, 1.2, 0], material: skin }),
    body('head', 'head', { type: 'sphere', r: 0.16, pos: [0, 1.68, 0], material: skin }, { parent: 'torso' }),
    body('armL', 'arm', { type: 'capsule', r: 0.06, len: 0.5, pos: [-0.34, 1.18, 0], rot: [0, 0, 14], material: skin }, { parent: 'torso' }),
    body('armR', 'arm', { type: 'capsule', r: 0.06, len: 0.5, pos: [0.34, 1.18, 0], rot: [0, 0, -14], material: skin }, { parent: 'torso' }),
    body('legL', 'leg', { type: 'capsule', r: 0.085, len: 0.68, pos: [-0.13, 0.56, 0], material: skin }, { parent: 'torso' }),
    body('legR', 'leg', { type: 'capsule', r: 0.085, len: 0.68, pos: [0.13, 0.56, 0], material: skin }, { parent: 'torso' }),
    part('hair', 'hair', 'hair', { type: 'sphere', r: 0.165, squashY: 0.72, pos: [0, 1.76, -0.015],
      material: { color: '#17120e', roughness: 0.82 } }, { parent: 'head' }),
  ];
  const outfits = {
    everyday: outfit('everyday', { preset: 'clothWhite' }, { preset: 'yellowPaint' }, { preset: 'clothBlack' }),
    formal: outfit('formal', { preset: 'clothBlack' }, { preset: 'clothBlack' }, { preset: 'darkSteel' }),
    redCap: outfit('redCap', { color: '#2456c8', roughness: 0.8 },
      { color: '#20242c', roughness: 0.85 }, { preset: 'clothWhite' }, { color: '#c81e1e', roughness: 0.75 }),
  };
  const a = createAssembly({ id: 'semantic-character', kind: 'character', parts,
    joints: parts.filter(p => p.parent).map(p => ({ id: 'body-' + p.id, a: p.id, b: p.parent,
      type: 'anatomical', removable: false })), outfits });
  return swapOutfit(a, 'everyday').assembly;
}

module.exports = { createAssembly, validate, assemblyHash, disassemble, reassemble,
  swapMaterial, removeLayer, swapOutfit, toScene, chairAssembly, characterAssembly, hash };
