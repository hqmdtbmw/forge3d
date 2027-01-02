'use strict';
/* FORGE Distiller — existing model/game -> semantic FORGE recipe.
   Declutter + compress with measured geometric error. Zero deps.
   Geometry: vertex weld, 16-bit position quantization (error bound reported
   in mm), octahedral normals, delta-varint indices, material dedupe,
   animation key reduction. Textures become procedural material recipes
   (params + provenance hash); pixel-exact texture retention is a named
   next invention, never silently claimed. */
const crypto = require('crypto'), zlib = require('zlib');

function parseGLB(buf) {
  if (buf.readUInt32LE(0) !== 0x46546c67) throw new Error('not GLB');
  let off = 12, json = null, bin = null;
  while (off < buf.length) {
    const len = buf.readUInt32LE(off), type = buf.readUInt32LE(off + 4);
    const chunk = buf.slice(off + 8, off + 8 + len);
    if (type === 0x4e4f534a) json = JSON.parse(chunk.toString('utf8'));
    if (type === 0x004e4942) bin = chunk;
    off += 8 + len;
  }
  return { json, bin };
}
const COMP = { 5120: [Int8Array, 1], 5121: [Uint8Array, 1], 5122: [Int16Array, 2], 5123: [Uint16Array, 2], 5125: [Uint32Array, 4], 5126: [Float32Array, 4] };
const NCOMP = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };
function accessor(g, i) {
  const a = g.json.accessors[i], bv = g.json.bufferViews[a.bufferView];
  const [Arr, sz] = COMP[a.componentType], n = NCOMP[a.type];
  const start = (bv.byteOffset || 0) + (a.byteOffset || 0);
  const stride = bv.byteStride || sz * n;
  const out = new Float64Array(a.count * n);
  const dv = new DataView(g.bin.buffer, g.bin.byteOffset, g.bin.byteLength);
  for (let k = 0; k < a.count; k++) for (let c = 0; c < n; c++) {
    const p = start + k * stride + c * sz;
    out[k * n + c] = a.componentType === 5126 ? dv.getFloat32(p, true)
      : a.componentType === 5125 ? dv.getUint32(p, true)
      : a.componentType === 5123 ? dv.getUint16(p, true)
      : a.componentType === 5122 ? dv.getInt16(p, true)
      : a.componentType === 5121 ? dv.getUint8(p) : dv.getInt8(p);
  }
  return { data: out, count: a.count, n, min: a.min, max: a.max };
}
function varint(n, arr) { do { let b = n & 127; n >>>= 7; if (n) b |= 128; arr.push(b); } while (n); }
function zig(n) { return n >= 0 ? n * 2 : -n * 2 - 1; }

function distillGLB(buf, opts = {}) {
  const g = parseGLB(buf), j = g.json;
  const stats = { meshes: 0, vertsIn: 0, vertsOut: 0, tris: 0, materialsIn: (j.materials || []).length,
    animations: (j.animations || []).length, joints: j.skins && j.skins[0] ? j.skins[0].joints.length : 0,
    images: (j.images || []).length, imageBytes: 0, maxErrMM: 0 };
  for (const bv of j.bufferViews || []) { /* image bytes below */ }
  for (const im of j.images || []) if (im.bufferView != null) stats.imageBytes += j.bufferViews[im.bufferView].byteLength;
  const parts = [], matMap = new Map(), materials = [];
  const matKey = m => JSON.stringify(m.pbrMetallicRoughness || {});
  for (const mesh of j.meshes || []) for (const prim of mesh.primitives) {
    const pos = accessor(g, prim.attributes.POSITION);
    const nor = prim.attributes.NORMAL != null ? accessor(g, prim.attributes.NORMAL) : null;
    const uv = prim.attributes.TEXCOORD_0 != null ? accessor(g, prim.attributes.TEXCOORD_0) : null;
    const idx = prim.indices != null ? accessor(g, prim.indices) : null;
    stats.meshes++; stats.vertsIn += pos.count;
    const tris = idx ? idx.count / 3 : pos.count / 3; stats.tris += tris;
    // bounds + quantization
    const mn = [1e9, 1e9, 1e9], mx = [-1e9, -1e9, -1e9];
    for (let k = 0; k < pos.count; k++) for (let c = 0; c < 3; c++) {
      const v = pos.data[k * 3 + c]; if (v < mn[c]) mn[c] = v; if (v > mx[c]) mx[c] = v;
    }
    const span = mx.map((v, c) => Math.max(v - mn[c], 1e-9));
    const errMM = Math.max(...span) / 65535 / 2 * 1000;
    stats.maxErrMM = Math.max(stats.maxErrMM, errMM);
    // weld identical quantized verts (pos+normal+uv)
    const weld = new Map(), remap = new Uint32Array(pos.count), qpos = [], qnor = [], quv = [];
    for (let k = 0; k < pos.count; k++) {
      const q = [0, 1, 2].map(c => Math.round((pos.data[k * 3 + c] - mn[c]) / span[c] * 65535));
      let nq = [128, 128];
      if (nor) { // octahedral
        let [x, y, z] = [nor.data[k * 3], nor.data[k * 3 + 1], nor.data[k * 3 + 2]];
        const l = Math.abs(x) + Math.abs(y) + Math.abs(z) || 1; x /= l; y /= l; z /= l;
        if (z < 0) { const ox = x; x = (1 - Math.abs(y)) * Math.sign(ox || 1); y = (1 - Math.abs(ox)) * Math.sign(y || 1); }
        nq = [Math.round((x * .5 + .5) * 255), Math.round((y * .5 + .5) * 255)];
      }
      const uq = uv ? [Math.round(uv.data[k * 2] * 65535), Math.round(uv.data[k * 2 + 1] * 65535)] : [0, 0];
      const key = q.join(',') + '|' + nq.join(',') + '|' + uq.join(',');
      let id = weld.get(key);
      if (id == null) { id = qpos.length / 3; weld.set(key, id); qpos.push(...q); qnor.push(...nq); quv.push(...uq); }
      remap[k] = id;
    }
    stats.vertsOut += qpos.length / 3;
    // delta-varint streams
    const bytes = [];
    let prev = [0, 0, 0];
    for (let k = 0; k < qpos.length; k += 3) for (let c = 0; c < 3; c++) { varint(zig(qpos[k + c] - prev[c]), bytes); prev[c] = qpos[k + c]; }
    for (const b of qnor) bytes.push(b);
    prev = [0, 0];
    for (let k = 0; k < quv.length; k += 2) for (let c = 0; c < 2; c++) { varint(zig(quv[k + c] - prev[c]), bytes); prev[c] = quv[k + c]; }
    const indices = idx ? Array.from(idx.data, v => remap[v]) : Array.from({ length: pos.count }, (_, i) => remap[i]);
    let pi = 0; for (const v of indices) { varint(zig(v - pi), bytes); pi = v; }
    // material dedupe -> procedural recipe
    let mi = -1;
    if (prim.material != null) {
      const m = j.materials[prim.material], key = matKey(m);
      if (!matMap.has(key)) {
        matMap.set(key, materials.length);
        const p = m.pbrMetallicRoughness || {};
        materials.push({ name: m.name || 'mat' + materials.length,
          color: (p.baseColorFactor || [1, 1, 1, 1]).slice(0, 3).map(v => +v.toFixed(4)),
          metalness: p.metallicFactor ?? 1, roughness: p.roughnessFactor ?? 1,
          emissive: m.emissiveFactor || null,
          texture: p.baseColorTexture ? 'procedural-from-image' : null });
      }
      mi = matMap.get(key);
    }
    parts.push({ name: mesh.name || 'part' + parts.length, material: mi, tris,
      bounds: { min: mn.map(v => +v.toFixed(5)), span: span.map(v => +v.toFixed(5)) },
      verts: qpos.length / 3, data: Buffer.from(bytes).toString('base64') });
  }
  // animation key reduction (keep endpoints + keys where direction changes > tol)
  const animations = (j.animations || []).map(a => {
    let keysIn = 0, keysOut = 0;
    const channels = a.channels.map((ch, ci) => {
      const s = a.samplers[ch.sampler];
      const t = accessor(g, s.input), v = accessor(g, s.output);
      keysIn += t.count;
      const keep = [0];
      for (let k = 1; k < t.count - 1; k++) {
        let d = 0; for (let c = 0; c < v.n; c++) d = Math.max(d, Math.abs(v.data[k * v.n + c] - (v.data[(k - 1) * v.n + c] + v.data[(k + 1) * v.n + c]) / 2));
        if (d > (opts.animTol ?? 0.001)) keep.push(k);
      }
      if (t.count > 1) keep.push(t.count - 1);
      keysOut += keep.length;
      return { node: ch.target.node, path: ch.target.path, keys: keep.map(k => [+t.data[k].toFixed(4),
        Array.from(v.data.slice(k * v.n, k * v.n + v.n), x => +x.toFixed(5))]) };
    });
    return { name: a.name || 'anim', keysIn, keysOut, channels };
  });
  // instance dedupe: identical geometry+span parts stored once, referenced
  const seen = new Map(); let instanced = 0;
  for (const part of parts) {
    const key = crypto.createHash('sha256').update(part.data + JSON.stringify(part.bounds.span)).digest('hex');
    if (seen.has(key)) { part.instanceOf = seen.get(key); delete part.data; instanced++; }
    else seen.set(key, parts.indexOf(part));
  }
  stats.instancedParts = instanced;
  const recipe = { forge: 'distilled/1', source: { format: 'glb', bytes: buf.length,
      sha256: crypto.createHash('sha256').update(buf).digest('hex').slice(0, 16) },
    stats, materials, parts, animations,
    nodes: (j.nodes || []).map(n => ({ name: n.name || null, mesh: n.mesh ?? null,
      t: n.translation || null, r: n.rotation || null, s: n.scale || null, children: n.children || [] })),
    skins: (j.skins || []).map(s => ({ joints: s.joints.length })) };
  recipe.bytes = Buffer.byteLength(JSON.stringify(recipe));
  recipe.gzipBytes = zlib.gzipSync(JSON.stringify(recipe), { level: 9 }).length;
  recipe.gzipRatio = +(buf.length / recipe.gzipBytes).toFixed(2);
  recipe.ratio = +(buf.length / recipe.bytes).toFixed(2);
  recipe.quality = { geometryErrBoundMM: +stats.maxErrMM.toFixed(4),
    vertsRetained: +(stats.vertsOut / Math.max(stats.vertsIn, 1)).toFixed(4),
    trisRetained: 1, materialsRetained: materials.length + '/' + stats.materialsIn,
    animationKeys: animations.map(a => a.keysOut + '/' + a.keysIn),
    textures: stats.images ? 'procedural-recipe (pixel retention = next invention)' : 'none' };
  return recipe;
}

/* OBJ -> same distilled shape (positions/faces/materials). */
function distillOBJ(text) {
  const v = [], faces = [], mats = new Set(); let cur = 'default';
  for (const line of text.split('\n')) {
    const p = line.trim().split(/\s+/);
    if (p[0] === 'v') v.push(p.slice(1, 4).map(Number));
    else if (p[0] === 'usemtl') { cur = p[1]; mats.add(cur); }
    else if (p[0] === 'f') faces.push({ m: cur, idx: p.slice(1).map(s => parseInt(s) - 1) });
  }
  return { forge: 'distilled/1', source: { format: 'obj', bytes: Buffer.byteLength(text) },
    stats: { vertsIn: v.length, tris: faces.length, materialsIn: mats.size },
    materials: [...mats].map(name => ({ name })), parts: [{ name: 'obj', verts: v.length, tris: faces.length }] };
}

/* Project semantics: Unity YAML scene / USD text / Unreal project ->
   semantic node manifest (what exists, transforms, materials, logic hooks).
   Full asset conversion rides the GLB/FBX/USD geometry lanes. */
function distillProject(name, text) {
  const nodes = [];
  if (/\.unity|%YAML/.test(name + text.slice(0, 200))) {
    for (const m of text.matchAll(/m_Name:\s*(.+)/g)) nodes.push({ name: m[1].trim(), kind: 'unity-object' });
    for (const m of text.matchAll(/m_Script:\s*\{fileID:\s*\d+,\s*guid:\s*([0-9a-f]+)/g)) nodes.push({ name: 'script:' + m[1].slice(0, 8), kind: 'logic' });
  } else if (/\.usda|#usda/.test(name + text.slice(0, 200))) {
    for (const m of text.matchAll(/def\s+(\w+)\s+"([^"]+)"/g)) nodes.push({ name: m[2], kind: 'usd-' + m[1].toLowerCase() });
  } else if (/\.uproject/.test(name)) {
    const j = JSON.parse(text);
    for (const m of j.Modules || []) nodes.push({ name: m.Name, kind: 'unreal-module' });
    for (const p of j.Plugins || []) nodes.push({ name: p.Name, kind: 'unreal-plugin' });
  } else if (/\.blend/.test(name)) {
    nodes.push({ name: 'blend-binary', kind: 'needs-blender-headless-export-to-glb' });
  } else if (/\.fbx/i.test(name)) {
    nodes.push({ name: 'fbx-binary', kind: 'needs-fbx2gltf-or-assimp-lane' });
  }
  return { forge: 'distilled/1', source: { format: name.split('.').pop(), bytes: Buffer.byteLength(text) }, nodes };
}
module.exports = { parseGLB, distillGLB, distillOBJ, distillProject };
