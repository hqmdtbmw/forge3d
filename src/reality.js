/* FORGE reality benchmark harness — zero-dep CommonJS.
 *
 * Daniel's law: testing must be REAL-LIFE SIMULATION tests. A render is
 * scored against a real photo/video frame of the same class of scene,
 * never against "does it look like a nice stylised scene". 10/10 means
 * indistinguishable from reality in a blind side-by-side.
 *
 * Companion document: docs/REALITY-BENCHMARK.md (rubric anchors, blind
 * protocol, anti-gaming rules, v0.1 baseline justification, v0.2 targets).
 *
 * This module only validates, computes and formats scores. It never
 * renders and never judges pixels — scoring is done by a human (or a
 * vision model) following the blind protocol, then recorded here.
 */
'use strict';
const fs = require('fs');

/* ---------------- rubric categories ----------------
 * Five categories, each 0-2 in quarter steps, total /10.
 * Anchors (full text in the doc):
 *   0   = absent or wrong: the cue reads as fake at a glance.
 *   1   = present but stylised: recognisable, clearly CG on inspection.
 *   2   = indistinguishable from the reference class at 1080p.
 * Quarter steps (0.25) are allowed between anchors.
 */
const CATEGORIES = [
  { id: 'geometry', label: 'Geometry truth',
    question: 'Shapes, proportions, scale, edge wear and micro-detail match the real object?' },
  { id: 'material', label: 'Material truth',
    question: 'Surface response (roughness, metalness, translucency, wetness, dirt) matches the real substance?' },
  { id: 'light', label: 'Light truth',
    question: 'Light direction, falloff, bounce, shadows, reflections and exposure match a real camera in that place?' },
  { id: 'physics', label: 'Physics truth',
    question: 'Contact, gravity, flow, deformation and motion obey the real world — nothing floats, sinks or interpenetrates?' },
  { id: 'camera', label: 'Camera truth',
    question: 'Lens, depth of field, motion blur, noise and framing match a real photo/video frame?' },
];
const CATEGORY_IDS = CATEGORIES.map(c => c.id);

/* Machine classes for cost normalisation. `speed` is a rough multiple of
 * the reference machine (one small-laptop CPU core rendering 1080p).
 * Normalised render seconds = raw seconds x speed, i.e. what the same
 * frame would cost on the reference machine. Raw numbers are always
 * reported alongside; normalisation only stops a big GPU from hiding cost.
 */
const MACHINE_CLASSES = {
  'shared-vm-cpu': { speed: 0.5, label: 'Shared VM CPU (this workspace, ~1.5 shared cores, no GPU)' },
  'phone':         { speed: 0.7, label: 'Phone SoC' },
  'laptop-cpu':    { speed: 1,   label: 'Small laptop CPU (reference machine)' },
  'laptop-gpu':    { speed: 8,   label: 'Laptop GPU' },
  'desktop-gpu':   { speed: 20,  label: 'Desktop GPU' },
  'cloud-gpu':     { speed: 40,  label: 'Cloud GPU (A100-class)' },
};

/* ---------------- the 8 reality tests ----------------
 * Each test recreates a class of real-life frame. `reference` describes
 * the real frame it stands in for; `cues` are the truth cues a scorer
 * checks per category; `v01` is the measured baseline from the v0.1
 * proofs (justified in the doc); `v02Target` is the gate for v0.2.
 */
const TESTS = [
  {
    id: 'rain-drain-street',
    title: 'Rain-drain street',
    reference: {
      frame: 'Phone photo/video still, eye level (~1.6 m), looking along a wet city street in steady rain at dusk: kerb and gutter in the foreground, a storm drain grate taking a visible stream of water, one pedestrian with an umbrella on the pavement, lit windows and a street lamp behind.',
      truthCues: [
        'Asphalt is darkened by wetness, aggregate texture visible, painted lines worn and partly submerged',
        'Puddles are irregular, mirror the sky/lamp at grazing angles, and carry expanding rain rings',
        'Gutter water flows downhill as a connected stream into the grate; foam/debris collects at the bars',
        'Rain streaks vary with depth, splash crowns where drops land, drips fall from the umbrella edge',
        'Buildings sit on the ground with shopfronts/doors at human scale; nothing floats',
      ],
    },
    cues: {
      geometry: ['kerb, grate bars, umbrella canopy ribs, building bases grounded', 'human proportions under the umbrella'],
      material: ['wet asphalt darkening + roughness drop', 'puddle water mirror at grazing angle', 'soaked cloth, wet metal grate'],
      light: ['lamp reflection streak broken by ripples', 'overcast dusk ambient, no hard CG shadows', 'lit windows glow with falloff'],
      physics: ['gutter stream flows into grate, no bubble piles', 'rain rings expand and fade', 'feet contact pavement, umbrella sheds drips'],
      camera: ['eye-level phone lens, slight noise in dusk light', 'near rain streaks blurred, far rain faint'],
    },
    motion: { durationSec: 5, beats: ['rain falls continuously', 'gutter stream runs to grate', 'pedestrian takes two steps'] },
    recipeBudgetBytes: 16384, renderBudgetSec: 60,
    proof: 'proofs/rain-drain.png',
    v01: { categoryScores: { geometry: 0.5, material: 0, light: 0.5, physics: 0.5, camera: 0.5 },
      justification: 'Flat untextured slabs; buildings hover above the pavement with a visible gap; puddles are perfect blue ellipses with no reflection or rings; gutter flow is a pile of glass bubbles; rain is uniform white dashes with no splashes; umbrella is a solid cone; figure is a yellow mannequin. Reads as a diagram of rain, not rain.' },
    v02Target: { total: 5.0 },
  },
  {
    id: 'mechanism-macro',
    title: 'Mechanism macro',
    reference: {
      frame: 'Macro product video frame (Infinite Desk class): a steel bolt, hex nut and wrench filling the frame on a workbench, shallow depth of field, the nut mid-tighten with the wrench engaged on the flats.',
      truthCues: [
        'Thread is a true helical V-profile with crest/root flats, not a coil or stacked rings',
        'Hex faces have chamfered edges, stamped markings, machining lines and slight edge wear',
        'Steel shows anisotropic brushed highlights, oil sheen in the thread roots, fingerprints/dust',
        'Wrench jaws contact the nut flats exactly — no interpenetration, no floating gap',
        'Macro lens: focus plane on the nut, thread fore/aft falls off, bench texture blurred',
      ],
    },
    cues: {
      geometry: ['V-thread profile, chamfers, wrench jaw shape', 'nut/bolt/wrench scale relationships'],
      material: ['anisotropic machined steel', 'oil in thread roots, worn high spots'],
      light: ['softbox reflections stretched along brushing', 'contact shadow under nut and wrench'],
      physics: ['jaw-flat contact, torque strain before break-free', 'nut advances along thread pitch as it turns'],
      camera: ['macro DOF, focus on nut flats', 'no fisheye/toy-miniature look'],
    },
    motion: { durationSec: 4, beats: ['wrench strains', 'nut breaks free', 'nut seats with a stop'] },
    recipeBudgetBytes: 8192, renderBudgetSec: 60,
    proof: 'proofs/mechanism.png',
    v01: { categoryScores: { geometry: 0.5, material: 0.5, light: 0.5, physics: 0, camera: 0.5 },
      justification: 'Thread is a smooth coil (spring), not a V-thread; wrench is a torus plus slab interpenetrating the nut; gear is a flat gold cut-out; steel is uniform grey plastic with no anisotropy, oil or wear; void gradient background, no bench, no macro DOF. The story reads, the object does not.' },
    v02Target: { total: 6.0 },
  },
  {
    id: 'human-portrait-action',
    title: 'Human portrait / action',
    reference: {
      frame: 'Real photo/video frame of a person mid-action outdoors (walking, lifting, gripping a tool): face and hands visible, ordinary clothes, daylight.',
      truthCues: [
        'Anatomy: head/hands/feet proportions, joint placement, weight shift and balance in the pose',
        'Skin has subsurface warmth, pores/blemishes at close range, eyes with wet speculars and catchlights',
        'Hair/cloth move and fold with the body; clothes have seams, thickness and gravity drape',
        'Hands actually grip: fingers wrap, knuckles flex, contact shadow where skin meets object',
        'Feet plant on the ground with contact shadow; no floating, no skating',
      ],
    },
    cues: {
      geometry: ['anatomy and proportions', 'face structure, hands with fingers'],
      material: ['skin subsurface + specular', 'cloth weave, hair strands/clumps'],
      light: ['daylight modelling on face', 'catchlights, soft shadow under chin/brow'],
      physics: ['balance, weight, foot contact', 'cloth/hair secondary motion, grip contact'],
      camera: ['portrait lens compression', 'focus on eyes, natural skin tones'],
    },
    motion: { durationSec: 4, beats: ['person walks/grips/lifts', 'cloth and hair follow through'] },
    recipeBudgetBytes: 16384, renderBudgetSec: 60,
    proof: 'proofs/character.png',
    v01: { categoryScores: { geometry: 0.5, material: 0, light: 0.5, physics: 0, camera: 0.5 },
      justification: 'Stick mannequin: capsule limbs, no face, no hands or fingers, flat black "cloth", ball head with a visor stripe. Arms pass beside the bolt instead of gripping it; the bolt floats; tree is a green lollipop, rock is a grey blob. A pictogram of a person, not a person. Hardest test in the suite.' },
    v02Target: { total: 3.5 },
  },
  {
    id: 'water-pouring',
    title: 'Water pouring',
    reference: {
      frame: 'Slow-motion phone video frame: water poured from a jug into a glass on a kitchen counter, stream mid-air, glass half full, splash and bubbles at the surface.',
      truthCues: [
        'Stream narrows as it accelerates, surface tension holds it together, then breaks into droplets',
        'Refraction through stream and glass bends the background; caustic light pattern on the counter',
        'Impact crown/splash, rising bubbles, meniscus and swirling surface in the glass',
        'Droplets on the glass wall, wet ring where the jug was set down',
        'Glass has thickness, a heavy base, and imperfect reflections — not a transparent shell',
      ],
    },
    cues: {
      geometry: ['jug spout, glass wall thickness and base', 'stream cross-section narrowing with fall'],
      material: ['water refraction + total internal reflection', 'glass fresnel, wet counter sheen'],
      light: ['caustics on counter', 'bright rim highlights on stream and glass edge'],
      physics: ['stream acceleration, droplet breakup', 'splash, bubbles, surface settle, no volume gain/loss'],
      camera: ['slow-motion shutter: droplets sharp, stream smooth', 'counter-level framing'],
    },
    motion: { durationSec: 4, beats: ['pour starts, stream forms', 'splash and bubbles', 'pour stops, surface settles'] },
    recipeBudgetBytes: 8192, renderBudgetSec: 60,
    proof: 'proofs/elements.png (fountain element only — no pour exists yet)',
    v01: { categoryScores: { geometry: 0.25, material: 0, light: 0.25, physics: 0.25, camera: 0.25 },
      justification: 'No pouring scene exists. Nearest element is the elements.png fountain: a flat disc of blue-white bubbles hovering over a vase shape — no stream, no refraction, no splash, no glass. Scored from that element; effectively unattempted.' },
    v02Target: { total: 4.5 },
  },
  {
    id: 'fire',
    title: 'Fire',
    reference: {
      frame: 'Night photo/video frame of a small campfire or candle cluster: flames over logs/wick, embers, smoke rising into dark air, faces/ground lit by firelight.',
      truthCues: [
        'Flame shape: teardrop tongues that detach, stretch and vanish; blue root at the fuel, yellow-white core',
        'Fire lights its surroundings with flickering orange falloff; ground/logs brightest nearest the flame',
        'Embers glow, pulse and die; sparks rise, cool and fade on ballistic paths',
        'Smoke is soft, self-shadowed, lit from below by the fire, and curls with air currents',
        'Fuel chars: blackened, cracked, glowing cracks — not clean cylinders',
      ],
    },
    cues: {
      geometry: ['flame tongue shapes, log arrangement', 'charred fuel structure'],
      material: ['emissive flame gradient (blue root to pale tip)', 'glowing ember cracks, soot'],
      light: ['flickering point-light falloff on ground/logs', 'smoke lit from below'],
      physics: ['buoyant rise, curl, detachment', 'spark ballistics, smoke advection, wind bend'],
      camera: ['night exposure: flame highlights clip, shadows stay dark', 'slight motion blur on flame tips'],
    },
    motion: { durationSec: 5, beats: ['flames flicker and detach', 'sparks rise', 'smoke curls away'] },
    recipeBudgetBytes: 8192, renderBudgetSec: 60,
    proof: 'proofs/elements.png (fire element)',
    v01: { categoryScores: { geometry: 0.25, material: 0.25, light: 0.25, physics: 0.5, camera: 0.25 },
      justification: 'Fire is a cone of yellow bubbles over clean log cylinders; smoke is a stack of faceted translucent balloons; no flame tongues, no blue root, no flickering light cast on the ground, no embers or char. Rise direction is right; nothing else is fire.' },
    v02Target: { total: 4.5 },
  },
  {
    id: 'cloth-drape',
    title: 'Cloth drape',
    reference: {
      frame: 'Photo/video frame of cloth in the real world: a flag or garment in wind, or fabric draped over a chair/table edge, daylight.',
      truthCues: [
        'Folds form at multiple scales: large drape curves plus small wrinkles near contact points',
        'Cloth has thickness, seams/hems, weave texture and slight translucency against the light',
        'Free edges flutter with travelling waves; pinned edges stay put; no rubber-sheet stretching',
        'Cloth collides with the body/furniture — it rests on surfaces, never sinks through',
        'Self-shadowing inside folds; highlights follow the weave direction',
      ],
    },
    cues: {
      geometry: ['multi-scale folds and wrinkles', 'hem/seam thickness'],
      material: ['weave texture, sheen, translucency', 'dye variation, wear'],
      light: ['fold self-shadowing', 'backlit translucency at thin areas'],
      physics: ['drape under gravity, collision rest', 'flutter waves, no interpenetration or stretch'],
      camera: ['shutter freezes or blurs flutter like a real frame', 'focus on cloth surface detail'],
    },
    motion: { durationSec: 4, beats: ['cloth settles onto surface / wind gust', 'edges flutter, folds shift'] },
    recipeBudgetBytes: 8192, renderBudgetSec: 60,
    proof: 'proofs/elements.png (flag element)',
    v01: { categoryScores: { geometry: 0.25, material: 0, light: 0.25, physics: 0.25, camera: 0.25 },
      justification: 'Flag is a flat yellow rectangle with a gentle sine wave — no folds, wrinkles, hem, weave, translucency or flutter; it hangs beside the fire untouched by its heat or any wind. A coloured plane, not cloth.' },
    v02Target: { total: 5.0 },
  },
  {
    id: 'city-street',
    title: 'City street',
    reference: {
      frame: 'Street-level photo/video frame in a real city: road with markings and parked/moving cars, pavements, shopfronts with signs, street furniture, people, buildings rising with varied facades, daylight or dusk.',
      truthCues: [
        'Facades vary: windows recessed with frames/sills, AC units, signs, awnings, grime streaks below sills',
        'Street level is dense: kerbs, drains, bins, lamps, parked cars with reflections, road markings worn',
        'Atmospheric perspective: distant buildings haze and desaturate; sky gradient with clouds',
        'Shadows from buildings fall across the street with soft edges; bounce light lifts shaded facades',
        'People/cars give scale; nothing is a repeated identical box',
      ],
    },
    cues: {
      geometry: ['facade grammar: recessed windows, cornices, shopfronts', 'street furniture, cars, kerbs'],
      material: ['brick/concrete/glass variation, grime', 'car paint + glass reflections, worn tarmac'],
      light: ['sun shadows across street, sky bounce', 'haze with distance'],
      physics: ['everything grounded, cars on wheels', 'people walking, flags/awnings moving'],
      camera: ['street-level lens, verticals near-parallel', 'exposure holds sky and shadow detail'],
    },
    motion: { durationSec: 5, beats: ['traffic/pedestrians move', 'camera drifts or holds with micro-movement'] },
    recipeBudgetBytes: 16384, renderBudgetSec: 60,
    proof: 'proofs/city.png (aerial boxes — no street exists yet)',
    v01: { categoryScores: { geometry: 0.5, material: 0.25, light: 0.5, physics: 0.25, camera: 0.5 },
      justification: 'Identical beige boxes with sticker windows, flat roofs, ball trees; no street, road, cars, people, shopfronts or signs; facades wash pale with no grime or recess; aerial toy-city camera, not a street frame. Density sells scale from far away only.' },
    v02Target: { total: 5.0 },
  },
  {
    id: 'interior-light',
    title: 'Interior light',
    reference: {
      frame: 'Real-estate / phone photo of a lived-in room: window daylight raking across a floor, sofa/table/lamp, wall art, plants; bright window, readable shadows.',
      truthCues: [
        'Window light falls off with distance; bright patch on floor, soft-edged shadow of the frame/mullions',
        'Bounce light tints walls with floor/sofa colour; corners darken naturally (ambient occlusion)',
        'Materials separate: matte wall, woven sofa, wood grain floor with plank gaps, glass/metal accents',
        'Exposure compromise: window near clipping, room still readable, slight warm/cool white balance split',
        'Lived-in detail: cables, books, cushion creases, plant leaves — imperfection everywhere',
      ],
    },
    cues: {
      geometry: ['furniture proportions, skirting, window frame', 'small lived-in objects'],
      material: ['wood grain, fabric weave, matte paint', 'glass/metal accents'],
      light: ['window falloff + mullion shadows', 'colour bounce, corner AO, exposure balance'],
      physics: ['objects rest with contact shadows', 'curtain/plant micro-motion if video'],
      camera: ['wide interior lens, verticals corrected', 'window highlight roll-off like a phone HDR frame'],
    },
    motion: { durationSec: 4, beats: ['light holds or shifts slowly', 'curtain/plant micro-motion'] },
    recipeBudgetBytes: 16384, renderBudgetSec: 60,
    proof: 'none — no interior scene exists in v0.1',
    v01: { categoryScores: { geometry: 0, material: 0, light: 0, physics: 0, camera: 0 },
      justification: 'Unattempted: v0.1 has no interior scene, no window light, no bounce/GI proof at all. Scored 0 honestly rather than extrapolated from outdoor scenes.' },
    v02Target: { total: 5.5 },
  },
];

const TESTS_BY_ID = {};
for (const t of TESTS) TESTS_BY_ID[t.id] = t;

function totalOf(categoryScores) {
  return CATEGORY_IDS.reduce((s, id) => s + categoryScores[id], 0);
}
for (const t of TESTS) t.v01.total = round2(totalOf(t.v01.categoryScores));

/* ---------------- helpers ---------------- */
function round2(n) { return Math.round(n * 100) / 100; }
function fail(msg) { throw new Error('reality: ' + msg); }
function isNum(n) { return typeof n === 'number' && Number.isFinite(n); }

/* Cost score, 0-10 (10 = effectively free). Log-scale penalties so each
 * 10x of cost hurts about equally wherever it comes from:
 *   recipe: 10x bytes over 1 KB  -> -1 (cap -3)
 *   render: 10x normalised secs over 1 s -> -1 (cap -4)
 *   build:  10x (build secs + 1) -> -1 (cap -2)
 * A 5.6 KB recipe rendering in ~10 normalised seconds scores ~7.8:
 * cheap is FORGE's whole thesis, so v0.1 cost is already strong — the
 * fight is reality points per unit of this cost, not cost itself.
 */
function costScore(cost) {
  const norm = cost.renderSeconds * MACHINE_CLASSES[cost.machineClass].speed;
  const recipePenalty = Math.min(3, Math.max(0, Math.log10(cost.recipeBytes / 1024)));
  const renderPenalty = Math.min(4, Math.max(0, Math.log10(Math.max(1, norm))));
  const buildPenalty = Math.min(2, Math.max(0, Math.log10(cost.buildSeconds + 1)));
  return {
    score: round2(Math.max(0, 10 - recipePenalty - renderPenalty - buildPenalty)),
    normalisedRenderSeconds: round2(norm),
    penalties: { recipe: round2(recipePenalty), render: round2(renderPenalty), build: round2(buildPenalty) },
  };
}

/* ---------------- scoring ----------------
 * scoreRender({ testId, categoryScores, defects, cost, scorer, variant, seed })
 *   categoryScores: { geometry, material, light, physics, camera } each
 *                   0-2 in 0.25 steps.
 *   defects:        { categoryId: ['defect', ...] } — REQUIRED non-empty
 *                   for every category scored below 2 (name what is fake),
 *                   and must be empty/absent for a category scored 2.
 *                   This is the anti-inflation rule: no defect list, no score.
 *   cost:           { recipeBytes, buildSeconds, renderSeconds,
 *                     machineClass, width?, height? } — render must be
 *                     1920x1080 or 1080x1920 when dimensions are given.
 *   variant:        'public' (default) or 'hidden' (held-out variant).
 * Returns a plain result object safe to JSON-serialise into a version table.
 */
function scoreRender(input) {
  if (!input || typeof input !== 'object') fail('scoreRender needs an object');
  const test = TESTS_BY_ID[input.testId];
  if (!test) fail('unknown testId "' + input.testId + '" (known: ' + TESTS.map(t => t.id).join(', ') + ')');

  const cs = input.categoryScores;
  if (!cs || typeof cs !== 'object') fail(test.id + ': categoryScores object required');
  for (const key of Object.keys(cs)) {
    if (!CATEGORY_IDS.includes(key)) fail(test.id + ': unknown category "' + key + '"');
  }
  const defects = input.defects || {};
  if (typeof defects !== 'object' || Array.isArray(defects)) fail(test.id + ': defects must be an object keyed by category');
  for (const key of Object.keys(defects)) {
    if (!CATEGORY_IDS.includes(key)) fail(test.id + ': defects for unknown category "' + key + '"');
    if (!Array.isArray(defects[key]) || defects[key].some(d => typeof d !== 'string' || !d.trim())) {
      fail(test.id + ': defects.' + key + ' must be an array of non-empty strings');
    }
  }
  for (const id of CATEGORY_IDS) {
    const v = cs[id];
    if (!isNum(v)) fail(test.id + ': categoryScores.' + id + ' must be a number 0-2');
    if (v < 0 || v > 2) fail(test.id + ': categoryScores.' + id + ' = ' + v + ' is outside 0-2');
    if (Math.abs(v * 4 - Math.round(v * 4)) > 1e-9) {
      fail(test.id + ': categoryScores.' + id + ' = ' + v + ' is not a quarter step (0, 0.25, ..., 2)');
    }
    const list = defects[id] || [];
    if (v < 2 && list.length === 0) {
      fail(test.id + ': ' + id + ' scored ' + v + '/2 with no defects listed — name what is fake, or score it 2');
    }
    if (v === 2 && list.length > 0) {
      fail(test.id + ': ' + id + ' scored 2/2 (indistinguishable) but defects are listed — lower the score');
    }
  }

  const cost = input.cost;
  if (!cost || typeof cost !== 'object') fail(test.id + ': cost object required {recipeBytes, buildSeconds, renderSeconds, machineClass}');
  if (!Number.isInteger(cost.recipeBytes) || cost.recipeBytes <= 0) fail(test.id + ': cost.recipeBytes must be a positive integer');
  if (!isNum(cost.buildSeconds) || cost.buildSeconds < 0) fail(test.id + ': cost.buildSeconds must be a number >= 0');
  if (!isNum(cost.renderSeconds) || cost.renderSeconds <= 0) fail(test.id + ': cost.renderSeconds must be a number > 0');
  if (!MACHINE_CLASSES[cost.machineClass]) {
    fail(test.id + ': unknown machineClass "' + cost.machineClass + '" (known: ' + Object.keys(MACHINE_CLASSES).join(', ') + ')');
  }
  if (cost.width !== undefined || cost.height !== undefined) {
    const ok = (cost.width === 1920 && cost.height === 1080) || (cost.width === 1080 && cost.height === 1920);
    if (!ok) fail(test.id + ': render must be 1920x1080 or 1080x1920, got ' + cost.width + 'x' + cost.height);
  }
  const variant = input.variant === undefined ? 'public' : input.variant;
  if (variant !== 'public' && variant !== 'hidden') fail(test.id + ': variant must be "public" or "hidden"');

  const total = round2(totalOf(cs));
  const c = costScore(cost);
  return {
    testId: test.id,
    title: test.title,
    variant,
    seed: input.seed === undefined ? null : input.seed,
    scorer: input.scorer === undefined ? null : String(input.scorer),
    categoryScores: Object.fromEntries(CATEGORY_IDS.map(id => [id, cs[id]])),
    total,
    defects: Object.fromEntries(CATEGORY_IDS.map(id => [id, (defects[id] || []).slice()])),
    defectCount: CATEGORY_IDS.reduce((s, id) => s + (defects[id] || []).length, 0),
    cost: {
      recipeBytes: cost.recipeBytes,
      buildSeconds: cost.buildSeconds,
      renderSeconds: cost.renderSeconds,
      machineClass: cost.machineClass,
      normalisedRenderSeconds: c.normalisedRenderSeconds,
      width: cost.width === undefined ? 1920 : cost.width,
      height: cost.height === undefined ? 1080 : cost.height,
    },
    costScore: c.score,
    costPenalties: c.penalties,
    // Reality bought per unit of cost, 0-10. The number v0.2 must raise.
    costEfficiency: round2(total * c.score / 10),
    overRecipeBudget: cost.recipeBytes > test.recipeBudgetBytes,
    overRenderBudget: c.normalisedRenderSeconds > test.renderBudgetSec,
  };
}

/* ---------------- version comparison ----------------
 * compareVersions(table) where table = { 'v0.1': [results], 'v0.2': [results] }
 * (insertion order = version order; first vs last are diffed, consecutive
 * pairs are reported too when more than two versions are given).
 * Also accepts compareVersions(beforeResults, afterResults).
 * Results may be scoreRender() outputs or plain {testId, total, costScore}.
 *
 * Gate (Daniel's rule): an engine change must move a reality score or cut
 * cost. A version PASSES only if no test regresses by more than 0.25 AND
 * (mean reality rises OR mean cost score rises). Anything else is churn.
 */
function normaliseResults(results, label) {
  if (!Array.isArray(results)) fail(label + ' must be an array of results');
  const byId = {};
  for (const r of results) {
    if (!r || !TESTS_BY_ID[r.testId]) fail(label + ': result with unknown testId "' + (r && r.testId) + '"');
    if (!isNum(r.total)) fail(label + ': result for ' + r.testId + ' has no numeric total');
    if (byId[r.testId]) fail(label + ': duplicate result for ' + r.testId + ' (one scored render per test per version — no cherry-picking)');
    byId[r.testId] = r;
  }
  return byId;
}

function diffPair(beforeLabel, before, afterLabel, after) {
  const rows = TESTS.map(t => {
    const b = before[t.id], a = after[t.id];
    return {
      testId: t.id,
      before: b ? round2(b.total) : null,
      after: a ? round2(a.total) : null,
      delta: b && a ? round2(a.total - b.total) : null,
      costBefore: b && isNum(b.costScore) ? round2(b.costScore) : null,
      costAfter: a && isNum(a.costScore) ? round2(a.costScore) : null,
      costDelta: b && a && isNum(b.costScore) && isNum(a.costScore) ? round2(a.costScore - b.costScore) : null,
    };
  });
  const paired = rows.filter(r => r.delta !== null);
  const mean = xs => xs.length ? round2(xs.reduce((s, x) => s + x, 0) / xs.length) : null;
  const meanDelta = mean(paired.map(r => r.delta));
  const meanCostDelta = mean(paired.filter(r => r.costDelta !== null).map(r => r.costDelta));
  const regressions = paired.filter(r => r.delta < -0.25).map(r => r.testId);
  const improved = paired.filter(r => r.delta > 0).map(r => r.testId);
  const missing = rows.filter(r => r.before === null || r.after === null).map(r => r.testId);
  const gatePass = paired.length > 0 && regressions.length === 0 &&
    ((meanDelta !== null && meanDelta > 0) || (meanCostDelta !== null && meanCostDelta > 0));
  return {
    beforeLabel, afterLabel, rows,
    meanBefore: mean(paired.map(r => r.before)),
    meanAfter: mean(paired.map(r => r.after)),
    meanDelta, meanCostDelta, regressions, improved, missing,
    pairedCount: paired.length,
    gate: {
      pass: gatePass,
      rule: 'no test regresses > 0.25 AND (mean reality rises OR mean cost score rises)',
      reason: gatePass
        ? 'mean reality ' + (meanDelta >= 0 ? '+' : '') + meanDelta + ', mean cost ' +
          (meanCostDelta === null ? 'n/a' : (meanCostDelta >= 0 ? '+' : '') + meanCostDelta) + ', no regressions'
        : regressions.length
          ? 'regressions beyond 0.25: ' + regressions.join(', ')
          : 'neither mean reality nor mean cost score rose — churn, not progress',
    },
  };
}

function compareVersions(table, afterResults) {
  let entries;
  if (Array.isArray(table) && Array.isArray(afterResults)) {
    entries = [['before', table], ['after', afterResults]];
  } else if (table && typeof table === 'object' && !Array.isArray(table)) {
    entries = Object.entries(table);
    if (entries.length < 2) fail('compareVersions table needs at least two versions');
  } else {
    fail('compareVersions needs a {version: [results]} table or (beforeResults, afterResults)');
  }
  const norm = entries.map(([label, results]) => [label, normaliseResults(results, label)]);
  const pairs = [];
  for (let i = 1; i < norm.length; i++) {
    pairs.push(diffPair(norm[i - 1][0], norm[i - 1][1], norm[i][0], norm[i][1]));
  }
  const overall = norm.length > 2
    ? diffPair(norm[0][0], norm[0][1], norm[norm.length - 1][0], norm[norm.length - 1][1])
    : pairs[0];
  return { versions: norm.map(([label]) => label), pairs, overall };
}

/* ---------------- report ---------------- */
function fmt(n) { return n === null || n === undefined ? '—' : Number(n).toFixed(2).replace(/\.?0+$/, ''); }
function esc(s) { return String(s).replace(/\|/g, '\\|'); }

/* formatReport(results, {title}) -> markdown table, one row per test in
 * registry order (missing tests shown as not scored), mean row at the end.
 */
function formatReport(results, opts) {
  const byId = normaliseResults(results, 'formatReport results');
  const title = (opts && opts.title) || 'FORGE reality benchmark';
  const lines = [
    '## ' + title, '',
    '| Test | Geometry | Material | Light | Physics | Camera | Reality /10 | Defects | Recipe | Render (norm.) | Cost /10 | Efficiency |',
    '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|',
  ];
  let scored = 0, totalSum = 0, costSum = 0, effSum = 0;
  for (const t of TESTS) {
    const r = byId[t.id];
    if (!r) { lines.push('| ' + esc(t.title) + ' | — | — | — | — | — | not scored | — | — | — | — | — |'); continue; }
    scored++; totalSum += r.total;
    if (isNum(r.costScore)) costSum += r.costScore;
    if (isNum(r.costEfficiency)) effSum += r.costEfficiency;
    const cs = r.categoryScores || {};
    const cell = id => isNum(cs[id]) ? fmt(cs[id]) : '—';
    lines.push('| ' + esc(t.title) +
      ' | ' + CATEGORY_IDS.map(cell).join(' | ') +
      ' | **' + fmt(r.total) + '**' +
      ' | ' + (isNum(r.defectCount) ? r.defectCount : '—') +
      ' | ' + (r.cost ? r.cost.recipeBytes + ' B' : '—') +
      ' | ' + (r.cost ? fmt(r.cost.normalisedRenderSeconds) + ' s' : '—') +
      ' | ' + fmt(r.costScore) +
      ' | ' + fmt(r.costEfficiency) + ' |');
  }
  if (scored) {
    lines.push('| **Mean (' + scored + '/8 scored)** | | | | | | **' + fmt(round2(totalSum / scored)) +
      '** | | | | **' + fmt(round2(costSum / scored)) + '** | **' + fmt(round2(effSum / scored)) + '** |');
  }
  lines.push('', '10/10 = indistinguishable from a real photo/video frame in a blind side-by-side. ' +
    'Render seconds are normalised to the reference machine (small laptop CPU); raw seconds and machine class are in the result objects.');
  return lines.join('\n');
}

/* ---------------- recipe measurement ---------------- */
function measureRecipe(filePath) {
  let stat;
  try { stat = fs.statSync(filePath); } catch (e) { fail('measureRecipe: cannot stat ' + filePath + ' (' + e.code + ')'); }
  if (!stat.isFile()) fail('measureRecipe: ' + filePath + ' is not a file');
  return { path: String(filePath), bytes: stat.size, kib: round2(stat.size / 1024) };
}

/* Baseline + target tables as plain result-shaped rows, for
 * compareVersions({ 'v0.1': BASELINE_V01, 'v0.2 target': TARGET_V02 }).
 * Reality totals only — v0.1 cost numbers live in docs/BENCHMARKS.md and
 * are quoted in the doc's version table; they are not baked in here so
 * nobody mistakes a quoted cost for a freshly measured one.
 */
const BASELINE_V01 = TESTS.map(t => ({
  testId: t.id, total: t.v01.total, categoryScores: { ...t.v01.categoryScores },
  justification: t.v01.justification, proof: t.proof,
}));
const TARGET_V02 = TESTS.map(t => ({ testId: t.id, total: t.v02Target.total }));

module.exports = {
  CATEGORIES, CATEGORY_IDS, MACHINE_CLASSES, TESTS, TESTS_BY_ID,
  BASELINE_V01, TARGET_V02,
  scoreRender, compareVersions, formatReport, measureRecipe, costScore,
};
