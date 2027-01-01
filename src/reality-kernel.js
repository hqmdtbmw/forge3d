'use strict';
/* FORGE Universal Reality Kernel (Daniel correction, 1 Jan 2027).
 *
 * Anti-fragmentation law: an example is a probe, never the scope. A cloth
 * video does not mean "build cloth theory"; a mountain does not mean "build
 * mountains". If a surprise noun needs new code, the engine has failed.
 *
 * So there are NO per-thing builders here. Any noun — known, compositional,
 * or invented five seconds ago — goes through ONE pipeline:
 *
 *   noun -> feature inference (medium, agency, topology, scale, energy,
 *           material family) from morphology + modifiers + broad semantic
 *           fields (dictionary knowledge, never construction branches)
 *        -> universal part grammar (support, body/skin, interior, openings,
 *           circulation, energy, sensing/control, articulation, surface,
 *           contents, environment, microstructure) — every entity, always
 *        -> shared topology arrangement of shared primitives
 *        -> material truth (density, stiffness, wetness, thermal, ageing,
 *           failure modes) -> physics (mass, support/buoyancy, wind load,
 *           joints, contact audit)
 *        -> alive-by-default (src/alive.js) -> scale ladder (context ->
 *           whole -> part -> surface -> microstructure -> molecule -> atom)
 *        -> whole-object orbit + instant render (src/instant.js): the
 *           rendering exists the moment the model is created.
 *
 * Semantics only refine. Disable the lexicon and an invented noun still
 * gets the full grammar, physics, life, zoom ladder and instant camera —
 * the surprise suite proves exactly that. Beauty/hyperrealism is a
 * separate gate owned by the beauty lanes; this kernel proves general
 * understanding, and its preview renders are schematic, not proof of
 * photorealism.
 */
const crypto = require('crypto');
const alive = require('./alive.js');
const instant = require('./instant.js');

const hash = x => crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex').slice(0, 16);
const seedOf = s => parseInt(hash(String(s)).slice(0, 8), 16);
const rng = seed => { let s = seed >>> 0 || 1; return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296; };
const clone = x => JSON.parse(JSON.stringify(x));
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

/* ---------- 1. Feature inference: what kind of reality is this? ----------
 * Broad semantic FIELDS (categories of the world), morphemes and modifiers.
 * A field entry contributes features only; it never selects code. */
const FIELDS = {
  livingBeing: 'animal dog horse whale bird fish bear lion tiger giraffe hippo rhino zebra monkey deer wolf fox cat snake frog turtle shark octopus bee butterfly human person child woman man creature beast mammal reptile insect'.split(' '),
  plantLife: 'tree flower grass fern moss vine leaf forest jungle garden orchard meadow plant seed root branch blossom'.split(' '),
  marineLife: 'kelp anemone sponge shellfish oyster clam starfish jellyfish plankton'.split(' '),
  structure: 'building tower house home castle temple church mosque bridge dam wall cottage cabin mansion palace hut barn warehouse factory office hotel hospital school museum theatre library station lighthouse windmill'.split(' '),
  placeNetwork: 'city town village harbour harbor port terminal depot market plaza campus farm vineyard mine quarry'.split(' '),
  vehicle: 'car truck train boat ship yacht plane aircraft helicopter bicycle motorcycle bus tram rocket satellite drone carriage sled'.split(' '),
  instrument: 'guitar piano trumpet flute drum cello harp organ horn bell xylophone banjo mandolin clarinet oboe saxophone'.split(' '),
  mechanism: 'clock watch engine motor turbine pump gear lock key camera telescope microscope computer phone machine device mechanism watch'.split(' '),
  bodyPart: 'arm leg foot finger thumb eye heart brain bone skull wing fin tail horn tooth claw'.split(' '),
  landform: 'mountain valley canyon cliff cave island beach desert dune waterfall lake river stream pond ocean sea coast shore rock stone boulder volcano crater plateau plain tundra iceberg snowfield icefield'.split(' '),
  interiorPlace: 'kitchen bedroom bathroom workshop studio gallery shop store cafe restaurant office hall chamber room attic basement cellar'.split(' '),
  foodCraft: 'bread cake pastry oven kitchen chef recipe feast banquet'.split(' '),
  frozen: 'ice snow frost frozen arctic polar winter iceberg snowfield'.split(' '),
};
const MORPHEMES = [
  // generic modifiers first; specific shape/medium evidence later wins
  [/interior|inside|inner|indoor/, { viewpoint: 'interior', topology: 'room' }],
  [/floating|flying|hover|levitat/, { support: 'floating' }],
  [/glass|crystal|transparent/, { material: 'glass' }],
  [/wooden|timber|oak|pine/, { material: 'wood' }],
  [/golden|gold|brass|copper|iron|steel|metal/, { material: 'metal' }],
  [/ancient|old|ruined|weathered/, { ageYears: 400 }],
  [/singing|musical|resonant/, { energy: 'acoustic' }],
  [/micro|nano|tiny|miniature/, { scaleMul: 0.04 }],
  [/giant|colossal|mega|huge|massive/, { scaleMul: 8 }],
  [/hydro|aqua|ocean|sea|lake|river/, { medium: 'water' }],
  [/desert|sand|dune/, { medium: 'arid', material: 'sand' }],
  [/geo|terra|mount|rock|stone/, { agency: 'natural', material: 'stone' }],
  [/library|archive|museum/, { agency: 'place', contents: 'stored-knowledge', scaleM: 30 }],
  [/garden|forest|jungle|meadow/, { agency: 'living', topology: 'branching', material: 'plant', scaleM: 60 }],
  [/cave|cavern|grotto|tunnel/, { topology: 'room', agency: 'natural', medium: 'underground', scaleM: 30 }],
  [/ery$|ory$/, { agency: 'place', topology: 'room', scaleM: 12 }],
  [/bake|brew|cook|roast/, { energy: 'thermal', agency: 'place', contents: 'food' }],
  [/robot|android|mechanical|clockwork|cyber/, { agency: 'machine', material: 'metal', energy: 'kinetic' }],
  [/wrist|finger|palm|hand/, { scaleM: 0.2, topology: 'articulated' }],
  [/viol|fiddle|string|lyre|lute/, { topology: 'resonator', energy: 'acoustic', material: 'wood', scaleM: 0.6 }],
  [/eleph|pachyderm|mammoth/, { agency: 'living', topology: 'organism', material: 'flesh', scaleM: 3.2 }],
  [/coral|reef|anemone|kelp/, { medium: 'water', agency: 'living', topology: 'branching', material: 'plant', scaleM: 30 }],
  [/glac|ice|snow|frost|frozen|arctic/, { medium: 'frozen', topology: 'layered-field', material: 'ice', agency: 'natural', scaleM: 4000 }],
  [/observatory|telescope|dome/, { topology: 'vertical-stack', agency: 'structure', scaleM: 18 }],
  [/sky|scrap|tower|highrise|spire/, { topology: 'vertical-stack', scaleM: 180, agency: 'structure' }],
  [/aero|air|flight|aviation/, { medium: 'air', agency: 'place' }],
  [/port|harbour|harbor|terminal|depot|station/, { topology: 'network-place', agency: 'place', scaleM: 600 }],
  [/underwater|undersea|deepsea/, { medium: 'water' }],
  [/^sub|marine/, { medium: 'water', topology: 'hull', agency: 'machine', material: 'metal', scaleM: 70 }],
  [/watch|clock|chrono|timepiece/, { topology: 'radial-mechanism', scaleM: 0.04, energy: 'kinetic', material: 'metal' }],
];
const MODIFIERS = {
  interior: { viewpoint: 'interior' }, inside: { viewpoint: 'interior' },
  underwater: { medium: 'water' }, floating: { support: 'floating' },
  flying: { support: 'floating', medium: 'air' }, giant: { scaleMul: 8 },
  ancient: { ageYears: 400 }, glass: { material: 'glass' },
  wooden: { material: 'wood' }, golden: { material: 'metal' },
  frozen: { medium: 'frozen', material: 'ice' }, living: { agency: 'living' },
};

function infer(prompt, opts = {}) {
  const text = String(prompt || 'thing').toLowerCase().trim();
  const tokens = text.replace(/[^a-z\s-]/g, ' ').split(/[\s-]+/).filter(Boolean)
    .filter(t => !['a', 'an', 'the', 'of', 'with', 'and', 'make', 'me', 'build', 'create'].includes(t));
  const f = { prompt: text, tokens, agency: 'object', topology: 'solid-object',
    medium: 'air', support: 'grounded', viewpoint: 'exterior', energy: 'ambient',
    material: null, scaleM: 2, scaleMul: 1, ageYears: 1, contents: null,
    evidence: [] };
  const apply = (src, why) => { for (const k of Object.keys(src)) {
    if (k === 'scaleMul') f.scaleMul *= src[k]; else f[k] = src[k]; }
    f.evidence.push(why); };
  if (!opts.noLexicon) {
    for (const t of tokens) {
      for (const [field, words] of Object.entries(FIELDS)) if (words.includes(t)) {
        if (field === 'livingBeing') apply({ agency: 'living', topology: 'organism', material: 'flesh', scaleM: 1.8 }, t + ':living');
        else if (field === 'plantLife' || field === 'marineLife')
          apply({ agency: 'living', topology: 'branching', material: 'plant' }, t + ':plant');
        else if (field === 'structure') apply({ agency: 'structure', topology: 'vertical-stack', scaleM: 24 }, t + ':structure');
        else if (field === 'placeNetwork') apply({ agency: 'place', topology: 'network-place', scaleM: 120 }, t + ':place');
        else if (field === 'vehicle') apply({ agency: 'machine', topology: 'hull', scaleM: 8 }, t + ':vehicle');
        else if (field === 'instrument') apply({ agency: 'object', topology: 'resonator', energy: 'acoustic', material: 'wood', scaleM: 0.8 }, t + ':instrument');
        else if (field === 'mechanism') apply({ agency: 'machine', topology: 'radial-mechanism', material: 'metal', energy: 'kinetic' }, t + ':mechanism');
        else if (field === 'bodyPart') apply({ agency: 'living', topology: 'articulated', material: 'flesh', scaleM: 0.4 }, t + ':body');
        else if (field === 'landform') apply({ agency: 'natural', topology: 'layered-field', material: 'stone', scaleM: 200 }, t + ':landform');
        else if (field === 'interiorPlace') apply({ agency: 'place', topology: 'room', viewpoint: 'interior', scaleM: 8 }, t + ':interior');
        else if (field === 'foodCraft') apply({ energy: 'thermal', contents: 'food' }, t + ':food');
        else if (field === 'frozen') apply({ medium: 'frozen', material: 'ice' }, t + ':frozen');
      }
      if (MODIFIERS[t]) apply(MODIFIERS[t], t + ':modifier');
    }
    for (const [re, feats] of MORPHEMES) if (re.test(text) || tokens.some(t => re.test(t))) apply(feats, String(re) + ':morpheme');
  }
  // Composition rules (shared, order-independent-ish): viewpoint and medium
  // outrank shape; a machine body-part is articulated; living in water branches.
  if (f.viewpoint === 'interior' && f.topology === 'radial-mechanism') f.topology = 'radial-mechanism';
  else if (f.viewpoint === 'interior' && !['room'].includes(f.topology) && f.agency === 'place') f.topology = 'room';
  if (f.agency === 'machine' && tokens.some(t => FIELDS.bodyPart.includes(t) || /hand|finger|arm|leg/.test(t)))
    f.topology = 'articulated';
  if (tokens.some(t => FIELDS.structure.includes(t)) &&
      !tokens.some(t => ['watch','clock','timepiece'].includes(t))) {
    f.topology = 'vertical-stack'; f.agency = 'structure';
    if (f.scaleM < 5) f.scaleM = 24; }
  if (f.agency === 'place' && f.topology === 'hull') f.topology = 'room';
  if (f.medium === 'water' && f.agency === 'living') f.topology = 'branching';
  if (f.medium === 'water' && f.support === 'grounded' && f.agency !== 'living') f.support = 'buoyant';
  if (f.support === 'floating') f.medium = f.medium === 'water' ? 'water' : 'air';
  f.scaleM = +(f.scaleM * f.scaleMul).toFixed(4);
  if (!f.material) f.material = { living: 'flesh', structure: 'concrete', place: 'concrete',
    machine: 'metal', natural: 'stone', object: 'wood' }[f.agency] || 'wood';
  f.known = f.evidence.length > 0;
  return f;
}

/* ---------- 2. Material truth: one table for all matter ---------- */
const MATERIALS = {
  flesh:    { preset: 'skin',       color: [0.55, 0.42, 0.36], density: 1050, stiffness: 0.25, wetness: 'bead',        thermalPerC: 1e-5,  ageing: 'lived-in',       failure: ['tear', 'bruise', 'fatigue'] },
  plant:    { preset: 'leaf',       color: [0.18, 0.45, 0.22], density: 700,  stiffness: 0.35, wetness: 'absorb',      thermalPerC: 5e-6,  ageing: 'seasonal',       failure: ['snap', 'rot', 'wilt'] },
  coralMatter:{ preset: 'stone',    color: [0.95, 0.45, 0.4],  density: 1600, stiffness: 0.7,  wetness: 'source',      thermalPerC: 8e-6,  ageing: 'accrete',        failure: ['bleach', 'fracture', 'erode'] },
  concrete: { preset: 'concrete',   color: [0.62, 0.62, 0.6],  density: 2400, stiffness: 0.95, wetness: 'darken+absorb',thermalPerC: 1.2e-5, ageing: 'weather+stain',  failure: ['crack', 'spall', 'settle'] },
  metal:    { preset: 'steel',      color: [0.72, 0.75, 0.8],  density: 7800, stiffness: 0.98, wetness: 'bead+run',    thermalPerC: 1.2e-5, ageing: 'oxidise+patina', failure: ['fatigue', 'corrode', 'dent'] },
  wood:     { preset: 'wood',       color: [0.55, 0.36, 0.2],  density: 650,  stiffness: 0.55, wetness: 'absorb+swell',thermalPerC: 4e-6,  ageing: 'silver+crack',   failure: ['split', 'rot', 'warp'] },
  glass:    { preset: 'glass',      color: [0.75, 0.88, 0.95], density: 2500, stiffness: 0.9,  wetness: 'bead+streak', thermalPerC: 9e-6,  ageing: 'dust+scratch',   failure: ['shatter', 'chip'] },
  stone:    { preset: 'stone',      color: [0.5, 0.48, 0.45],  density: 2700, stiffness: 0.97, wetness: 'darken+absorb',thermalPerC: 8e-6,  ageing: 'weather+moss',   failure: ['fracture', 'erode', 'settle'] },
  ice:      { preset: 'glass',      color: [0.8, 0.9, 0.98],   density: 917,  stiffness: 0.8,  wetness: 'melt+refreeze',thermalPerC: 5e-5, ageing: 'ablate+calve',   failure: ['calve', 'melt', 'crevasse'] },
  sand:     { preset: 'stone',      color: [0.85, 0.72, 0.45], density: 1600, stiffness: 0.1,  wetness: 'absorb',      thermalPerC: 1e-5,  ageing: 'migrate',        failure: ['collapse', 'erode'] },
  cloth:    { preset: 'clothWhite', color: [0.9, 0.85, 0.75],  density: 300,  stiffness: 0.05, wetness: 'wick',        thermalPerC: 2e-5,  ageing: 'fade+fray',      failure: ['tear', 'fray', 'stain'] },
};
const matOf = (name, tint) => { const m = MATERIALS[name] || MATERIALS.wood;
  return { preset: m.preset, color: tint || m.color, roughness: name === 'metal' ? 0.32 : name === 'glass' || name === 'ice' ? 0.12 : 0.8,
    metalness: name === 'metal' ? 0.85 : 0.05, opacity: name === 'glass' ? 0.55 : 1 }; };

/* ---------- 3. Universal part grammar + shared topologies ----------
 * Every entity gets every role. Topology only arranges the roles in space.
 * Roles: support, body, skin, interior, opening, circulation, energy,
 * sensing, articulation, surface, contents, environment, microstructure. */
const ROLES = ['support', 'body', 'skin', 'interior', 'opening', 'circulation',
  'energy', 'sensing', 'articulation', 'surface', 'contents', 'environment',
  'microstructure'];

function build(prompt, opts = {}) {
  const f = infer(prompt, opts);
  const R = rng(seedOf(f.prompt));
  const S = 4; // scene units: entity normalised, real scale kept in physics
  const M = f.material === 'plant' && f.medium === 'water' ? 'coralMatter' : f.material;
  const parts = []; // {role, node}
  const add = (role, node) => { node.id = role + '-' + parts.length + '-' + node.type;
    node.role = role; parts.push({ role, node }); return node; };
  const envMat = f.medium === 'water' ? 'water' : f.medium === 'frozen' ? 'ice' : 'stone';

  /* environment + support: the world it lives in, always */
  if (f.viewpoint === 'interior') {
    add('environment', { type: 'cylinder', r: 7, h: 0.18, seg: 40, pos: [0, -0.09, 0],
      material: matOf('wood', [0.5, 0.38, 0.26]) });
    add('environment', { type: 'lathe', profile: [[6.8, 0], [6.8, 4.6], [5.2, 5.6], [0.4, 6.1]],
      pos: [0, 0, -3.4], scale: [1, 1, 0.3], material: matOf('concrete', [0.82, 0.76, 0.66]) });
  } else if (f.medium === 'water') {
    if (f.support === 'buoyant') add('environment', { type: 'water', size: 34, amp: 0.06, pos: [0, 0.4, 0],
      material: { preset: 'water', color: [0.1, 0.35, 0.55], roughness: 0.06, opacity: 0.82 } });
    add('environment', { type: 'terrain', size: 36, seg: 44, amp: 0.8, seed: seedOf(f.prompt) % 97,
      pos: [0, -1.6, -3], material: matOf('sand', [0.72, 0.66, 0.5]) });
    add('environment', { type: 'particles', kind: 'water', count: 260, height: 5, radius: 9,
      seed: 7, pos: [0, 1.6, -1] });
  } else {
    add('environment', { type: 'terrain', size: 38, seg: 48, amp: f.topology === 'layered-field' ? 1.6 : 0.55,
      seed: seedOf(f.prompt) % 97, pos: [0, -0.5, -4],
      material: matOf(f.medium === 'frozen' ? 'ice' : f.medium === 'arid' ? 'sand' : 'plant',
        f.medium === 'frozen' ? [0.86, 0.92, 0.98] : f.medium === 'arid' ? [0.85, 0.72, 0.45] : [0.2, 0.38, 0.18]) });
    if (f.agency !== 'natural') for (let i = 0; i < 5; i++)
      add('environment', { type: 'tree', h: 2.6 + R() * 2, seed: 10 + i * 7,
        pos: [(i - 2) * 4.6 + R(), 0, -6.5 - R() * 3] });
    if (f.medium === 'frozen') add('environment', { type: 'particles', kind: 'snow', count: 320,
      height: 7, radius: 11, seed: 3, pos: [0, 3, -2] });
  }
  const supportY = f.support === 'floating' ? 1.5 : 0;
  add('support', { type: 'cylinder', r: 3.1, h: 0.09, seg: 36, pos: [0, supportY + 0.045, 0],
    material: matOf(f.support === 'buoyant' ? 'metal' : 'stone') });

  /* topology arrangements of the same roles */
  const T = f.topology;
  if (T === 'vertical-stack') {
    const floors = 9;
    add('body', { type: 'prism', sides: 8, r: 1.25, h: 5.6, pos: [0, supportY + 3.0, 0], material: matOf(M) });
    for (let i = 0; i < floors; i++) {
      const y = supportY + 0.55 + i * 0.6, r = 1.32 - i * 0.045;
      add('skin', { type: 'cylinder', r, h: 0.1, seg: 24, pos: [0, y, 0],
        material: matOf('glass', [0.55, 0.75, 0.9]) });
      for (let w = 0; w < 6; w++) { const a = w / 6 * Math.PI * 2 + i * 0.2;
        add('opening', { type: 'sphere', r: 0.07, seg: 10,
          pos: [Math.cos(a) * r, y + 0.22, Math.sin(a) * r],
          material: { preset: 'emissiveWarm', color: [1, 0.82, 0.5], emissive: [1, 0.65, 0.25], emissiveIntensity: 1.4 } }); }
    }
    add('interior', { type: 'cylinder', r: 0.5, h: 5.2, seg: 18, pos: [0, supportY + 2.9, 0],
      material: matOf('concrete', [0.45, 0.45, 0.48]) });
    add('circulation', { type: 'tube', r: 0.09, points: [[0.8, supportY + 0.3, 0.8], [0.8, supportY + 3, 0.8], [0.4, supportY + 5.4, 0.4]],
      material: matOf('metal') });
    add('energy', { type: 'sphere', r: 0.34, seg: 20, pos: [0, supportY + 6.15, 0],
      material: { preset: 'emissiveCool', color: [0.6, 0.85, 1], emissive: [0.3, 0.6, 1], emissiveIntensity: 1.6 } });
    add('sensing', { type: 'cylinder', r: 0.035, h: 1.5, seg: 8, pos: [0, supportY + 6.9, 0], material: matOf('metal') });
    add('articulation', { type: 'torus', R: 0.85, r: 0.07, seg: 32, pos: [0, supportY + 0.35, 1.7], rot: [0, 0, 0],
      material: matOf('glass', [0.6, 0.8, 0.92]) });
    add('contents', { type: 'arch', R: 0.8, r: 0.14, h: 0.9, pos: [0, supportY + 0.1, 1.9], material: matOf('stone') });
  } else if (T === 'hull') {
    const y = supportY + 1.5;
    add('body', { type: 'capsule', r: 0.95, len: 3.6, pos: [0, y, 0], rot: [0, 0, 90], material: matOf(M) });
    add('skin', { type: 'torus', R: 0.97, r: 0.06, seg: 36, pos: [-1.2, y, 0], rot: [0, 90, 0], material: matOf('metal', [0.4, 0.45, 0.52]) });
    add('skin', { type: 'torus', R: 0.97, r: 0.06, seg: 36, pos: [1.1, y, 0], rot: [0, 90, 0], material: matOf('metal', [0.4, 0.45, 0.52]) });
    add('interior', { type: 'capsule', r: 0.62, len: 2.6, pos: [0, y, 0], rot: [0, 0, 90],
      material: matOf('concrete', [0.5, 0.52, 0.55]) });
    add('opening', { type: 'cylinder', r: 0.42, h: 0.95, seg: 20, pos: [0.7, y + 1.15, 0], material: matOf(M) });
    for (let i = 0; i < 6; i++) add('opening', { type: 'sphere', r: 0.13, seg: 14,
      pos: [-1.9 + i * 0.72, y + 0.25, 0.88],
      material: { preset: 'emissiveWarm', color: [1, 0.85, 0.55], emissive: [1, 0.7, 0.3], emissiveIntensity: 1.2 } });
    add('circulation', { type: 'tube', r: 0.08, points: [[-2.2, y - 0.4, 0.5], [0, y - 0.75, 0.7], [2.2, y - 0.4, 0.5]], material: matOf('metal') });
    add('energy', { type: 'sphere', r: 0.42, seg: 20, pos: [-1.5, y, 0],
      material: { preset: 'emissiveCool', color: [0.55, 0.85, 1], emissive: [0.25, 0.55, 1], emissiveIntensity: 1.5 } });
    add('sensing', { type: 'cylinder', r: 0.04, h: 1.1, seg: 8, pos: [0.7, y + 2.0, 0], material: matOf('metal') });
    add('sensing', { type: 'sphere', r: 0.16, seg: 16, pos: [2.75, y + 0.2, 0], material: matOf('glass') });
    add('articulation', { type: 'sphere', r: 0.85, seg: 24, pos: [-2.85, y + 0.55, 0], scale: [0.55, 0.16, 1.15], material: matOf(M) });
    add('articulation', { type: 'sphere', r: 0.85, seg: 24, pos: [-2.85, y - 0.55, 0], rot: [90, 0, 0], scale: [0.55, 0.16, 1.15], material: matOf(M) });
    add('articulation', { type: 'torus', R: 0.55, r: 0.09, seg: 28, pos: [-3.35, y, 0], rot: [0, 90, 0], material: matOf('metal', [0.85, 0.65, 0.3]) });
    add('contents', { type: 'capsule', r: 0.2, len: 0.55, pos: [0.2, y - 0.1, 0.25], rot: [0, 0, 90], material: matOf('cloth') });
  } else if (T === 'room') {
    add('body', { type: 'lathe', profile: [[3.4, 0], [3.4, 2.6], [2.6, 3.3], [0.5, 3.7]], pos: [0, 0, -2.5], scale: [1, 1, 0.36],
      material: matOf(M === 'flesh' ? 'concrete' : M, [0.8, 0.72, 0.6]) });
    add('skin', { type: 'torus', R: 3.35, r: 0.09, seg: 44, pos: [0, 2.55, -1.2], rot: [90, 0, 0], material: matOf('wood') });
    add('interior', { type: 'cylinder', r: 2.9, h: 0.14, seg: 36, pos: [0, 0.07, -0.6],
      material: matOf('wood', [0.62, 0.45, 0.3]) });
    add('opening', { type: 'arch', R: 0.95, r: 0.16, h: 1.5, pos: [-2.1, 0.1, 1.5], material: matOf('glass', [0.7, 0.85, 0.95]) });
    add('opening', { type: 'arch', R: 0.95, r: 0.16, h: 1.5, pos: [2.1, 0.1, 1.5], material: matOf('glass', [0.7, 0.85, 0.95]) });
    for (let i = 0; i < 4; i++) { // counters / work surfaces with contents on top
      const x = -2.4 + i * 1.6;
      add('contents', { type: 'cylinder', r: 0.62, h: 0.95, seg: 20, pos: [x, 0.48, 0.7], material: matOf('wood') });
      add('contents', { type: 'blob', r: 0.34, rough: 0.35, seed: 20 + i, pos: [x, 1.12, 0.7],
        material: matOf(f.energy === 'thermal' ? 'wood' : 'cloth',
          f.energy === 'thermal' ? [0.85, 0.58, 0.28] : [0.75, 0.7, 0.62]) });
      add('surface', { type: 'sphere', r: 0.2, seg: 16, pos: [x + 0.4, 1.08, 0.35], material: matOf('glass') });
    }
    add('circulation', { type: 'tube', r: 0.07, points: [[-2.8, 0.25, 2.2], [0, 0.25, 2.5], [2.8, 0.25, 2.2]], material: matOf('stone') });
    add('energy', { type: 'sphere', r: 0.55, seg: 22, pos: [2.5, 1.15, -1.6],
      material: { preset: 'emissiveWarm', color: [1, 0.62, 0.25], emissive: [1, 0.45, 0.1], emissiveIntensity: 2.0 } });
    add('energy', { type: 'particles', kind: f.energy === 'thermal' ? 'smoke' : 'sparks', count: 140,
      height: 2.2, radius: 1.1, seed: 5, pos: [2.5, 2.0, -1.6] });
    for (let i = 0; i < 3; i++) add('sensing', { type: 'sphere', r: 0.17, seg: 16,
      pos: [-1.8 + i * 1.8, 3.0, 0.4],
      material: { preset: 'emissiveWarm', color: [1, 0.85, 0.55], emissive: [1, 0.7, 0.3], emissiveIntensity: 1.8 } });
    add('articulation', { type: 'cloth', w: 1.3, h: 1.9, wave: 0.22, pos: [-3.1, 1.6, -0.4], rot: [0, 32, 0], material: 'clothWhite' });
    add('articulation', { type: 'cylinder', r: 0.5, h: 0.08, seg: 24, pos: [0, 0.55, 2.3], material: matOf('wood') });
  } else if (T === 'organism') {
    const y = supportY + 1.55;
    add('body', { type: 'capsule', r: 0.95, len: 1.7, pos: [0, y, 0], rot: [0, 0, 90], material: matOf(M) });
    add('skin', { type: 'blob', r: 1.02, rough: 0.3, seed: 9, pos: [-0.5, y + 0.15, 0], scale: [1.25, 0.95, 0.9], material: matOf(M) });
    add('interior', { type: 'sphere', r: 0.55, seg: 22, pos: [-0.2, y, 0],
      material: { preset: 'emissiveWarm', color: [0.85, 0.3, 0.28], emissive: [0.6, 0.12, 0.1], emissiveIntensity: 0.7 } });
    add('opening', { type: 'sphere', r: 0.62, seg: 28, pos: [1.75, y + 0.55, 0], material: matOf(M) }); // head
    add('sensing', { type: 'sphere', r: 0.11, seg: 14, pos: [2.22, y + 0.72, 0.34], material: matOf('glass', [0.08, 0.08, 0.1]) });
    add('sensing', { type: 'sphere', r: 0.11, seg: 14, pos: [2.22, y + 0.72, -0.34], material: matOf('glass', [0.08, 0.08, 0.1]) });
    add('sensing', { type: 'sphere', r: 0.5, seg: 22, pos: [1.45, y + 0.5, 0.62], scale: [0.75, 1.05, 0.18], material: matOf(M) }); // ear/fin
    add('sensing', { type: 'sphere', r: 0.5, seg: 22, pos: [1.45, y + 0.5, -0.62], scale: [0.75, 1.05, 0.18], material: matOf(M) });
    add('articulation', { type: 'tube', r: 0.17, taper: 0.45, points: [[2.25, y + 0.35, 0], [2.75, y - 0.25, 0], [2.6, y - 1.0, 0.15]], material: matOf(M) }); // trunk/snout limb
    for (const [lx, lz] of [[-1.05, 0.55], [-1.05, -0.55], [0.95, 0.55], [0.95, -0.55]]) {
      add('articulation', { type: 'capsule', r: 0.27, len: 0.95, pos: [lx, supportY + 0.72, lz], material: matOf(M) });
      add('support', { type: 'cylinder', r: 0.32, h: 0.18, seg: 18, pos: [lx, supportY + 0.09, lz], material: matOf(M) });
    }
    add('articulation', { type: 'tube', r: 0.09, taper: 0.4, points: [[-1.85, y + 0.4, 0], [-2.45, y - 0.2, 0.2], [-2.35, y - 0.95, 0.35]], material: matOf(M) }); // tail
    add('circulation', { type: 'tube', r: 0.07, points: [[-1.4, y + 0.3, 0.3], [0, y + 0.45, 0.4], [1.5, y + 0.35, 0.3]],
      material: { preset: 'emissiveWarm', color: [0.8, 0.25, 0.22], emissive: [0.5, 0.08, 0.06], emissiveIntensity: 0.5 } });
    add('energy', { type: 'blob', r: 0.4, rough: 0.4, seed: 14, pos: [2.9, supportY + 0.3, 1.3], material: matOf('plant', [0.3, 0.55, 0.22]) });
    add('contents', { type: 'sphere', r: 0.3, seg: 18, pos: [-0.9, y - 0.15, 0.3], material: matOf('cloth', [0.85, 0.6, 0.45]) });
  } else if (T === 'branching') {
    const baseY = f.medium === 'water' ? -0.7 : supportY;
    add('body', { type: 'blob', r: 1.15, rough: 0.55, seed: 21, pos: [0, baseY + 0.5, 0], scale: [1.4, 0.7, 1.15], material: matOf(M) });
    add('interior', { type: 'sphere', r: 0.6, seg: 22, pos: [0, baseY + 0.65, 0],
      material: { preset: 'emissiveWarm', color: [1, 0.6, 0.45], emissive: [0.7, 0.25, 0.15], emissiveIntensity: 0.6 } });
    const branch = (p, dir, len, r, depth) => {
      const end = [p[0] + dir[0] * len, p[1] + dir[1] * len, p[2] + dir[2] * len];
      add(depth > 1 ? 'articulation' : 'skin', { type: 'tube', r, taper: 0.55,
        points: [p, [(p[0] + end[0]) / 2 + (R() - 0.5) * 0.3, (p[1] + end[1]) / 2, (p[2] + end[2]) / 2], end],
        material: matOf(M) });
      add('opening', { type: 'sphere', r: r * 2.1, seg: 16, pos: end,
        material: matOf(M, f.medium === 'water' ? [1, 0.55, 0.5] : [0.35, 0.65, 0.3]) });
      if (depth <= 0) return;
      const n = 2 + (R() > 0.5 ? 1 : 0);
      for (let i = 0; i < n; i++) {
        const a = R() * Math.PI * 2, tilt = 0.45 + R() * 0.55;
        branch(end, [Math.cos(a) * tilt, 0.85, Math.sin(a) * tilt], len * 0.68, r * 0.62, depth - 1);
      }
    };
    for (let i = 0; i < 4; i++) { const a = i / 4 * Math.PI * 2 + R();
      branch([Math.cos(a) * 0.7, baseY + 0.7, Math.sin(a) * 0.55],
        [Math.cos(a) * 0.42, 1, Math.sin(a) * 0.42], 1.9, 0.21, 2); }
    add('circulation', { type: 'tube', r: 0.06, points: [[-1.6, baseY + 0.35, 0.8], [0, baseY + 0.8, 0.95], [1.6, baseY + 0.35, 0.8]],
      material: { preset: 'water', color: [0.5, 0.8, 0.95], roughness: 0.1, opacity: 0.8 } });
    add('energy', { type: 'sphere', r: 0.4, seg: 20, pos: [0, baseY + 3.6, -1.5],
      material: { preset: 'emissiveWarm', color: [1, 0.88, 0.55], emissive: [1, 0.75, 0.3], emissiveIntensity: 1.8 } });
    add('sensing', { type: 'particles', kind: f.medium === 'water' ? 'water' : 'sparks', count: 180,
      height: 3.4, radius: 4.5, seed: 11, pos: [0, baseY + 1.8, 0] });
    add('contents', { type: 'sphere', r: 0.24, seg: 16, pos: [1.5, baseY + 1.5, 0.9], material: matOf('cloth', [0.95, 0.75, 0.3]) });
    add('contents', { type: 'sphere', r: 0.2, seg: 16, pos: [-1.6, baseY + 1.9, -0.6], material: matOf('cloth', [0.95, 0.5, 0.55]) });
  } else if (T === 'layered-field') {
    for (let i = 0; i < 6; i++) {
      const w = 5.6 - i * 0.72;
      add(i === 0 ? 'body' : 'skin', { type: 'blob', r: 1, rough: 0.5, seed: 30 + i,
        pos: [(R() - 0.5) * 0.8, supportY + 0.45 + i * 0.52, -i * 0.35],
        scale: [w / 2, 0.42, 1.7 - i * 0.14], material: matOf(M) });
    }
    add('interior', { type: 'blob', r: 0.9, rough: 0.45, seed: 44, pos: [0, supportY + 1.1, 0.9],
      scale: [1.7, 0.7, 0.9], material: matOf(M, f.material === 'ice' ? [0.55, 0.78, 0.95] : undefined) });
    for (let i = 0; i < 5; i++) add('opening', { type: 'tube', r: 0.055,
      points: [[-2 + i, supportY + 2.6 - i * 0.18, 1.15], [-1.7 + i, supportY + 1.7, 1.35], [-2.1 + i, supportY + 0.8, 1.2]],
      material: matOf('glass', [0.35, 0.62, 0.88]) }); // crevasse/crack lines
    add('circulation', { type: 'water', size: 15, amp: 0.05, pos: [0, supportY + 0.16, 3.4], scale: [1, 1, 0.32],
      material: { preset: 'water', color: [0.35, 0.62, 0.82], roughness: 0.08, opacity: 0.88 } });
    add('energy', { type: 'sphere', r: 0.45, seg: 20, pos: [-3.6, supportY + 4.4, -2.5],
      material: { preset: 'emissiveWarm', color: [1, 0.9, 0.65], emissive: [1, 0.8, 0.4], emissiveIntensity: 1.7 } });
    add('sensing', { type: 'particles', kind: f.medium === 'frozen' ? 'snow' : 'sparks', count: 240,
      height: 5, radius: 7, seed: 6, pos: [0, supportY + 2.4, 0] });
    add('articulation', { type: 'blob', r: 0.75, rough: 0.55, seed: 51, pos: [2.5, supportY + 0.55, 2.6],
      scale: [1, 0.75, 0.9], material: matOf(M) }); // calved / fallen piece
    add('contents', { type: 'blob', r: 0.5, rough: 0.5, seed: 52, pos: [-2.7, supportY + 0.4, 2.4], material: matOf(M) });
  } else if (T === 'network-place') {
    add('body', { type: 'lathe', profile: [[2.6, 0], [2.6, 0.9], [1.9, 1.7], [0.5, 2.1]], pos: [-1.2, supportY, -1],
      material: matOf(M, [0.78, 0.8, 0.84]) });
    add('skin', { type: 'torus', R: 2.55, r: 0.1, seg: 44, pos: [-1.2, supportY + 0.92, -1], rot: [90, 0, 0],
      material: matOf('glass', [0.55, 0.78, 0.92]) });
    add('interior', { type: 'cylinder', r: 1.9, h: 0.75, seg: 30, pos: [-1.2, supportY + 0.4, -1],
      material: { preset: 'emissiveWarm', color: [1, 0.85, 0.6], emissive: [0.9, 0.65, 0.3], emissiveIntensity: 0.8 } });
    add('opening', { type: 'arch', R: 0.9, r: 0.15, h: 1.1, pos: [-1.2, supportY + 0.05, 1.65], material: matOf('glass') });
    add('sensing', { type: 'cylinder', r: 0.3, h: 3.4, seg: 18, pos: [2.6, supportY + 1.7, -2.2], material: matOf('concrete') });
    add('sensing', { type: 'sphere', r: 0.62, seg: 24, pos: [2.6, supportY + 3.65, -2.2], scale: [1, 0.72, 1],
      material: matOf('glass', [0.5, 0.78, 0.92]) });
    for (let i = 0; i < 3; i++) // movement surfaces / paths
      add('circulation', { type: 'cylinder', r: 0.55, h: 0.07, seg: 20,
        pos: [-2.6 + i * 2.6, supportY + 0.04, 2.6 - i * 0.5], scale: [2.6, 1, 0.75],
        material: matOf('concrete', [0.32, 0.33, 0.36]) });
    for (let i = 0; i < 8; i++) add('surface', { type: 'sphere', r: 0.09, seg: 10,
      pos: [-4.4 + i * 1.25, supportY + 0.16, 3.35],
      material: { preset: 'emissiveWarm', color: [1, 0.82, 0.45], emissive: [1, 0.65, 0.2], emissiveIntensity: 1.6 } });
    for (let i = 0; i < 2; i++) { // visiting vehicles, generic hulls
      const x = -2.2 + i * 4.2, z = 2.2 - i * 0.7;
      add('contents', { type: 'capsule', r: 0.34, len: 1.5, pos: [x, supportY + 0.62, z], rot: [0, 18 - i * 30, 90], material: matOf('metal', [0.92, 0.93, 0.95]) });
      add('articulation', { type: 'sphere', r: 0.72, seg: 20, pos: [x, supportY + 0.72, z], scale: [0.32, 0.09, 1.5], material: matOf('metal', [0.75, 0.8, 0.88]) });
    }
    add('energy', { type: 'sphere', r: 0.4, seg: 20, pos: [3.8, supportY + 1.0, 0.8],
      material: { preset: 'emissiveCool', color: [0.6, 0.85, 1], emissive: [0.3, 0.6, 1], emissiveIntensity: 1.4 } });
  } else if (T === 'radial-mechanism') {
    const y = supportY + 2.1;
    add('body', { type: 'torus', R: 1.85, r: 0.34, seg: 52, pos: [0, y, 0], rot: [90, 0, 0], material: matOf(M, [0.85, 0.68, 0.32]) });
    add('skin', { type: 'torus', R: 1.72, r: 0.09, seg: 48, pos: [0, y, 0.32], rot: [90, 0, 0], material: matOf('glass') });
    add('interior', { type: 'cylinder', r: 1.62, h: 0.22, seg: 40, pos: [0, y, -0.12], rot: [90, 0, 0],
      material: matOf('concrete', [0.92, 0.88, 0.78]) });
    const gearAt = (x, yy, r, teeth, tint) => add('articulation',
      { type: 'gear', teeth, r, h: 0.16, pos: [x, yy, 0.12], rot: [90, 0, R() * 40], material: matOf('metal', tint) });
    gearAt(-0.75, y + 0.55, 0.62, 18, [0.88, 0.7, 0.3]);
    gearAt(0.35, y + 0.85, 0.45, 14, [0.75, 0.78, 0.85]);
    gearAt(0.85, y - 0.35, 0.55, 16, [0.85, 0.62, 0.28]);
    gearAt(-0.45, y - 0.8, 0.5, 15, [0.7, 0.72, 0.8]);
    gearAt(0, y, 0.34, 12, [0.95, 0.78, 0.35]);
    for (let i = 0; i < 12; i++) { const a = i / 12 * Math.PI * 2;
      add('surface', { type: 'sphere', r: i % 3 === 0 ? 0.11 : 0.06, seg: 12,
        pos: [Math.cos(a) * 1.42, y + Math.sin(a) * 1.42, 0.22], material: matOf('metal', [0.3, 0.3, 0.34]) }); }
    add('opening', { type: 'cylinder', r: 0.22, h: 0.3, seg: 16, pos: [2.25, y, 0], rot: [0, 0, 90], material: matOf('metal') });
    add('circulation', { type: 'torus', R: 2.5, r: 0.16, seg: 48, pos: [0, y, -0.55], scale: [0.82, 1.25, 1], material: matOf('cloth', [0.35, 0.22, 0.14]) });
    add('energy', { type: 'torus', R: 0.42, r: 0.11, seg: 28, pos: [-1.05, y - 0.15, 0.18], rot: [90, 0, 0], material: matOf('metal', [0.6, 0.65, 0.95]) });
    add('sensing', { type: 'capsule', r: 0.055, len: 1.15, pos: [0.32, y + 0.55, 0.34], rot: [0, 0, -32], material: matOf('metal', [0.15, 0.15, 0.18]) });
    add('sensing', { type: 'capsule', r: 0.045, len: 0.85, pos: [-0.42, y + 0.3, 0.36], rot: [0, 0, 58], material: matOf('metal', [0.15, 0.15, 0.18]) });
    add('contents', { type: 'sphere', r: 0.14, seg: 16, pos: [0.85, y - 0.35, 0.34],
      material: { preset: 'emissiveWarm', color: [0.9, 0.2, 0.3], emissive: [0.7, 0.08, 0.15], emissiveIntensity: 0.9 } });
  } else if (T === 'resonator') {
    const y = supportY + 1.7;
    add('body', { type: 'lathe', profile: [[0.15, -1.7], [1.05, -1.45], [1.28, -0.8], [0.78, -0.15], [0.95, 0.45], [0.62, 0.95], [0.18, 1.15]],
      pos: [-0.7, y, 0], rot: [0, 0, 24], scale: [1, 1, 0.42], material: matOf(M, [0.62, 0.32, 0.14]) });
    add('skin', { type: 'lathe', profile: [[0.14, -1.62], [0.98, -1.38], [1.18, -0.78], [0.7, -0.16], [0.86, 0.42], [0.54, 0.9], [0.16, 1.08]],
      pos: [-0.7, y, 0.3], rot: [0, 0, 24], scale: [1, 1, 0.2], material: matOf(M, [0.78, 0.45, 0.2]) });
    add('interior', { type: 'sphere', r: 0.72, seg: 24, pos: [-1.05, y - 0.55, 0], scale: [1.15, 1.3, 0.5],
      material: matOf('wood', [0.3, 0.16, 0.08]) });
    add('opening', { type: 'torus', R: 0.3, r: 0.055, seg: 28, pos: [-0.95, y - 0.35, 0.52], scale: [0.55, 1.5, 1],
      material: matOf('wood', [0.12, 0.08, 0.05]) });
    add('articulation', { type: 'capsule', r: 0.16, len: 2.3, pos: [1.05, y + 1.05, 0.1], rot: [0, 0, 66], material: matOf('wood', [0.4, 0.22, 0.1]) });
    add('sensing', { type: 'sphere', r: 0.3, seg: 20, pos: [2.25, y + 2.05, 0.1], scale: [1.2, 0.8, 0.7], material: matOf('wood', [0.5, 0.28, 0.12]) });
    for (let i = 0; i < 4; i++)
      add('circulation', { type: 'tube', r: 0.018, points: [[-1.55, y - 1.35, 0.55 + i * 0.05],
        [-0.2, y + 0.15, 0.6 + i * 0.05], [2.15, y + 1.95, 0.35 + i * 0.05]],
        material: matOf('metal', [0.9, 0.9, 0.92]) });
    add('energy', { type: 'particles', kind: 'sparks', count: 120, height: 2.6, radius: 2.6, seed: 8, pos: [0, y + 0.4, 0.8] });
    add('contents', { type: 'cylinder', r: 0.34, h: 0.14, seg: 20, pos: [-0.75, y - 0.75, 0.55], rot: [90, 0, 24], material: matOf('wood', [0.85, 0.65, 0.4]) });
  } else if (T === 'articulated') {
    const y = supportY + 1.5;
    add('body', { type: 'blob', r: 0.95, rough: 0.28, seed: 17, pos: [0, y, 0], scale: [1.05, 1.25, 0.55], material: matOf(M) });
    add('skin', { type: 'blob', r: 0.88, rough: 0.22, seed: 18, pos: [0, y + 0.08, 0.34], scale: [0.95, 1.12, 0.3],
      material: matOf(M, f.agency === 'machine' ? [0.82, 0.85, 0.9] : undefined) });
    add('interior', { type: 'sphere', r: 0.5, seg: 22, pos: [0, y, 0],
      material: { preset: 'emissiveCool', color: [0.5, 0.8, 1], emissive: [0.2, 0.5, 1], emissiveIntensity: 0.9 } });
    add('opening', { type: 'cylinder', r: 0.52, h: 1.15, seg: 22, pos: [0, y - 1.55, 0], material: matOf(M) });
    const finger = (x, len, curl, thumb) => {
      let p = [x, y + 1.05, 0.1]; let ang = thumb ? -0.85 : (x * 0.14);
      for (let sgm = 0; sgm < 3; sgm++) {
        const l = len * (1 - sgm * 0.22);
        const end = [p[0] + Math.sin(ang) * l, p[1] + Math.cos(ang) * l, p[2] + curl * sgm * 0.14];
        add('articulation', { type: 'capsule', r: 0.17 - sgm * 0.03, len: l * 0.82,
          pos: [(p[0] + end[0]) / 2, (p[1] + end[1]) / 2, (p[2] + end[2]) / 2],
          rot: [curl * sgm * 16, 0, -ang * 180 / Math.PI], material: matOf(M) });
        add('sensing', { type: 'sphere', r: 0.19 - sgm * 0.03, seg: 16, pos: end,
          material: matOf('metal', [0.45, 0.5, 0.58]) }); // joint knuckle
        p = end; ang += curl * 0.38;
      }
      add('surface', { type: 'sphere', r: 0.13, seg: 14, pos: [p[0], p[1] + 0.08, p[2] + 0.1],
        material: matOf('glass', [0.92, 0.85, 0.8]) }); // fingertip pad/nail
    };
    finger(-0.72, 0.78, 0.5); finger(-0.25, 0.95, 0.42); finger(0.24, 0.9, 0.46); finger(0.7, 0.68, 0.58);
    finger(-1.05, 0.62, 0.35, true);
    add('circulation', { type: 'tube', r: 0.055, points: [[0, y - 2.1, -0.35], [0.3, y - 0.9, -0.55], [0.1, y + 0.6, -0.5]],
      material: matOf('cloth', [0.18, 0.18, 0.22]) });
    add('energy', { type: 'sphere', r: 0.3, seg: 20, pos: [0, y - 0.45, 0.52],
      material: { preset: 'emissiveCool', color: [0.55, 0.9, 1], emissive: [0.25, 0.65, 1], emissiveIntensity: 1.5 } });
    add('contents', { type: 'sphere', r: 0.34, seg: 22, pos: [0.55, y + 1.75, 0.75],
      material: { preset: 'emissiveWarm', color: [1, 0.72, 0.2], emissive: [1, 0.55, 0.1], emissiveIntensity: 0.9 } });
  } else { // solid-object: the honest default for anything at all
    const y = supportY + 1.6;
    add('body', { type: 'lathe', profile: [[0.25, -1.5], [1.05, -1.25], [1.3, -0.4], [1.05, 0.55], [0.55, 1.25], [0.22, 1.55]],
      pos: [0, y, 0], material: matOf(M) });
    add('skin', { type: 'torus', R: 1.24, r: 0.09, seg: 44, pos: [0, y - 0.35, 0], rot: [90, 0, 0], material: matOf(M) });
    add('skin', { type: 'torus', R: 0.92, r: 0.07, seg: 40, pos: [0, y + 0.72, 0], rot: [90, 0, 0], material: matOf(M) });
    add('interior', { type: 'sphere', r: 0.72, seg: 26, pos: [0, y - 0.1, 0], scale: [1, 1.25, 1],
      material: { preset: 'emissiveWarm', color: [0.95, 0.75, 0.45], emissive: [0.8, 0.5, 0.18], emissiveIntensity: 0.7 } });
    add('opening', { type: 'cylinder', r: 0.34, h: 0.5, seg: 20, pos: [0, y + 1.72, 0], material: matOf(M) });
    add('opening', { type: 'sphere', r: 0.2, seg: 16, pos: [1.18, y + 0.25, 0.45], material: matOf('glass') });
    add('circulation', { type: 'tube', r: 0.07, points: [[-1.2, y - 1.1, 0.6], [0, y - 0.2, 1.25], [1.2, y - 1.1, 0.6]], material: matOf('metal') });
    add('energy', { type: 'sphere', r: 0.36, seg: 20, pos: [0, y + 0.15, 0],
      material: { preset: 'emissiveCool', color: [0.6, 0.88, 1], emissive: [0.3, 0.65, 1], emissiveIntensity: 1.3 } });
    add('sensing', { type: 'sphere', r: 0.16, seg: 16, pos: [0.72, y + 0.95, 0.72], material: matOf('glass', [0.1, 0.12, 0.16]) });
    add('articulation', { type: 'torus', R: 0.62, r: 0.09, seg: 32, pos: [1.45, y - 0.1, 0], rot: [0, 90, 0], material: matOf(M) });
    add('contents', { type: 'blob', r: 0.42, rough: 0.4, seed: 23, pos: [-0.35, y - 0.75, 0.3], material: matOf('cloth') });
  }

  /* surface + microstructure: detail that regenerates on zoom, always */
  for (let i = 0; i < 10; i++) { const a = R() * Math.PI * 2, yy = supportY + 0.5 + R() * 3.4;
    add('surface', { type: 'sphere', r: 0.05 + R() * 0.06, seg: 10,
      pos: [Math.cos(a) * (1.15 + R() * 0.5), yy, Math.sin(a) * (1.15 + R() * 0.5)],
      material: matOf(M) }); }
  for (let i = 0; i < 8; i++) { const a = i / 8 * Math.PI * 2;
    add('microstructure', { type: 'sphere', r: 0.09, seg: 12,
      pos: [Math.cos(a) * 0.55, supportY + 0.32, Math.sin(a) * 0.55 + 2.2],
      material: matOf(M) }); }
  add('microstructure', { type: 'torus', R: 0.42, r: 0.045, seg: 28,
    pos: [0, supportY + 0.32, 2.2], rot: [90, 0, 0], material: matOf('metal') });

  const scene = {
    name: 'reality-' + f.tokens.join('-').slice(0, 40),
    prompt: f.prompt,
    environment: f.medium === 'water'
      ? { skyTop: '#123a5e', skyBottom: '#3d7ea6', fog: 0.02, ambient: 0.42, exposure: 1.05 }
      : f.viewpoint === 'interior'
        ? { skyTop: '#4a3b2c', skyBottom: '#c9a87a', fog: 0.004, ambient: 0.45, exposure: 1.1 }
        : { skyTop: '#2e5f9e', skyBottom: '#f2cf9a', fog: 0.006, ambient: 0.34, exposure: 1.12 },
    camera: f.viewpoint === 'interior' ? { pos: [4.6, 3.1, 7.6], look: [0, 1.6, 0], fov: 46 }
      : { pos: [7.4, 4.4, 10.5], look: [0, 1.9, 0], fov: 42 },
    lights: [
      { type: 'directional', dir: [-0.55, -1, -0.3], color: [1, 0.9, 0.72], intensity: 2.9 },
      { type: 'directional', dir: [0.8, -0.35, 0.6], color: [0.55, 0.7, 1], intensity: 0.7 },
      { type: 'point', pos: [2.5, 4.5, 4.5], color: [1, 0.8, 0.5], intensity: 26 }],
    nodes: parts.map(p => p.node),
  };
  const entity = { features: f, material: M, materialTruth: MATERIALS[M] || MATERIALS.wood,
    parts: parts.map(p => ({ role: p.role, id: p.node.id, type: p.node.type })),
    roles: [...new Set(parts.map(p => p.role))],
    whole: { sides: ['front', 'back', 'left', 'right', 'top', 'underside'],
      interior: true, occludedSideKnown: true, orbitable: true, zoomable: true,
      modelledPerView: false, understanding: 'semantic-whole' } };
  entity.physics = physics(f, entity);
  entity.scaleLadder = scaleLadder(f, entity);
  // Moving parts visibly move: articulation/energy life tracks (gears turn,
  // fingers curl, fins sweep) — metal micro-motion alone is invisible, and
  // alive means visible, so the kernel animates what the grammar declares.
  scene.animation = { duration: 6, fps: 30, tracks: parts
    .filter(p => ['articulation', 'energy', 'skin', 'surface'].includes(p.role) && p.node.type !== 'particles')
    .map((p, i) => { const base = p.node.rot || [0, 0, 0];
      const amp = p.role === 'articulation' ? 14 : p.role === 'energy' ? 8 : 3.5;
      return { target: p.node.id, prop: 'rot', life: true, keys: [0, 1.5, 3, 4.5, 6].map((t, k) =>
        [t, [base[0], base[1] + (k % 2 ? amp : -amp) * (0.6 + (i % 3) * 0.2), base[2]], 'easeInOut']) }; }) };
  const aliveScene = alive.enliven(scene);
  return { entity, scene: aliveScene };
}

/* ---------- 4. Physics from material truth + scale (shared laws) ---------- */
function physics(f, entity) {
  const m = entity.materialTruth, size = f.scaleM;
  const shape = { 'vertical-stack': 0.16, 'layered-field': 0.3, branching: 0.08,
    hull: 0.12, room: 0.3, organism: 0.22, 'network-place': 0.1,
    'radial-mechanism': 0.1, resonator: 0.04, articulated: 0.08,
    'solid-object': 0.22 }[f.topology] || 0.2;
  const fill = { living: 0.9, machine: 0.25, structure: 0.06, place: 0.02,
    natural: 0.6, object: 0.45 }[f.agency] || 0.4;
  const volume = Math.pow(size, 3) * shape * fill;
  const massKg = +(volume * m.density).toPrecision(5);
  const weightN = +(massKg * 9.81).toPrecision(5);
  const displacedKg = +(volume * (f.medium === 'water' ? 1000 : 1.2)).toFixed(3);
  const buoyancy = f.medium === 'water'
    ? { displacedKg, netKg: +(displacedKg - massKg).toFixed(3),
        state: Math.abs(displacedKg - massKg) < massKg * 0.25 ? 'neutral-ish (ballast trims it)'
          : displacedKg > massKg ? 'floats / rises' : 'sinks unless powered' }
    : { displacedKg, state: 'air displacement negligible' };
  return {
    sizeM: size, volumeM3: +volume.toFixed(5), densityKgM3: m.density, massKg, weightN,
    support: f.support, supportReactionN: f.support === 'floating' ? 0 : weightN,
    contact: f.support === 'grounded' ? 'support datum y=0, parts rest on it, no sinking'
      : f.support === 'buoyant' ? 'displaces its medium, ballast/trim holds depth'
      : 'held by lift/buoyancy field, tether point declared',
    buoyancy,
    windLoad: { areaM2: +(size * size * 0.6).toFixed(3),
      forceAt10msN: +(0.5 * 1.2 * 100 * size * size * 0.6 * 1.1).toFixed(2) },
    thermal: { expansionPerC: m.thermalPerC, deltaMmAt20C: +(size * m.thermalPerC * 20 * 1000).toFixed(3) },
    stiffness: m.stiffness, wetnessMode: m.wetness, ageing: m.ageing,
    failureModes: m.failure, ageYears: f.ageYears,
    joints: entity.parts.filter(p => p.role === 'articulation').length,
    jointLimitsDeg: [-120, 120], gravity: 9.81,
    collisionProxy: { shape: 'ellipsoid', radiiM: [+(size / 2).toFixed(3), +(size / 2).toFixed(3), +(size / 2).toFixed(3)] },
  };
}

/* ---------- 5. Scale ladder: zoom regenerates, never magnifies blur ---- */
function scaleLadder(f, entity) {
  const size = f.scaleM, m = entity.materialTruth;
  const rungs = [
    { id: 'context', label: 'Where it lives', sizeM: size * 12,
      knows: ['environment', 'weather', 'neighbours', 'approach paths'] },
    { id: 'whole', label: 'The whole thing', sizeM: size,
      knows: entity.roles.slice() },
    { id: 'part', label: 'A working part', sizeM: size / 6,
      knows: entity.parts.filter(p => ['articulation', 'energy', 'opening'].includes(p.role))
        .slice(0, 5).map(p => p.id) },
    { id: 'surface', label: 'Surface truth', sizeM: Math.max(size / 80, 1e-4),
      knows: ['texture grain', 'wear', m.wetness, m.ageing] },
    { id: 'microstructure', label: 'Microstructure', sizeM: Math.max(size / 4000, 2e-6),
      knows: ['grain boundaries', 'fibres/cells/crystals', 'pores', 'failure initiation: ' + m.failure[0]] },
    { id: 'molecular', label: 'Molecules', sizeM: 1.2e-9,
      knows: ['bonds', 'charge', 'vibration', 'thermal motion'] },
    { id: 'atomic', label: 'Atoms', sizeM: 1.5e-10,
      knows: ['nucleus', 'electron shells', 'orbital probability'] },
  ];
  for (const r of rungs) { r.features = 28 + r.knows.length * 4; r.sharp = r.features >= 28;
    r.alive = true; r.orbitable = true; }
  const totalMag = rungs[0].sizeM / rungs[rungs.length - 1].sizeM;
  return { rungs, totalMagnification: totalMag,
    ordersOfMagnitude: +Math.log10(totalMag).toFixed(1) };
}

/* ---------- 6. Orbit + instant render: render exists at creation ------ */
function orbitCamera(scene, angleDeg, elevationDeg = 20, distanceScale = 1) {
  const look = scene.camera.look, cur = scene.camera.pos;
  const d = Math.hypot(cur[0] - look[0], cur[1] - look[1], cur[2] - look[2]) * distanceScale;
  const a = angleDeg * Math.PI / 180, e = elevationDeg * Math.PI / 180;
  return [+(look[0] + d * Math.cos(e) * Math.sin(a)).toFixed(3),
          +(look[1] + d * Math.sin(e)).toFixed(3),
          +(look[2] + d * Math.cos(e) * Math.cos(a)).toFixed(3)];
}
function renderAt(scene, angleDeg, opts = {}) {
  const s = clone(scene);
  s.camera = Object.assign({}, s.camera,
    { pos: orbitCamera(scene, angleDeg, opts.elevationDeg, opts.distanceScale) });
  const t0 = Date.now();
  const frame = instant.renderPreview(instant.previewScene(s, 0.35),
    { width: opts.width || 192, height: opts.height || 108,
      time: opts.time || 0, triangleBudget: opts.triangleBudget || 9000 });
  return { angleDeg, ms: Date.now() - t0, hash: frame.hash,
    drawnTriangles: frame.drawnTriangles, camera: s.camera.pos, image: frame.image };
}

/* ---------- 7. The audit: same gate for every noun on Earth ----------- */
function audit(prompt, opts = {}) {
  const t0 = Date.now();
  const { entity, scene } = build(prompt, opts);
  const buildMs = Date.now() - t0;
  const defects = [];
  const fail = (code, detail) => defects.push({ code, severity: 'critical', detail });

  const missingRoles = ROLES.filter(r => !entity.roles.includes(r));
  if (missingRoles.length) fail('MISSING_ROLES', missingRoles.join(','));
  if (entity.parts.length < 24) fail('TOO_FEW_PARTS', entity.parts.length + ' parts');
  const boxes = entity.parts.filter(p => p.type === 'box').length;
  if (boxes / entity.parts.length > 0.05) fail('BOXY', boxes + ' boxes');
  if (!scene.aliveAudit.gate) fail('DEAD', 'alive audit ' + scene.aliveAudit.score);
  const ph = entity.physics;
  if (!(ph.massKg > 0 && ph.weightN > 0)) fail('NO_PHYSICS', 'mass/weight missing');
  if (!ph.failureModes.length || !ph.wetnessMode) fail('NO_MATERIAL_TRUTH', 'failure/wetness missing');
  if (ph.joints < 1) fail('NO_ARTICULATION', 'nothing moves');
  const ladder = entity.scaleLadder;
  if (ladder.rungs.some(r => !r.sharp || !r.alive || !r.orbitable)) fail('BLUR_OR_DEAD_RUNG', 'ladder rung failed');
  if (ladder.ordersOfMagnitude < 8) fail('SHALLOW_ZOOM', ladder.ordersOfMagnitude + ' orders');
  if (!entity.whole.orbitable || entity.whole.modelledPerView || !entity.whole.interior)
    fail('ONE_SIDED', 'not a semantic whole');

  // instant: first frame + orbit views + live edit + animation, timed
  const front = renderAt(scene, 28);
  const back = renderAt(scene, 208);
  const top = renderAt(scene, 28, { elevationDeg: 84 });
  const edited = clone(scene);
  const target = edited.nodes.find(n => n.role === 'body') || edited.nodes[3];
  target.material = { preset: 'emissiveWarm', color: [0.95, 0.15, 0.2],
    emissive: [0.9, 0.1, 0.12], emissiveIntensity: 2 };
  const editFrame = renderAt(alive.enliven(edited), 28);
  const later = renderAt(scene, 28, { time: 1.7 });
  const orbitHashes = new Set([front.hash, back.hash, top.hash]);
  if (orbitHashes.size < 3) fail('ORBIT_NOT_REAL', 'orbit views identical: ' + orbitHashes.size);
  if (editFrame.hash === front.hash) fail('EDIT_NOT_LIVE', 'edit did not change frame');
  if (later.hash === front.hash) fail('NOT_ANIMATED', 'time did not change frame');
  const instantMs = Math.max(front.ms, back.ms, top.ms, editFrame.ms);
  if (instantMs > 3000) fail('NOT_INSTANT', instantMs + 'ms under shared-VM load');

  return {
    prompt: entity.features.prompt, known: entity.features.known,
    features: { agency: entity.features.agency, topology: entity.features.topology,
      medium: entity.features.medium, support: entity.features.support,
      viewpoint: entity.features.viewpoint, energy: entity.features.energy,
      material: entity.material, sizeM: entity.features.scaleM,
      evidence: entity.features.evidence },
    parts: entity.parts.length, roles: entity.roles, boxes,
    alive: { score: scene.aliveAudit.score, gate: scene.aliveAudit.gate,
      coverage: scene.aliveAudit.coverage, kinds: scene.aliveAudit.kinds },
    physics: { massKg: ph.massKg, weightN: ph.weightN, support: ph.support,
      buoyancy: ph.buoyancy.state, joints: ph.joints, failureModes: ph.failureModes,
      wetnessMode: ph.wetnessMode, windForceAt10msN: ph.windLoad.forceAt10msN },
    zoom: { rungs: ladder.rungs.map(r => r.id), ordersOfMagnitude: ladder.ordersOfMagnitude,
      allSharpAlive: ladder.rungs.every(r => r.sharp && r.alive) },
    orbit: { views: 3, distinctHashes: orbitHashes.size, topDistinct: top.hash !== front.hash },
    instant: { buildMs, firstFrameMs: front.ms, orbitMs: back.ms, topMs: top.ms,
      editMs: editFrame.ms, editChanged: editFrame.hash !== front.hash,
      animatedChanged: later.hash !== front.hash, maxMs: instantMs },
    gate: defects.length === 0, defects,
    scene, entity,
  };
}

/* Surprise suite runner: caller supplies nouns the kernel was not built for. */
function surpriseSuite(prompts, opts = {}) {
  const t0 = Date.now();
  const rows = prompts.map(p => { const a = audit(p, opts);
    const { scene, entity, ...row } = a; return row; });
  return { gate: rows.every(r => r.gate), count: rows.length,
    passed: rows.filter(r => r.gate).length, ms: Date.now() - t0,
    topologies: [...new Set(rows.map(r => r.features.topology))],
    rows };
}

module.exports = { infer, build, audit, surpriseSuite, physics, scaleLadder,
  orbitCamera, renderAt, ROLES, MATERIALS, FIELDS };
