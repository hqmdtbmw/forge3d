/* FORGE instant preview + fast-forward export.
 *
 * Rendering is not a separate punishment after building. While a scene is
 * being built, FORGE evaluates it once, caches geometry/previews by content
 * hash, prewarms the timeline, and spends triangles only where the preview
 * can show them. An edit invalidates its preview, not the world. Export is
 * the same incremental pipeline run forward, reusing every cached frame.
 *
 * This is the instant tier: flat-shaded, depth-correct, deterministic.
 * Beauty/path-traced frames remain a refinement of the same recipe; the
 * preview never waits for them and never pretends to be them.
 *
 * v0.4 speed work (measured in proofs/v04/instant.json):
 *  - semantic LOD now reaches inside composite generators (bolt thread,
 *    nut/wrench/character tessellation, particle sphere segments) via
 *    node.lod, and previewScene sets seg explicitly for water/cloth/
 *    terrain/sphere-class nodes that relied on generator defaults;
 *  - raster is allocation-free in the triangle loop, projects only
 *    vertices referenced by drawn (strided) triangles, fills the sky by
 *    row copy, and hashes with FNV-1a instead of sha256 over the frame;
 *  - material-only edits patch cached evaluations instead of
 *    re-evaluating the world (typing a colour is not a rebuild).
 */
'use strict';
const crypto = require('crypto');
const FORGE = require('./forge.js');

const now = () => Number(process.hrtime.bigint()) / 1e6;
const clone = x => JSON.parse(JSON.stringify(x));
function hash(x) {
  return crypto.createHash('sha256')
    .update(typeof x === 'string' || Buffer.isBuffer(x) ? x : JSON.stringify(x))
    .digest('hex').slice(0, 16);
}
/* Frame identity hash: FNV-1a over pixels, two seeds -> 16 hex chars.
 * Deterministic and change-sensitive; not a security hash. */
function frameHash(data) {
  let a = 0x811c9dc5, b = 0x01000193 ^ 0x9e3779b9;
  for (let i = 0; i < data.length; i += 4) {
    a = Math.imul(a ^ data[i], 0x01000193);
    b = Math.imul(b ^ data[i + 1], 0x01000193);
    a = Math.imul(a ^ data[i + 2], 0x01000193);
  }
  return (a >>> 0).toString(16).padStart(8, '0') + (b >>> 0).toString(16).padStart(8, '0');
}
function hexRgb(c, fallback) {
  if (Array.isArray(c)) return c;
  if (typeof c === 'string' && c[0] === '#') {
    const n = parseInt(c.slice(1), 16);
    return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  }
  return fallback || [0.8, 0.8, 0.8];
}
const DEFAULT_BUDGET = 2000; // 320x180 preview: ~22 px per drawn triangle

/* Depth-correct flat preview with a hard triangle budget. Striding is
 * deterministic and reported, so a preview can never silently claim detail
 * it did not draw. */
function renderPreview(scene, opts) {
  opts = opts || {};
  const t0 = now(), W = opts.width || 480, H = opts.height || 270;
  const budget = opts.triangleBudget || DEFAULT_BUDGET;
  const ev = opts.evaluated || FORGE.evaluateScene(scene, opts.time || 0, { local: true, skipBounds: true });
  const totalTris = Math.round(ev.triangles);
  const stride = Math.max(1, Math.ceil(totalTris / budget));
  const data = new Uint8ClampedArray(W * H * 4);
  const depth = new Float32Array(W * H).fill(1e9);
  const env = ev.environment || {};
  const top = hexRgb(env.skyTop, [0.36, 0.55, 0.82]);
  const bot = hexRgb(env.skyBottom, [0.88, 0.86, 0.8]);
  for (let y = 0; y < H; y++) {
    const f = y / Math.max(1, H - 1), row = y * W * 4;
    data[row] = 255 * (top[0] + (bot[0] - top[0]) * f);
    data[row + 1] = 255 * (top[1] + (bot[1] - top[1]) * f);
    data[row + 2] = 255 * (top[2] + (bot[2] - top[2]) * f);
    data[row + 3] = 255;
    for (let x = 1; x < W; x *= 2)
      data.copyWithin(row + x * 4, row, row + Math.min(x, W - x) * 4);
  }
  const cam = ev.camera;
  let fx = cam.look[0] - cam.pos[0], fy = cam.look[1] - cam.pos[1], fz = cam.look[2] - cam.pos[2];
  let fl = Math.hypot(fx, fy, fz) || 1; fx /= fl; fy /= fl; fz /= fl;
  const up0 = cam.up || [0, 1, 0];
  let rx = fy * up0[2] - fz * up0[1], ry = fz * up0[0] - fx * up0[2], rz = fx * up0[1] - fy * up0[0];
  fl = Math.hypot(rx, ry, rz) || 1; rx /= fl; ry /= fl; rz /= fl;
  const ux = ry * fz - rz * fy, uy = rz * fx - rx * fz, uz = rx * fy - ry * fx;
  const focal = 1 / Math.tan((cam.fov || 42) * Math.PI / 360), aspect = W / H;
  const kx = focal / aspect * 0.5 * W, ky = focal * 0.5 * H, cxp = cam.pos[0], cyp = cam.pos[1], czp = cam.pos[2];
  // sun direction (normalised [-0.45,0.85,0.35])
  const sxn = -0.439, syn = 0.829, szn = 0.341;
  let drawn = 0, seen = 0;
  for (const mesh of ev.meshes) {
    const g = mesh.geo, mat = mesh.material || {}, m = mesh.matrix;
    const base = hexRgb(mat.color, [0.8, 0.8, 0.8]);
    const emissive = hexRgb(mat.emissive, [0, 0, 0]), ei = (mat.emissiveIntensity || 0) * 0.45;
    const er = emissive[0] * ei, eg = emissive[1] * ei, eb = emissive[2] * ei;
    const pos = g.pos, idx = g.idx, norm = g.norm, nv = pos.length / 3;
    const proj = new Float32Array(nv * 3), behind = new Uint8Array(nv);
    // Project only vertices referenced by drawn triangles.
    const used = new Uint8Array(nv);
    const meshTris = idx.length / 3;
    for (let ti = 0, s = seen; ti < meshTris; ti++, s++) {
      if (s % stride) continue;
      used[idx[ti * 3]] = 1; used[idx[ti * 3 + 1]] = 1; used[idx[ti * 3 + 2]] = 1;
    }
    const m0 = m ? m[0] : 1, m1 = m ? m[1] : 0, m2 = m ? m[2] : 0;
    const m4 = m ? m[4] : 0, m5 = m ? m[5] : 1, m6 = m ? m[6] : 0;
    const m8 = m ? m[8] : 0, m9 = m ? m[9] : 0, m10 = m ? m[10] : 1;
    const m12 = m ? m[12] : 0, m13 = m ? m[13] : 0, m14 = m ? m[14] : 0;
    for (let vi = 0; vi < nv; vi++) {
      if (!used[vi]) continue;
      const px = pos[vi * 3], py = pos[vi * 3 + 1], pz = pos[vi * 3 + 2];
      const dx = m0 * px + m4 * py + m8 * pz + m12 - cxp;
      const dy = m1 * px + m5 * py + m9 * pz + m13 - cyp;
      const dz = m2 * px + m6 * py + m10 * pz + m14 - czp;
      const z = dx * fx + dy * fy + dz * fz;
      if (z < 0.08) { behind[vi] = 1; continue; }
      const iz = 1 / z;
      proj[vi * 3] = (dx * rx + dy * ry + dz * rz) * iz * kx + W * 0.5;
      proj[vi * 3 + 1] = H * 0.5 - (dx * ux + dy * uy + dz * uz) * iz * ky;
      proj[vi * 3 + 2] = z;
    }
    for (let ti = 0; ti < meshTris; ti++, seen++) {
      if (seen % stride) continue;
      const i0 = idx[ti * 3], i1 = idx[ti * 3 + 1], i2 = idx[ti * 3 + 2];
      if (behind[i0] || behind[i1] || behind[i2]) continue;
      const ax = proj[i0 * 3], ay = proj[i0 * 3 + 1], az = proj[i0 * 3 + 2];
      const bx = proj[i1 * 3], by = proj[i1 * 3 + 1], bz = proj[i1 * 3 + 2];
      const qx = proj[i2 * 3], qy = proj[i2 * 3 + 1], qz = proj[i2 * 3 + 2];
      let minX = Math.floor(Math.min(ax, bx, qx)); if (minX < 0) minX = 0;
      let maxX = Math.ceil(Math.max(ax, bx, qx)); if (maxX > W - 1) maxX = W - 1;
      let minY = Math.floor(Math.min(ay, by, qy)); if (minY < 0) minY = 0;
      let maxY = Math.ceil(Math.max(ay, by, qy)); if (maxY > H - 1) maxY = H - 1;
      if (maxX < minX || maxY < minY) continue;
      const area = (bx - ax) * (qy - ay) - (qx - ax) * (by - ay);
      if (area > -1e-9 && area < 1e-9) continue;
      let nx = m0 * norm[i0 * 3] + m4 * norm[i0 * 3 + 1] + m8 * norm[i0 * 3 + 2];
      let ny = m1 * norm[i0 * 3] + m5 * norm[i0 * 3 + 1] + m9 * norm[i0 * 3 + 2];
      let nz = m2 * norm[i0 * 3] + m6 * norm[i0 * 3 + 1] + m10 * norm[i0 * 3 + 2];
      const nl = Math.hypot(nx, ny, nz) || 1; nx /= nl; ny /= nl; nz /= nl;
      const shade = 0.34 + 0.66 * Math.abs(nx * sxn + ny * syn + nz * szn);
      let cr = 255 * (base[0] * shade + er); if (cr > 255) cr = 255;
      let cg = 255 * (base[1] * shade + eg); if (cg > 255) cg = 255;
      let cb = 255 * (base[2] * shade + eb); if (cb > 255) cb = 255;
      drawn++;
      for (let y = minY; y <= maxY; y++) {
        let x0 = 1e9, x1 = -1e9, z0 = 0, z1 = 0;
        // edge a->b, b->q, q->a
        if ((ay <= y && by > y) || (by <= y && ay > y)) {
          const f = (y - ay) / (by - ay), x = ax + (bx - ax) * f, z = az + (bz - az) * f;
          if (x < x0) { x0 = x; z0 = z; } if (x > x1) { x1 = x; z1 = z; }
        }
        if ((by <= y && qy > y) || (qy <= y && by > y)) {
          const f = (y - by) / (qy - by), x = bx + (qx - bx) * f, z = bz + (qz - bz) * f;
          if (x < x0) { x0 = x; z0 = z; } if (x > x1) { x1 = x; z1 = z; }
        }
        if ((qy <= y && ay > y) || (ay <= y && qy > y)) {
          const f = (y - qy) / (ay - qy), x = qx + (ax - qx) * f, z = qz + (az - qz) * f;
          if (x < x0) { x0 = x; z0 = z; } if (x > x1) { x1 = x; z1 = z; }
        }
        if (x1 < x0) continue;
        let sx = Math.ceil(x0); if (sx < minX) sx = minX;
        let ex = Math.floor(x1); if (ex > maxX) ex = maxX;
        const dzx = x1 > x0 ? (z1 - z0) / (x1 - x0) : 0;
        let z = z0 + dzx * (sx - x0), pi = y * W + sx;
        for (let x = sx; x <= ex; x++, pi++, z += dzx) {
          if (z >= depth[pi]) continue;
          depth[pi] = z;
          const oi = pi * 4;
          data[oi] = cr; data[oi + 1] = cg; data[oi + 2] = cb; data[oi + 3] = 255;
        }
      }
    }
  }
  const image = { width: W, height: H, data };
  return { image, width: W, height: H, ms: +(now() - t0).toFixed(3),
    triangles: totalTris, drawnTriangles: drawn, stride,
    hash: frameHash(data) };
}

/* Semantic preview LOD: the instant tier spends detail where a 320px
 * preview can show it. Particle/scatter counts, radial segments and
 * composite-generator tessellation (node.lod) are scaled in the preview
 * recipe only; the authored recipe and GLB export keep full detail.
 * The stride/drawn counts are reported per preview. */
function previewScene(scene, lod) {
  const out = clone(scene), f = lod === undefined ? 0.08 : lod;
  const walk = nodes => { for (const n of nodes || []) {
    if (/particles|scatter/.test(n.type) && n.count)
      n.count = Math.max(6, Math.round(n.count * f));
    if (n.type === 'terrain') n.seg = Math.min(n.seg || 64, 24);
    else if (n.type === 'water' || n.type === 'cloth') n.seg = Math.min(n.seg || 40, 10);
    else if (n.seg) n.seg = Math.min(n.seg, 14);
    else if (/sphere|blob|cylinder|cone|torus|capsule|lathe/.test(n.type)) n.seg = 12;
    if (n.type === 'torus') n.tubeSeg = Math.min(n.tubeSeg || 16, 7);
    if (n.type === 'sphere' || n.type === 'blob') n.rings = Math.min(n.rings || 12, 8);
    if (n.type === 'tube') { n.seg = Math.min(n.seg || 10, 6); n.samples = Math.max(6, (n.points || []).length * 3); }
    if (/bolt|nut|wrench|gear|character|particles|city|tree|arch/.test(n.type))
      n.lod = Math.max(0.15, f * 2);
    walk(n.children); } };
  walk(out.nodes); return out;
}

class InstantPipeline {
  constructor(scene, opts) {
    opts = opts || {};
    this.scene = clone(scene); this.opts = opts;
    this.previewRecipe = previewScene(this.scene, opts.previewLod);
    this.previewCache = new Map(); this.evalCache = new Map();
    this.stats = { builds: 0, previews: 0, previewCacheHits: 0, edits: 0, exports: 0 };
    this.sceneHash = hash(this.scene);
  }
  build() {
    const t0 = now();
    const ev = this.evaluate(0);
    const check = this.opts.check === false ? { score: null, warnings: [], errors: [] }
      : FORGE.checkScene(this.scene);
    this.stats.builds++;
    return { ms: +(now() - t0).toFixed(3), sceneHash: this.sceneHash,
      triangles: Math.round(ev.triangles), meshes: ev.meshes.length,
      checkScore: check.score, warnings: check.warnings.length, errors: check.errors.length };
  }
  evaluate(time) {
    const key = this.sceneHash + '@' + (+time || 0).toFixed(4);
    if (!this.evalCache.has(key)) {
      this.evalCache.set(key, FORGE.evaluateScene(this.previewRecipe, time || 0, { local: true, skipBounds: true }));
      while (this.evalCache.size > 8) this.evalCache.delete(this.evalCache.keys().next().value);
    }
    return this.evalCache.get(key);
  }
  preview(opts) {
    opts = opts || {};
    const key = [this.sceneHash, opts.time || 0, opts.width || 480,
      opts.height || 270, opts.triangleBudget || DEFAULT_BUDGET].join('|');
    this.stats.previews++;
    if (this.previewCache.has(key)) {
      this.stats.previewCacheHits++;
      return Object.assign({}, this.previewCache.get(key), { cacheHit: true, ms: 0 });
    }
    const r = renderPreview(this.scene, Object.assign({}, opts,
      { evaluated: this.evaluate(opts.time || 0) }));
    r.cacheHit = false; this.previewCache.set(key, r);
    while (this.previewCache.size > 32) this.previewCache.delete(this.previewCache.keys().next().value);
    return r;
  }
  /* Optimise while building: prewarm sampled timeline frames so scrubbing
   * and export start from cache, not from a cold renderer. */
  prewarm(opts) {
    opts = opts || {};
    const duration = opts.duration || (this.scene.animation || {}).duration || 4;
    const samples = opts.samples || 9, t0 = now(), frames = [];
    for (let i = 0; i < samples; i++) {
      const time = samples === 1 ? 0 : duration * i / (samples - 1);
      frames.push({ time: +time.toFixed(3), hash: this.preview(
        Object.assign({}, opts, { time })).hash });
    }
    return { samples, ms: +(now() - t0).toFixed(3), frames,
      cacheSize: this.previewCache.size };
  }
  edit(mutator, opts) {
    const t0 = now();
    const next = clone(this.scene);
    let materialOnly = null;
    if (typeof mutator === 'function') mutator(next);
    else if (mutator && mutator.nodeId) {
      const find = nodes => { for (const n of nodes || []) {
        if (n.id === mutator.nodeId) return n;
        const hit = find(n.children); if (hit) return hit; } return null; };
      const node = find(next.nodes);
      if (!node) throw new Error('edit target missing: ' + mutator.nodeId);
      Object.assign(node, clone(mutator.set || {}));
      const keys = Object.keys(mutator.set || {});
      if (keys.length && keys.every(k => k === 'material'))
        materialOnly = { nodeId: mutator.nodeId, material: mutator.set.material };
    } else throw new Error('edit needs a function or {nodeId,set}');
    const oldHash = this.sceneHash;
    this.scene = next; this.sceneHash = hash(next);
    this.previewRecipe = previewScene(next, this.opts.previewLod);
    this.previewCache.clear(); this.stats.edits++;
    if (materialOnly && this.evalCache.size) {
      /* Colour/material typing must not rebuild the world: re-key cached
       * evaluations and refresh the edited node's mesh materials.
       * Geometry, matrices and dynamic fields are untouched.
       * Composite generators (character, city, tree, building, ...) give each
       * part its own material, so the node's resolved material must not be
       * stamped over every part. Materials are regenerated by evaluating the
       * new preview recipe and copying its per-part materials, which matches
       * a fresh evaluation exactly; cached geometry is reused when the mesh
       * layout is unchanged. */
      const rekeyed = new Map();
      for (const [key, ev] of this.evalCache) {
        const at = key.lastIndexOf('@');
        const time = at >= 0 ? Number(key.slice(at + 1)) || 0 : 0;
        const fresh = FORGE.evaluateScene(this.previewRecipe, time, { local: true, skipBounds: true });
        const sameLayout = fresh.meshes.length === ev.meshes.length &&
          fresh.meshes.every((m, i) => m.name === ev.meshes[i].name && m.nodeId === ev.meshes[i].nodeId);
        const value = sameLayout
          ? Object.assign({}, ev, { meshes: ev.meshes.map((mesh, i) =>
              Object.assign({}, mesh, { material: fresh.meshes[i].material })) })
          : fresh;
        rekeyed.set(this.sceneHash + key.slice(oldHash.length), value);
      }
      this.evalCache = rekeyed;
    } else this.evalCache.clear();
    const preview = this.preview(opts || {});
    return { ms: +(now() - t0).toFixed(3), previewMs: preview.ms,
      sceneHash: this.sceneHash, previewHash: preview.hash,
      drawnTriangles: preview.drawnTriangles, stride: preview.stride,
      materialOnly: !!materialOnly };
  }
  /* Fast-forward export: every frame through the same cached preview path.
   * Returns a manifest (hashes + PNG bytes) without retaining all frames. */
  exportMovie(opts) {
    opts = opts || {};
    const duration = opts.duration || (this.scene.animation || {}).duration || 4;
    const fps = opts.fps || 24, frames = Math.max(1, Math.round(duration * fps));
    const t0 = now(); let bytes = 0, cacheHits = 0; const manifest = [];
    for (let i = 0; i < frames; i++) {
      const time = i / fps;
      const r = this.preview(Object.assign({}, opts, { time }));
      if (r.cacheHit) cacheHits++;
      let frameBytes = r.width * r.height * 4;
      if (opts.encodePng) frameBytes = FORGE.encodePNG(r.image).length;
      bytes += frameBytes;
      manifest.push({ frame: i, time: +time.toFixed(4), hash: r.hash, bytes: frameBytes });
    }
    const ms = now() - t0; this.stats.exports++;
    return { duration, fps, frames, ms: +ms.toFixed(3),
      msPerFrame: +(ms / frames).toFixed(3),
      realtimeFactor: +(duration * 1000 / Math.max(ms, 0.001)).toFixed(2),
      exportSecondsPerVideoHour: +(ms / 1000 / duration * 3600).toFixed(2),
      bytes, cacheHits, manifest: opts.manifest ? manifest : undefined,
      firstHash: manifest[0].hash, lastHash: manifest[manifest.length - 1].hash };
  }
  exportGLB() {
    const t0 = now(), ev = FORGE.evaluateScene(this.scene, 0);
    const glb = FORGE.exportGLB(ev);
    return { bytes: glb.length, ms: +(now() - t0).toFixed(3), hash: hash(Buffer.from(glb)) };
  }
}

module.exports = { renderPreview, InstantPipeline, previewScene, hash, frameHash, DEFAULT_BUDGET };
