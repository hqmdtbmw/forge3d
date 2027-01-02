'use strict';
/* FORGE realistic world rebuild — research-first (docs/REALISTIC-WORLD-RESEARCH.md).
 * Daniel scored Ember Valley 0/10: cones/blobs, fantasy rings/gate, flat light.
 * This compiler builds a real river-valley game world instead: geography first,
 * eye-level camera, vegetation by rule, materials that answer differently,
 * one golden-hour light story, height fog, DOF. No rings, no gate, no orb. */
const fs = require('fs');
const hyperreal = require('./hyperreal.js');

function worldPipe(opts = {}) {
  const W = opts.width || 1920, H = opts.height || 1080, spp = opts.spp || 16;
  // Forest walls: limited species, aggressive variation, dense near water,
  // framing both sides, thinning to background range. Deterministic table.
  const trees = [];
  const kinds = ['oak', 'beech', 'spruce', 'willow', 'oak', 'beech'];
  let seed = 101;
  const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
  for (let i = 0; i < 14; i++) {
    const side = i % 2 === 0 ? -1 : 1;
    const y = -6 + i * 1.55 + rnd() * 1.2;              // depth rows
    const x = side * (6.5 + rnd() * 7 + Math.max(0, y) * 0.12);
    const kind = kinds[i % kinds.length];
    const h = (kind === 'spruce' ? 9 : 6.5) + rnd() * 3.5;
    const leaves = Math.round(5200 + rnd() * 2600);
    const g = 0.30 + rnd() * 0.14;
    trees.push(`tree${i} = tree(kind="${kind}", height=${h.toFixed(2)}, seed=${3 + i * 7}, leaves=${leaves}, size=0.27, trunk=${(0.26 + rnd() * 0.14).toFixed(2)}, color=(${(g * 0.62).toFixed(3)},${g.toFixed(3)},${(g * 0.42).toFixed(3)})) | rot(0, 0, ${Math.round(rnd() * 360)}) | move(${x.toFixed(2)}, ${y.toFixed(2)}, -0.15)`);
  }
  return `# FORGE realistic valley — research-first rebuild, one prompt: make me a game
smooth(42)
# --- geography first: valley floor, river channel, far range in haze ---
range = terrain(420, 220, 66, res=96, seed=11, ridged=true, falloff=0.06) | move(0, 165, -3) | mat("alpine", color=(0.17,0.27,0.16), color2=(0.34,0.33,0.34), snow=30, roughness=0.94)
meadow = cyl(20, 0.14, segs=80, z0=-0.12, at=(0, 3, 0)) | mat("grass", texture="upstream/bob/examples/textures/grassfield_diffuse.hdr", rough_tex="upstream/bob/examples/textures/grassfield_rough.hdr", bump_tex="upstream/bob/examples/textures/grassfield_bump.hdr", tscale=1.6, bump=7, color=(0.92,0.95,0.88), roughness=0.96)
# river: leading line diagonal through frame, ripple normal, sky reflection
river = box(46, 4.6, 0.09, z0=-0.055, at=(-1, 1.2, 0)) | rot(0, 0, -11) | mat("water", color=(0.085,0.26,0.33), depth=0.9, shader="ripple", scale=2.2, bump=4.5, roughness=0.045, clearcoat=0.7)
# wet bank band: darker, low roughness, soaked edge where water meets land
bank = box(46, 6.4, 0.05, z0=-0.075, at=(-1, 1.2, 0)) | rot(0, 0, -11) | mat("mud", color=(0.16,0.13,0.09), color2=(0.09,0.075,0.055), shader="noise", scale=11, bump=0.8, roughness=0.34, dirt=0.85, vary=0.8)
# worn stepping stones crossing at hero, mossy, irregular
stones = join([icosphere(0.34 + 0.22 * rand(i, seed=41), 3) | scale(1.35, 0.95, 0.42) | rot(8 * rand(i, seed=42), 6 * rand(i, seed=43), 360 * rand(i, seed=44)) | move(-2.6 + i * 0.95, 0.35 + 0.55 * sin(i * 1.3), -0.02) for i in range(7)]) | mat("rock", texture="upstream/bob/examples/textures/rock_diffuse.hdr", rough_tex="upstream/bob/examples/textures/rock_rough.hdr", bump_tex="upstream/bob/examples/textures/rock_bump.hdr", tscale=0.8, bump=18, color=(0.85,0.84,0.80), color2=(0.17,0.22,0.13), shader="noise", scale=9,  roughness=0.62, dirt=0.85, vary=0.85)
# boulders placed first, terrain reads around them; foreground pair frames shot
rocks = join([icosphere(0.4 + 0.9 * rand(i, seed=51), 3) | deform(noise, amount=0.16, scale=1.6, seed=i, octaves=4) | scale(1 + 0.55 * rand(i, seed=52), 0.85 + 0.4 * rand(i, seed=53), 0.55 + 0.35 * rand(i, seed=54)) | rot(28 * rand(i, seed=55), 18 * rand(i, seed=56), 360 * rand(i, seed=57)) | move((rand(i, seed=58) - 0.5) * 26, -4 + rand(i, seed=59) * 17, 0.02) for i in range(30) if abs((rand(i, seed=58) - 0.5) * 26) > 3.4]) | mat("rock", texture="upstream/bob/examples/textures/rock_diffuse.hdr", rough_tex="upstream/bob/examples/textures/rock_rough.hdr", bump_tex="upstream/bob/examples/textures/rock_bump.hdr", tscale=0.8, bump=18, color=(0.82,0.81,0.77), color2=(0.16,0.21,0.12), shader="noise", scale=7,  roughness=0.86, dirt=0.85, vary=0.9)
fg_rock_l = icosphere(1.15, 3) | deform(noise, amount=0.18, scale=1.4, seed=91, octaves=4) | scale(1.5, 1.0, 0.72) | rot(12, 8, 38) | move(-4.6, -5.2, 0.05) | mat("rock", texture="upstream/bob/examples/textures/rock_diffuse.hdr", rough_tex="upstream/bob/examples/textures/rock_rough.hdr", bump_tex="upstream/bob/examples/textures/rock_bump.hdr", tscale=0.8, bump=18, color=(0.78,0.77,0.73), color2=(0.14,0.19,0.11), shader="noise", scale=8,  roughness=0.88, dirt=0.9)
fg_rock_r = icosphere(0.85, 3) | deform(noise, amount=0.18, scale=1.4, seed=92, octaves=4) | scale(1.3, 0.95, 0.62) | rot(9, 14, 112) | move(5.4, -4.6, 0.02) | mat("rock", texture="upstream/bob/examples/textures/rock_diffuse.hdr", rough_tex="upstream/bob/examples/textures/rock_rough.hdr", bump_tex="upstream/bob/examples/textures/rock_bump.hdr", tscale=0.8, bump=18, color=(0.80,0.79,0.75), color2=(0.15,0.20,0.12), shader="noise", scale=8,  roughness=0.87, dirt=0.88)
# fallen log near water (dead wood rule), bark material
log = tube([(-5.8, 3.4, 0.28), (-4.4, 2.7, 0.34), (-3.1, 2.9, 0.26)], [0.30, 0.26, 0.20], segs=20) | mat("walnut", color=(0.30,0.21,0.13), color2=(0.17,0.12,0.08), shader="noise", scale=12, bump=0.9, roughness=0.92, dirt=0.8)
# --- hero: traveller on right third, back three-quarter, staff, yellow scarf ---
cloak = revolve([(0.001,0.02),(0.47,0.04),(0.43,0.35),(0.31,0.95),(0.27,1.32),(0.31,1.52),(0.20,1.68),(0.001,1.75)], segs=40) | scale(1, 0.82, 1) | move(2.05, -1.15, 0)
hood = sphere(0.215, segs=36, rings=24) | scale(0.92, 1, 1.12) | move(2.05, -1.13, 1.80)
arm_r = tube([(2.29,-1.17,1.44),(2.55,-0.98,1.06),(2.68,-0.86,0.80)], [0.088,0.072,0.056], segs=18)
arm_l = tube([(1.81,-1.17,1.44),(1.62,-1.36,1.04),(1.70,-1.52,0.74)], [0.088,0.072,0.056], segs=18)
hero = join(cloak, hood, arm_r, arm_l) | mat("fabric", color=(0.07,0.07,0.085), roughness=0.93, sheen=0.7, dirt=0.4)
scarf = join(torus(0.205, 0.058, segs=36, rings=14) | rot(12, 0, 0) | move(2.05, -1.15, 1.62), box(0.13, 0.025, 0.44, at=(2.24, -1.36, 1.32)) | rot(8, -14, 6)) | mat("fabric", color=(0.95,0.72,0.08), roughness=0.86, sheen=0.55)
staff = tube([(2.72,-0.84,0.02),(2.70,-0.86,0.92),(2.74,-0.88,1.88)], [0.033,0.029,0.025], segs=16) | mat("walnut", color=(0.34,0.22,0.13), roughness=0.7, dirt=0.4)
staff_gem = sphere(0.078, segs=28, rings=18) | move(2.74, -0.88, 1.97) | mat("glass", color=(1,0.70,0.25), emissive=(1,0.52,0.10), emission=2.2, roughness=0.15)
legs = join(tube([(1.92,-1.18,0.85),(1.88,-1.28,0.45),(1.86,-1.42,0.06)], [0.11,0.09,0.075], segs=16), tube([(2.20,-1.14,0.85),(2.28,-1.02,0.45),(2.34,-0.94,0.06)], [0.11,0.09,0.075], segs=16)) | mat("fabric", color=(0.13,0.12,0.11), roughness=0.9, dirt=0.5)
boots = join(box(0.13, 0.30, 0.11, at=(1.86,-1.50,0.055)) | bevel(all, 0.03, segs=2), box(0.13, 0.30, 0.11, at=(2.34,-1.02,0.055)) | bevel(all, 0.03, segs=2)) | mat("leather", color=(0.20,0.13,0.08), roughness=0.62, dirt=0.6, wear=0.5)
belt = torus(0.30, 0.045, segs=36, rings=12) | scale(1, 0.82, 1) | move(2.05, -1.15, 1.02) | mat("leather", color=(0.24,0.15,0.09), roughness=0.6, wear=0.5)
shoulders = sphere(0.30, segs=32, rings=20) | scale(1.25, 0.8, 0.72) | move(2.05, -1.15, 1.52) | mat("fabric", color=(0.075,0.075,0.09), roughness=0.93, sheen=0.7, dirt=0.4)
light("point", at=(2.74, -0.88, 1.97), color=(1,0.62,0.24), power=42, radius=0.12)
# --- vegetation by rule: forest walls, bushes, grass carpet, ferns ---
${trees.join('\n')}
grass_carpet = cyl(11, 0.05, segs=56, z0=-0.03, at=(0, -0.5, 0)) | mat("leaf", color=(0.12,0.28,0.09), roughness=0.96) | leaves("grass", size=0.09, count=6000, lift=0.92, droop=0.28, jitter=0.8, seed=9)
# drifting embers/pollen in light, sparse
pollen = join([sphere(0.012 + 0.016 * rand(i, seed=61), segs=8, rings=6) | move((rand(i, seed=62) - 0.5) * 16, -3 + rand(i, seed=63) * 12, 0.4 + rand(i, seed=64) * 2.8) for i in range(110)]) | mat("glass", color=(1,0.78,0.42), emissive=(1,0.62,0.20), emission=1.6, roughness=0.4)
# --- one light story: low golden sun side-back, physical sky, height fog ---
world(physical=2, sun=(-0.62, -0.38, 0.52), sun_strength=3.4, fog=0.0055, fog_height=16, glow=(0.52,0.36,0.22))
camera((2.7, -7.4, 1.62), (-0.5, 4.5, 1.35), fov=48, aperture=0.012, focus=7.2)
render(size=(${W}, ${H}), spp=${spp}, bounces=3, denoise=true, ground=false, bloom=0.34, exposure=0.10, tonemap="aces", clamp=8, lens=0.32)
`;
}

function renderWorld(pipeFile, outPng, opts = {}) {
  fs.writeFileSync(pipeFile, worldPipe(opts));
  const t0 = Date.now();
  const r = hyperreal.renderPipe(pipeFile, outPng, { timeoutMs: opts.timeoutMs || 1800000 });
  return { ms: Date.now() - t0, log: r.log };
}
module.exports = { worldPipe, renderWorld };
