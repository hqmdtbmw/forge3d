'use strict';
/* FORGE device-invariant runtime plan.
   One recipe -> film / video / game / XR. Same hero quality on any device:
   degradation ladder degrades COST (samples, background detail, resolution
   scale, effect density), never hero geometry/material/story. Deterministic:
   same recipe + tier + seed = same plan, byte-identical. */
const TIERS = {
  potato:  { label: '₦40k budget phone / old laptop, CPU only', gpu: 0,   cpuGF: 8,   memMB: 512,  px: 0.5,  spp: 1,  bgDetail: 0.25, fx: 0.3 },
  budget:  { label: 'budget smartphone / integrated GPU',       gpu: 60,  cpuGF: 20,  memMB: 1024, px: 0.75, spp: 2,  bgDetail: 0.5,  fx: 0.6 },
  mid:     { label: 'mid phone / laptop iGPU',                  gpu: 400, cpuGF: 60,  memMB: 2048, px: 1,    spp: 4,  bgDetail: 0.8,  fx: 0.85 },
  desktop: { label: 'desktop GPU',                              gpu: 8000,cpuGF: 200, memMB: 8192, px: 1,    spp: 16, bgDetail: 1,    fx: 1 },
  cinema:  { label: 'offline cinema / path-traced final',       gpu: 0,   cpuGF: 200, memMB: 16384,px: 1,    spp: 256,bgDetail: 1,    fx: 1 },
};
const TARGETS = {
  film:  { w: 3840, h: 2160, fps: 24, interactive: false },
  video: { w: 1920, h: 1080, fps: 30, interactive: false },
  short: { w: 1080, h: 1920, fps: 30, interactive: false },
  game:  { w: 1920, h: 1080, fps: 60, interactive: true },
  xr:    { w: 2064, h: 2208, fps: 90, interactive: true, stereo: 2 },
};
/* Cost model (calibrated order-of-magnitude, refined by Reality Benchmark):
   frame ms = tris*px*spp / throughput + physics + fx. Hero tris never cut. */
function plan(recipe, targetName, tierName) {
  const t = TARGETS[targetName], d = TIERS[tierName];
  if (!t || !d) throw new Error('unknown target/tier');
  const tris = recipe.tris || 100000, heroTris = recipe.heroTris ?? Math.round(tris * 0.4);
  const bgTris = tris - heroTris;
  const drawnTris = heroTris + Math.round(bgTris * d.bgDetail);
  const pixels = t.w * t.h * d.px * d.px * (t.stereo || 1);
  const throughput = (d.gpu ? d.gpu * 2.2e6 : d.cpuGF * 0.9e6); // tri-px-spp / ms, model
  const renderMs = drawnTris * (pixels / 2.07e6) * d.spp / throughput * 1000;
  const physicsMs = (recipe.physicsBodies || 50) * 0.004 / (d.cpuGF / 20);
  const fxMs = (recipe.fxParticles || 2000) * d.fx * 0.0004;
  const frameMs = renderMs + physicsMs + fxMs;
  const fps = Math.min(t.fps, Math.floor(1000 / Math.max(frameMs, 0.01)));
  return { target: targetName, tier: tierName, device: d.label,
    resolution: [Math.round(t.w * d.px), Math.round(t.h * d.px)],
    heroTris, drawnTris, spp: d.spp, bgDetail: d.bgDetail, fxDensity: d.fx,
    estFrameMs: +frameMs.toFixed(2), estFps: t.interactive ? fps : t.fps,
    renderSecondsPerFrame: t.interactive ? null : +(frameMs / 1000).toFixed(3),
    qualityFloor: 'hero geometry/material/story identical on every tier; only cost degrades',
    deterministic: true };
}
function compileAll(recipe) {
  const out = {};
  for (const target of Object.keys(TARGETS)) { out[target] = {};
    for (const tier of Object.keys(TIERS)) out[target][tier] = plan(recipe, target, tier); }
  return out;
}
module.exports = { TIERS, TARGETS, plan, compileAll };
