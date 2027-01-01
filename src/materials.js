/* FORGE hyperreal material system v0.2.
 * Daniel's v0.1 autopsy: flat colour + flat roughness = toy. Reality is
 * micro-detail: roughness variation, wear, dirt in crevices, edge grazing,
 * wetness darkening + gloss, anisotropic brushing. Every FORGE material is
 * a procedural recipe (seed-sized, no texture files) that compiles to:
 *  - Bob mat() call for the path-traced beauty render (MIT upstream), and
 *  - PBR params for FORGE's own preview renderer / GLB export.
 * A small model picks a NAME; the engine enforces the realism. */
'use strict';

/* name -> { bob: mat() args, pbr: preview params, truth: what makes it real } */
const LIBRARY = {
  wetAsphalt: {
    bob: 'mat("concrete", color="#17181c", roughness=0.32, rough_var=0.85, wear=0.5, dirt=0.6, shader="noise", color2="#23252b", scale=14, bump=6, grime=0.5)',
    pbr: { color: [0.035,0.037,0.045], roughness: 0.32, metalness: 0.0, clearcoat: 0.7 },
    truth: 'wet stone darkens ~50% and gloss rises unevenly; aggregate speckle breaks reflections' },
  puddleWater: {
    bob: 'mat("water", color="#9db4c4", depth=0.04, shader="ripple", scale=6, bump=5, roughness=0.03)',
    pbr: { color: [0.10,0.16,0.22], roughness: 0.03, metalness: 0.0, opacity: 0.92 },
    truth: 'near-mirror at grazing angle (Fresnel), ripple normals shatter light streaks' },
  gutterFlow: {
    bob: 'mat("water", color="#7e97a8", depth=0.03, shader="wave", scale=9, bump=9, roughness=0.06)',
    pbr: { color: [0.09,0.15,0.20], roughness: 0.06, metalness: 0.0, opacity: 0.94 },
    truth: 'moving sheet: directional ripple, foam flecks at obstacles, darker centre' },
  castIronDrain: {
    bob: 'mat("steel", color="#2b2b2e", roughness=0.62, rough_var=0.7, wear=0.8, dirt=0.85, bump=4, shader="noise", color2="#4a3423", scale=22)',
    pbr: { color: [0.05,0.05,0.055], roughness: 0.62, metalness: 0.85 },
    truth: 'cast texture, rust bloom in recesses, polished wear on raised bars where tyres pass' },
  machinedSteel: {
    bob: 'mat("brushed_steel", roughness=0.28, aniso=0.85, rough_var=0.35, wear=0.35, dirt=0.25, edge=(0.9,0.92,0.95))',
    pbr: { color: [0.55,0.57,0.60], roughness: 0.28, metalness: 1.0 },
    truth: 'anisotropic brushing streaks highlights; edges catch light brighter than faces' },
  chromeVanadium: {
    bob: 'mat("chrome_steel", color=(0.56, 0.58, 0.62), roughness=0.25, aniso=0.8, rough_var=0.5, wear=0.5, dirt=0.35)',
    pbr: { color: [0.56,0.58,0.62], roughness: 0.25, metalness: 1.0 },
    truth: 'wrench chrome: near-mirror with fingerprint-scale roughness patches' },
  zincBolt: {
    bob: 'mat("steel", color="#8b9299", roughness=0.42, aniso=0.5, rough_var=0.5, wear=0.45, dirt=0.4)',
    pbr: { color: [0.42,0.45,0.48], roughness: 0.42, metalness: 1.0 },
    truth: 'galvanised spangle, thread roots darker with grime, crest wear bright' },
  concreteCurb: {
    bob: 'mat("concrete", color="#6d6d6a", roughness=0.85, rough_var=0.6, wear=0.5, dirt=0.7, grime=0.65, bump=5, shader="noise", scale=8)',
    pbr: { color: [0.32,0.32,0.31], roughness: 0.85, metalness: 0.0 },
    truth: 'aggregate pores, dark wet band at base, chipped arrises, streak grime' },
  brickWallWet: {
    bob: 'mat("brick", color="#5d3a30", color2="#8a7a68", roughness=0.55, grime=0.7, dirt=0.6, bump=7, scale=9)',
    pbr: { color: [0.28,0.16,0.13], roughness: 0.55, metalness: 0.0 },
    truth: 'wet brick saturates, mortar stays pale, streaks run from sills' },
  skin: {
    bob: 'mat("skin", roughness=0.55, subsurface=0.65, sss_radius=0.004, rough_var=0.3, wear=0.1)',
    pbr: { color: [0.45,0.28,0.20], roughness: 0.55, metalness: 0.0 },
    truth: 'SSS glow at ears/fingers, specular only on T-zone, pore-scale normal detail' },
  denim: {
    bob: 'mat("fabric", color="#2c3a55", roughness=0.92, wear=0.55, dirt=0.3, bump=3)',
    pbr: { color: [0.06,0.09,0.16], roughness: 0.92, metalness: 0.0 },
    truth: 'woven bump, fade at stress points, sheen at grazing angles' },
  cottonTee: {
    bob: 'mat("fabric", color="#d8d5cc", roughness=0.95, wear=0.35, dirt=0.25, bump=2)',
    pbr: { color: [0.72,0.70,0.65], roughness: 0.95, metalness: 0.0 },
    truth: 'soft sheen, wrinkles shade cloth, never plastic-smooth' },
  leatherBoot: {
    bob: 'mat("leather", color="#2e2019", roughness=0.5, rough_var=0.55, wear=0.7, dirt=0.6, clearcoat=0.25)',
    pbr: { color: [0.08,0.05,0.04], roughness: 0.5, metalness: 0.0 },
    truth: 'crease gloss, scuffed toe, mud in welt stitching' },
  glassWindowLit: {
    bob: 'mat("windows", scale=0.34, lit=0.55, rough_var=0.4, dirt=0.35, color="#1c2733", color2="#3d4c5c")',
    pbr: { color: [0.10,0.14,0.19], roughness: 0.12, metalness: 0.4, emissive: [0.9,0.65,0.35], emissiveIntensity: 0.6 },
    truth: 'rooms behind glass, varied lamp colour, frames catch sky reflection' },
  sodiumLamp: {
    bob: 'mat("neon", color="#ffb45e", emissive=(1.0,0.62,0.25), emission=14, rough_var=0.2)',
    pbr: { color: [1.0,0.7,0.37], roughness: 0.4, metalness: 0, emissive: [1,0.62,0.25], emissiveIntensity: 3 },
    truth: 'practical source must match its light: colour, position, falloff' },
  paintedMetalYellow: {
    bob: 'mat("plastic", color="#e8b90f", roughness=0.38, clearcoat=0.6, wear=0.5, dirt=0.45, rough_var=0.4)',
    pbr: { color: [0.85,0.62,0.02], roughness: 0.38, metalness: 0.1 },
    truth: 'paint chips to primer/metal at edges, gloss varies with handling' },
  rubberTyre: {
    bob: 'mat("rubber", color="#131315", roughness=0.9, rough_var=0.5, dirt=0.65, bump=4)',
    pbr: { color: [0.02,0.02,0.02], roughness: 0.9, metalness: 0.0 },
    truth: 'never pure black in sun; dust lightens tread, sidewall satin' },
  woodPlankWet: {
    bob: 'mat("wood", color="#5a4230", roughness=0.45, plank=0.14, wear=0.6, dirt=0.55, bump=5)',
    pbr: { color: [0.25,0.16,0.10], roughness: 0.45, metalness: 0.0 },
    truth: 'grain direction, wet sheen in valleys, silvered raised grain' },
  marbleCounter: {
    bob: 'mat("marble", roughness=0.18, clearcoat=0.5, rough_var=0.2, wear=0.15)',
    pbr: { color: [0.80,0.80,0.78], roughness: 0.18, metalness: 0.0 },
    truth: 'veins under surface (SSS), polished reflection with soft edge' },
};

function get(name) {
  const m = LIBRARY[name];
  if (!m) throw new Error('unknown FORGE material "' + name + '"; known: ' + Object.keys(LIBRARY).join(', '));
  return m;
}
function bobMat(name) { return get(name).bob; }
function pbr(name) { return Object.assign({}, get(name).pbr); }
function names() { return Object.keys(LIBRARY); }

/* Material validation: every material must declare micro-detail (wear/dirt/
 * rough_var/bump/aniso/subsurface/clearcoat/shader) — a bare colour+roughness
 * is exactly the v0.1 toy failure and is rejected. */
function validate() {
  const problems = [];
  for (const [name, m] of Object.entries(LIBRARY)) {
    if (!/(wear|dirt|rough_var|bump|aniso|subsurface|clearcoat|shader|grime)/.test(m.bob))
      problems.push(name + ': no micro-detail term');
    if (!m.truth || m.truth.length < 30) problems.push(name + ': missing truth cue');
    if (m.pbr.roughness === undefined) problems.push(name + ': missing roughness');
  }
  return { ok: problems.length === 0, problems, count: Object.keys(LIBRARY).length };
}

module.exports = { LIBRARY, get, bobMat, pbr, names, validate };
