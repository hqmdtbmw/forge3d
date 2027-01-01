/* FORGE cloth beauty macro — beauty tier over the cloth-fluid sim.
 * Weave is geometry, not texture: warp/weft threads alternate over-under,
 * each thread carries a cylindrical normal, fibre fuzz and wet darkening.
 * Skin is a layered SSS material: epidermis, red subsurface bleed, pores,
 * fine hair, pressure redness from the sim. DOF from circle of confusion. */
(function (global) {
'use strict';
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
/* over-under plain weave: thread (i,j) warp passes over when (i+j) even */
function weaveOver(i, j) { return ((i + j) & 1) === 0; }
/* cylindrical thread normal at across-thread position t in [-1,1],
 * tilted by weave phase so over-threads catch light, under-threads shade */
function threadNormal(t, over, warp) {
  const a = clamp(t, -1, 1) * Math.PI / 2;
  const lift = over ? 0.35 : -0.35;
  const n = warp ? [Math.sin(a), lift, Math.cos(a)] : [lift, Math.sin(a), Math.cos(a)];
  const l = Math.hypot(n[0], n[1], n[2]);
  return [n[0] / l, n[1] / l, n[2] / l];
}
/* anisotropic fibre highlight: Kajiya-Kay along thread tangent */
function fibreSpec(tangent, light, view, shininess) {
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const h = [light[0] + view[0], light[1] + view[1], light[2] + view[2]];
  const hl = Math.hypot(h[0], h[1], h[2]) || 1;
  const th = dot(tangent, [h[0] / hl, h[1] / hl, h[2] / hl]);
  return Math.pow(Math.sqrt(Math.max(0, 1 - th * th)), shininess || 40);
}
/* skin SSS: wrap diffuse + red bleed strongest at grazing/backlit angles */
function skinShade(ndl, wrap, redness, wet) {
  const diffuse = clamp((ndl + wrap) / (1 + wrap), 0, 1);
  const bleed = Math.pow(clamp(1 - Math.abs(ndl), 0, 1), 2) * (0.35 + 0.65 * redness);
  return {
    r: clamp(diffuse * 0.92 + bleed * 0.55, 0, 1.4),
    g: clamp(diffuse * 0.62 + bleed * 0.16, 0, 1.2),
    b: clamp(diffuse * 0.48 + bleed * 0.08, 0, 1.1),
    spec: 0.08 + 0.5 * clamp(wet, 0, 1) /* wet skin beads and shines */
  };
}
/* circle of confusion in px for macro DOF */
function coc(depth, focusDepth, aperture, focalPx) {
  return Math.abs(depth - focusDepth) * aperture * (focalPx || 1400);
}
const api = { weaveOver, threadNormal, fibreSpec, skinShade, coc };
if (typeof module !== 'undefined' && module.exports) module.exports = api;
global.ForgeClothBeauty = api;
})(typeof window !== 'undefined' ? window : globalThis);
