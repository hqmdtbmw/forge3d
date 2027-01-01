'use strict';
/* FORGE beauty tier for directed games.
 * Same one-shot prompt and same directed game (audit + bot win untouched);
 * this compiler re-expresses that game for the path tracer: real recursive
 * trees with leaf cards, reflective river, worn stone, cloaked hero,
 * golden-hour physical sky, DOF and bloom. The instant preview stays the
 * fast tier; this is the beauty tier the preview promises. */
const antiboxy = require('./antiboxy.js');
const hyperreal = require('./hyperreal.js');

function beautyPipe(scene, opts = {}) {
  const rings = antiboxy.walk(scene.nodes).filter(n => n.id.startsWith('ring'));
  const ringLines = rings.map((r, i) => {
    const spots=[[-1.3,-0.6,1.55],[1.5,0.9,1.7],[-1.7,2.4,1.85],[1.8,3.9,1.9],[-1.2,5.2,2.05],[0,6.6,2.6],[-3.4,4.6,2.2],[3.6,2.6,2.0]]; const [x,z,y]=spots[i];
    return `ring${i} = torus(0.21, 0.022, segs=64, rings=20) | rot(78, 0, ${i * 18}) | move(${x.toFixed(2)}, ${z.toFixed(2)}, ${y.toFixed(2)}) | mat("gold", color=(0.85,0.55,0.12), metallic=1, roughness=0.24, emissive=(1,0.5,0.08), emission=0.0, wear=0.25)`;
  }).join('\n');
  const tier = opts.tier || 'final';
  const W = opts.width || (tier==='preview'?960:1920), H = opts.height || (tier==='preview'?540:1080);
  const spp = opts.spp || (tier==='preview'?1:tier==='draft'?4:12);
  const leafScale = tier==='preview'?0.18:tier==='draft'?0.55:1;
  const fast = tier==='preview' ? ', fast=true' : '';
  return `# Ember Valley beauty tier — directed from one prompt: "${scene.prompt}"
smooth(42)
# valley floor + far mountains (alpine shader: grass, rock on steeps, snow caps)
_valley = terrain(90, 90, 7, res=56, seed=7, falloff=0.32, flat=(0, 4, 26)) | move(0, 10, -0.35) | mat("alpine", color=(0.16,0.30,0.12), color2=(0.32,0.30,0.28), snow=999, roughness=0.95, shader="noise", scale=6, bump=0.5)
mountains = terrain(340, 180, 52, res=48, seed=11, ridged=true, falloff=0.08) | move(0, 145, -2) | mat("alpine", color=(0.20,0.30,0.18), color2=(0.36,0.35,0.36), snow=26, roughness=0.92)
meadow = cyl(60, 0.12, segs=72, z0=-0.1, at=(0, 2, 0)) | mat("leaf", color=(0.14,0.29,0.10), color2=(0.27,0.41,0.14), shader="noise", scale=9, bump=0.35, roughness=0.95, vary=0.7)
# river: real water, ripple normal, sky reflection, sun glints
river = box(26, 2.7, 0.08, z0=-0.045, at=(-1, 1.4, 0)) | rot(0, 0, -16) | mat(color=(0.05,0.13,0.18), roughness=0.28, metallic=0.0, clearcoat=0.4)
river2 = box(16, 2.2, 0.08, z0=-0.045, at=(8.5, 5.8, 0)) | rot(0, 0, 32) | mat(color=(0.05,0.13,0.18), roughness=0.28, metallic=0.0, clearcoat=0.4)
# worn stepping-stone path to the gate
path = join([cyl(0.42 + 0.16 * rand(i, seed=41), 0.16, segs=18, z0=-0.01, at=(0.55 * sin(i * 1.15), -3.4 + i * 0.92, 0)) | scale(1.25, 0.85, 1) | rot(0, 0, 40 * rand(i, seed=42)) for i in range(12)]) | mat("concrete", color=(0.58,0.54,0.46), color2=(0.26,0.25,0.23), shader="noise", scale=14, bump=0.55, roughness=0.72, dirt=0.75, wear=0.7, vary=0.8)
# rocks: displaced-looking icospheres, mossy stone
rocks = join([icosphere(0.35 + 0.75 * rand(i, seed=51), 2) | scale(1 + 0.5 * rand(i, seed=52), 0.8 + 0.4 * rand(i, seed=53), 0.34 + 0.22 * rand(i, seed=54)) | rot(30 * rand(i, seed=55), 20 * rand(i, seed=56), 360 * rand(i, seed=57)) | move((rand(i, seed=58) - 0.5) * 24, -3 + rand(i, seed=59) * 13, 0.05) for i in range(26) if abs((rand(i, seed=58) - 0.5) * 24) > 2.2]) | mat("concrete", color=(0.36,0.35,0.33), color2=(0.20,0.24,0.16), shader="noise", scale=7, bump=0.9, roughness=0.88, dirt=0.8, vary=0.85)
# shrine gate: stone pillars, arc, capitals, hanging lanterns, banners
pillar_l = revolve([(0.62,0),(0.55,0.35),(0.42,0.8),(0.40,3.4),(0.52,3.8),(0.58,4.15),(0.44,4.45),(0.001,4.5)], segs=36) | move(-3.1, 7.5, 0)
pillar_r = revolve([(0.62,0),(0.55,0.35),(0.42,0.8),(0.40,3.4),(0.52,3.8),(0.58,4.15),(0.44,4.45),(0.001,4.5)], segs=36) | move(3.1, 7.5, 0)
arch = arc_tube((0, 7.5, 4.15), 3.1, 2.5, start=0, end=180, r=0.34) | scale(1, 1, 1)
gate = join(pillar_l, pillar_r, arch) | mat("concrete", color=(0.55,0.49,0.40), color2=(0.34,0.31,0.26), shader="noise", scale=8, bump=0.65, roughness=0.78, dirt=0.85, grime=0.75) | leaves("ivy", size=0.14, cover=0.38, color=(0.12,0.28,0.09), seed=7)
gate_trim = join([torus(0.47, 0.07, segs=40, rings=12) | move(x, 7.5, z) for x in (-3.1, 3.1) for z in (0.85, 3.55)]) | mat("gold", color=(0.72,0.48,0.14), metallic=1, roughness=0.34, wear=0.5, dirt=0.4)
_orb = sphere(0.26, segs=40, rings=24) | move(0, 7.5, 6.95) | mat("glass", color=(1,0.72,0.30), emissive=(1,0.55,0.12), emission=2.6, roughness=0.18)
steps = join([box(4.6 - 0.7 * i, 1.1, 0.22, z0=0.02 + 0.2 * i, at=(0, 6.15 - 0.32 * i, 0)) | bevel(all, 0.035, segs=2) for i in range(3)]) | mat("concrete", color=(0.46,0.43,0.38), color2=(0.30,0.28,0.25), shader="noise", scale=10, bump=0.5, roughness=0.8, dirt=0.75)
_voussoirs = join([box(0.62, 0.72, 0.78, at=(3.1 * cos(radians(12 + i * 13)), 7.5, 4.15 + 2.5 * sin(radians(12 + i * 13)))) | bevel(all, 0.04, segs=2) | rot(0, 90 - (12 + i * 13), 0) for i in range(13)]) | mat("concrete", color=(0.50,0.45,0.37), color2=(0.32,0.30,0.25), shader="noise", scale=9, bump=0.35, roughness=0.82, dirt=0.8, vary=0.7)
# twin shrine towers with tiled roofs
def tower(x) = join(revolve([(1.35,0),(1.22,0.5),(0.95,1.7),(1.05,2.25),(0.72,3.3),(0.88,3.8),(0.30,4.7),(0.001,5.15)], segs=36) | move(x, 8.4, 0), revolve([(1.30,4.55),(1.18,4.72),(0.72,5.15),(0.78,5.32),(0.34,5.72),(0.001,6.05)], segs=32) | move(x, 8.4, 0))
_towers = join(tower(-6.2), tower(6.2)) | mat("concrete", color=(0.58,0.51,0.41), color2=(0.38,0.34,0.28), shader="noise", scale=7, bump=0.6, roughness=0.8, dirt=0.65, grime=0.5, vary=0.4)
_tower_windows = join([box(0.34, 0.1, 0.62, at=(x, 7.62, z)) | bevel(all, 0.03, segs=2) for x in (-6.2, 6.2) for z in (1.7, 3.1)]) | mat("glass", color=(1,0.72,0.34), emissive=(1,0.58,0.16), emission=1.8, roughness=0.25)
# banners: cloth waves on poles
_banner_poles = join([cyl(0.035, 3.6, segs=12, z0=0, at=(x, 6.6, 0)) for x in (-4.4, 4.4)]) | mat("walnut", color=(0.30,0.20,0.12), roughness=0.72, dirt=0.4)
_banners = join([box(0.85, 0.03, 1.7, at=(x, 6.6, 2.55)) | rot(0, 6 if x < 0 else -6, 0) for x in (-4.4, 4.4)]) | mat("fabric", color=(0.92,0.68,0.10), roughness=0.88, sheen=0.5, vary=0.3)
# stone lanterns along the path, warm practicals
def lantern(x, y) = join(revolve([(0.30,0),(0.24,0.18),(0.13,0.45),(0.13,0.95),(0.30,1.08),(0.34,1.42),(0.12,1.62),(0.001,1.78)], segs=24) | move(x, y, 0))
_lanterns = join([lantern(x, y) for (x, y) in ((-1.7,-2.2),(1.8,-0.4),(-1.8,1.6),(1.9,3.4),(-2.0,5.0),(2.1,5.6))]) | mat("concrete", color=(0.44,0.42,0.39), color2=(0.28,0.27,0.25), shader="noise", scale=9, bump=0.55, roughness=0.82, dirt=0.7)
_lantern_glow = join([sphere(0.15, segs=20, rings=12) | move(x, y, 1.24) for (x, y) in ((-1.7,-2.2),(1.8,-0.4),(-1.8,1.6),(1.9,3.4),(-2.0,5.0),(2.1,5.6))]) | mat("glass", color=(1,0.76,0.40), emissive=(1,0.60,0.18), emission=3.2, roughness=0.3)
light("point", at=(0, 6.8, 2.2), color=(1,0.66,0.30), power=260, radius=0.5)
light("point", at=(0, 7.5, 7.0), color=(1,0.62,0.22), power=420, radius=0.45)
# hero: cloaked traveller, back three-quarter, staff, yellow scarf (MDTBMW accent)
cloak = revolve([(0.001,0.02),(0.46,0.04),(0.42,0.35),(0.30,0.95),(0.26,1.32),(0.30,1.52),(0.20,1.68),(0.001,1.74)], segs=36) | scale(1, 0.82, 1) | move(0.7, 4.6, 0)
hood = sphere(0.21, segs=32, rings=20) | scale(0.92, 1, 1.12) | move(0.7, 4.62, 1.78)
arm_r = tube([(0.93,4.58,1.42),(1.17,4.75,1.05),(1.29,4.88,0.78)], [0.085,0.07,0.055], segs=16)
arm_l = tube([(0.47,4.58,1.42),(0.29,4.40,1.02),(0.37,4.25,0.72)], [0.085,0.07,0.055], segs=16)
hero = join(cloak, hood, arm_r, arm_l) | mat("fabric", color=(0.20,0.16,0.13), roughness=0.92, sheen=0.65, dirt=0.35)
scarf = join(torus(0.20, 0.055, segs=32, rings=12) | rot(12, 0, 0) | move(0.7, 4.60, 1.60), box(0.13, 0.025, 0.5, at=(0.55, 4.36, 1.22)) | rot(10, 12, -8)) | mat("fabric", color=(0.95,0.72,0.08), roughness=0.85, sheen=0.5)
face = sphere(0.135, segs=28, rings=18) | scale(0.88, 0.92, 1.08) | move(0.7, 4.50, 1.74) | mat("skin", color=(0.62,0.42,0.30), roughness=0.62)
hands = join(sphere(0.062, segs=18, rings=12) | scale(0.8,1.15,1.3) | move(1.29, 4.88, 0.76), sphere(0.062, segs=18, rings=12) | scale(0.8,1.15,1.3) | move(0.37, 4.25, 0.70)) | mat("skin", color=(0.62,0.42,0.30), roughness=0.62)
belt = torus(0.285, 0.035, segs=36, rings=10) | scale(1, 0.82, 1) | move(0.7, 4.6, 1.06) | mat("leather", color=(0.32,0.20,0.11), roughness=0.58, wear=0.4)
satchel = box(0.30, 0.13, 0.36, at=(0.38, 4.42, 0.92)) | bevel(all, 0.04, segs=2) | rot(0, 8, -10) | mat("leather", color=(0.40,0.26,0.14), roughness=0.66, dirt=0.35)
boots = join(box(0.13, 0.30, 0.11, at=(0.56, 4.42, 0.055)) | bevel(all, 0.03, segs=2), box(0.13, 0.30, 0.11, at=(0.86, 4.78, 0.055)) | bevel(all, 0.03, segs=2) | rot(0,0,-14)) | mat("leather", color=(0.16,0.11,0.08), roughness=0.55, dirt=0.5)
folds = join([tube([(0.7 + 0.30 * sin(a), 4.6 - 0.24 * cos(a), 1.38), (0.7 + 0.38 * sin(a + 0.12), 4.6 - 0.31 * cos(a + 0.12), 0.75), (0.7 + 0.46 * sin(a + 0.2), 4.6 - 0.38 * cos(a + 0.2), 0.08)], [0.035, 0.045, 0.055], segs=10) for a in (-1.1, -0.55, 0, 0.55, 1.1)]) | mat("fabric", color=(0.14,0.13,0.12), roughness=0.94, sheen=0.7)
light("point", at=(-2.6, 2.2, 2.6), color=(1,0.72,0.42), power=170, radius=0.6)
staff = tube([(1.33,4.90,0.02),(1.31,4.88,0.9),(1.35,4.86,1.85)], [0.032,0.028,0.024], segs=14) | mat("walnut", color=(0.34,0.22,0.13), roughness=0.68, dirt=0.35)
staff_gem = sphere(0.075, segs=24, rings=16) | move(1.35, 4.86, 1.94) | mat("glass", color=(1,0.70,0.25), emissive=(1,0.52,0.10), emission=2.4, roughness=0.15)
light("point", at=(1.35, 4.86, 1.94), color=(1,0.62,0.24), power=55, radius=0.12)
# ember rings from the directed game, gold + emissive
${ringLines}
# fireflies / embers drifting
embers = join([sphere(0.016 + 0.02 * rand(i, seed=61), segs=8, rings=6) | move((rand(i, seed=62) - 0.5) * 15, -3 + rand(i, seed=63) * 11, 0.4 + rand(i, seed=64) * 2.6) for i in range(70)]) | mat("glass", color=(1,0.74,0.34), emissive=(1,0.58,0.14), emission=2.8, roughness=0.4)
# real trees: recursive branches + leaf cards, three species, layered depth
tree1 = tree(kind="oak", height=6.4, seed=3, leaves=${Math.round(19600*leafScale)}, size=0.31, trunk=0.34, color=(0.26,0.44,0.16)) | move(-7.6, 3.2, 0)
tree2 = tree(kind="beech", height=7.2, seed=5, leaves=${Math.round(19600*leafScale)}, size=0.31, trunk=0.30, color=(0.30,0.48,0.18)) | move(8.2, 4.6, 0)
tree3 = tree(kind="oak", height=5.4, seed=8, leaves=${Math.round(12600*leafScale)}, size=0.31, trunk=0.28, color=(0.17,0.33,0.12)) | move(-9.6, 8.8, 0)
tree4 = tree(kind="maple", height=5.8, seed=13, leaves=${Math.round(12600*leafScale)}, size=0.31, trunk=0.27, color=(0.42,0.30,0.10)) | move(9.8, 9.6, 0)
tree5 = tree(kind="spruce", height=8.6, seed=17, leaves=${Math.round(9800*leafScale)}, size=0.31, trunk=0.30, color=(0.10,0.26,0.13)) | move(-12.5, 13, 0)
tree6 = tree(kind="spruce", height=9.4, seed=19, leaves=${Math.round(9800*leafScale)}, size=0.31, trunk=0.32, color=(0.09,0.24,0.12)) | move(12.8, 14, 0)
tree7 = tree(kind="oak", height=7.6, seed=23, leaves=${Math.round(8400*leafScale)}, size=0.31, trunk=0.36, color=(0.19,0.35,0.13)) | move(-15, 18, 0)
tree8 = tree(kind="beech", height=8.2, seed=29, leaves=${Math.round(8400*leafScale)}, size=0.31, trunk=0.34, color=(0.22,0.38,0.14)) | move(15.5, 19, 0)
tree9 = tree(kind="willow", height=6.8, seed=31, leaves=${Math.round(16800*leafScale)}, size=0.31, trunk=0.34, color=(0.33,0.51,0.20)) | move(-6.4, -1.4, 0)
tree10 = tree(kind="oak", height=4.6, seed=37, leaves=${Math.round(14000*leafScale)}, size=0.31, trunk=0.24, color=(0.27,0.45,0.16)) | move(7.0, -2.6, 0)
bush0 = tree(kind="oak", height=1.6, stems=7, seed=200, leaves=${Math.round(3639*leafScale)}, size=0.16, trunk=0.08, color=(0.13,0.30,0.10)) | move(-4.8, -1, 0)
bush1 = tree(kind="oak", height=1.6, stems=7, seed=201, leaves=${Math.round(3639*leafScale)}, size=0.16, trunk=0.08, color=(0.13,0.30,0.10)) | move(5.2, 0.5, 0)
bush2 = tree(kind="oak", height=1.6, stems=7, seed=202, leaves=${Math.round(3639*leafScale)}, size=0.16, trunk=0.08, color=(0.13,0.30,0.10)) | move(-5.6, 4.5, 0)
bush3 = tree(kind="oak", height=1.6, stems=7, seed=203, leaves=${Math.round(3639*leafScale)}, size=0.16, trunk=0.08, color=(0.13,0.30,0.10)) | move(6, 5.5, 0)
bush4 = tree(kind="oak", height=1.6, stems=7, seed=204, leaves=${Math.round(3639*leafScale)}, size=0.16, trunk=0.08, color=(0.13,0.30,0.10)) | move(-3.8, 6.8, 0)
bush5 = tree(kind="oak", height=1.6, stems=7, seed=205, leaves=${Math.round(3639*leafScale)}, size=0.16, trunk=0.08, color=(0.13,0.30,0.10)) | move(4.2, 7.2, 0)
bush6 = tree(kind="oak", height=1.6, stems=7, seed=206, leaves=${Math.round(3639*leafScale)}, size=0.16, trunk=0.08, color=(0.13,0.30,0.10)) | move(-8, 0.5, 0)
bush7 = tree(kind="oak", height=1.6, stems=7, seed=207, leaves=${Math.round(3639*leafScale)}, size=0.16, trunk=0.08, color=(0.13,0.30,0.10)) | move(8.6, -1.5, 0)
hill_l = terrain(70, 60, 13, res=48, seed=41, falloff=0.3) | move(-38, 26, -1.5) | mat("alpine", color=(0.13,0.26,0.11), color2=(0.30,0.29,0.27), snow=999, roughness=0.95)
hill_r = terrain(70, 60, 15, res=48, seed=43, falloff=0.3) | move(40, 28, -1.5) | mat("alpine", color=(0.12,0.24,0.10), color2=(0.29,0.28,0.26), snow=999, roughness=0.95)
pond = cyl(5.2, 0.07, segs=56, z0=-0.04, at=(-2.6, -3.2, 0)) | scale(1.35, 0.72, 1) | mat(color=(0.06,0.14,0.19), roughness=0.30, metallic=0.0, clearcoat=0.4)
mid0 = tree(kind="beech", height=7, seed=300, leaves=${Math.round(7000*leafScale)}, size=0.31, trunk=0.3, color=(0.20,0.39,0.14)) | move(-13, 12, 0)
mid1 = tree(kind="oak", height=8, seed=301, leaves=${Math.round(7000*leafScale)}, size=0.31, trunk=0.3, color=(0.20,0.39,0.14)) | move(-9, 15, 0)
mid2 = tree(kind="beech", height=9, seed=302, leaves=${Math.round(7000*leafScale)}, size=0.31, trunk=0.3, color=(0.20,0.39,0.14)) | move(10, 13, 0)
mid3 = tree(kind="oak", height=7, seed=303, leaves=${Math.round(7000*leafScale)}, size=0.31, trunk=0.3, color=(0.20,0.39,0.14)) | move(14, 16, 0)
mid4 = tree(kind="beech", height=8, seed=304, leaves=${Math.round(7000*leafScale)}, size=0.31, trunk=0.3, color=(0.20,0.39,0.14)) | move(-17, 17, 0)
mid5 = tree(kind="oak", height=9, seed=305, leaves=${Math.round(7000*leafScale)}, size=0.31, trunk=0.3, color=(0.20,0.39,0.14)) | move(18, 12, 0)
# grass carpet near camera + ferns at banks
moss = join([cyl(0.8 + 1.3 * rand(i, seed=71), 0.04, segs=24, z0=-0.015, at=((rand(i, seed=72) - 0.5) * 20, -3.5 + rand(i, seed=73) * 11, 0)) | scale(1.4, 0.8, 1) for i in range(22) if abs((rand(i, seed=72) - 0.5) * 20) > 1.6]) | mat("leaf", color=(0.13,0.30,0.10), color2=(0.30,0.44,0.15), shader="noise", scale=16, bump=0.8, roughness=0.97, vary=0.8)
_fallen = cyl(13, 0.03, segs=40, z0=-0.01, at=(0, 1.5, 0)) | mat("leaf", color=(0.20,0.34,0.12), roughness=0.97) | leaves("maple", size=0.11, count=${Math.round(900*leafScale)}, lift=0.06, droop=0.9, jitter=0.9, color=(0.42,0.30,0.13), hue=0.8, seed=19)
ferns = join([cyl(0.55, 0.05, segs=20, z0=-0.02, at=(x, y, 0)) for (x, y) in ((-3.4,-1.8),(3.8,-0.8),(-4.2,2.2),(4.6,3.2),(-3.2,5.4),(3.4,6.0),(-6.2,0.8),(6.6,1.2))]) | mat("leaf", color=(0.12,0.28,0.09), roughness=0.97) | leaves("fern", size=0.42, count=${Math.round(900*leafScale)}, lift=0.75, droop=0.85, jitter=0.85, color=(0.16,0.40,0.14), seed=23)
grass_patch = cyl(15, 0.05, segs=48, z0=-0.02, at=(0, -1, 0)) | mat("leaf", color=(0.13,0.28,0.09), color2=(0.24,0.38,0.12), shader="noise", scale=34, bump=0.45, roughness=0.97, vary=0.5) | leaves("grass", size=0.09, count=${Math.round(11000*leafScale)}, lift=0.9, droop=0.3, jitter=0.85, color=(0.16,0.36,0.11), hue=0.6, seed=31)
world(physical=4, sun=(-0.72, 0.50, 0.34), sun_strength=2.9, fog=0.0042, fog_height=16, glow=(0.42,0.32,0.22))
camera((4.3, -7.6, 1.65), (-0.4, 4.9, 2.0), fov=44, aperture=0.010, focus=10)
render(size=(${W}, ${H}), spp=${spp}, bounces=4, denoise=true, ground=false, bloom=0.28, exposure=-0.06, tonemap="aces", clamp=8, lens=0.30${fast})
`;
}

function renderBeauty(scene, pipeFile, outPng, opts = {}) {
  const fs = require('fs');
  fs.writeFileSync(pipeFile, beautyPipe(scene, opts));
  const t0 = Date.now();
  const log = hyperreal.renderPipe(pipeFile, outPng, { timeoutMs: opts.timeoutMs || 1800000 });
  return { ms: Date.now() - t0, log: String(log).slice(-400) };
}
module.exports = { beautyPipe, renderBeauty };
