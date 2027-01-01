'use strict';
/* FORGE game compile slice: flagship mechanism scene -> playable game.
   Same recipe semantics, deterministic fixed-step physics, input, camera.
   Runs headless (Node test measures fps) and in any browser canvas. */
const WORLD = { // AABB colliders distilled from mechanism flagship
  plate:   { min: [-3, -0.4, -2], max: [3, 0, 2], color: '#8a8f96' },
  bolt:    { min: [-1.2, 0, -0.25], max: [1.2, 0.5, 0.25], color: '#c9ced6' },
  nut:     { min: [0.55, 0.5, -0.45], max: [1.45, 1.4, 0.45], color: '#aab0ba' },
  wrench:  { min: [0.8, 1.4, -0.12], max: [2.6, 1.62, 0.12], color: '#d7dbe2' },
  washers: [[-2, 0.15, 1.2], [2.2, 0.15, -1.3], [-2.4, 0.15, -1.4], [1.8, 0.15, 1.5]],
};
function createGame() {
  return { t: 0, player: { p: [-2.5, 0.9, 0], v: [0, 0, 0], r: 0.35, grounded: false },
    cam: { yaw: 0.6, pitch: 0.45, dist: 9 }, collected: 0, washers: WORLD.washers.map(w => [...w, true]) };
}
const solids = () => [WORLD.plate, WORLD.bolt, WORLD.nut, WORLD.wrench];
function step(g, input, dt = 1 / 60) {
  const pl = g.player, speed = 4.2;
  const fwd = [Math.sin(g.cam.yaw), Math.cos(g.cam.yaw)], right = [fwd[1], -fwd[0]];
  pl.v[0] = (fwd[0] * (input.f || 0) + right[0] * (input.r || 0)) * speed;
  pl.v[2] = (fwd[1] * (input.f || 0) + right[1] * (input.r || 0)) * speed;
  pl.v[1] -= 18 * dt;
  if (input.jump && pl.grounded) { pl.v[1] = 7.5; pl.grounded = false; }
  for (let c = 0; c < 3; c++) {
    pl.p[c] += pl.v[c] * dt;
    for (const s of solids()) {
      if (pl.p[0] > s.min[0] - pl.r && pl.p[0] < s.max[0] + pl.r &&
          pl.p[1] > s.min[1] && pl.p[1] - 0.9 < s.max[1] &&
          pl.p[2] > s.min[2] - pl.r && pl.p[2] < s.max[2] + pl.r) {
        if (c === 1 && pl.v[1] <= 0 && pl.p[1] - 0.9 <= s.max[1] + 0.3) { pl.p[1] = s.max[1] + 0.9; pl.v[1] = 0; pl.grounded = true; }
        else if (c !== 1) pl.p[c] -= pl.v[c] * dt;
      }
    }
  }
  pl.p[0] = Math.max(-2.8, Math.min(2.8, pl.p[0])); pl.p[2] = Math.max(-1.8, Math.min(1.8, pl.p[2]));
  if (pl.p[1] < 0.9) { pl.p[1] = 0.9; pl.v[1] = 0; pl.grounded = true; }
  for (const w of g.washers) if (w[3] && Math.hypot(pl.p[0] - w[0], pl.p[2] - w[2]) < 0.6 && Math.abs(pl.p[1] - 0.9 - w[1]) < 1.2) { w[3] = false; g.collected++; }
  g.t += dt;
  return g;
}
function project(g, w, h) { // painter-sorted box faces for canvas
  const eye = [g.player.p[0] - Math.sin(g.cam.yaw) * g.cam.dist, 4.2, g.player.p[2] - Math.cos(g.cam.yaw) * g.cam.dist];
  const faces = [];
  const push = (box, color) => {
    const [x0, y0, z0] = box.min, [x1, y1, z1] = box.max;
    const quads = [[[x0,y1,z0],[x1,y1,z0],[x1,y1,z1],[x0,y1,z1]], [[x0,y0,z1],[x1,y0,z1],[x1,y1,z1],[x0,y1,z1]],
      [[x1,y0,z0],[x1,y0,z1],[x1,y1,z1],[x1,y1,z0]], [[x0,y0,z0],[x0,y0,z1],[x0,y1,z1],[x0,y1,z0]]];
    for (const q of quads) {
      const pts = q.map(p => { const dx = p[0]-eye[0], dy = p[1]-eye[1], dz = p[2]-eye[2];
        const cy = Math.cos(-g.cam.yaw), sy = Math.sin(-g.cam.yaw);
        const rx = dx*cy - dz*sy, rz = dx*sy + dz*cy;
        const s = (h * 0.9) / Math.max(rz, 0.1);
        return [w/2 + rx*s, h*0.62 - dy*s, rz]; });
      faces.push({ pts, color, depth: pts.reduce((a,p)=>a+p[2],0)/4 });
    }
  };
  for (const s of solids()) push(s, s.color);
  push({ min: [g.player.p[0]-0.3, g.player.p[1]-0.9, g.player.p[2]-0.3], max: [g.player.p[0]+0.3, g.player.p[1]+0.5, g.player.p[2]+0.3] }, '#f5c518');
  for (const ws of g.washers) if (ws[3]) push({ min: [ws[0]-0.25, ws[1], ws[2]-0.25], max: [ws[0]+0.25, ws[1]+0.12, ws[2]+0.25] }, '#ffe27a');
  return faces.sort((a, b) => b.depth - a.depth);
}
if (typeof module !== 'undefined') module.exports = { WORLD, createGame, step, project };
if (typeof document !== 'undefined') {
  const cv = document.getElementById('c'), ctx = cv.getContext('2d'), g = createGame(), keys = {};
  addEventListener('keydown', e => keys[e.key.toLowerCase()] = true);
  addEventListener('keyup', e => keys[e.key.toLowerCase()] = false);
  let last = performance.now(), acc = 0;
  (function frame(now) {
    acc += Math.min(now - last, 100); last = now;
    const input = { f: (keys.w?1:0)-(keys.s?1:0), r: (keys.d?1:0)-(keys.a?1:0), jump: keys[' '] };
    if (keys.q) g.cam.yaw -= 0.03; if (keys.e) g.cam.yaw += 0.03;
    while (acc >= 16.7) { step(g, input); acc -= 16.7; }
    cv.width = innerWidth; cv.height = innerHeight;
    ctx.fillStyle = '#14161c'; ctx.fillRect(0, 0, cv.width, cv.height);
    for (const f of project(g, cv.width, cv.height)) {
      ctx.beginPath(); f.pts.forEach((p, i) => i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]));
      ctx.closePath(); ctx.fillStyle = f.color; ctx.fill(); ctx.strokeStyle = 'rgba(0,0,0,.35)'; ctx.stroke();
    }
    ctx.fillStyle = '#fff'; ctx.font = '20px system-ui';
    ctx.fillText(`FORGE game slice — washers ${g.collected}/4 · WASD move · Space jump · Q/E camera`, 20, 34);
    requestAnimationFrame(frame);
  })(last);
}
