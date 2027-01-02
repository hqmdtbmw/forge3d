/* FORGE v0.1 — agent-native 3D creation engine core.
 * Clean-room unified core inspired by Bob (agent checks + tiny spec),
 * Sculta (declarative pipe modelling) and openSculpt (sculpt-first organic
 * forms). No upstream code is copied; upstream engines plug in through
 * separate-process adapters (src/adapters.js).
 *
 * One file, zero dependencies, runs in Node and the browser.
 * A scene is a small JSON *recipe*; geometry is generated procedurally,
 * so a city ships in kilobytes, not gigabytes.
 */
(function (global) {
'use strict';
const VERSION = '0.1.0';

/* ---------------- deterministic RNG + noise ---------------- */
function rng(seed) { let s = (seed >>> 0) || 1; return function () {
  s ^= s << 13; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; }; }
function hash2(x, y, seed) { let h = Math.sin(x * 127.1 + y * 311.7 + (seed || 0) * 74.7) * 43758.5453; return h - Math.floor(h); }
function vnoise(x, y, seed) {
  const xi = Math.floor(x), yi = Math.floor(y), xf = x - xi, yf = y - yi;
  const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf);
  return hash2(xi, yi, seed) * (1 - u) * (1 - v) + hash2(xi + 1, yi, seed) * u * (1 - v) +
         hash2(xi, yi + 1, seed) * (1 - u) * v + hash2(xi + 1, yi + 1, seed) * u * v;
}
function fbm(x, y, seed, oct) { let a = 0, amp = 0.5, f = 1;
  for (let i = 0; i < (oct || 4); i++) { a += amp * vnoise(x * f, y * f, seed + i * 13); f *= 2.03; amp *= 0.5; } return a; }
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
const D2R = Math.PI / 180;

/* ---------------- easing (MOTION-TRAINING family) ---------------- */
function bezier(x1, y1, x2, y2) { return function (t) {
  let lo = 0, hi = 1, u = t;
  for (let i = 0; i < 24; i++) { u = (lo + hi) / 2;
    const x = 3 * (1 - u) * (1 - u) * u * x1 + 3 * (1 - u) * u * u * x2 + u * u * u;
    if (x < t) lo = u; else hi = u; }
  return 3 * (1 - u) * (1 - u) * u * y1 + 3 * (1 - u) * u * u * y2 + u * u * u; }; }
const EASING = {
  linear: t => t,
  easeOut: bezier(0.22, 1, 0.36, 1),      // Daniel's fluid family
  easeSoft: bezier(0.16, 1, 0.3, 1),
  easeIn: bezier(0.55, 0, 0.85, 0.35),
  easeInOut: bezier(0.65, 0, 0.35, 1),
  anticipation: t => t < 0.25 ? -0.08 * Math.sin(t / 0.25 * Math.PI) : bezier(0.22, 1, 0.36, 1)((t - 0.25) / 0.75),
  overshoot: t => { const c = 1.2; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); },
  settle: t => 1 - Math.exp(-6 * t) * Math.cos(10 * t),
  spring: t => { const c = 1.2; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); }
};

/* ---------------- materials ---------------- */
const MATERIALS = {
  steel:      { color: [0.48, 0.51, 0.55], metalness: 0.9, roughness: 0.32 },
  brushedSteel:{ color: [0.42, 0.45, 0.49], metalness: 0.9, roughness: 0.48 },
  chrome:     { color: [0.72, 0.75, 0.79], metalness: 1.0, roughness: 0.08 },
  darkSteel:  { color: [0.22, 0.23, 0.25], metalness: 0.85, roughness: 0.45 },
  gold:       { color: [0.83, 0.62, 0.20], metalness: 1.0, roughness: 0.25 },
  copper:     { color: [0.72, 0.38, 0.22], metalness: 1.0, roughness: 0.3 },
  glass:      { color: [0.75, 0.88, 0.95], metalness: 0.0, roughness: 0.05, opacity: 0.35 },
  plastic:    { color: [0.8, 0.8, 0.82], metalness: 0.0, roughness: 0.45 },
  rubber:     { color: [0.05, 0.05, 0.06], metalness: 0.0, roughness: 0.92 },
  wood:       { color: [0.45, 0.30, 0.17], metalness: 0.0, roughness: 0.8 },
  stone:      { color: [0.52, 0.50, 0.47], metalness: 0.0, roughness: 0.95 },
  concrete:   { color: [0.62, 0.62, 0.60], metalness: 0.0, roughness: 0.9 },
  skin:       { color: [0.76, 0.55, 0.42], metalness: 0.0, roughness: 0.55, subsurface: 0.4 },
  clothBlack: { color: [0.045, 0.045, 0.05], metalness: 0.0, roughness: 0.88 },
  clothWhite: { color: [0.92, 0.92, 0.90], metalness: 0.0, roughness: 0.85 },
  yellowPaint:{ color: [0.96, 0.77, 0.09], metalness: 0.15, roughness: 0.4 },
  inkPaint:   { color: [0.07, 0.07, 0.075], metalness: 0.2, roughness: 0.5 },
  cream:      { color: [0.96, 0.93, 0.85], metalness: 0.0, roughness: 0.85 },
  leaf:       { color: [0.16, 0.42, 0.18], metalness: 0.0, roughness: 0.9 },
  water:      { color: [0.10, 0.35, 0.55], metalness: 0.0, roughness: 0.08, opacity: 0.78 },
  emissiveWarm:{ color: [1, 0.75, 0.4], emissive: [1, 0.62, 0.25], emissiveIntensity: 2.2, roughness: 0.6 },
  emissiveCool:{ color: [0.7, 0.85, 1], emissive: [0.45, 0.7, 1], emissiveIntensity: 2.0, roughness: 0.6 }
};
function resolveMaterial(m) {
  if (!m) return Object.assign({}, MATERIALS.plastic);
  if (typeof m === 'string') return Object.assign({}, MATERIALS[m] || MATERIALS.plastic);
  const base = m.preset ? Object.assign({}, MATERIALS[m.preset] || {}) : {};
  const out = Object.assign(base, m); delete out.preset;
  if (out.color && typeof out.color === 'string') out.color = hexColor(out.color);
  if (out.emissive && typeof out.emissive === 'string') out.emissive = hexColor(out.emissive);
  if (!out.color) out.color = [0.8, 0.8, 0.8];
  if (out.metalness === undefined) out.metalness = 0;
  if (out.roughness === undefined) out.roughness = 0.6;
  return out;
}
function hexColor(h) { h = h.replace('#', '');
  if (h.length === 3) h = h.split('').map(c => c + c).join('');
  const n = parseInt(h, 16); return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255]; }

/* ---------------- math: 4x4 matrices (column-major) ---------------- */
function matIdentity() { return [1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]; }
function matMul(a, b) { const o = new Array(16);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
    o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3]; }
  return o; }
function matCompose(pos, rotDeg, scale) {
  const [rx, ry, rz] = (rotDeg || [0, 0, 0]).map(v => v * D2R);
  const cx = Math.cos(rx), sx = Math.sin(rx), cy = Math.cos(ry), sy = Math.sin(ry), cz = Math.cos(rz), sz = Math.sin(rz);
  const Rx = [1,0,0,0, 0,cx,sx,0, 0,-sx,cx,0, 0,0,0,1];
  const Ry = [cy,0,-sy,0, 0,1,0,0, sy,0,cy,0, 0,0,0,1];
  const Rz = [cz,sz,0,0, -sz,cz,0,0, 0,0,1,0, 0,0,0,1];
  const s = scale === undefined ? [1, 1, 1] : (Array.isArray(scale) ? scale : [scale, scale, scale]);
  const S = [s[0],0,0,0, 0,s[1],0,0, 0,0,s[2],0, 0,0,0,1];
  const T = [1,0,0,0, 0,1,0,0, 0,0,1,0, (pos||[0,0,0])[0], (pos||[0,0,0])[1], (pos||[0,0,0])[2], 1];
  return matMul(T, matMul(Ry, matMul(Rx, matMul(Rz, S))));
}
function matPoint(m, p) { return [
  m[0]*p[0] + m[4]*p[1] + m[8]*p[2] + m[12],
  m[1]*p[0] + m[5]*p[1] + m[9]*p[2] + m[13],
  m[2]*p[0] + m[6]*p[1] + m[10]*p[2] + m[14] ]; }
function matNormal(m, n) { // inverse-transpose approximated by rotation part, renormalised (uniform-ish scale ok)
  const v = [m[0]*n[0] + m[4]*n[1] + m[8]*n[2], m[1]*n[0] + m[5]*n[1] + m[9]*n[2], m[2]*n[0] + m[6]*n[1] + m[10]*n[2]];
  const l = Math.hypot(v[0], v[1], v[2]) || 1; return [v[0]/l, v[1]/l, v[2]/l]; }
const sub = (a, b) => [a[0]-b[0], a[1]-b[1], a[2]-b[2]];
const cross = (a, b) => [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]];
const dot = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
const norm = a => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0]/l, a[1]/l, a[2]/l]; };

/* ---------------- geometry builders ----------------
 * Each returns {pos:[], norm:[], idx:[], col:[]|null, closed:bool} in local space. */
function Geo() { return { pos: [], norm: [], idx: [], col: null, closed: true }; }
function pushVert(g, p, n, c) { g.pos.push(p[0], p[1], p[2]); g.norm.push(n[0], n[1], n[2]);
  if (c) { if (!g.col) { g.col = new Array((g.pos.length / 3 - 1) * 3).fill(1); } g.col.push(c[0], c[1], c[2]); }
  return g.pos.length / 3 - 1; }
function quad(g, a, b, c, d, n) { const i0 = pushVert(g, a, n), i1 = pushVert(g, b, n), i2 = pushVert(g, c, n), i3 = pushVert(g, d, n);
  g.idx.push(i0, i1, i2, i0, i2, i3); }
function mergeGeo(dst, src, matrix) {
  const base = dst.pos.length / 3;
  const useCol = !!(dst.col || src.col);
  if (useCol && !dst.col) dst.col = new Array(base * 3).fill(1);
  for (let i = 0; i < src.pos.length; i += 3) {
    const p = matrix ? matPoint(matrix, [src.pos[i], src.pos[i+1], src.pos[i+2]]) : [src.pos[i], src.pos[i+1], src.pos[i+2]];
    const n = matrix ? matNormal(matrix, [src.norm[i], src.norm[i+1], src.norm[i+2]]) : [src.norm[i], src.norm[i+1], src.norm[i+2]];
    dst.pos.push(p[0], p[1], p[2]); dst.norm.push(n[0], n[1], n[2]);
    if (useCol) { const c = src.col ? [src.col[i], src.col[i+1], src.col[i+2]] : [1, 1, 1]; dst.col.push(c[0], c[1], c[2]); }
  }
  for (const ix of src.idx) dst.idx.push(ix + base);
  dst.closed = dst.closed && src.closed;
  return dst;
}
function computeNormals(g) { // smooth normals from faces (for displaced/organic forms)
  g.norm = new Array(g.pos.length).fill(0);
  for (let i = 0; i < g.idx.length; i += 3) {
    const a = g.idx[i] * 3, b = g.idx[i+1] * 3, c = g.idx[i+2] * 3;
    const pa = [g.pos[a], g.pos[a+1], g.pos[a+2]], pb = [g.pos[b], g.pos[b+1], g.pos[b+2]], pc = [g.pos[c], g.pos[c+1], g.pos[c+2]];
    const n = cross(sub(pb, pa), sub(pc, pa));
    for (const k of [a, b, c]) { g.norm[k] += n[0]; g.norm[k+1] += n[1]; g.norm[k+2] += n[2]; }
  }
  for (let i = 0; i < g.norm.length; i += 3) { const n = norm([g.norm[i], g.norm[i+1], g.norm[i+2]]);
    g.norm[i] = n[0]; g.norm[i+1] = n[1]; g.norm[i+2] = n[2]; }
  return g;
}

function geoBox(p) { const w = (p.size ? p.size[0] : p.w || 1) / 2, h = (p.size ? p.size[1] : p.h || 1) / 2, d = (p.size ? p.size[2] : p.d || 1) / 2;
  const g = Geo(); const c = [[-w,-h,-d],[w,-h,-d],[w,h,-d],[-w,h,-d],[-w,-h,d],[w,-h,d],[w,h,d],[-w,h,d]];
  quad(g, c[4], c[5], c[6], c[7], [0,0,1]); quad(g, c[1], c[0], c[3], c[2], [0,0,-1]);
  quad(g, c[5], c[1], c[2], c[6], [1,0,0]); quad(g, c[0], c[4], c[7], c[3], [-1,0,0]);
  quad(g, c[7], c[6], c[2], c[3], [0,1,0]); quad(g, c[0], c[1], c[5], c[4], [0,-1,0]); return g; }

function geoSphere(p) { const r = p.r || 0.5, seg = p.seg || 28, rings = p.rings || Math.max(8, Math.floor(seg * 0.7));
  const g = Geo(); const rough = p.rough || 0, seed = p.seed || 1;
  for (let j = 0; j <= rings; j++) { const phi = j / rings * Math.PI;
    for (let i = 0; i <= seg; i++) { const th = i / seg * Math.PI * 2;
      let dir = [Math.sin(phi) * Math.cos(th), Math.cos(phi), Math.sin(phi) * Math.sin(th)];
      let rr = r;
      if (rough) rr *= 1 + rough * (fbm(dir[0] * 2.2 + seed, dir[1] * 2.2 + dir[2] * 1.7, seed, 4) - 0.5) * 2;
      if (p.taper) { const t = (dir[1] + 1) / 2; dir = [dir[0] * lerp(1, p.taper, t), dir[1], dir[2] * lerp(1, p.taper, t)]; }
      pushVert(g, [dir[0] * rr, dir[1] * rr * (p.squashY || 1), dir[2] * rr], norm(dir)); } }
  for (let j = 0; j < rings; j++) for (let i = 0; i < seg; i++) {
    const a = j * (seg + 1) + i, b = a + 1, c = a + seg + 1, d = c + 1; g.idx.push(a, c, b, b, c, d); }
  if (rough) computeNormals(g);
  return g; }

function geoCylinder(p) { const rt = p.rTop !== undefined ? p.rTop : (p.r || 0.5), rb = p.rBot !== undefined ? p.rBot : (p.r || 0.5);
  const h = p.h || 1, seg = p.seg || 28, g = Geo(), capped = p.capped !== false;
  for (let i = 0; i <= seg; i++) { const th = i / seg * Math.PI * 2, co = Math.cos(th), si = Math.sin(th);
    const slope = (rb - rt) / h; const n = norm([co, slope, si]);
    pushVert(g, [rb * co, -h / 2, rb * si], n); pushVert(g, [rt * co, h / 2, rt * si], n); }
  for (let i = 0; i < seg; i++) { const a = i * 2; g.idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3); }
  if (capped) for (const [y, r, ny] of [[h / 2, rt, 1], [-h / 2, rb, -1]]) {
    if (r <= 0.0001) continue; const ci = pushVert(g, [0, y, 0], [0, ny, 0]); const ring = [];
    for (let i = 0; i <= seg; i++) { const th = i / seg * Math.PI * 2; ring.push(pushVert(g, [r * Math.cos(th), y, r * Math.sin(th)], [0, ny, 0])); }
    for (let i = 0; i < seg; i++) { if (ny > 0) g.idx.push(ci, ring[i + 1], ring[i]); else g.idx.push(ci, ring[i], ring[i + 1]); } }
  g.closed = capped; return g; }

function geoTorus(p) { const R = p.R || 0.6, r = p.r || 0.18, seg = p.seg || 36, tube = p.tubeSeg || 16, arc = (p.arc || 360) * D2R;
  const g = Geo();
  for (let i = 0; i <= seg; i++) { const u = i / seg * arc;
    for (let j = 0; j <= tube; j++) { const v = j / tube * Math.PI * 2;
      const cx = R * Math.cos(u), cz = R * Math.sin(u);
      const n = [Math.cos(v) * Math.cos(u), Math.sin(v), Math.cos(v) * Math.sin(u)];
      pushVert(g, [cx + r * n[0], r * n[1], cz + r * n[2]], n); } }
  for (let i = 0; i < seg; i++) for (let j = 0; j < tube; j++) {
    const a = i * (tube + 1) + j, b = a + tube + 1; g.idx.push(a, b, a + 1, a + 1, b, b + 1); }
  g.closed = (p.arc || 360) >= 360; return g; }

function geoLathe(p) { // profile: [[radius,y],...] bottom->top
  const prof = p.profile || [[0.001, -0.5], [0.4, -0.5], [0.45, 0], [0.3, 0.5], [0.001, 0.5]];
  const seg = p.seg || 32, g = Geo();
  for (let j = 0; j < prof.length; j++) for (let i = 0; i <= seg; i++) {
    const th = i / seg * Math.PI * 2;
    const p0 = prof[Math.max(0, j - 1)], p1 = prof[Math.min(prof.length - 1, j + 1)];
    const dr = p1[0] - p0[0], dy = p1[1] - p0[1];
    const n = norm([Math.cos(th) * dy, -dr, Math.sin(th) * dy]);
    pushVert(g, [prof[j][0] * Math.cos(th), prof[j][1], prof[j][0] * Math.sin(th)], n); }
  for (let j = 0; j < prof.length - 1; j++) for (let i = 0; i < seg; i++) {
    const a = j * (seg + 1) + i, b = a + 1, c = a + seg + 1, d = c + 1; g.idx.push(a, b, c, b, d, c); }
  return g; }

function geoCapsule(p) { const r = p.r || 0.25, len = p.len || 0.8, prof = [];
  for (let i = 0; i <= 6; i++) { const a = -Math.PI / 2 + i / 6 * Math.PI / 2; prof.push([Math.max(0.001, r * Math.cos(a)), -len / 2 + r * Math.sin(a)]); }
  for (let i = 1; i <= 6; i++) { const a = i / 6 * Math.PI / 2; prof.push([Math.max(0.001, r * Math.cos(a)), len / 2 + r * Math.sin(a)]); }
  return geoLathe({ profile: prof, seg: p.seg || 20 }); }

function geoPrism(p) { // regular polygon prism, optional through-hole
  const sides = p.sides || 6, r = p.r || 0.6, h = p.h || 0.5, hole = p.hole || 0, g = Geo();
  const pt = (i, rr, y) => { const th = i / sides * Math.PI * 2 + Math.PI / sides; return [rr * Math.cos(th), y, rr * Math.sin(th)]; };
  for (let i = 0; i < sides; i++) {
    const a = pt(i, r, -h/2), b = pt(i + 1, r, -h/2), c = pt(i + 1, r, h/2), d = pt(i, r, h/2);
    const n = norm(cross(sub(b, a), sub(d, a))); quad(g, a, b, c, d, n);
    if (hole) { const a2 = pt(i, hole, -h/2), b2 = pt(i + 1, hole, -h/2), c2 = pt(i + 1, hole, h/2), d2 = pt(i, hole, h/2);
      const n2 = norm(cross(sub(d2, a2), sub(b2, a2))); quad(g, a2, b2, c2, d2, n2);
      quad(g, d, c, c2, d2, [0, 1, 0]); quad(g, b, a, a2, b2, [0, -1, 0]); }
    else { const ci = pushVert(g, [0, h/2, 0], [0,1,0]); const i1 = pushVert(g, d, [0,1,0]), i2 = pushVert(g, c, [0,1,0]); g.idx.push(ci, i2, i1);
           const cj = pushVert(g, [0, -h/2, 0], [0,-1,0]); const j1 = pushVert(g, a, [0,-1,0]), j2 = pushVert(g, b, [0,-1,0]); g.idx.push(cj, j1, j2); }
  }
  return g; }

function geoExtrude(p) { // polygon [[x,y]...] extruded along z by depth, centred
  const poly = p.points || [[-0.5,-0.5],[0.5,-0.5],[0.5,0.5],[-0.5,0.5]], depth = p.depth || 0.4, g = Geo();
  const n = poly.length;
  for (let i = 0; i < n; i++) { const a = poly[i], b = poly[(i + 1) % n];
    const e = [b[0] - a[0], b[1] - a[1]]; const nn = norm([e[1], -e[0], 0]);
    quad(g, [a[0], a[1], -depth/2], [b[0], b[1], -depth/2], [b[0], b[1], depth/2], [a[0], a[1], depth/2], nn); }
  // caps: fan from centroid (convex-ish polygons; documented v0.1 limit, repair hint in checks)
  const cx = poly.reduce((s, q) => s + q[0], 0) / n, cy = poly.reduce((s, q) => s + q[1], 0) / n;
  for (const [z, nz] of [[depth/2, 1], [-depth/2, -1]]) {
    const ci = pushVert(g, [cx, cy, z], [0, 0, nz]);
    for (let i = 0; i < n; i++) { const a = poly[i], b = poly[(i + 1) % n];
      const ia = pushVert(g, [a[0], a[1], z], [0, 0, nz]), ib = pushVert(g, [b[0], b[1], z], [0, 0, nz]);
      if (nz > 0) g.idx.push(ci, ia, ib); else g.idx.push(ci, ib, ia); } }
  return g; }

function geoTube(p) { // tube along points [[x,y,z]...]
  const pts = p.points || [[0,0,0],[0,1,0]], r = p.r || 0.08, seg = p.seg || 10, g = Geo();
  const curve = [];
  const P = i => pts[clamp(i, 0, pts.length - 1)];
  const samples = p.samples || Math.max(8, pts.length * 8);
  for (let s = 0; s <= samples; s++) { const t = s / samples * (pts.length - 1), i = Math.floor(t), f = t - i;
    const p0 = P(i - 1), p1 = P(i), p2 = P(i + 1), p3 = P(i + 2), out = [0, 0, 0];
    for (let k = 0; k < 3; k++) out[k] = 0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * f +
      (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * f * f + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * f * f * f);
    curve.push(out); }
  let up = [0, 1, 0];
  for (let s = 0; s < curve.length; s++) {
    const tan = norm(sub(curve[Math.min(s + 1, curve.length - 1)], curve[Math.max(s - 1, 0)]));
    if (Math.abs(dot(tan, up)) > 0.9) up = [1, 0, 0];
    const side = norm(cross(up, tan)), upv = cross(tan, side);
    const rr = r * (p.taper ? lerp(1, p.taper, s / (curve.length - 1)) : 1);
    for (let i = 0; i <= seg; i++) { const th = i / seg * Math.PI * 2;
      const n = [Math.cos(th) * side[0] + Math.sin(th) * upv[0], Math.cos(th) * side[1] + Math.sin(th) * upv[1], Math.cos(th) * side[2] + Math.sin(th) * upv[2]];
      pushVert(g, [curve[s][0] + rr * n[0], curve[s][1] + rr * n[1], curve[s][2] + rr * n[2]], n); } }
  for (let s = 0; s < curve.length - 1; s++) for (let i = 0; i < seg; i++) {
    const a = s * (seg + 1) + i, b = a + seg + 1; g.idx.push(a, b, a + 1, a + 1, b, b + 1); }
  g.closed = false; return g; }

function geoGear(p) { const teeth = p.teeth || 12, r = p.r || 0.7, h = p.h || 0.25, pts = [];
  for (let i = 0; i < teeth; i++) { const a = i / teeth * Math.PI * 2, step = Math.PI * 2 / teeth;
    for (const [f, rr] of [[0, r * 0.82], [0.25, r * 0.82], [0.38, r], [0.62, r], [0.75, r * 0.82]])
      pts.push([rr * Math.cos(a + step * f), rr * Math.sin(a + step * f)]); }
  const g = geoExtrude({ points: pts, depth: h });
  return g; }

/* ---------------- composite / procedural generators ----------------
 * Each returns an array of {geo, material, name} parts in local space. */
function part(geo, material, name) { return { geo, material: resolveMaterial(material), name: name || 'part' }; }
function xform(geo, pos, rot, scale) { const g = Geo(); mergeGeo(g, geo, matCompose(pos, rot, scale)); return g; }
/* Semantic LOD: p.lod in (0,1] scales tessellation only; authored recipe
 * (no lod) is byte-identical full detail. Instant preview sets lod. */
function lodSeg(p, full, min) { return p.lod ? Math.max(min || 4, Math.round(full * p.lod)) : full; }

function genBolt(p) { const r = p.r || 0.32, len = p.len || 2.2, pitch = p.pitch || r * 0.55;
  const parts = [];
  parts.push(part(xform(geoCylinder({ r: r * 0.92, h: len, seg: lodSeg(p, 36, 10) }), [0, 0, 0]), p.material || 'steel', 'shaft'));
  // helical thread: tube swept around shaft
  const turns = len / pitch, pts = [], steps = Math.floor(turns * (p.lod ? Math.max(5, Math.round(20 * p.lod)) : 20));
  for (let i = 0; i <= steps; i++) { const t = i / steps, a = t * turns * Math.PI * 2;
    pts.push([(r * 0.94) * Math.cos(a), -len / 2 + pitch / 2 + t * (len - pitch), (r * 0.94) * Math.sin(a)]); }
  const thread = geoTube({ points: pts, r: pitch * 0.27, seg: lodSeg(p, 7, 4), samples: p.lod ? steps : undefined }); thread.closed = true;
  parts.push(part(thread, p.material || 'steel', 'thread'));
  parts.push(part(xform(geoPrism({ sides: 6, r: r * 1.75, h: r * 1.1 }), [0, len / 2 + r * 0.55, 0]), p.material || 'steel', 'head'));
  parts.push(part(xform(geoCylinder({ r: r * 1.45, h: r * 0.28, seg: lodSeg(p, 36, 10) }), [0, len / 2 + r * 0.12, 0]), p.material || 'brushedSteel', 'washerFace'));
  return parts; }

function genNut(p) { const r = p.r || 0.56, h = p.h || 0.5, hole = p.hole || r * 0.58;
  const parts = [part(geoPrism({ sides: 6, r, h, hole }), p.material || 'steel', 'hex')];
  for (const s of [1, -1]) // chamfer rings top/bottom
    parts.push(part(xform(geoLathe({ profile: [[hole, 0], [r * 0.86, 0], [r * 0.72, h * 0.16 * s]], seg: lodSeg(p, 36, 12) }),
      [0, s * h / 2, 0], s > 0 ? [0, 0, 0] : [180, 0, 0]), p.material || 'brushedSteel', 'chamfer'));
  return parts; }

function genWrench(p) { const len = p.len || 2.6, jawR = p.jawR || 0.62;
  // local space: handle along +X lying flat, ring horizontal (XZ) at far end,
  // so gripping a vertical nut is just a Y rotation at the nut centre.
  const handleRaw = geoExtrude({ points: [[0, -0.23], [len * 0.8, -0.15], [len * 0.8, 0.15], [0, 0.23]], depth: 0.15 });
  const handle = xform(handleRaw, [0, 0, 0], [90, 0, 0]);
  const ringRaw = geoTorus({ R: jawR * 0.86, r: jawR * 0.15, seg: lodSeg(p, 44, 14), tubeSeg: lodSeg(p, 14, 6), arc: 322 });
  const ring = xform(xform(ringRaw, [len * 0.8 + jawR * 0.5, 0, 0], [0, 128, 0]), [0, 0, 0], [0, 0, 0], [1, 0.62, 1]);
  return [part(handle, p.material || 'chrome', 'handle'), part(ring, p.material || 'chrome', 'ring')]; }

function genTerrain(p) { const size = p.size || 40, seg = p.seg || 64, amp = p.amp || 3, seed = p.seed || 7;
  const g = Geo(); g.closed = false;
  for (let j = 0; j <= seg; j++) for (let i = 0; i <= seg; i++) {
    const x = (i / seg - 0.5) * size, z = (j / seg - 0.5) * size;
    const edge = 1 - Math.pow(Math.max(Math.abs(x), Math.abs(z)) / (size / 2), 4);
    const y = (fbm(x * 0.06 + seed, z * 0.06, seed, 5) - 0.45) * amp * 2 * Math.max(0, edge);
    pushVert(g, [x, y, z], [0, 1, 0]); }
  for (let j = 0; j < seg; j++) for (let i = 0; i < seg; i++) {
    const a = j * (seg + 1) + i, b = a + 1, c = a + seg + 1, d = c + 1; g.idx.push(a, c, b, b, c, d); }
  computeNormals(g);
  return [part(g, p.material || { preset: 'stone', color: [0.35, 0.45, 0.30] }, 'terrain')]; }

function genCity(p) { // procedural city: one recipe node -> thousands of instances
  const seed = p.seed || 42, rand = rng(seed);
  const blocksX = p.blocksX || 7, blocksZ = p.blocksZ || 7, block = p.blockSize || 14, road = p.roadWidth || 5;
  const density = p.density || 0.92, maxH = p.maxHeight || 42;
  const bodies = Geo(), windows = Geo(), roofs = Geo(), trunks = Geo(), canopies = Geo(), lamps = Geo();
  let instances = 0;
  const palette = p.palette || [[0.72,0.70,0.68],[0.62,0.64,0.68],[0.78,0.72,0.64],[0.55,0.60,0.66],[0.68,0.62,0.58],[0.48,0.52,0.58]];
  for (let bx = 0; bx < blocksX; bx++) for (let bz = 0; bz < blocksZ; bz++) {
    const cx = (bx - (blocksX - 1) / 2) * (block + road), cz = (bz - (blocksZ - 1) / 2) * (block + road);
    const distC = Math.hypot(bx - (blocksX - 1) / 2, bz - (blocksZ - 1) / 2) / Math.max(blocksX, blocksZ);
    const lots = 2 + Math.floor(rand() * 3);
    for (let l = 0; l < lots; l++) {
      if (rand() > density) continue;
      const w = 3.5 + rand() * (block / lots), d = 3.5 + rand() * (block / lots);
      const h = Math.max(3, maxH * Math.pow(rand(), 1.6) * (1.15 - distC) + 2);
      const x = cx + (rand() - 0.5) * (block - w), z = cz + (rand() - 0.5) * (block - d);
      const col = palette[Math.floor(rand() * palette.length)];
      const b = geoBox({ size: [w, h, d] });
      // vertex-colour the body so one merged mesh carries the whole palette
      b.col = []; for (let i = 0; i < b.pos.length / 3; i++) b.col.push(col[0], col[1], col[2]);
      mergeGeo(bodies, b, matCompose([x, h / 2, z])); instances++;
      mergeGeo(roofs, geoBox({ size: [w * 1.02, 0.35, d * 1.02] }), matCompose([x, h + 0.17, z])); instances++;
      if (rand() < 0.5) { mergeGeo(roofs, geoBox({ size: [w * 0.3, 1.1, d * 0.3] }), matCompose([x, h + 0.9, z])); instances++; }
      // lit windows on two facades
      const floors = Math.floor(h / 2.6), cols = Math.max(2, Math.floor(w / 1.7));
      for (let f = 0; f < floors; f++) for (let cix = 0; cix < cols; cix++) {
        if (rand() < 0.45) continue;
        const wx = x - w / 2 + (cix + 0.5) * (w / cols), wy = 1.6 + f * 2.6;
        const warm = rand() < 0.75;
        const q = Geo(); const wc = warm ? [1, 0.72, 0.38] : [0.65, 0.82, 1];
        const s = 0.42;
        const i0 = pushVert(q, [wx - s, wy - s * 1.3, z + d / 2 + 0.03], [0, 0, 1], wc);
        const i1 = pushVert(q, [wx + s, wy - s * 1.3, z + d / 2 + 0.03], [0, 0, 1], wc);
        const i2 = pushVert(q, [wx + s, wy + s * 1.3, z + d / 2 + 0.03], [0, 0, 1], wc);
        const i3 = pushVert(q, [wx - s, wy + s * 1.3, z + d / 2 + 0.03], [0, 0, 1], wc);
        q.idx.push(i0, i1, i2, i0, i2, i3); q.closed = false;
        mergeGeo(windows, q); instances++;
      }
    }
    // street trees + lamps around block
    for (let t = 0; t < 4; t++) {
      const tx = cx + (rand() - 0.5) * block, tz = cz + (block / 2 + road / 2 - 0.8) * (t % 2 ? 1 : -1);
      mergeGeo(trunks, geoCylinder({ r: 0.14, h: 1.6, seg: 7 }), matCompose([tx, 0.8, tz]));
      mergeGeo(canopies, geoSphere({ r: 1.05 + rand() * 0.5, seg: 10, rough: 0.25, seed: seed + t }), matCompose([tx, 2.6, tz]));
      instances += 2;
    }
    mergeGeo(lamps, geoSphere({ r: 0.22, seg: 8 }), matCompose([cx + block / 2 + 1, 4.4, cz + block / 2 + 1]));
    mergeGeo(trunks, geoCylinder({ r: 0.07, h: 4.4, seg: 6 }), matCompose([cx + block / 2 + 1, 2.2, cz + block / 2 + 1]));
    instances += 2;
  }
  const groundSize = Math.max(blocksX, blocksZ) * (block + road) + road * 2;
  const ground = xform(geoBox({ size: [groundSize, 0.2, groundSize] }), [0, -0.1, 0]);
  const parts = [
    part(ground, { color: [0.16, 0.17, 0.19], roughness: 0.95 }, 'ground'),
    part(bodies, { color: [1, 1, 1], roughness: 0.75, metalness: 0.05 }, 'buildings'),
    part(roofs, { color: [0.25, 0.25, 0.27], roughness: 0.9 }, 'roofs'),
    part(windows, { color: [1, 1, 1], emissive: [1, 0.8, 0.5], emissiveIntensity: 1.6, roughness: 0.4 }, 'windows'),
    part(trunks, 'wood', 'trunks'), part(canopies, 'leaf', 'canopies'),
    part(lamps, 'emissiveWarm', 'lamps')
  ];
  parts.instances = instances;
  return parts; }

function genTree(p) { const h = p.h || 3, seed = p.seed || 3, rand = rng(seed);
  const parts = [part(xform(geoCylinder({ rTop: 0.09, rBot: 0.2, h: h * 0.55, seg: 9 }), [0, h * 0.27, 0]), 'wood', 'trunk')];
  const blobs = p.blobs || 5;
  for (let i = 0; i < blobs; i++) {
    const a = i / blobs * Math.PI * 2, rr = i === 0 ? 0 : h * 0.22;
    parts.push(part(xform(geoSphere({ r: h * (0.30 - i * 0.02), seg: 14, rough: 0.35, seed: seed + i * 7 }),
      [Math.cos(a) * rr, h * (0.62 + (i === 0 ? 0.22 : rand() * 0.18)), Math.sin(a) * rr]),
      { preset: 'leaf', color: [0.14 + rand() * 0.08, 0.38 + rand() * 0.14, 0.16] }, 'canopy')); }
  return parts; }

function genCharacter(p) { // parametric performer: proportions + pose, faceless visor option
  const H = p.height || 1.78, pose = p.pose || {};
  const suit = p.suit || 'clothBlack', accent = p.accent || 'yellowPaint';
  const parts = [];
  const legL = pose.legL || [0, 0], legR = pose.legR || [0, 0];       // [hipPitch, kneeBend] deg
  const armL = pose.armL || [8, -14], armR = pose.armR || [-8, -14]; // [shoulderPitch, elbowBend]
  const lean = pose.lean || 0, crouch = pose.crouch || 0;
  const hipY = H * 0.52 - crouch;
  function limb(x, y, pitch, bend, upperLen, lowerLen, r, mat, bootMat) {
    const hip = matCompose([x, y, 0], [pitch, 0, 0]);
    const up = Geo(); mergeGeo(up, geoCapsule({ r, len: upperLen, seg: lodSeg(p, 20, 8) }), matMul(hip, matCompose([0, -upperLen / 2, 0])));
    const kneeM = matMul(hip, matCompose([0, -upperLen, 0], [bend, 0, 0]));
    const lo = Geo(); mergeGeo(lo, geoCapsule({ r: r * 0.85, len: lowerLen, seg: lodSeg(p, 20, 8) }), matMul(kneeM, matCompose([0, -lowerLen / 2, 0])));
    parts.push(part(up, mat, 'limbUpper'), part(lo, mat, 'limbLower'));
    if (bootMat) { const footM = matMul(kneeM, matCompose([0, -lowerLen - r * 0.4, r * 0.9]));
      const foot = Geo(); mergeGeo(foot, geoBox({ size: [r * 1.7, r * 1.1, r * 3.4] }), footM);
      parts.push(part(foot, bootMat, 'boot')); }
    return kneeM;
  }
  limb(-H * 0.06, hipY, legL[0], legL[1], H * 0.26, H * 0.24, H * 0.058, suit, 'rubber');
  limb(H * 0.06, hipY, legR[0], legR[1], H * 0.26, H * 0.24, H * 0.058, suit, 'rubber');
  const torsoM = matCompose([0, hipY, 0], [lean, pose.twist || 0, 0]);
  const torso = Geo(); mergeGeo(torso, geoLathe({ seg: lodSeg(p, 24, 10), profile: [
    [0.001, -H * 0.02], [H * 0.10, 0], [H * 0.112, H * 0.16], [H * 0.122, H * 0.30], [H * 0.10, H * 0.40], [H * 0.04, H * 0.44]] }), torsoM);
  parts.push(part(torso, suit, 'torso'));
  const zip = Geo(); mergeGeo(zip, geoBox({ size: [H * 0.016, H * 0.36, H * 0.012] }),
    matMul(torsoM, matCompose([0, H * 0.20, H * 0.121])));
  parts.push(part(zip, accent, 'zip'));
  const belt = Geo(); mergeGeo(belt, geoTorus({ R: H * 0.088, r: H * 0.014, seg: lodSeg(p, 28, 10), tubeSeg: lodSeg(p, 8, 5) }),
    matMul(torsoM, matCompose([0, H * 0.045, 0])));
  parts.push(part(belt, accent, 'belt'));
  function arm(side, prm) {
    const sh = matMul(torsoM, matCompose([side * H * 0.115, H * 0.385, 0], [prm[0], 0, side * (prm[2] || 10)]));
    const up = Geo(); mergeGeo(up, geoCapsule({ r: H * 0.046, len: H * 0.20, seg: lodSeg(p, 20, 8) }), matMul(sh, matCompose([0, -H * 0.10, 0])));
    const el = matMul(sh, matCompose([0, -H * 0.20, 0], [prm[1], 0, 0]));
    const lo = Geo(); mergeGeo(lo, geoCapsule({ r: H * 0.04, len: H * 0.18, seg: lodSeg(p, 20, 8) }), matMul(el, matCompose([0, -H * 0.09, 0])));
    const cuff = Geo(); mergeGeo(cuff, geoTorus({ R: H * 0.034, r: H * 0.010, seg: lodSeg(p, 20, 8), tubeSeg: lodSeg(p, 8, 5) }),
      matMul(el, matCompose([0, -H * 0.165, 0])));
    const hand = Geo(); mergeGeo(hand, geoSphere({ r: H * 0.038, seg: lodSeg(p, 14, 7) }), matMul(el, matCompose([0, -H * 0.205, 0])));
    parts.push(part(up, suit, 'armUpper'), part(lo, suit, 'armLower'), part(cuff, accent, 'cuff'), part(hand, 'rubber', 'glove'));
  }
  arm(-1, armL); arm(1, armR);
  const headM = matMul(torsoM, matCompose([0, H * 0.44, 0], [pose.headPitch || 0, pose.headYaw || 0, 0]));
  const head = Geo(); mergeGeo(head, geoSphere({ r: H * 0.072, seg: lodSeg(p, 26, 10), squashY: 1.12 }), matMul(headM, matCompose([0, H * 0.075, 0])));
  parts.push(part(head, p.helmet === false ? 'skin' : suit, 'head'));
  if (p.helmet !== false) {
    const visor = Geo(); mergeGeo(visor, geoSphere({ r: H * 0.066, seg: lodSeg(p, 22, 9), squashY: 0.62 }),
      matMul(headM, matCompose([0, H * 0.082, H * 0.030])));
    parts.push(part(visor, { color: [0.03, 0.03, 0.04], metalness: 0.6, roughness: 0.12 }, 'visor'));
    const stripe = Geo(); mergeGeo(stripe, geoBox({ size: [H * 0.105, H * 0.016, H * 0.02] }),
      matMul(headM, matCompose([0, H * 0.088, H * 0.082], [-8, 0, 0])));
    parts.push(part(stripe, { preset: 'yellowPaint', emissive: [0.96, 0.72, 0.05], emissiveIntensity: 1.4 }, 'visorStripe'));
    const hood = Geo(); mergeGeo(hood, geoTorus({ R: H * 0.082, r: H * 0.026, seg: lodSeg(p, 24, 10), tubeSeg: lodSeg(p, 10, 5), arc: 230 }),
      matMul(headM, matCompose([0, H * 0.07, -H * 0.012], [90, 0, 155])));
    parts.push(part(hood, suit, 'hood'));
  }
  return parts; }

function genParticles(p) { // fire / water / smoke / sparks / snow — deterministic recipe sim
  const kind = p.kind || 'fire', count = p.count || 420, seed = p.seed || 5, rand = rng(seed);
  const height = p.height || 2.4, radius = p.radius || 0.8, t = p.time || 0;
  const g = Geo(); g.closed = false; g.col = [];
  /* Stamp one template per particle instead of allocating a Geo + matrix
   * per particle per frame (dynamic-field cost in instant export). */
  const tmpl = kind === 'rain' ? geoBox({ size: [0.012, 0.34, 0.012] })
    : geoSphere({ r: 1, seg: lodSeg(p, 7, 4), rings: lodSeg(p, 5, 2) });
  if (kind === 'rain') { const m = matCompose([0, 0, 0], [0, 0, 9]);
    for (let i = 0; i < tmpl.pos.length; i += 3) {
      const q = matPoint(m, [tmpl.pos[i], tmpl.pos[i+1], tmpl.pos[i+2]]);
      const n = matNormal(m, [tmpl.norm[i], tmpl.norm[i+1], tmpl.norm[i+2]]);
      tmpl.pos[i] = q[0]; tmpl.pos[i+1] = q[1]; tmpl.pos[i+2] = q[2];
      tmpl.norm[i] = n[0]; tmpl.norm[i+1] = n[1]; tmpl.norm[i+2] = n[2]; } }
  for (let i = 0; i < count; i++) {
    const life = (rand() + t * (p.speed || 0.35)) % 1; // 0 born -> 1 dead, loops with time
    const a = rand() * Math.PI * 2; let pos, r, col;
    if (kind === 'fire') {
      const rr = radius * (1 - life * 0.85) * Math.sqrt(rand());
      pos = [Math.cos(a) * rr + Math.sin(life * 9 + seed) * 0.12 * life, life * height, Math.sin(a) * rr];
      r = 0.16 * (1 - life * 0.55) * (0.7 + rand() * 0.6);
      col = life < 0.18 ? [1, 0.85, 0.4] : life < 0.45 ? [1, 0.45, 0.06] : life < 0.78 ? [0.88, 0.18, 0.03] : [0.3, 0.05, 0.03];
    } else if (kind === 'smoke') {
      const rr = radius * (0.4 + life * 1.3) * Math.sqrt(rand());
      pos = [Math.cos(a) * rr + life * (p.wind || 0.8), life * height, Math.sin(a) * rr];
      r = 0.22 + life * 0.55; const v = 0.32 + rand() * 0.18; col = [v, v, v * 1.05];
    } else if (kind === 'water') { // fountain parabolas
      const ang = a, spread = 0.25 + rand() * 0.75, v0 = height;
      const tt = life * 1.4;
      pos = [Math.cos(ang) * spread * tt * radius, Math.max(0.04, v0 * tt - 2.6 * tt * tt), Math.sin(ang) * spread * tt * radius];
      r = 0.035 + rand() * 0.05; col = [0.55, 0.78, 1];
    } else if (kind === 'sparks') {
      const tt = life; pos = [Math.cos(a) * radius * tt * (0.4 + rand()), height * tt - 2.2 * tt * tt, Math.sin(a) * radius * tt * (0.4 + rand())];
      r = 0.032 + rand() * 0.03; col = [1, 0.75, 0.3];
    } else if (kind === 'flow') { // gutter stream: travels +X, ripples, accelerates to drain
      const u = life;
      pos = [(u - 0.5) * height, 0.02 + Math.sin(u * 40 + rand() * 6) * 0.012, (rand() - 0.5) * radius];
      r = 0.025 + rand() * 0.04; col = [0.62, 0.82, 1];
    } else { // snow / rain volume
      pos = [(rand() - 0.5) * radius * 6, (1 - life) * height, (rand() - 0.5) * radius * 6];
      r = kind === 'rain' ? 0.012 : 0.03 + rand() * 0.03; col = kind === 'rain' ? [0.7, 0.85, 1] : [1, 1, 1];
    }
    const base = g.pos.length / 3, sc = kind === 'rain' ? 1 : r * (p.size || 1);
    for (let k = 0; k < tmpl.pos.length; k += 3) {
      g.pos.push(pos[0] + tmpl.pos[k] * sc, pos[1] + tmpl.pos[k+1] * sc, pos[2] + tmpl.pos[k+2] * sc);
      g.norm.push(tmpl.norm[k], tmpl.norm[k+1], tmpl.norm[k+2]);
      g.col.push(col[0], col[1], col[2]); }
    for (const ix of tmpl.idx) g.idx.push(ix + base);
  }
  const mats = { fire: { color: [1,1,1], emissive: [1, 0.5, 0.12], emissiveIntensity: 2.6, roughness: 1, opacity: 0.92 },
    smoke: { color: [0.55,0.55,0.6], roughness: 1, opacity: 0.3 },
    water: { color: [1,1,1], emissive: [0.15, 0.35, 0.6], emissiveIntensity: 0.7, roughness: 0.1, opacity: 0.85 },
    sparks: { color: [1,1,1], emissive: [1, 0.65, 0.2], emissiveIntensity: 3.2, roughness: 1 },
    snow: { color: [1,1,1], roughness: 0.9 }, rain: { color: [1,1,1], opacity: 0.55, roughness: 0.2 },
    flow: { color: [1,1,1], emissive: [0.2, 0.4, 0.65], emissiveIntensity: 0.8, roughness: 0.08, opacity: 0.85 } };
  const parts = [part(g, mats[kind] || mats.fire, kind)]; parts.instances = count; return parts; }

function genCloth(p) { const w = p.w || 2.4, h = p.h || 1.6, seg = p.seg || 26, wave = p.wave || 0.22, t = p.time || 0;
  const g = Geo(); g.closed = false;
  for (let j = 0; j <= seg; j++) for (let i = 0; i <= seg; i++) {
    const u = i / seg, v = j / seg;
    const x = (u - 0.5) * w, y = (0.5 - v) * h;
    const z = Math.sin(u * 9 - t * 6) * wave * u + Math.sin(v * 5 + u * 4 - t * 4) * wave * 0.35 * u;
    pushVert(g, [x, y, z], [0, 0, 1]); }
  for (let j = 0; j < seg; j++) for (let i = 0; i < seg; i++) {
    const a = j * (seg + 1) + i, b = a + 1, c = a + seg + 1, d = c + 1; g.idx.push(a, b, c, b, d, c); }
  computeNormals(g);
  return [part(g, Object.assign({ doubleSide: true }, resolveMaterial(p.material || 'yellowPaint')), 'cloth')]; }

function genWaterSurface(p) { const size = p.size || 16, seg = p.seg || 40, amp = p.amp || 0.09, t = p.time || 0;
  const g = Geo(); g.closed = false;
  for (let j = 0; j <= seg; j++) for (let i = 0; i <= seg; i++) {
    const x = (i / seg - 0.5) * size, z = (j / seg - 0.5) * size;
    const y = Math.sin(x * 1.4 + t * 2.2) * amp + Math.cos(z * 1.9 - t * 1.7) * amp * 0.7 +
              Math.sin((x + z) * 3.1 + t * 3) * amp * 0.35;
    pushVert(g, [x, y, z], [0, 1, 0]); }
  for (let j = 0; j < seg; j++) for (let i = 0; i < seg; i++) {
    const a = j * (seg + 1) + i, b = a + 1, c = a + seg + 1, d = c + 1; g.idx.push(a, c, b, b, c, d); }
  computeNormals(g);
  return [part(g, p.material || 'water', 'water')]; }

function genScatter(p) { // instance a primitive across an area — recipe stays tiny
  const count = p.count || 120, area = p.area || 18, seed = p.seed || 9, rand = rng(seed);
  const kind = p.of || 'rock', g = Geo(); let instances = 0;
  for (let i = 0; i < count; i++) {
    const x = (rand() - 0.5) * area, z = (rand() - 0.5) * area;
    if (p.clearCenter && Math.hypot(x, z) < p.clearCenter) continue;
    const s = (p.scale || 0.5) * (0.6 + rand() * 0.9);
    let geo;
    if (kind === 'rock') geo = geoSphere({ r: s, seg: 10, rough: 0.5, seed: seed + i, squashY: 0.72 });
    else if (kind === 'grass') geo = geoCylinder({ rTop: 0.001, rBot: s * 0.16, h: s * 1.6, seg: 5 });
    else if (kind === 'pine') geo = geoCylinder({ rTop: 0.001, rBot: s * 0.55, h: s * 2.6, seg: 9 });
    else geo = geoSphere({ r: s, seg: 10 });
    mergeGeo(g, geo, matCompose([x, kind === 'rock' ? s * 0.35 : s * (kind === 'pine' ? 1.3 : 0.8), z], [0, rand() * 360, 0]));
    instances++; }
  const mats = { rock: 'stone', grass: 'leaf', pine: { preset: 'leaf', color: [0.10, 0.32, 0.16] } };
  const parts = [part(g, p.material || mats[kind] || 'stone', 'scatter')]; parts.instances = instances; return parts; }

function genBuilding(p) { const w = p.w || 6, d = p.d || 6, h = p.h || 16, rand = rng(p.seed || 4);
  const parts = [part(xform(geoBox({ size: [w, h, d] }), [0, h / 2, 0]), p.material || { color: [0.66, 0.64, 0.62], roughness: 0.8 }, 'body')];
  const win = Geo(); win.closed = false;
  const floors = Math.floor(h / 2.8), cols = Math.max(2, Math.floor(w / 1.8));
  for (let f = 0; f < floors; f++) for (let c = 0; c < cols; c++) {
    if (rand() < 0.35) continue;
    const x = -w / 2 + (c + 0.5) * (w / cols), y = 1.8 + f * 2.8, s = 0.36;
    const q = Geo(); const i0 = pushVert(q, [x - s, y - s * 1.25, d / 2 + 0.03], [0,0,1]);
    const i1 = pushVert(q, [x + s, y - s * 1.25, d / 2 + 0.03], [0,0,1]);
    const i2 = pushVert(q, [x + s, y + s * 1.25, d / 2 + 0.03], [0,0,1]);
    const i3 = pushVert(q, [x - s, y + s * 1.25, d / 2 + 0.03], [0,0,1]);
    q.idx.push(i0, i1, i2, i0, i2, i3); mergeGeo(win, q); }
  parts.push(part(win, 'emissiveWarm', 'windows'));
  parts.push(part(xform(geoBox({ size: [w * 1.03, 0.4, d * 1.03] }), [0, h + 0.2, 0]), 'concrete', 'roof'));
  return parts; }

function genStairs(p) { const steps = p.steps || 8, w = p.w || 2.2, rise = p.rise || 0.32, run = p.run || 0.55;
  const g = Geo();
  for (let i = 0; i < steps; i++)
    mergeGeo(g, geoBox({ size: [w, rise * (i + 1), run] }), matCompose([0, rise * (i + 1) / 2, i * run]));
  return [part(g, p.material || 'concrete', 'stairs')]; }

function genArch(p) { const R = p.R || 2.2, r = p.r || 0.32, h = p.h || 2.4;
  const parts = [];
  for (const s of [-1, 1]) parts.push(part(xform(geoCylinder({ r, h, seg: 18 }), [s * R, h / 2, 0]), p.material || 'stone', 'pillar'));
  parts.push(part(xform(geoTorus({ R, r, seg: 36, tubeSeg: 14, arc: 180 }), [0, h, 0], [-90, 0, 0]), p.material || 'stone', 'arc'));
  return parts; }

/* ---------------- node registry (extension point) ---------------- */
const GENERATORS = {
  box: p => [part(geoBox(p), p.material, 'box')],
  sphere: p => [part(geoSphere(p), p.material, 'sphere')],
  blob: p => [part(geoSphere(Object.assign({ rough: 0.35, seg: 36 }, p)), p.material || 'stone', 'blob')], // sculpt-class organic
  cylinder: p => [part(geoCylinder(p), p.material, 'cylinder')],
  cone: p => [part(geoCylinder(Object.assign({}, p, { rTop: 0.001, rBot: p.r || 0.5 })), p.material, 'cone')],
  torus: p => [part(geoTorus(p), p.material, 'torus')],
  capsule: p => [part(geoCapsule(p), p.material, 'capsule')],
  lathe: p => [part(geoLathe(p), p.material, 'lathe')],
  prism: p => [part(geoPrism(p), p.material, 'prism')],
  extrude: p => [part(geoExtrude(p), p.material, 'extrude')],
  tube: p => [part(geoTube(p), p.material, 'tube')],
  gear: p => [part(xform(geoGear(p), [0, 0, 0], [90, 0, 0]), p.material || 'steel', 'gear')],
  plane: p => { const g = Geo(); g.closed = false; const w = (p.w || p.size || 10) / 2, d = (p.d || p.size || 10) / 2;
    quad(g, [-w, 0, -d], [-w, 0, d], [w, 0, d], [w, 0, -d], [0, 1, 0]);
    return [part(g, Object.assign({ doubleSide: true }, resolveMaterial(p.material || 'concrete')), 'plane')]; },
  bolt: genBolt, nut: genNut, wrench: genWrench, terrain: genTerrain, city: genCity,
  tree: genTree, character: genCharacter, particles: genParticles, cloth: genCloth,
  water: genWaterSurface, scatter: genScatter, building: genBuilding, stairs: genStairs, arch: genArch,
  group: () => []
};
function registerNodeType(name, fn) { GENERATORS[name] = fn; } // plugins / ecosystem recipes

const PIPELINE_STAGES = ['previs', 'layout', 'modelling', 'sculpt', 'retopo', 'uv', 'surfacing',
  'rig', 'animation', 'fx', 'lighting', 'render', 'comp', 'grade', 'delivery'];
const STUDIO_ROLES = ['director', 'modeler', 'sculptor', 'animator', 'lighter', 'fx', 'compositor', 'qa'];


/* Recipe normalization: the skill teaches friendly names; the core accepts
 * them all and compiles to one canonical schema (small-model action compiler:
 * invalid scenes should be hard to write, forgiving to read). */
function normalizeNode(n) {
  const out = Object.assign({}, n, n.params || {});
  delete out.params;
  if (!out.id && out.name) out.id = out.name;
  if (!out.pos && out.position) out.pos = out.position;
  if (!out.rot && out.rotation) out.rot = out.rotation;
  if (out.segments && !out.seg) out.seg = out.segments;
  const size = out.size;
  if (out.type === 'hexPrism') { out.type = 'prism'; out.sides = 6;
    if (size) { out.r = size[0] / 2; out.h = size[1]; }
    if (out.hole) out.hole = out.hole / 2; }
  if (out.type === 'threadedBolt') { out.type = 'bolt';
    if (size) { out.r = size[0] / 2; out.len = size[1]; } }
  if (out.type === 'cityBlock') { out.type = 'city';
    if (out.rows) out.blocksZ = out.rows;
    if (out.cols) out.blocksX = out.cols; }
  if (out.type === 'sphere' && size && !out.r) { out.r = size[0] / 2;
    out.scale = [1, size[1] / size[0], size[2] / size[0]]; }
  if (out.type === 'cylinder' && size && !out.r) { out.r = size[0] / 2; out.h = size[1]; }
  if (out.radiusTop !== undefined) out.rTop = out.radiusTop;
  if (out.radiusBottom !== undefined) out.rBot = out.radiusBottom;
  if (out.type === 'torus' && out.tube !== undefined) out.r = out.tube;
  if (out.type === 'tube' && out.radius !== undefined) out.r = out.radius;
  if (out.type === 'terrain' && out.height !== undefined && out.amp === undefined) out.amp = out.height;
  if (out.children) out.children = out.children.map(normalizeNode);
  return out;
}
function normalizeScene(scene) {
  if (scene.__normalized) return scene;
  const out = Object.assign({}, scene, { __normalized: true });
  out.nodes = (scene.nodes || []).map(normalizeNode);
  if (scene.animation && scene.animation.tracks) {
    out.animation = Object.assign({}, scene.animation, { tracks: scene.animation.tracks.map(tr => {
      const t = Object.assign({}, tr);
      if (!t.prop && t.property) t.prop = t.property;
      if (t.prop === 'position') t.prop = 'pos';
      if (t.prop === 'rotation') t.prop = 'rot';
      if (t.ease) t.keys = t.keys.map(k => k.length > 2 ? k : [k[0], k[1], t.ease]);
      return t; }) });
  }
  return out;
}

/* ---------------- scene evaluation + animation ---------------- */
function sampleTrack(keys, t) { // keys [[time, value, easeToNext?], ...]
  if (!keys.length) return undefined;
  if (t <= keys[0][0]) return keys[0][1];
  if (t >= keys[keys.length - 1][0]) return keys[keys.length - 1][1];
  for (let i = 0; i < keys.length - 1; i++) {
    if (t >= keys[i][0] && t <= keys[i + 1][0]) {
      const f = (t - keys[i][0]) / Math.max(1e-6, keys[i + 1][0] - keys[i][0]);
      const e = (EASING[keys[i][2]] || EASING.easeOut)(f);
      const a = keys[i][1], b = keys[i + 1][1];
      if (Array.isArray(a)) return a.map((v, k) => lerp(v, b[k], e));
      return lerp(a, b, e);
    } }
  return keys[keys.length - 1][1];
}
const GEO_CACHE = new Map(); // recipe -> parts; static geometry generated once, reused every frame
function evaluateScene(scene, time, opts) { opts = opts || {}; scene = normalizeScene(scene);
  const t = time || 0;
  const anim = scene.animation || {};
  const overrides = {};
  const lifeTracks = []; // alive-by-default tracks compose onto authored motion instead of replacing it
  for (const tr of anim.tracks || []) {
    if (tr.life && (tr.prop === 'pos' || tr.prop === 'rot')) { lifeTracks.push(tr); continue; }
    overrides[tr.target] = overrides[tr.target] || {};
    overrides[tr.target][tr.prop] = sampleTrack(tr.keys, t);
  }
  const lifeOffsets = {}; // target -> prop -> [{ base recorded by enliven (optional), sampled value }]
  for (const tr of lifeTracks) {
    const v = sampleTrack(tr.keys, t);
    if (!Array.isArray(v)) continue;
    const byProp = lifeOffsets[tr.target] = lifeOffsets[tr.target] || {};
    (byProp[tr.prop] = byProp[tr.prop] || []).push({ base: Array.isArray(tr.base) ? tr.base : null, value: v });
  }
  // Life offset = sampled life value - the base it was generated around.
  // Older life tracks carry no base; then the node's own pos/rot is that base.
  const withLife = (current, nodeBase, list) => !list ? current : current.map((v, k) =>
    list.reduce((acc, L) => acc + L.value[k] - ((L.base || nodeBase || [0, 0, 0])[k] || 0), v));
  const meshes = []; let instances = 0;
  function walk(node, parentM) {
    const ov = overrides[node.id] || {};
    let pos = ov.pos || node.pos || [0, 0, 0];
    let rot = ov.rot || node.rot || [0, 0, 0];
    const life = lifeOffsets[node.id];
    if (life) { // the authored track, or the node itself, stays the base; life adds its offset on top
      pos = withLife(pos, node.pos, life.pos);
      rot = withLife(rot, node.rot, life.rot);
    }
    const scale = ov.scale !== undefined ? ov.scale : node.scale;
    const local = matCompose(pos, rot, scale);
    const world = parentM ? matMul(parentM, local) : local;
    const gen = GENERATORS[node.type];
    if (gen) {
      const params = Object.assign({}, node, { time: t });
      if (ov.params) Object.assign(params, ov.params);
      let parts;
      const dynamic = /particles|cloth|water/.test(node.type);
      if (!dynamic && node.type !== 'group') {
        const keyParams = Object.assign({}, params);
        for (const k of ['id','pos','rot','scale','children','repeat','joins','background','time']) delete keyParams[k];
        const key = node.type + '|' + JSON.stringify(keyParams);
        parts = GEO_CACHE.get(key);
        if (!parts) { parts = gen(params); if (GEO_CACHE.size > 512) GEO_CACHE.clear(); GEO_CACHE.set(key, parts); }
      } else parts = gen(params);
      instances += parts.instances || 1;
      const repeat = node.repeat;
      const reps = repeat ? (repeat.count || 1) : 1;
      for (let rIdx = 0; rIdx < reps; rIdx++) {
        let m = world;
        if (repeat) { const off = (repeat.offset || [1, 0, 0]).map(v => v * rIdx);
          const rotStep = (repeat.rotStep || [0, 0, 0]).map(v => v * rIdx);
          m = matMul(world, matCompose(off, rotStep)); instances++; }
        for (const pt of parts) {
          if (opts.local) { // studio fast path: upload once, transform per frame
            meshes.push({ name: (node.id || node.type) + ':' + pt.name, nodeId: node.id || node.type,
              nodeType: node.type, background: !!node.background, geo: pt.geo, matrix: m,
              dynamic: /particles|cloth|water/.test(node.type),
              material: pt.material, closed: pt.geo.closed });
          } else {
            const g = Geo(); mergeGeo(g, pt.geo, m);
            meshes.push({ name: (node.id || node.type) + ':' + pt.name, nodeId: node.id || node.type, nodeType: node.type, background: !!node.background,
              geo: g, material: pt.material, closed: pt.geo.closed });
          }
        } }
    }
    for (const child of node.children || []) walk(child, world);
  }
  for (const node of scene.nodes || []) walk(node, null);
  const cam = Object.assign({}, scene.camera || { pos: [6, 4, 9], look: [0, 1, 0], fov: 42 });
  if (anim.camera) {
    if (anim.camera.pos) cam.pos = sampleTrack(anim.camera.pos, t);
    if (anim.camera.look) cam.look = sampleTrack(anim.camera.look, t);
    if (anim.camera.fov) cam.fov = sampleTrack(anim.camera.fov, t);
  }
  let triangles = 0, vertices = 0;
  const bounds = { min: [1e9, 1e9, 1e9], max: [-1e9, -1e9, -1e9] };
  for (const m of meshes) {
    triangles += m.geo.idx.length / 3; vertices += m.geo.pos.length / 3;
    if (opts.skipBounds) continue; // instant preview path: bounds not needed
    for (let i = 0; i < m.geo.pos.length; i += 3) {
      const p = m.matrix ? matPoint(m.matrix, [m.geo.pos[i], m.geo.pos[i+1], m.geo.pos[i+2]])
                         : [m.geo.pos[i], m.geo.pos[i+1], m.geo.pos[i+2]];
      for (let k = 0; k < 3; k++) {
        if (p[k] < bounds.min[k]) bounds.min[k] = p[k];
        if (p[k] > bounds.max[k]) bounds.max[k] = p[k]; } }
  }
  return { meshes, camera: cam, lights: scene.lights || defaultLights(),
    environment: scene.environment || {}, triangles, vertices, instances, bounds, time: t };
}
function defaultLights() { return [
  { type: 'directional', dir: [-0.55, -1, -0.35], color: [1, 0.96, 0.9], intensity: 2.6 },
  { type: 'directional', dir: [0.7, -0.35, 0.5], color: [0.65, 0.78, 1], intensity: 0.7 },
  { type: 'point', pos: [0, 6, 4], color: [1, 0.85, 0.6], intensity: 18 } ]; }

/* ---------------- checks: compact feedback for agent self-repair ---------------- */
function checkScene(scene, evaluated) { scene = normalizeScene(scene);
  const ev = evaluated || evaluateScene(scene, 0);
  const warnings = [], errors = [];
  const nodeIds = new Set();
  (function collect(nodes) { for (const n of nodes || []) {
    if (n.id) { if (nodeIds.has(n.id)) errors.push({ code: 'DUP_ID', node: n.id, fix: 'rename one node id' }); nodeIds.add(n.id); }
    if (!GENERATORS[n.type]) errors.push({ code: 'UNKNOWN_TYPE', node: n.id || n.type, fix: 'use a type from `forge spec` or register a plugin' });
    collect(n.children); } })(scene.nodes);
  for (const tr of (scene.animation || {}).tracks || [])
    if (!nodeIds.has(tr.target)) errors.push({ code: 'TRACK_TARGET_MISSING', node: tr.target, fix: 'track target must match a node id' });
  // per-node bounds: floating / overlap / scale sanity
  const byNode = {};
  for (const m of ev.meshes) { const b = byNode[m.nodeId] = byNode[m.nodeId] || { min: [1e9,1e9,1e9], max: [-1e9,-1e9,-1e9], tris: 0, closed: true, type: m.nodeType, background: m.background };
    b.tris += m.geo.idx.length / 3; b.closed = b.closed && m.closed;
    for (let i = 0; i < m.geo.pos.length; i += 3) for (let k = 0; k < 3; k++) {
      b.min[k] = Math.min(b.min[k], m.geo.pos[i + k]); b.max[k] = Math.max(b.max[k], m.geo.pos[i + k]); } }
  const ids = Object.keys(byNode);
  const joinsOf = {}; (function collectJoins(nodes) { for (const n of nodes || []) {
    if (n.id && n.joins) joinsOf[n.id] = n.joins; collectJoins(n.children); } })(scene.nodes);
  for (const id of ids) { const b = byNode[id];
    const size = [b.max[0]-b.min[0], b.max[1]-b.min[1], b.max[2]-b.min[2]];
    if (Math.max(...size) > 500) warnings.push({ code: 'HUGE_NODE', node: id, fix: 'check units — FORGE units are metres' });
    if (!b.closed && /^(box|sphere|cylinder|prism|bolt|nut|gear)$/.test(b.type))
      warnings.push({ code: 'OPEN_SHELL', node: id, fix: 'open geometry: fine for cloth/water, wrong for a solid part' });
  }
  for (let i = 0; i < ids.length; i++) for (let j = i + 1; j < ids.length; j++) {
    const a = byNode[ids[i]], b = byNode[ids[j]];
    if (/particles|scatter|city|terrain|plane|cloth|water/.test(a.type + b.type)) continue;
    if ((joinsOf[ids[i]] || []).includes(ids[j]) || (joinsOf[ids[j]] || []).includes(ids[i])) continue;
    const overlap = [0,1,2].every(k => a.min[k] < b.max[k] && b.min[k] < a.max[k]);
    if (overlap) { const vol = [0,1,2].reduce((s, k) => s * (Math.min(a.max[k], b.max[k]) - Math.max(a.min[k], b.min[k])), 1);
      const va = [0,1,2].reduce((s, k) => s * (a.max[k] - a.min[k]), 1);
      const vb = [0,1,2].reduce((s, k) => s * (b.max[k] - b.min[k]), 1);
      if (vol > 0.62 * Math.min(va, vb) && va > 0) warnings.push({ code: 'DEEP_OVERLAP', node: ids[i] + '∩' + ids[j],
        fix: 'parts interpenetrate >55% of the smaller AABB — intended join or misplacement?' }); }
  }
  // camera framing: project bounds corners
  const cam = ev.camera, frame = cameraFrame(cam);
  const fb = { min: [1e9,1e9,1e9], max: [-1e9,-1e9,-1e9] };
  for (const id of ids) { const b = byNode[id]; if (b.background) continue;
    for (let k = 0; k < 3; k++) { fb.min[k] = Math.min(fb.min[k], b.min[k]); fb.max[k] = Math.max(fb.max[k], b.max[k]); } }
  if (fb.min[0] > 1e8) { fb.min = ev.bounds.min; fb.max = ev.bounds.max; }
  let minX = 1e9, maxX = -1e9, minY = 1e9, maxY = -1e9, behind = 0;
  for (const x of [fb.min[0], fb.max[0]]) for (const y of [fb.min[1], fb.max[1]])
    for (const z of [fb.min[2], fb.max[2]]) {
      const v = toCam(frame, [x, y, z]);
      if (v[2] <= 0.05) { behind++; continue; }
      const f = 1 / Math.tan((cam.fov || 42) * D2R / 2);
      minX = Math.min(minX, v[0] / v[2] * f); maxX = Math.max(maxX, v[0] / v[2] * f);
      minY = Math.min(minY, v[1] / v[2] * f); maxY = Math.max(maxY, v[1] / v[2] * f); }
  const fillX = (maxX - minX) / 2, fillY = (maxY - minY) / 2;
  if (behind) warnings.push({ code: 'BEHIND_CAMERA', fix: 'part of scene is behind camera — pull camera back' });
  if (fillY < 0.35 && fillX < 0.35) warnings.push({ code: 'SUBJECT_SMALL', fix: 'subject fills <35% of frame — move camera closer or raise focal length (lower fov)' });
  if (fillY > 1.08 || fillX > 1.9) warnings.push({ code: 'SUBJECT_CROPPED', fix: 'subject overflows frame — pull back unless crop is the shot' });
  if (!(scene.lights || []).length) warnings.push({ code: 'DEFAULT_LIGHTS', fix: 'no lights authored — three-point rig auto-applied; author lights for a look' });
  const score = clamp(100 - errors.length * 25 - warnings.length * 6, 0, 100);
  return { ok: errors.length === 0, score, errors, warnings,
    stats: { nodes: ids.length, meshes: ev.meshes.length, instances: ev.instances,
      triangles: Math.round(ev.triangles), vertices: Math.round(ev.vertices),
      bounds: { min: ev.bounds.min.map(v => +v.toFixed(2)), max: ev.bounds.max.map(v => +v.toFixed(2)) },
      frameFill: { x: +fillX.toFixed(2), y: +fillY.toFixed(2) } } };
}
function cameraFrame(cam) {
  const fwd = norm(sub(cam.look, cam.pos));
  const right = norm(cross(fwd, cam.up || [0, 1, 0]));
  const up = cross(right, fwd);
  return { pos: cam.pos, fwd, right, up };
}
function toCam(frame, p) { const d = sub(p, frame.pos);
  return [dot(d, frame.right), dot(d, frame.up), dot(d, frame.fwd)]; }

/* ---------------- software renderer (reference path; studio uses WebGL) ----------------
 * Per-pixel Blinn-Phong + fresnel + hemisphere ambient + directional shadow map
 * + fog + ACES tonemap. Deterministic: same recipe + time = same pixels. */
function renderScene(scene, opts) {
  opts = opts || {};
  const W = opts.width || 1280, H = opts.height || 720, ss = opts.supersample || 1;
  const ev = opts.evaluated || evaluateScene(scene, opts.time || 0);
  const w = W * ss, h = H * ss;
  const color = new Float32Array(w * h * 3), depth = new Float32Array(w * h).fill(1e9);
  const env = ev.environment;
  const skyTop = env.skyTop ? hexOr(env.skyTop) : [0.36, 0.55, 0.82];
  const skyBot = env.skyBottom ? hexOr(env.skyBottom) : [0.88, 0.86, 0.80];
  const fogColor = env.fogColor ? hexOr(env.fogColor) : skyBot;
  const fogDensity = env.fog !== undefined ? env.fog : 0.004;
  for (let y = 0; y < h; y++) { const t = y / h;
    const c = [lerp(skyTop[0], skyBot[0], Math.pow(t, 0.75)), lerp(skyTop[1], skyBot[1], Math.pow(t, 0.75)), lerp(skyTop[2], skyBot[2], Math.pow(t, 0.75))];
    for (let x = 0; x < w; x++) { const i = (y * w + x) * 3; color[i] = c[0]; color[i+1] = c[1]; color[i+2] = c[2]; } }
  const cam = ev.camera, frame = cameraFrame(cam);
  const f = 1 / Math.tan((cam.fov || 42) * D2R / 2), aspect = w / h;
  const lights = ev.lights.map(L => Object.assign({}, L, {
    color: L.color ? hexOr(L.color) : [1, 1, 1],
    dirN: L.dir ? norm(L.dir) : null }));
  // shadow map from first directional light
  const sun = lights.find(L => L.type === 'directional');
  let shadow = null;
  if (sun && opts.shadows !== false) shadow = buildShadowMap(ev, sun);
  const transparent = [];
  const project = p => { const v = toCam(frame, p);
    return [ (v[0] / v[2] * f / aspect * 0.5 + 0.5) * w, (0.5 - v[1] / v[2] * f * 0.5) * h, v[2] ]; };
  function raster(mesh, alphaPass) {
    const g = mesh.geo, mat = mesh.material;
    const opacity = mat.opacity !== undefined ? mat.opacity : 1;
    if (alphaPass !== (opacity < 0.999)) return;
    for (let ti = 0; ti < g.idx.length; ti += 3) {
      const idx = [g.idx[ti], g.idx[ti+1], g.idx[ti+2]];
      const wp = idx.map(i => [g.pos[i*3], g.pos[i*3+1], g.pos[i*3+2]]);
      const wn = idx.map(i => [g.norm[i*3], g.norm[i*3+1], g.norm[i*3+2]]);
      const wc = idx.map(i => g.col ? [g.col[i*3], g.col[i*3+1], g.col[i*3+2]] : [1, 1, 1]);
      const sp = wp.map(project);
      if (sp.some(s => s[2] < 0.08)) continue;
      const area = (sp[1][0]-sp[0][0]) * (sp[2][1]-sp[0][1]) - (sp[2][0]-sp[0][0]) * (sp[1][1]-sp[0][1]);
      // no backface culling in reference renderer: recipe geometry windings vary;
      // depth + normal-facing flip below keep it correct and deterministic.
      if (Math.abs(area) < 1e-9) continue;
      const minX = Math.max(0, Math.floor(Math.min(sp[0][0], sp[1][0], sp[2][0])));
      const maxX = Math.min(w - 1, Math.ceil(Math.max(sp[0][0], sp[1][0], sp[2][0])));
      const minY = Math.max(0, Math.floor(Math.min(sp[0][1], sp[1][1], sp[2][1])));
      const maxY = Math.min(h - 1, Math.ceil(Math.max(sp[0][1], sp[1][1], sp[2][1])));
      if (maxX - minX > w || maxY - minY > h) continue;
      for (let y = minY; y <= maxY; y++) for (let x = minX; x <= maxX; x++) {
        const px = x + 0.5, py = y + 0.5;
        const w0 = ((sp[1][0]-px) * (sp[2][1]-py) - (sp[2][0]-px) * (sp[1][1]-py)) / area;
        const w1 = ((sp[2][0]-px) * (sp[0][1]-py) - (sp[0][0]-px) * (sp[2][1]-py)) / area;
        const w2 = 1 - w0 - w1;
        if (w0 < -0.001 || w1 < -0.001 || w2 < -0.001) continue;
        const iz = w0 / sp[0][2] + w1 / sp[1][2] + w2 / sp[2][2];
        const z = 1 / iz, di = y * w + x;
        if (!alphaPass && z >= depth[di]) continue;
        if (alphaPass && z >= depth[di] + 0.001) continue;
        const b0 = w0 / sp[0][2] * z, b1 = w1 / sp[1][2] * z, b2 = w2 / sp[2][2] * z;
        const P = [b0*wp[0][0]+b1*wp[1][0]+b2*wp[2][0], b0*wp[0][1]+b1*wp[1][1]+b2*wp[2][1], b0*wp[0][2]+b1*wp[1][2]+b2*wp[2][2]];
        let N = norm([b0*wn[0][0]+b1*wn[1][0]+b2*wn[2][0], b0*wn[0][1]+b1*wn[1][1]+b2*wn[2][1], b0*wn[0][2]+b1*wn[1][2]+b2*wn[2][2]]);
        const viewDir = norm(sub(cam.pos, P));
        if (dot(N, viewDir) < 0) N = [-N[0], -N[1], -N[2]];
        const base = [mat.color[0]*(b0*wc[0][0]+b1*wc[1][0]+b2*wc[2][0]), mat.color[1]*(b0*wc[0][1]+b1*wc[1][1]+b2*wc[2][1]), mat.color[2]*(b0*wc[0][2]+b1*wc[1][2]+b2*wc[2][2])];
        const rgb = shade(P, N, viewDir, base, mat, lights, shadow, env);
        const fogF = 1 - Math.exp(-fogDensity * z);
        const ci = di * 3;
        for (let k = 0; k < 3; k++) {
          const c = lerp(rgb[k], fogColor[k], clamp(fogF, 0, 0.92));
          color[ci+k] = alphaPass ? lerp(color[ci+k], c, opacity) : c;
        }
        if (!alphaPass) depth[di] = z;
      }
    }
  }
  for (const m of ev.meshes) raster(m, false);
  // transparent sorted far->near by mesh centre
  const alphaMeshes = ev.meshes.filter(m => (m.material.opacity !== undefined && m.material.opacity < 0.999));
  alphaMeshes.sort((a, b) => meshCentreDist(b, cam.pos) - meshCentreDist(a, cam.pos));
  for (const m of alphaMeshes) raster(m, true);
  // downsample + tonemap + gamma
  const out = new Uint8ClampedArray(W * H * 4);
  const exposure = opts.exposure || env.exposure || 1.05;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    let r = 0, gg = 0, b = 0;
    for (let sy = 0; sy < ss; sy++) for (let sx = 0; sx < ss; sx++) {
      const i = ((y * ss + sy) * w + x * ss + sx) * 3; r += color[i]; gg += color[i+1]; b += color[i+2]; }
    const n = ss * ss, oi = (y * W + x) * 4;
    out[oi] = aces(r / n * exposure) * 255; out[oi+1] = aces(gg / n * exposure) * 255;
    out[oi+2] = aces(b / n * exposure) * 255; out[oi+3] = 255;
  }
  return { width: W, height: H, data: out, evaluated: ev, depth, depthW: w, depthH: h, supersample: ss };
}
function hexOr(c) { return typeof c === 'string' ? hexColor(c) : c; }
function aces(x) { return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0, 1); }
function meshCentreDist(m, p) { let c = [0,0,0]; const n = Math.max(1, m.geo.pos.length / 3);
  for (let i = 0; i < m.geo.pos.length; i += 3) { c[0] += m.geo.pos[i]; c[1] += m.geo.pos[i+1]; c[2] += m.geo.pos[i+2]; }
  return Math.hypot(c[0]/n - p[0], c[1]/n - p[1], c[2]/n - p[2]); }
function shade(P, N, V, base, mat, lights, shadow, env) {
  const rough = mat.roughness !== undefined ? mat.roughness : 0.6;
  const metal = mat.metalness || 0;
  const hemi = 0.5 + 0.5 * N[1];
  const amb = (env.ambient !== undefined ? env.ambient : 0.34) * (0.55 + 0.45 * hemi);
  let r = base[0] * amb, g = base[1] * amb, b = base[2] * amb * 1.08;
  const specPow = lerp(220, 8, rough * rough);
  const specAmp = lerp(0.04, 1.0, metal) * (1 - rough * 0.55);
  const fres = Math.pow(1 - Math.max(0, dot(N, V)), 5) * lerp(0.03, 0.5, metal) * 0.14;
  for (let li = 0; li < lights.length; li++) {
    const L = lights[li];
    let lx, ly, lz, inten;
    if (L.type === 'directional') { lx = -L.dirN[0]; ly = -L.dirN[1]; lz = -L.dirN[2]; inten = L.intensity || 1;
      if (shadow) inten *= sampleShadow(shadow, P, N);
    } else { const dx = L.pos[0]-P[0], dy = L.pos[1]-P[1], dz = L.pos[2]-P[2];
      const dist = Math.sqrt(dx*dx + dy*dy + dz*dz) || 1;
      lx = dx/dist; ly = dy/dist; lz = dz/dist;
      inten = (L.intensity || 10) / (1 + dist * dist * 0.55); }
    const ndl = N[0]*lx + N[1]*ly + N[2]*lz;
    if (ndl <= 0 && metal < 0.5) continue;
    let hx = lx + V[0], hy = ly + V[1], hz = lz + V[2];
    const hl = Math.sqrt(hx*hx + hy*hy + hz*hz) || 1; hx/=hl; hy/=hl; hz/=hl;
    const ndh = Math.max(0, N[0]*hx + N[1]*hy + N[2]*hz);
    const spec = Math.pow(ndh, specPow) * specAmp * Math.max(ndl, 0.12);
    const diff = Math.max(ndl, 0) * (1 - metal * 0.85);
    const lc = L.color;
    r += lc[0] * inten * (base[0] * diff + lerp(1, base[0] * 1.6, metal) * spec + fres);
    g += lc[1] * inten * (base[1] * diff + lerp(1, base[1] * 1.6, metal) * spec + fres);
    b += lc[2] * inten * (base[2] * diff + lerp(1, base[2] * 1.6, metal) * spec + fres);
  }
  if (mat.subsurface) { const wrap = Math.max(0, (dot(N, V) + 0.6) / 1.6) * mat.subsurface * 0.18;
    r += base[0] * wrap; g += base[1] * wrap; b += base[2] * wrap; }
  if (mat.emissive) { const ei = mat.emissiveIntensity || 1;
    r += mat.emissive[0] * ei * (0.35 + 0.65 * Math.max(base[0], 0.25));
    g += mat.emissive[1] * ei * (0.35 + 0.65 * Math.max(base[1], 0.25));
    b += mat.emissive[2] * ei * (0.35 + 0.65 * Math.max(base[2], 0.25)); }
  return [r, g, b];
}
function buildShadowMap(ev, sun) {
  const size = 768, map = new Float32Array(size * size).fill(1e9);
  const dir = sun.dirN;
  const centre = [0,1,2].map(k => (ev.bounds.min[k] + ev.bounds.max[k]) / 2);
  const radius = Math.max(4, Math.hypot(ev.bounds.max[0]-ev.bounds.min[0], ev.bounds.max[1]-ev.bounds.min[1], ev.bounds.max[2]-ev.bounds.min[2]) / 2);
  const eye = [centre[0] - dir[0] * radius * 2, centre[1] - dir[1] * radius * 2, centre[2] - dir[2] * radius * 2];
  const frame = cameraFrame({ pos: eye, look: centre });
  const project = p => { const v = toCam(frame, p);
    return [ (v[0] / radius * 0.5 + 0.5) * size, (0.5 - v[1] / radius * 0.5) * size, v[2] ]; };
  for (const m of ev.meshes) {
    if (m.material.opacity !== undefined && m.material.opacity < 0.6) continue;
    const g = m.geo;
    for (let ti = 0; ti < g.idx.length; ti += 3) {
      const sp = [g.idx[ti], g.idx[ti+1], g.idx[ti+2]].map(i => project([g.pos[i*3], g.pos[i*3+1], g.pos[i*3+2]]));
      const area = (sp[1][0]-sp[0][0]) * (sp[2][1]-sp[0][1]) - (sp[2][0]-sp[0][0]) * (sp[1][1]-sp[0][1]);
      if (Math.abs(area) < 1e-9) continue;
      const minX = Math.max(0, Math.floor(Math.min(sp[0][0], sp[1][0], sp[2][0])));
      const maxX = Math.min(size - 1, Math.ceil(Math.max(sp[0][0], sp[1][0], sp[2][0])));
      const minY = Math.max(0, Math.floor(Math.min(sp[0][1], sp[1][1], sp[2][1])));
      const maxY = Math.min(size - 1, Math.ceil(Math.max(sp[0][1], sp[1][1], sp[2][1])));
      if (maxX - minX > size / 2 || maxY - minY > size / 2) continue;
      for (let y = minY; y <= maxY; y++) for (let x = minX; x <= maxX; x++) {
        const px = x + 0.5, py = y + 0.5;
        const w0 = ((sp[1][0]-px) * (sp[2][1]-py) - (sp[2][0]-px) * (sp[1][1]-py)) / area;
        const w1 = ((sp[2][0]-px) * (sp[0][1]-py) - (sp[0][0]-px) * (sp[2][1]-py)) / area;
        const w2 = 1 - w0 - w1;
        if (w0 < 0 || w1 < 0 || w2 < 0) continue;
        const z = w0 * sp[0][2] + w1 * sp[1][2] + w2 * sp[2][2];
        const di = y * size + x; if (z < map[di]) map[di] = z;
      } } }
  return { map, size, frame, radius, project, bias: Math.max(0.045, radius * 0.0035), normalBias: Math.max(0.03, radius * 0.002) };
}
function sampleShadow(shadow, P, N) {
  const nb = shadow.normalBias || 0.03;
  const biased = [P[0] + N[0] * nb, P[1] + N[1] * nb, P[2] + N[2] * nb];
  const s = shadow.project(biased);
  let lit = 0, total = 0;
  for (let dy = 0; dy <= 1; dy++) for (let dx = 0; dx <= 1; dx++) {
    const x = Math.floor(s[0]) + dx, y = Math.floor(s[1]) + dy;
    if (x < 0 || y < 0 || x >= shadow.size || y >= shadow.size) { lit++; total++; continue; }
    total++; if (s[2] - (shadow.bias || 0.06) <= shadow.map[y * shadow.size + x]) lit++;
  }
  return 0.22 + 0.78 * (lit / total);
}

/* ---------------- export: OBJ / GLB / PNG ---------------- */
function exportOBJ(ev) {
  let out = '# FORGE v' + VERSION + ' — procedural recipe export\n'; let base = 1;
  for (const m of ev.meshes) {
    out += 'o ' + m.name.replace(/[^\w:.-]/g, '_') + '\n';
    const g = m.geo;
    for (let i = 0; i < g.pos.length; i += 3)
      out += 'v ' + g.pos[i].toFixed(5) + ' ' + g.pos[i+1].toFixed(5) + ' ' + g.pos[i+2].toFixed(5) + '\n';
    for (let i = 0; i < g.norm.length; i += 3)
      out += 'vn ' + g.norm[i].toFixed(4) + ' ' + g.norm[i+1].toFixed(4) + ' ' + g.norm[i+2].toFixed(4) + '\n';
    for (let i = 0; i < g.idx.length; i += 3)
      out += 'f ' + [0,1,2].map(k => { const v = base + g.idx[i+k]; return v + '//' + v; }).join(' ') + '\n';
    base += g.pos.length / 3;
  }
  return out;
}
function exportGLB(ev) { // minimal binary glTF 2.0, PBR materials
  const binChunks = [], bufferViews = [], accessors = [], meshes = [], materials = [], nodes = [];
  let offset = 0;
  function addBuffer(typed, target) {
    const bytes = new Uint8Array(typed.buffer, typed.byteOffset, typed.byteLength);
    const pad = (4 - (bytes.length % 4)) % 4;
    binChunks.push(bytes); if (pad) binChunks.push(new Uint8Array(pad));
    bufferViews.push({ buffer: 0, byteOffset: offset, byteLength: bytes.length, target });
    offset += bytes.length + pad; return bufferViews.length - 1;
  }
  for (const m of ev.meshes) {
    const g = m.geo;
    const pos = new Float32Array(g.pos), nor = new Float32Array(g.norm), idx = new Uint32Array(g.idx);
    const min = [1e9,1e9,1e9], max = [-1e9,-1e9,-1e9];
    for (let i = 0; i < g.pos.length; i += 3) for (let k = 0; k < 3; k++) {
      min[k] = Math.min(min[k], g.pos[i+k]); max[k] = Math.max(max[k], g.pos[i+k]); }
    const pv = addBuffer(pos, 34962), nv = addBuffer(nor, 34962), iv = addBuffer(idx, 34963);
    accessors.push({ bufferView: pv, componentType: 5126, count: pos.length / 3, type: 'VEC3', min, max });
    accessors.push({ bufferView: nv, componentType: 5126, count: nor.length / 3, type: 'VEC3' });
    accessors.push({ bufferView: iv, componentType: 5125, count: idx.length, type: 'SCALAR' });
    const attributes = { POSITION: accessors.length - 3, NORMAL: accessors.length - 2 };
    const indexAccessor = accessors.length - 1;
    const vertexCount = pos.length / 3;
    if (g.col && g.col.length >= vertexCount * 3) { // vertex colours survive export as COLOR_0
      const col = new Float32Array(vertexCount * 3);
      for (let i = 0; i < col.length; i++) col[i] = Math.min(1, Math.max(0, g.col[i]));
      const cv = addBuffer(col, 34962);
      accessors.push({ bufferView: cv, componentType: 5126, count: vertexCount, type: 'VEC3' });
      attributes.COLOR_0 = accessors.length - 1;
    }
    const mat = m.material;
    materials.push({ name: m.name, pbrMetallicRoughness: {
      baseColorFactor: [...mat.color, mat.opacity !== undefined ? mat.opacity : 1],
      metallicFactor: mat.metalness || 0, roughnessFactor: mat.roughness !== undefined ? mat.roughness : 0.6 },
      emissiveFactor: mat.emissive || [0, 0, 0],
      alphaMode: (mat.opacity !== undefined && mat.opacity < 1) ? 'BLEND' : 'OPAQUE',
      doubleSided: true });
    meshes.push({ name: m.name, primitives: [{ attributes,
      indices: indexAccessor, material: materials.length - 1 }] });
    nodes.push({ name: m.name, mesh: meshes.length - 1 });
  }
  const gltf = { asset: { version: '2.0', generator: 'FORGE v' + VERSION }, scene: 0,
    scenes: [{ nodes: nodes.map((_, i) => i) }], nodes, meshes, materials, accessors, bufferViews,
    buffers: [{ byteLength: offset }] };
  const json = new TextEncoder().encode(JSON.stringify(gltf));
  const jsonPad = (4 - (json.length % 4)) % 4;
  const total = 12 + 8 + json.length + jsonPad + 8 + offset;
  const out = new Uint8Array(total), dv = new DataView(out.buffer);
  dv.setUint32(0, 0x46546C67, true); dv.setUint32(4, 2, true); dv.setUint32(8, total, true);
  dv.setUint32(12, json.length + jsonPad, true); dv.setUint32(16, 0x4E4F534A, true);
  out.set(json, 20); for (let i = 0; i < jsonPad; i++) out[20 + json.length + i] = 0x20;
  const binStart = 20 + json.length + jsonPad;
  dv.setUint32(binStart, offset, true); dv.setUint32(binStart + 4, 0x004E4942, true);
  let p = binStart + 8; for (const c of binChunks) { out.set(c, p); p += c.length; }
  return out;
}
function encodePNG(img) { // Node only (zlib); browser uses canvas
  const zlib = require('zlib');
  const { width, height, data } = img;
  const raw = Buffer.alloc((width * 4 + 1) * height);
  for (let y = 0; y < height; y++) { raw[y * (width * 4 + 1)] = 0;
    Buffer.from(data.buffer, data.byteOffset + y * width * 4, width * 4).copy(raw, y * (width * 4 + 1) + 1); }
  const idat = zlib.deflateSync(raw, { level: 6 });
  function chunk(type, body) {
    const len = Buffer.alloc(4); len.writeUInt32BE(body.length);
    const td = Buffer.concat([Buffer.from(type, 'ascii'), body]);
    const crc = Buffer.alloc(4); crc.writeUInt32BE(crc32(td) >>> 0);
    return Buffer.concat([len, td, crc]); }
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0); ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8; ihdr[9] = 6;
  return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]), chunk('IHDR', ihdr), chunk('IDAT', idat), chunk('IEND', Buffer.alloc(0))]);
}
const CRC_TABLE = (() => { const t = new Int32Array(256);
  for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c; } return t; })();
function crc32(buf) { let c = -1; for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 255] ^ (c >>> 8); return c ^ -1; }

/* ---------------- compact spec for small models (~1.2k tokens) ---------------- */
const SPEC = `FORGE scene recipe v0.1 — write JSON, run check, fix warnings, render.
Units metres, Y up, rot degrees [x,y,z], colours [r,g,b] 0-1 or "#hex".
{"name":"x","environment":{"skyTop":"#5b8fd6","skyBottom":"#e8e2d4","fog":0.004,"ambient":0.34},
 "camera":{"pos":[6,4,9],"look":[0,1,0],"fov":42},
 "lights":[{"type":"directional","dir":[-0.55,-1,-0.35],"color":[1,0.96,0.9],"intensity":2.6},
           {"type":"point","pos":[0,6,4],"color":[1,0.85,0.6],"intensity":18}],
 "nodes":[{"id":"hero","type":"bolt","r":0.32,"len":2.2,"pos":[0,1.4,0],"rot":[0,0,90],"material":"steel"}],
 "animation":{"duration":4,"fps":30,
   "tracks":[{"target":"hero","prop":"rot","keys":[[0,[0,0,90],"easeOut"],[4,[0,360,90]]]}],
   "camera":{"pos":[[0,[7,3,7],"easeInOut"],[4,[4,2,5]]],"look":[[0,[0,1,0]],[4,[0,1.2,0]]]}}}
NODE TYPES (params): box{size[w,h,d]} sphere{r,seg,rough,seed,squashY,taper} blob{r,rough,seed}
 cylinder{r,rTop,rBot,h,seg} cone{r,h} torus{R,r,arc} capsule{r,len} lathe{profile[[r,y]..]}
 prism{sides,r,h,hole} extrude{points[[x,y]..],depth} tube{points[[x,y,z]..],r,taper}
 gear{teeth,r,h} plane{size} bolt{r,len,pitch} nut{r,h,hole} wrench{len,jawR}
 terrain{size,seg,amp,seed} city{seed,blocksX,blocksZ,blockSize,roadWidth,maxHeight,density}
 building{w,d,h,seed} tree{h,seed} character{height,suit,accent,helmet,pose{lean,crouch,twist,
   legL[hip,knee],legR,armL[shoulder,elbow,spread],armR,headPitch,headYaw}}
 particles{kind:fire|smoke|water|flow|sparks|snow|rain,count,height,radius,seed,wind}
 cloth{w,h,wave} water{size,amp} scatter{of:rock|grass|pine,count,area,scale,seed,clearCenter}
 stairs{steps,w,rise,run} arch{R,r,h} group{children[]}
Every node: id, pos, rot, scale, material, children[], repeat{count,offset,rotStep}.
MATERIALS: steel brushedSteel chrome darkSteel gold copper glass plastic rubber wood stone
 concrete skin clothBlack clothWhite yellowPaint inkPaint cream leaf water emissiveWarm
 emissiveCool, or {preset,color,metalness,roughness,opacity,emissive,emissiveIntensity}.
RULES: silhouette first; bevel/chamfer reads as quality (prism/lathe profiles, not raw boxes
for hero parts); three-point light (key dir + cool fill + warm point); fov 35-45 hero, 55+ wide;
subject fills 55-85% frame height; ground everything (check DEEP_OVERLAP/SUBJECT_SMALL);
animate with easeOut/easeInOut/anticipation, never linear for living things; stagger 30-80ms.
LOOP: write recipe -> forge check (score+warnings+fixes) -> repair -> forge render -> compare
against reference (silhouette, proportions, light direction) -> iterate. Never ship unchecked.`;

const api = { VERSION, MATERIALS, EASING, GENERATORS, registerNodeType, PIPELINE_STAGES, STUDIO_ROLES,
  evaluateScene, checkScene, renderScene, normalizeScene, exportOBJ, exportGLB, encodePNG, SPEC,
  resolveMaterial, sampleTrack, rng, fbm };
if (typeof module !== 'undefined' && module.exports) module.exports = api;
global.FORGE = api;
})(typeof window !== 'undefined' ? window : globalThis);
