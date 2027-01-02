/* FORGE v0.2 — physics core: bodies must never sink, float or interpenetrate.
 * Zero dependencies, deterministic (seeded), Node + browser, metres, Y up.
 * Shapes are box / sphere / vertical capsule (AABB + sphere approximation):
 * orientation is fixed for boxes (no tumbling), which keeps stacks, crates,
 * characters and mechanism parts stable and exactly groundable — the cases
 * FORGE scenes actually contain. Angular velocity is carried for visual spin.
 *
 * Law (Daniel, v0.2): hyperrealism starts with contact. Everything rests ON
 * something, water flows downhill to the drain, cloth drapes without passing
 * through the body under it. analyze() proves it, autoRepair() fixes it.
 */
(function (global) {
'use strict';
const VERSION = '0.2.0';

/* ---------------- deterministic RNG + vec helpers ---------------- */
function rng(seed) { let s = (seed >>> 0) || 1; return function () {
  s ^= s << 13; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; }; }
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const v3 = (a, d) => a ? [a[0] || 0, a[1] || 0, a[2] || 0] : (d || [0, 0, 0]).slice();
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const len3 = a => Math.hypot(a[0], a[1], a[2]);
const norm3 = a => { const l = len3(a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
const GRAVITY = [0, -9.81, 0];

/* ---------------- bodies ----------------
 * createBody({id, shape:'box'|'sphere'|'capsule', pos, size|[halfExtents],
 *   r, halfHeight (capsule cylinder half-length) | len | height,
 *   mass, restitution, friction, static, vel, allowFloating}) */
let bodySeq = 0;
function halfExtentsOf(o) {
  const shape = o.shape || o.type || 'box';
  if (shape === 'sphere') { const r = o.r || o.radius || 0.5; return [r, r, r]; }
  if (shape === 'capsule') {
    const r = o.r || o.radius || 0.3;
    let hh = o.halfHeight;
    if (hh === undefined && o.len !== undefined) hh = o.len / 2;
    if (hh === undefined && o.height !== undefined) hh = Math.max(0, o.height / 2 - r);
    if (hh === undefined) hh = 0.5;
    return [r, hh + r, r];
  }
  if (o.halfExtents) return v3(o.halfExtents);
  const s = o.size || [o.w || 1, o.h || 1, o.d || 1];
  return [s[0] / 2, s[1] / 2, s[2] / 2];
}
function createBody(o) {
  o = o || {};
  const shape = o.shape || o.type || 'box';
  const he = halfExtentsOf(o);
  const isStatic = !!(o.static || o.isStatic || o.mass === 0);
  const mass = isStatic ? 0 : (o.mass || 1);
  const b = {
    _isBody: true, id: o.id || o.name || ('body' + (++bodySeq)), shape,
    pos: v3(o.pos || o.position), vel: v3(o.vel || o.velocity),
    angVel: v3(o.angVel), angle: v3(o.angle),
    halfExtents: he, size: [he[0] * 2, he[1] * 2, he[2] * 2],
    r: (shape === 'box') ? Math.min(he[0], he[1], he[2]) : he[0],
    halfHeight: shape === 'capsule' ? Math.max(0, he[1] - he[0]) : 0,
    mass, invMass: isStatic ? 0 : 1 / mass, static: isStatic,
    restitution: o.restitution !== undefined ? o.restitution : 0.2,
    friction: o.friction !== undefined ? o.friction : 0.6,
    linearDamping: o.linearDamping || 0,
    sleeping: false, sleepTimer: 0, grounded: false, contactCount: 0,
    allowFloating: !!(o.allowFloating || o.floating), support: o.support
  };
  return b;
}
/* Accept plain scene descriptors ({id,type,pos,size,r}) anywhere a body is
 * expected; fills physics fields in place so autoRepair moves the original. */
function asBody(o) {
  if (o && o._isBody) return o;
  const b = createBody(o || {});
  if (o && typeof o === 'object') {
    const posRef = o.pos || o.position;
    Object.assign(o, b);
    if (posRef) { o.pos = posRef; if (o.position) o.position = posRef; }
    return o;
  }
  return b;
}
const bodyAABB = b => { b = asBody(b); return {
  min: [b.pos[0] - b.halfExtents[0], b.pos[1] - b.halfExtents[1], b.pos[2] - b.halfExtents[2]],
  max: [b.pos[0] + b.halfExtents[0], b.pos[1] + b.halfExtents[1], b.pos[2] + b.halfExtents[2]] }; };
const bodyBottom = b => b.pos[1] - b.halfExtents[1];
const bodyTop = b => b.pos[1] + b.halfExtents[1];

/* ---------------- ground ---------------- */
function groundHeightAt(src, x, z) {
  if (!src) return 0;
  if (typeof src === 'function') return src(x, z);
  if (typeof src === 'number') return src;
  if (src.groundHeightFn) return src.groundHeightFn(x, z);
  return src.groundY || 0;
}
function groundNormalAt(src, x, z) {
  const e = 0.02;
  const dx = (groundHeightAt(src, x + e, z) - groundHeightAt(src, x - e, z)) / (2 * e);
  const dz = (groundHeightAt(src, x, z + e) - groundHeightAt(src, x, z - e)) / (2 * e);
  return norm3([-dx, 1, -dz]);
}
/* Highest ground under the body's footprint (box corners + centre). */
function groundUnder(src, b) {
  const pts = [[b.pos[0], b.pos[2]]];
  if (b.shape === 'box') for (const sx of [-1, 1]) for (const sz of [-1, 1])
    pts.push([b.pos[0] + sx * b.halfExtents[0] * 0.98, b.pos[2] + sz * b.halfExtents[2] * 0.98]);
  let best = -Infinity, bx = b.pos[0], bz = b.pos[2];
  for (const [x, z] of pts) { const h = groundHeightAt(src, x, z);
    if (h > best) { best = h; bx = x; bz = z; } }
  return { height: best, x: bx, z: bz };
}

/* ---------------- collision detection ----------------
 * collide(a,b) -> {normal (a->b), depth, point} or null. Depth > 0 is real
 * interpenetration; a small negative depth is a near-contact (for friction). */
const NEAR = 0.002;
function segY(b) { return [b.pos[1] - b.halfHeight, b.pos[1] + b.halfHeight]; }
function collideSphereSphere(a, b) {
  const d = sub(b.pos, a.pos), dist = len3(d), rr = a.r + b.r;
  if (dist > rr + NEAR) return null;
  const n = dist > 1e-9 ? [d[0] / dist, d[1] / dist, d[2] / dist] : [0, 1, 0];
  return { normal: n, depth: rr - dist,
    point: [a.pos[0] + n[0] * a.r, a.pos[1] + n[1] * a.r, a.pos[2] + n[2] * a.r] };
}
function collideSphereBox(s, box, flip) { // normal points box -> sphere
  const bb = bodyAABB(box);
  const c = [clamp(s.pos[0], bb.min[0], bb.max[0]), clamp(s.pos[1], bb.min[1], bb.max[1]),
             clamp(s.pos[2], bb.min[2], bb.max[2])];
  const d = sub(s.pos, c), dist = len3(d);
  let n, depth;
  if (dist > 1e-9) {
    if (dist > s.r + NEAR) return null;
    n = [d[0] / dist, d[1] / dist, d[2] / dist]; depth = s.r - dist;
  } else { // centre inside the box: exit along the shallowest axis
    const exits = [0, 1, 2].map(k => Math.min(s.pos[k] - bb.min[k], bb.max[k] - s.pos[k]) + s.r);
    const k = exits.indexOf(Math.min(...exits));
    n = [0, 0, 0]; n[k] = (s.pos[k] - box.pos[k] >= 0) ? 1 : -1; depth = exits[k];
  }
  if (flip) n = [-n[0], -n[1], -n[2]];
  return { normal: n, depth, point: c };
}
function collideBoxBox(a, b) {
  const d = sub(b.pos, a.pos);
  const overlap = [0, 1, 2].map(k => a.halfExtents[k] + b.halfExtents[k] - Math.abs(d[k]));
  if (overlap.some(v => v < -NEAR)) return null;
  const k = overlap.indexOf(Math.min(...overlap));
  const n = [0, 0, 0]; n[k] = d[k] >= 0 ? 1 : -1;
  return { normal: n, depth: overlap[k],
    point: [(a.pos[0] + b.pos[0]) / 2, (a.pos[1] + b.pos[1]) / 2, (a.pos[2] + b.pos[2]) / 2] };
}
function capsuleClosestY(cap, y) { const [lo, hi] = segY(cap); return clamp(y, lo, hi); }
function collideCapsuleSphere(cap, s, flip) { // normal capsule -> sphere
  const cy = capsuleClosestY(cap, s.pos[1]);
  const c = [cap.pos[0], cy, cap.pos[2]], d = sub(s.pos, c), dist = len3(d), rr = cap.r + s.r;
  if (dist > rr + NEAR) return null;
  let n = dist > 1e-9 ? [d[0] / dist, d[1] / dist, d[2] / dist] : [0, 1, 0];
  if (flip) n = [-n[0], -n[1], -n[2]];
  return { normal: n, depth: rr - dist, point: c };
}
function collideCapsuleCapsule(a, b) {
  let ya = capsuleClosestY(a, b.pos[1]), yb = capsuleClosestY(b, ya);
  ya = capsuleClosestY(a, yb);
  const pa = [a.pos[0], ya, a.pos[2]], pb = [b.pos[0], yb, b.pos[2]];
  const d = sub(pb, pa), dist = len3(d), rr = a.r + b.r;
  if (dist > rr + NEAR) return null;
  const n = dist > 1e-9 ? [d[0] / dist, d[1] / dist, d[2] / dist] : [0, 1, 0];
  return { normal: n, depth: rr - dist, point: pa };
}
function collideCapsuleBox(cap, box, flip) { // normal box -> capsule
  const bb = bodyAABB(box), [lo, hi] = segY(cap);
  const cx = clamp(cap.pos[0], bb.min[0], bb.max[0]);
  const cz = clamp(cap.pos[2], bb.min[2], bb.max[2]);
  const cy = clamp(clamp(box.pos[1], lo, hi), bb.min[1], bb.max[1]);
  const sy = clamp(cy, lo, hi);
  const cp = [cap.pos[0], sy, cap.pos[2]], bp = [cx, cy, cz];
  const d = sub(cp, bp), dist = len3(d);
  let n, depth;
  if (dist > 1e-9) {
    if (dist > cap.r + NEAR) return null;
    n = [d[0] / dist, d[1] / dist, d[2] / dist]; depth = cap.r - dist;
  } else { // segment inside the box footprint: push straight up out of it
    n = [0, 1, 0]; depth = bb.max[1] - (lo - cap.r);
  }
  if (flip) n = [-n[0], -n[1], -n[2]];
  return { normal: n, depth, point: bp };
}
function collide(a, b) {
  a = asBody(a); b = asBody(b);
  const sa = a.shape, sb = b.shape;
  if (sa === 'sphere' && sb === 'sphere') return collideSphereSphere(a, b);
  if (sa === 'box' && sb === 'box') return collideBoxBox(a, b);
  if (sa === 'capsule' && sb === 'capsule') return collideCapsuleCapsule(a, b);
  if (sa === 'sphere' && sb === 'box') return collideSphereBox(a, b, true);
  if (sa === 'box' && sb === 'sphere') return collideSphereBox(b, a, false);
  if (sa === 'capsule' && sb === 'sphere') return collideCapsuleSphere(a, b, false);
  if (sa === 'sphere' && sb === 'capsule') return collideCapsuleSphere(b, a, true);
  if (sa === 'capsule' && sb === 'box') return collideCapsuleBox(a, b, true);
  if (sa === 'box' && sb === 'capsule') return collideCapsuleBox(b, a, false);
  return collideBoxBox(a, b);
}
const penetrationBetween = (a, b) => { const c = collide(a, b); return c ? Math.max(0, c.depth) : 0; };
function groundContact(world, b) {
  const g = groundUnder(world, b);
  const depth = g.height - bodyBottom(b);
  if (depth < -NEAR) return null;
  return { normal: groundNormalAt(world, g.x, g.z), depth,
    point: [g.x, g.height, g.z], groundHeight: g.height };
}

/* ---------------- world ---------------- */
function createWorld(o) {
  o = o || {};
  const world = {
    gravity: v3(o.gravity, GRAVITY), groundY: o.groundY || 0,
    groundHeightFn: o.groundHeightFn || null,
    groundFriction: o.groundFriction !== undefined ? o.groundFriction : 0.8,
    groundRestitution: o.groundRestitution !== undefined ? o.groundRestitution : 0.2,
    iterations: o.iterations || 16, seed: o.seed || 1, time: 0,
    bodies: [], colliders: [], constraints: [],
    addBody(b) { b = asBody(b); this.bodies.push(b); return b; },
    addStatic(b) { b = asBody(Object.assign({}, b, { static: true })); this.colliders.push(b); return b; },
    addConstraint(c) { this.constraints.push(resolveConstraint(this, c)); return c; },
    step(dt) { stepWorld(this, dt); return this; },
    analyze(opts) { return analyze(this.bodies.concat(this.colliders), Object.assign({}, this, opts)); },
    autoRepair(opts) { return autoRepair(this.bodies, Object.assign({}, this, opts)); }
  };
  for (const b of o.bodies || []) world.addBody(b);
  for (const c of o.colliders || []) world.addStatic(c);
  for (const c of o.constraints || []) world.addConstraint(c);
  return world;
}
function resolveBody(world, ref) {
  if (!ref || typeof ref === 'object') return ref ? asBody(ref) : null;
  return world.bodies.find(b => b.id === ref) || world.colliders.find(b => b.id === ref) || null;
}
function resolveConstraint(world, c) {
  c = Object.assign({}, c);
  c.a = resolveBody(world, c.a || c.body);
  c.b = c.b ? resolveBody(world, c.b) : null;
  if (c.anchor) c.anchor = v3(c.anchor);
  if (c.type === 'hinge' && c.length === undefined && c.a && c.anchor)
    c.length = len3(sub(c.a.pos, c.anchor));
  if ((c.type === 'spring' || c.type === 'distance') && c.restLength === undefined) {
    const other = c.b ? c.b.pos : c.anchor;
    if (c.a && other) c.restLength = len3(sub(c.a.pos, other));
  }
  return c;
}
const invMassOf = b => (!b || b.static || b.sleeping) ? 0 : b.invMass;
const velOf = b => b ? b.vel : [0, 0, 0];

function applySpringForces(world, h) {
  for (const c of world.constraints) {
    if (c.type !== 'spring' || !c.a) continue;
    const otherPos = c.b ? c.b.pos : c.anchor, otherVel = c.b ? c.b.vel : [0, 0, 0];
    if (!otherPos) continue;
    const d = sub(c.a.pos, otherPos), dist = len3(d) || 1e-9, n = [d[0] / dist, d[1] / dist, d[2] / dist];
    const relVel = dot(sub(c.a.vel, otherVel), n);
    const f = -(c.stiffness || 50) * (dist - (c.restLength || 0)) - (c.damping || 0.5) * relVel;
    const ia = invMassOf(c.a), ib = c.b ? invMassOf(c.b) : 0;
    for (let k = 0; k < 3; k++) {
      c.a.vel[k] += n[k] * f * ia * h;
      if (c.b) c.b.vel[k] -= n[k] * f * ib * h;
    }
  }
}
/* Positional constraints: hinge (pendulum), slider, rigid distance. */
function solveConstraints(world) {
  for (const c of world.constraints) {
    if (!c.a || c.a.static || c.a.sleeping) continue;
    if (c.type === 'hinge' && c.anchor) {
      const axis = norm3(c.axis || [0, 0, 1]);
      let d = sub(c.a.pos, c.anchor);
      const along = dot(d, axis);              // stay in the swing plane
      d = [d[0] - axis[0] * along, d[1] - axis[1] * along, d[2] - axis[2] * along];
      const dist = len3(d) || 1e-9, L = c.length;
      c.a.pos = [c.anchor[0] + d[0] / dist * L, c.anchor[1] + d[1] / dist * L,
                 c.anchor[2] + d[2] / dist * L];
      const n = [d[0] / dist, d[1] / dist, d[2] / dist];  // kill radial + axial velocity
      const vr = dot(c.a.vel, n), va = dot(c.a.vel, axis);
      for (let k = 0; k < 3; k++) c.a.vel[k] -= n[k] * vr + axis[k] * va;
    } else if (c.type === 'slider' && c.anchor) {
      const axis = norm3(c.axis || [1, 0, 0]);
      let t = dot(sub(c.a.pos, c.anchor), axis);
      t = clamp(t, c.min !== undefined ? c.min : -Infinity, c.max !== undefined ? c.max : Infinity);
      c.a.pos = [c.anchor[0] + axis[0] * t, c.anchor[1] + axis[1] * t, c.anchor[2] + axis[2] * t];
      const vt = dot(c.a.vel, axis);
      for (let k = 0; k < 3; k++) c.a.vel[k] = axis[k] * vt;   // only along the rail
    } else if (c.type === 'distance') {
      const otherPos = c.b ? c.b.pos : c.anchor;
      if (!otherPos) continue;
      const d = sub(c.a.pos, otherPos), dist = len3(d) || 1e-9;
      const err = (dist - (c.restLength || 0)) * (c.stiffness !== undefined ? c.stiffness : 1);
      const ia = invMassOf(c.a), ib = c.b ? invMassOf(c.b) : 0, sum = ia + ib;
      if (!sum) continue;
      for (let k = 0; k < 3; k++) {
        c.a.pos[k] -= d[k] / dist * err * ia / sum;
        if (c.b && !c.b.sleeping) c.b.pos[k] += d[k] / dist * err * ib / sum;
      }
    }
  }
}
function collectContacts(world) {
  const contacts = [], all = world.bodies.concat(world.colliders);
  for (let i = 0; i < all.length; i++) for (let j = i + 1; j < all.length; j++) {
    const a = all[i], b = all[j];
    if ((a.static || a.sleeping) && (b.static || b.sleeping)) continue;
    const c = collide(a, b);
    if (c) contacts.push(Object.assign(c, { a, b }));
  }
  for (const b of world.bodies) {
    if (b.static) continue;
    const c = groundContact(world, b);
    if (c) contacts.push(Object.assign(c, { a: null, b, ground: true }));
  }
  return contacts;
}
function solveContactVelocities(world, contacts) {
  for (const c of contacts) {  // restitution target from the impact speed
    const vn = dot(sub(velOf(c.b), velOf(c.a)), c.normal);
    const e = c.ground ? Math.min(c.b.restitution, world.groundRestitution)
                       : Math.min(c.a.restitution, c.b.restitution);
    c.targetVn = vn < -1.0 ? -e * vn : 0;
    c.jn = 0;
    // a fast impact wakes a sleeper
    if (vn < -0.5) for (const b of [c.a, c.b]) if (b && b.sleeping) { b.sleeping = false; b.sleepTimer = 0; }
  }
  for (let iter = 0; iter < 10; iter++) {
    for (const c of contacts) {
      const ia = invMassOf(c.a), ib = invMassOf(c.b), sum = ia + ib;
      if (!sum) continue;
      const vn = dot(sub(velOf(c.b), velOf(c.a)), c.normal);
      const j = (c.targetVn - vn) / sum;
      if (j <= 0) continue;
      c.jn += j;
      for (let k = 0; k < 3; k++) {
        if (c.a) c.a.vel[k] -= c.normal[k] * j * ia;
        c.b.vel[k] += c.normal[k] * j * ib;
      }
    }
  }
  for (const c of contacts) {  // Coulomb friction, clamped by the normal impulse
    const ia = invMassOf(c.a), ib = invMassOf(c.b), sum = ia + ib;
    if (!sum || c.jn <= 0) continue;
    const mu = c.ground ? Math.sqrt(c.b.friction * world.groundFriction)
                        : Math.sqrt(c.a.friction * c.b.friction);
    const rv = sub(velOf(c.b), velOf(c.a)), vn = dot(rv, c.normal);
    const vt = [rv[0] - c.normal[0] * vn, rv[1] - c.normal[1] * vn, rv[2] - c.normal[2] * vn];
    let jt = [-vt[0] / sum, -vt[1] / sum, -vt[2] / sum];
    const jtLen = len3(jt), maxJt = mu * c.jn;
    if (jtLen > maxJt && jtLen > 1e-12) jt = jt.map(v => v * maxJt / jtLen);
    for (let k = 0; k < 3; k++) {
      if (c.a) c.a.vel[k] -= jt[k] * ia;
      c.b.vel[k] += jt[k] * ib;
    }
  }
}
function solveContactPositions(world) {
  const all = world.bodies.concat(world.colliders);
  for (let iter = 0; iter < world.iterations; iter++) {
    solveConstraints(world);
    for (let i = 0; i < all.length; i++) for (let j = i + 1; j < all.length; j++) {
      const a = all[i], b = all[j];
      const ia = invMassOf(a), ib = invMassOf(b), sum = ia + ib;
      if (!sum) continue;
      const c = collide(a, b);
      if (!c || c.depth <= 0) continue;
      const corr = c.depth * 0.95 / sum;
      for (let k = 0; k < 3; k++) {
        a.pos[k] -= c.normal[k] * corr * ia;
        b.pos[k] += c.normal[k] * corr * ib;
      }
    }
    for (const b of world.bodies) {
      if (b.static || b.sleeping) continue;
      const c = groundContact(world, b);
      if (c && c.depth > 0)
        for (let k = 0; k < 3; k++) b.pos[k] += c.normal[k] * c.depth * 0.98;
    }
  }
}
function stepWorld(world, dt) {
  dt = dt || 1 / 60;
  const substeps = clamp(Math.ceil(dt / (1 / 240)), 1, 32), h = dt / substeps;
  for (let s = 0; s < substeps; s++) {
    applySpringForces(world, h);
    for (const b of world.bodies) {
      b.grounded = false; b.contactCount = 0;
      if (b.static || b.sleeping) continue;
      for (let k = 0; k < 3; k++) b.vel[k] += world.gravity[k] * h;
      if (b.linearDamping) { const f = Math.max(0, 1 - b.linearDamping * h);
        b.vel = b.vel.map(v => v * f); }
      for (let k = 0; k < 3; k++) {
        b.pos[k] += b.vel[k] * h;
        b.angle[k] += b.angVel[k] * h;
        b.angVel[k] *= Math.max(0, 1 - 0.4 * h);
      }
    }
    const contacts = collectContacts(world);
    solveContactVelocities(world, contacts);
    solveContactPositions(world);
    solveConstraints(world);
    for (const c of contacts) {
      if (c.b) { c.b.contactCount++; if (c.normal[1] > 0.6) c.b.grounded = true; }
      if (c.a) { c.a.contactCount++; if (c.normal[1] < -0.6) c.a.grounded = true; }
    }
    for (const b of world.bodies) {  // sleeping / rest detection
      if (b.static || b.sleeping) continue;
      const speed = len3(b.vel);
      if (b.contactCount > 0 && speed < 0.08 && len3(b.angVel) < 0.1) {
        b.sleepTimer += h;
        if (b.sleepTimer > 0.45) { b.sleeping = true; b.vel = [0, 0, 0]; b.angVel = [0, 0, 0]; }
      } else b.sleepTimer = 0;
    }
    world.time += h;
  }
  return world;
}
function wake(b) { b = asBody(b); b.sleeping = false; b.sleepTimer = 0; return b; }

/* ---------------- checks: analyze + autoRepair ---------------- */
function supportHeight(bodies, body, opts) {
  let support = groundUnder(opts, body).height, supporter = 'ground';
  const bb = bodyAABB(body), bottom = bodyBottom(body);
  for (const other of bodies) {
    if (other === body) continue;
    const ob = bodyAABB(other), top = bodyTop(other);
    const overlapXZ = bb.min[0] < ob.max[0] && ob.min[0] < bb.max[0] &&
                      bb.min[2] < ob.max[2] && ob.min[2] < bb.max[2];
    if (overlapXZ && top <= bottom + 0.001 && top > support) { support = top; supporter = other.id; }
  }
  return { height: support, supporter };
}
function analyze(bodies, opts) {
  opts = opts || {};
  const list = (bodies || []).map(asBody);
  const tol = opts.tolerance !== undefined ? opts.tolerance : 0.001;      // 1mm
  const floatTol = opts.floatingTolerance !== undefined ? opts.floatingTolerance : 0.02;
  const exempt = new Set(opts.exemptFloating || []);
  const interpenetrations = [], floating = [], contactErrors = [], grounded = [];
  let maxPenetration = 0;
  for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
    const c = collide(list[i], list[j]);
    if (c && c.depth > tol) {
      interpenetrations.push({ a: list[i].id, b: list[j].id, depth: +c.depth.toFixed(6) });
      maxPenetration = Math.max(maxPenetration, c.depth);
      contactErrors.push({ code: 'INTERPENETRATION', a: list[i].id, b: list[j].id,
        depth: +c.depth.toFixed(6), fix: 'separate along the contact normal (autoRepair)' });
    }
  }
  for (const b of list) {
    const g = groundUnder(opts, b), sink = g.height - bodyBottom(b);
    if (sink > tol) {
      maxPenetration = Math.max(maxPenetration, sink);
      interpenetrations.push({ a: b.id, b: 'ground', depth: +sink.toFixed(6) });
      contactErrors.push({ code: 'SUNK_IN_GROUND', id: b.id, depth: +sink.toFixed(6),
        fix: 'raise so the bottom sits exactly on the ground (autoRepair)' });
    }
    if (b.static || b.allowFloating || b.support === 'none' || exempt.has(b.id)) continue;
    const sup = supportHeight(list, b, opts);
    const gap = bodyBottom(b) - sup.height;
    if (gap > floatTol) {
      floating.push({ id: b.id, gap: +gap.toFixed(6), supporter: sup.supporter });
      contactErrors.push({ code: 'FLOATING', id: b.id, gap: +gap.toFixed(6),
        fix: 'drop onto ' + sup.supporter + ' or mark allowFloating (autoRepair)' });
    } else if (gap >= -tol) grounded.push(b.id);
  }
  const depthPenalty = interpenetrations.reduce((s, p) => s + Math.min(25, p.depth * 400), 0);
  const score = Math.max(0, Math.round(100 - depthPenalty - floating.length * 10));
  return { ok: contactErrors.length === 0, score, interpenetrations, floating,
    contactErrors, grounded, maxPenetration: +maxPenetration.toFixed(6),
    bodies: list.length };
}
function autoRepair(bodies, opts) {
  opts = opts || {};
  const list = (bodies || []).map(asBody);
  const before = analyze(list, opts);
  const start = new Map(list.map(b => [b, b.pos.slice()]));
  const exempt = new Set(opts.exemptFloating || []);
  for (let iter = 0; iter < 80; iter++) {
    let movedAny = false;
    for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
      const a = list[i], b = list[j], c = collide(a, b);
      if (!c || c.depth <= 0.0005) continue;
      const ia = a.static ? 0 : a.invMass, ib = b.static ? 0 : b.invMass, sum = ia + ib;
      if (!sum) continue;                       // both static: report, never move scenery
      const corr = (c.depth + 0.0002) / sum;
      for (let k = 0; k < 3; k++) {
        a.pos[k] -= c.normal[k] * corr * ia;
        b.pos[k] += c.normal[k] * corr * ib;
      }
      movedAny = true;
    }
    for (const b of list) {                     // un-sink from the ground
      if (b.static) continue;
      const sink = groundUnder(opts, b).height - bodyBottom(b);
      if (sink > 0.0005) { b.pos[1] += sink; movedAny = true; }
    }
    if (!movedAny) break;
  }
  if (opts.dropFloating !== false) {            // ground the floaters, lowest first
    const sorted = list.slice().sort((a, b) => bodyBottom(a) - bodyBottom(b));
    for (const b of sorted) {
      if (b.static || b.allowFloating || b.support === 'none' || exempt.has(b.id)) continue;
      const gap = bodyBottom(b) - supportHeight(list, b, opts).height;
      if (gap > 0.0005) b.pos[1] -= gap;
    }
    // dropping may re-introduce a touch of overlap on uneven supports: re-separate
    for (let iter = 0; iter < 40; iter++) {
      let movedAny = false;
      for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
        const a = list[i], b = list[j], c = collide(a, b);
        if (!c || c.depth <= 0.0005) continue;
        const ia = a.static ? 0 : a.invMass, ib = b.static ? 0 : b.invMass, sum = ia + ib;
        if (!sum) continue;
        const corr = (c.depth + 0.0002) / sum;
        for (let k = 0; k < 3; k++) { a.pos[k] -= c.normal[k] * corr * ia; b.pos[k] += c.normal[k] * corr * ib; }
        movedAny = true;
      }
      for (const b of list) {
        if (b.static) continue;
        const sink = groundUnder(opts, b).height - bodyBottom(b);
        if (sink > 0.0005) { b.pos[1] += sink; movedAny = true; }
      }
      if (!movedAny) break;
    }
  }
  for (const b of list) { wake(b); if (b.vel) b.vel = [0, 0, 0]; }
  const moved = list.filter(b => len3(sub(b.pos, start.get(b))) > 0.0005)
    .map(b => ({ id: b.id, from: start.get(b), to: b.pos.slice(),
      delta: +len3(sub(b.pos, start.get(b))).toFixed(6) }));
  const after = analyze(list, opts);
  return { bodies: list, before, after, moved, ok: after.ok };
}
/* Place a character capsule (or any body) with its feet exactly on the ground. */
function groundBody(body, ground, opts) {
  const b = asBody(body);
  const h = groundUnder(ground, b).height;
  b.pos[1] = h + b.halfExtents[1] + ((opts && opts.clearance) || 0);
  b.vel[1] = 0; b.grounded = true;
  return { body: b, groundHeight: h, gap: bodyBottom(b) - h };
}

/* ---------------- edge awareness ----------------
 * A raw box edge catches no light and reads as CG. Every hero box wants a
 * bevel of ~5% of its smallest dimension (clamped to real machining sizes). */
function autoBevelParams(box) {
  const b = asBody(Object.assign({ shape: 'box' }, box));
  const minDim = Math.min(...b.size);
  const bevelRadius = clamp(minDim * 0.05, 0.004, 0.04);
  return { bevelRadius: +bevelRadius.toFixed(4),
    bevelSegments: bevelRadius > 0.02 ? 4 : bevelRadius > 0.01 ? 3 : 2,
    chamfer: +(bevelRadius * 0.7).toFixed(4), minDimension: +minDim.toFixed(4) };
}
function sharpEdgeReport(boxes, opts) {
  opts = opts || {};
  const edges = [];
  let totalSharpEdges = 0;
  for (const box of boxes || []) {
    const b = asBody(Object.assign({ shape: 'box' }, box));
    const rec = autoBevelParams(box);
    const bevel = box.bevel !== undefined ? box.bevel
      : box.bevelRadius !== undefined ? box.bevelRadius : 0;
    const sharp = bevel < rec.bevelRadius * 0.8;
    const sharpEdges = sharp ? 12 : 0;
    totalSharpEdges += sharpEdges;
    edges.push({ id: b.id, size: b.size.map(v => +v.toFixed(4)), bevel,
      recommendedBevel: rec.bevelRadius, bevelSegments: rec.bevelSegments,
      sharpEdges, severity: !sharp ? 'none' : bevel === 0 ? 'high' : 'medium',
      fix: sharp ? 'apply bevelRadius ' + rec.bevelRadius + ' x' + rec.bevelSegments + ' segments' : 'ok' });
  }
  const score = Math.max(0, 100 - totalSharpEdges * 4);
  return { ok: totalSharpEdges === 0, score, totalSharpEdges, edges };
}

/* ---------------- verlet rope + cloth ---------------- */
function verletParticle(pos, pinned) {
  return { pos: v3(pos), prev: v3(pos), pinPos: v3(pos), pinned: !!pinned };
}
function createRope(o) {
  o = o || {};
  const start = v3(o.start), end = v3(o.end, [start[0] + 1, start[1], start[2]]);
  const segments = o.segments || 16, particles = [], constraints = [];
  for (let i = 0; i <= segments; i++) {
    const t = i / segments;
    particles.push(verletParticle(
      [start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t,
       start[2] + (end[2] - start[2]) * t],
      (i === 0 && o.pinStart !== false) || (i === segments && o.pinEnd)));
  }
  const rest = len3(sub(end, start)) / segments * (o.slack || 1);
  for (let i = 0; i < segments; i++) constraints.push({ a: i, b: i + 1, rest });
  return { kind: 'rope', particles, constraints, iterations: o.iterations || 24,
    damping: o.damping !== undefined ? o.damping : 0.99, thickness: o.thickness || 0.01, time: 0 };
}
function createCloth(o) {
  o = o || {};
  const cols = o.cols || 13, rows = o.rows || 13, spacing = o.spacing || 0.12;
  const origin = v3(o.origin, [0, 1.2, 0]);
  const horizontal = o.orientation !== 'vertical';
  const pinSet = new Set(o.pinIndices || []);
  const particles = [], constraints = [];
  const idx = (i, j) => j * cols + i;
  for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
    const x = origin[0] + (i - (cols - 1) / 2) * spacing;
    const pos = horizontal
      ? [x, origin[1], origin[2] + (j - (rows - 1) / 2) * spacing]
      : [x, origin[1] - j * spacing, origin[2]];
    const pinned = pinSet.has(idx(i, j)) ||
      (o.pin === 'top' && j === 0) || (o.pin === 'corners' && j === 0 && (i === 0 || i === cols - 1));
    particles.push(verletParticle(pos, pinned));
  }
  const link = (a, b) => constraints.push({ a, b,
    rest: len3(sub(particles[a].pos, particles[b].pos)) });
  for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
    if (i < cols - 1) link(idx(i, j), idx(i + 1, j));
    if (j < rows - 1) link(idx(i, j), idx(i, j + 1));
    if (i < cols - 1 && j < rows - 1) { link(idx(i, j), idx(i + 1, j + 1)); link(idx(i + 1, j), idx(i, j + 1)); }
  }
  return { kind: 'cloth', cols, rows, spacing, particles, constraints,
    iterations: o.iterations || 24, damping: o.damping !== undefined ? o.damping : 0.985,
    friction: o.friction !== undefined ? o.friction : 0.55,
    thickness: o.thickness !== undefined ? o.thickness : 0.005, time: 0 };
}
function collideParticle(p, colliders, ground, thickness, friction) {
  let contacted = false;
  for (const raw of colliders || []) {
    const c = asBody(raw);
    if (c.shape === 'sphere' || c.shape === 'capsule') {
      const cy = c.shape === 'capsule' ? capsuleClosestY(c, p.pos[1]) : c.pos[1];
      const centre = [c.pos[0], cy, c.pos[2]];
      const d = sub(p.pos, centre), dist = len3(d), rr = c.r + thickness;
      if (dist < rr + 0.002) contacted = true;
      if (dist < rr) {
        const n = dist > 1e-9 ? [d[0] / dist, d[1] / dist, d[2] / dist] : [0, 1, 0];
        p.pos = [centre[0] + n[0] * rr, centre[1] + n[1] * rr, centre[2] + n[2] * rr];
      }
    } else {
      const bb = bodyAABB(c);
      const inside = [0, 1, 2].every(k => p.pos[k] > bb.min[k] - thickness && p.pos[k] < bb.max[k] + thickness);
      if (inside) contacted = true;
      if (inside) {
        const exits = [0, 1, 2].map(k => Math.min(p.pos[k] - bb.min[k], bb.max[k] - p.pos[k]));
        const k = exits.indexOf(Math.min(...exits));
        p.pos[k] = (p.pos[k] - c.pos[k] >= 0) ? bb.max[k] + thickness : bb.min[k] - thickness;
      }
    }
  }
  if (ground !== undefined && ground !== null) {
    const gh = groundHeightAt(ground, p.pos[0], p.pos[2]) + thickness;
    if (p.pos[1] < gh + 0.002) contacted = true;
    if (p.pos[1] < gh) p.pos[1] = gh;
  }
  // Contact friction: bleed verlet velocity of a particle in contact,
  // so cloth grips the body it drapes over instead of sliding off it.
  if (friction && p.prev && contacted)
    for (let k = 0; k < 3; k++) p.prev[k] += (p.pos[k] - p.prev[k]) * friction;
}
function stepVerlet(sys, dt, opts) {
  opts = opts || {};
  dt = dt || 1 / 60;
  const substeps = opts.substeps || 2, h = dt / substeps;
  const gravity = v3(opts.gravity, GRAVITY);
  const wind = typeof opts.wind === 'function' ? opts.wind(sys.time) : v3(opts.wind);
  const colliders = opts.colliders || [];
  for (let s = 0; s < substeps; s++) {
    for (const p of sys.particles) {
      if (p.pinned) { p.pos = p.pinPos.slice(); p.prev = p.pinPos.slice(); continue; }
      const vel = sub(p.pos, p.prev).map(v => v * sys.damping);
      p.prev = p.pos.slice();
      for (let k = 0; k < 3; k++)
        p.pos[k] += vel[k] + (gravity[k] + wind[k]) * h * h;
    }
    for (let iter = 0; iter < sys.iterations; iter++) {
      // alternate sweep direction: Gauss-Seidel order must not bias the drape
      const cons = iter % 2 ? sys.constraints.slice().reverse() : sys.constraints;
      for (const c of cons) {
        const pa = sys.particles[c.a], pb = sys.particles[c.b];
        const d = sub(pb.pos, pa.pos), dist = len3(d) || 1e-12;
        const diff = (dist - c.rest) / dist;
        const wa = pa.pinned ? 0 : 1, wb = pb.pinned ? 0 : 1, w = wa + wb;
        if (!w) continue;
        for (let k = 0; k < 3; k++) {
          pa.pos[k] += d[k] * diff * wa / w;
          pb.pos[k] -= d[k] * diff * wb / w;
        }
      }
      for (const p of sys.particles) if (!p.pinned)
        collideParticle(p, colliders, opts.ground, sys.thickness);
    }
    for (const p of sys.particles) if (!p.pinned)  // final projection: zero penetration + grip
      collideParticle(p, colliders, opts.ground, sys.thickness,
        opts.friction !== undefined ? opts.friction : (sys.friction !== undefined ? sys.friction : 0.35));
    sys.time += h;
  }
  return sys;
}
const stepCloth = stepVerlet, stepRope = stepVerlet;
function maxStretch(sys) {
  let m = 0;
  for (const c of sys.constraints)
    m = Math.max(m, Math.abs(len3(sub(sys.particles[c.b].pos, sys.particles[c.a].pos)) - c.rest) / c.rest);
  return m;
}
function clothPenetration(sys, collider) {
  const c = asBody(collider);
  let m = 0;
  for (const p of sys.particles) {
    const cy = c.shape === 'capsule' ? capsuleClosestY(c, p.pos[1]) : c.pos[1];
    const dist = len3(sub(p.pos, [c.pos[0], cy, c.pos[2]]));
    m = Math.max(m, c.r - dist);
  }
  return Math.max(0, m);
}

/* ---------------- particle fluid (PBF-lite) ----------------
 * Pressure = positional density correction (push apart inside one diameter),
 * viscosity = neighbour velocity smoothing, ground = heightfield with real
 * tangential gravity so water genuinely flows downhill into the drain sink. */
function createFluid(o) {
  o = o || {};
  const count = o.count || 240, spacing = o.spacing || 0.11;
  const r = o.particleRadius || spacing * 0.5;
  const origin = v3(o.origin, [-1.9, 0, 0]);
  const nx = o.nx || 12, nz = o.nz || 8;
  const rand = rng(o.seed || 7);
  const ground = o.groundHeightFn || (o.groundY !== undefined ? o.groundY : 0);
  const particles = [];
  for (let i = 0; i < count; i++) {
    const ix = i % nx, iz = Math.floor(i / nx) % nz, layer = Math.floor(i / (nx * nz));
    const x = origin[0] + ix * spacing + (rand() - 0.5) * 0.008;
    const z = origin[2] + (iz - (nz - 1) / 2) * spacing + (rand() - 0.5) * 0.008;
    const baseY = o.spawnOnGround === false ? origin[1] : groundHeightAt(ground, x, z);
    particles.push({ pos: [x, baseY + r + layer * spacing * 0.95, z],
      vel: [0, 0, 0], drained: false });
  }
  return { particles, particleRadius: r, spacing, seed: o.seed || 7, time: 0,
    gravity: v3(o.gravity, GRAVITY), viscosity: o.viscosity !== undefined ? o.viscosity : 0.06,
    groundFriction: o.groundFriction !== undefined ? o.groundFriction : 0.12,
    groundHeightFn: o.groundHeightFn || null, groundY: o.groundY || 0,
    drain: o.drain ? { pos: v3(o.drain.pos), radius: o.drain.radius || 0.5,
      suction: o.drain.suction !== undefined ? o.drain.suction : 6 } : null,
    bounds: o.bounds || null, colliders: o.colliders || [] };
}
function fluidStats(fluid) {
  const drained = fluid.particles.filter(p => p.drained).length;
  return { total: fluid.particles.length, drained,
    fraction: fluid.particles.length ? drained / fluid.particles.length : 0 };
}
function stepFluid(fluid, dt, opts) {
  opts = opts || {};
  dt = dt || 1 / 60;
  const substeps = clamp(Math.ceil(dt / (1 / 120)), 1, 16), h = dt / substeps;
  const r = fluid.particleRadius, diameter = r * 2;
  const ground = fluid.groundHeightFn || fluid.groundY;
  for (let s = 0; s < substeps; s++) {
    for (const p of fluid.particles) {
      if (p.drained) continue;
      for (let k = 0; k < 3; k++) p.vel[k] += fluid.gravity[k] * h;
      const gh = groundHeightAt(ground, p.pos[0], p.pos[2]);
      if (p.pos[1] - gh < diameter * 1.6) {   // tangential gravity: flow downhill
        const n = groundNormalAt(ground, p.pos[0], p.pos[2]);
        const gn = dot(fluid.gravity, n);
        p.vel[0] += (fluid.gravity[0] - n[0] * gn) * h;
        p.vel[2] += (fluid.gravity[2] - n[2] * gn) * h;
      }
      if (fluid.drain) {                       // drain suction near the grate
        const dx = fluid.drain.pos[0] - p.pos[0], dz = fluid.drain.pos[2] - p.pos[2];
        const distXZ = Math.hypot(dx, dz);
        if (distXZ < fluid.drain.radius * 2.4 && distXZ > 1e-6 && p.pos[1] - gh < 0.45) {
          p.vel[0] += dx / distXZ * fluid.drain.suction * h;
          p.vel[2] += dz / distXZ * fluid.drain.suction * h;
        }
      }
      const speed = len3(p.vel);
      if (speed > 6) p.vel = p.vel.map(v => v * 6 / speed);
      for (let k = 0; k < 3; k++) p.pos[k] += p.vel[k] * h;
    }
    // neighbour pressure + viscosity via spatial hash (deterministic order)
    for (let iter = 0; iter < 2; iter++) {
      const cell = diameter, grid = new Map();
      fluid.particles.forEach((p, i) => {
        if (p.drained) return;
        const key = Math.floor(p.pos[0] / cell) + ',' + Math.floor(p.pos[1] / cell) + ',' + Math.floor(p.pos[2] / cell);
        if (!grid.has(key)) grid.set(key, []);
        grid.get(key).push(i);
      });
      fluid.particles.forEach((p, i) => {
        if (p.drained) return;
        const cx = Math.floor(p.pos[0] / cell), cy = Math.floor(p.pos[1] / cell), cz = Math.floor(p.pos[2] / cell);
        for (let gx = cx - 1; gx <= cx + 1; gx++) for (let gy = cy - 1; gy <= cy + 1; gy++)
          for (let gz = cz - 1; gz <= cz + 1; gz++) {
            const bucket = grid.get(gx + ',' + gy + ',' + gz);
            if (!bucket) continue;
            for (const j of bucket) {
              if (j <= i) continue;
              const q = fluid.particles[j];
              const d = sub(q.pos, p.pos), dist = len3(d);
              if (dist >= diameter || dist < 1e-9) continue;
              const push = (diameter - dist) / dist * 0.5;
              for (let k = 0; k < 3; k++) { p.pos[k] -= d[k] * push; q.pos[k] += d[k] * push; }
              const visc = fluid.viscosity;
              for (let k = 0; k < 3; k++) {
                const dv = (q.vel[k] - p.vel[k]) * visc;
                p.vel[k] += dv; q.vel[k] -= dv;
              }
            }
          }
      });
    }
    for (const p of fluid.particles) {
      if (p.drained) continue;
      if (fluid.bounds) {
        const b = fluid.bounds;
        if (b.minX !== undefined && p.pos[0] < b.minX + r) { p.pos[0] = b.minX + r; p.vel[0] = Math.abs(p.vel[0]) * 0.3; }
        if (b.maxX !== undefined && p.pos[0] > b.maxX - r) { p.pos[0] = b.maxX - r; p.vel[0] = -Math.abs(p.vel[0]) * 0.3; }
        if (b.minZ !== undefined && p.pos[2] < b.minZ + r) { p.pos[2] = b.minZ + r; p.vel[2] = Math.abs(p.vel[2]) * 0.3; }
        if (b.maxZ !== undefined && p.pos[2] > b.maxZ - r) { p.pos[2] = b.maxZ - r; p.vel[2] = -Math.abs(p.vel[2]) * 0.3; }
      }
      for (const raw of fluid.colliders) collideParticle(p, [raw], null, r);
      const gh = groundHeightAt(ground, p.pos[0], p.pos[2]);
      if (p.pos[1] < gh + r) {
        p.pos[1] = gh + r;
        if (p.vel[1] < 0) p.vel[1] = 0;
        const f = Math.max(0, 1 - fluid.groundFriction * h);
        p.vel[0] *= f; p.vel[2] *= f;
      }
      if (fluid.drain) {
        const distXZ = Math.hypot(fluid.drain.pos[0] - p.pos[0], fluid.drain.pos[2] - p.pos[2]);
        if (distXZ < fluid.drain.radius && p.pos[1] - gh < 0.4) {
          p.drained = true; p.vel = [0, 0, 0];
          p.pos = [fluid.drain.pos[0], gh, fluid.drain.pos[2]];
        }
      }
    }
    fluid.time += h;
  }
  return fluid;
}

/* ---------------- compact spec for small models ---------------- */
const SPEC = `FORGE physics v0.2 — contact law: nothing sinks, floats or interpenetrates.
const P = require('./src/physics.js'); metres, Y up, deterministic (seeded).
world = P.createWorld({groundY:0 | groundHeightFn:(x,z)=>h, gravity:[0,-9.81,0]})
body = world.addBody({id, shape:'box'|'sphere'|'capsule', pos:[x,y,z],
  size:[w,h,d] | r | r+halfHeight, mass, restitution, friction, static, allowFloating})
world.addStatic({shape:'box', pos, size})          // scenery colliders
world.addConstraint({type:'hinge', a:body|id, anchor:[x,y,z], length, axis:[0,0,1]})
world.addConstraint({type:'slider', a, anchor, axis, min, max})
world.addConstraint({type:'spring'|'distance', a, b|anchor, restLength, stiffness, damping})
world.step(1/60)  // gravity, collision, restitution, friction, sleeping, rest height exact
cloth = P.createCloth({cols,rows,spacing,origin,orientation:'horizontal'|'vertical',pin:'top'})
rope  = P.createRope({start,end,segments,pinStart,pinEnd})
P.stepCloth(cloth,1/60,{wind:[x,y,z], colliders:[sphereBody], ground:0})  // drapes, no pass-through
fluid = P.createFluid({count,origin,spacing,seed,groundHeightFn:(x,z)=>h,
  drain:{pos:[x,y,z],radius}, bounds:{minX,maxX,minZ,maxZ}})
P.stepFluid(fluid,1/60); P.fluidStats(fluid)  // {drained, fraction} water flows downhill to drain
CHECKS (run before every render): P.analyze(bodies,{groundY}) ->
  {ok,score,interpenetrations:[{a,b,depth}],floating:[{id,gap}],contactErrors,grounded}
P.autoRepair(bodies,{groundY}) separates, un-sinks and grounds floaters; returns before/after.
P.groundBody(capsule, groundFn) feet exactly on uneven ground.
P.sharpEdgeReport(boxes) / P.autoBevelParams(box) — raw box edges read as CG; bevel ~5% min dim.
RULE: score 100 and maxPenetration < 0.001 before shipping a frame.`;

const api = { VERSION, GRAVITY, rng, createBody, asBody, bodyAABB, bodyBottom, bodyTop,
  createWorld, stepWorld, wake, collide, penetrationBetween, groundContact,
  groundHeightAt, groundNormalAt, groundUnder, groundBody, supportHeight,
  analyze, autoRepair, sharpEdgeReport, autoBevelParams,
  createRope, createCloth, stepVerlet, stepCloth, stepRope, maxStretch, clothPenetration,
  createFluid, stepFluid, fluidStats, SPEC };
if (typeof module !== 'undefined' && module.exports) module.exports = api;
global.FORGE_PHYSICS = api;
})(typeof window !== 'undefined' ? window : globalThis);
