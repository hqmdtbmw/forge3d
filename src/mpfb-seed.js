/* FORGE v0.4 — MPFB2 CC0 human seed integration slice.
 *
 * Licence architecture (verified 2027-01-01 against the pinned files):
 * MPFB2 bundled assets (base mesh, rigs, weights) are CC0 1.0 Universal;
 * MPFB2 source code is GPLv3. FORGE therefore fetches ONLY asset files,
 * pinned by commit + sha256, into a cache OUTSIDE the repository, and
 * never vendors asset or code into core. No MPFB2/MakeHuman code is
 * copied or run: the OBJ/JSON parsers, skinning and garment zoning
 * below are clean-room FORGE code operating on CC0 data. Output
 * (renders, exports) carries no claim by the MakeHuman team
 * (LICENSE.md section D).
 *
 * Slice scope, honestly: real CC0 body topology (13,380 verts /
 * 13,378 quads, helper shell stripped), helper joint cubes as exact
 * bind-pose pivots, game-engine weights, linear-blend skinning into a
 * relaxed pose, garment zones segmented by dominant bone, FORGE skin /
 * hair / eye materials on top, emitted as a Bob scene in the cache
 * (the generated .pipe embeds mesh data, so it is never committed).
 * Not yet: macro identity targets, face correctives, cloth shells,
 * strand groom. Those are the next slices, in docs/V04-HUMAN-INSTANT.md.
 */
'use strict';
const fs = require('fs'), path = require('path'), os = require('os');
const crypto = require('crypto'), https = require('https');

const PINNED_COMMIT = '3527e72fdb70c4f2669ba8456e906bcc01eea982';
const RAW = 'https://raw.githubusercontent.com/makehumancommunity/mpfb2/' + PINNED_COMMIT + '/';
const FILES = [
  { name: 'base.obj', repoPath: 'src/mpfb/data/3dobjs/base.obj', bytes: 1749303,
    sha256: '8e761e6624b8f54536409135d1636da63b32486a90d4897f84e121d144f6fb4c', licence: 'CC0-1.0' },
  { name: 'rig.game_engine.json', repoPath: 'src/mpfb/data/rigs/standard/rig.game_engine.json', bytes: 40936,
    sha256: 'b324ddb4b707721c19630bfadb87c3e3b38eed3b6e4590bb3cead43ea918f799', licence: 'CC0-1.0' },
  { name: 'weights.game_engine.json', repoPath: 'src/mpfb/data/rigs/standard/weights.game_engine.json', bytes: 3026778,
    sha256: '9f4a773e74ce5ba08415b4f30070338e9f75bae5971b5075b10cd6b9caa58473', licence: 'CC0-1.0' },
  { name: 'LICENSE.md', repoPath: 'LICENSE.md', bytes: 3188,
    sha256: '5cefb60680cb9efd4550a2e65d719021cfbec9dad3658481d11d48ae863ce04d', licence: 'licence text' },
  { name: 'LICENSE.ASSETS.md', repoPath: 'LICENSE.ASSETS.md', bytes: 6962,
    sha256: 'f6089cba01cb570a24712b41ab8a586ccd3cc5ef53dc266ca50b95c288956d2c', licence: 'CC0-1.0 legal text' },
];
const LICENCE = {
  assets: 'CC0 1.0 Universal (base mesh, rigs, weights) — LICENSE.md section C',
  code: 'GPLv3 — never fetched, vendored or run by FORGE',
  output: 'no claim by the MakeHuman team — LICENSE.md section D',
  avoid: 'MakeHuman standalone (automated-export carve-out), SMPL/AMASS (non-commercial), Mixamo raw files (no redistribution)',
};

function cacheDir() {
  const dir = process.env.FORGE_CACHE
    ? path.join(process.env.FORGE_CACHE, 'mpfb2-' + PINNED_COMMIT)
    : path.join(os.homedir(), '.cache', 'forge3d', 'mpfb2-' + PINNED_COMMIT);
  const repo = path.resolve(__dirname, '..');
  const rel = path.relative(repo, path.resolve(dir));
  if (!rel.startsWith('..') && !path.isAbsolute(rel))
    throw new Error('MPFB2 cache must live outside the repository (never vendored): ' + dir);
  return dir;
}
const sha256 = buf => crypto.createHash('sha256').update(buf).digest('hex');
function download(url) {
  return new Promise((resolve, reject) => {
    https.get(url, res => {
      if (res.statusCode !== 200) { res.resume(); return reject(new Error('fetch ' + url + ' -> HTTP ' + res.statusCode)); }
      const chunks = []; res.on('data', c => chunks.push(c));
      res.on('end', () => resolve(Buffer.concat(chunks)));
    }).on('error', reject);
  });
}
/* Pinned fetch: download only missing/mismatched files, verify sha256
 * before anything parses them. Returns per-file provenance. */
async function fetchSeed(opts) {
  opts = opts || {};
  const dir = opts.dir || cacheDir();
  fs.mkdirSync(dir, { recursive: true });
  const report = [];
  for (const f of FILES) {
    const dest = path.join(dir, f.name);
    let buf = null, source = 'cache';
    if (fs.existsSync(dest)) {
      buf = fs.readFileSync(dest);
      if (sha256(buf) !== f.sha256) buf = null;
    }
    if (!buf) {
      buf = await (opts.download || download)(RAW + f.repoPath);
      source = 'fetched';
      if (sha256(buf) !== f.sha256)
        throw new Error('sha256 mismatch for ' + f.name + ' at pinned commit ' + PINNED_COMMIT);
      fs.writeFileSync(dest, buf);
    }
    report.push({ name: f.name, bytes: buf.length, sha256: sha256(buf),
      licence: f.licence, source, url: RAW + f.repoPath });
  }
  return { commit: PINNED_COMMIT, dir, files: report, licence: LICENCE };
}
function loadSeed(dir) {
  dir = dir || cacheDir();
  const read = name => {
    const buf = fs.readFileSync(path.join(dir, name));
    const spec = FILES.find(f => f.name === name);
    if (sha256(buf) !== spec.sha256) throw new Error('cached ' + name + ' fails pinned sha256; refetch');
    return buf.toString('utf8');
  };
  return { objText: read('base.obj'),
    rig: JSON.parse(read('rig.game_engine.json')),
    weights: JSON.parse(read('weights.game_engine.json')) };
}

/* Clean-room OBJ parse. Groups: 'body' is the render mesh; 'joint-*'
 * helper cubes give exact bind pivots; every other helper group
 * (tights/skirt/hair/eyes/teeth/...) is stripped from the body. */
function parseObj(text) {
  const verts = [], groups = new Map();
  let group = null;
  for (const line of text.split('\n')) {
    if (line.startsWith('v ')) {
      const p = line.split(/\s+/); verts.push([+p[1], +p[2], +p[3]]);
    } else if (line.startsWith('g ')) {
      group = line.slice(2).trim();
      if (!groups.has(group)) groups.set(group, []);
    } else if (line.startsWith('f ') && group) {
      groups.get(group).push(line.slice(2).trim().split(/\s+/)
        .map(tok => parseInt(tok.split('/')[0], 10) - 1));
    }
  }
  const bodyFaces = groups.get('body') || [];
  const used = new Set(); bodyFaces.forEach(f => f.forEach(i => used.add(i)));
  const pivots = {};
  for (const [name, faces] of groups) {
    if (!name.startsWith('joint-')) continue;
    const idx = new Set(); faces.forEach(f => f.forEach(i => idx.add(i)));
    const c = [0, 0, 0];
    idx.forEach(i => { c[0] += verts[i][0]; c[1] += verts[i][1]; c[2] += verts[i][2]; });
    pivots[name.slice(6)] = c.map(v => v / idx.size);
  }
  return { verts, groups, bodyFaces, bodyVertCount: used.size, pivots,
    helperGroups: [...groups.keys()].filter(g => g !== 'body') };
}

/* Weights: bone -> [[vertIndex, weight]...]. Keep body verts only,
 * normalise per vertex, report coverage honestly. */
function parseWeights(weightsJson, bodyVertCount) {
  const perVert = new Map();
  let entries = 0;
  for (const [bone, list] of Object.entries(weightsJson.weights || {})) {
    for (const [idx, w] of list) {
      if (idx >= bodyVertCount || !(w > 0)) continue;
      entries++;
      if (!perVert.has(idx)) perVert.set(idx, []);
      perVert.get(idx).push([bone, w]);
    }
  }
  let maxSumErr = 0;
  for (const list of perVert.values()) {
    const sum = list.reduce((s, [, w]) => s + w, 0);
    maxSumErr = Math.max(maxSumErr, Math.abs(sum - 1));
    for (const e of list) e[1] /= sum;
  }
  return { perVert, bones: Object.keys(weightsJson.weights || {}),
    coveredVerts: perVert.size, entries, maxSumErr,
    licence: weightsJson.license || null };
}

/* --- small mat4 (row-major, column-vector points) --- */
const I4 = () => [1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1];
function mul(a, b) {
  const o = new Array(16).fill(0);
  for (let r = 0; r < 4; r++) for (let c = 0; c < 4; c++)
    for (let k = 0; k < 4; k++) o[r * 4 + c] += a[r * 4 + k] * b[k * 4 + c];
  return o;
}
function rotAxis(axis, deg) {
  const a = deg * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
  if (axis === 'x') return [1,0,0,0, 0,c,-s,0, 0,s,c,0, 0,0,0,1];
  if (axis === 'y') return [c,0,s,0, 0,1,0,0, -s,0,c,0, 0,0,0,1];
  return [c,-s,0,0, s,c,0,0, 0,0,1,0, 0,0,0,1];
}
const trans = p => [1,0,0,p[0], 0,1,0,p[1], 0,0,1,p[2], 0,0,0,1];
function applyMat(m, p) {
  return [m[0]*p[0] + m[1]*p[1] + m[2]*p[2] + m[3],
          m[4]*p[0] + m[5]*p[1] + m[6]*p[2] + m[7],
          m[8]*p[0] + m[9]*p[1] + m[10]*p[2] + m[11]];
}
/* Bone -> helper-joint pivot name in base.obj. */
const BONE_PIVOT = {
  pelvis: 'pelvis', spine_01: 'spine-4', spine_02: 'spine-3', spine_03: 'spine-2',
  neck_01: 'neck', head: 'head',
  clavicle_l: 'l-clavicle', clavicle_r: 'r-clavicle',
  upperarm_l: 'l-shoulder', upperarm_r: 'r-shoulder',
  lowerarm_l: 'l-elbow', lowerarm_r: 'r-elbow',
  hand_l: 'l-hand', hand_r: 'r-hand',
  thigh_l: 'l-upper-leg', thigh_r: 'r-upper-leg',
  calf_l: 'l-knee', calf_r: 'r-knee',
  foot_l: 'l-ankle', foot_r: 'r-ankle',
  ball_l: 'l-foot-1', ball_r: 'r-foot-1',
};
/* Relaxed standing pose from the bind A-pose: arms adduct toward the
 * body, elbows soften forward, stance narrows, head turns a touch.
 * Angles in degrees, obj space (x left, y up, z front). */
const DEFAULT_POSE = {
  upperarm_l: [['z', -22], ['x', 4]], upperarm_r: [['z', 22], ['x', 4]],
  lowerarm_l: [['z', -6], ['x', -18]], lowerarm_r: [['z', 6], ['x', -18]],
  hand_l: [['x', -6]], hand_r: [['x', -6]],
  thigh_l: [['z', -5]], thigh_r: [['z', 5]],
  calf_l: [['z', -2]], calf_r: [['z', 2]],
  neck_01: [['y', 2]], head: [['y', 3], ['x', 2]],
};
function boneMatrices(rig, pivots, pose) {
  pose = pose || DEFAULT_POSE;
  const mats = {}, visiting = new Set();
  function matFor(bone) {
    if (mats[bone]) return mats[bone];
    if (visiting.has(bone)) throw new Error('rig cycle at ' + bone);
    visiting.add(bone);
    const parent = rig[bone] && rig[bone].parent;
    let m = parent && rig[parent] ? matFor(parent) : I4();
    const pivotName = BONE_PIVOT[bone];
    const pivot = pivotName && pivots[pivotName];
    if (pose[bone] && pivot) {
      let local = trans(pivot);
      for (const [axis, deg] of pose[bone]) local = mul(local, rotAxis(axis, deg));
      local = mul(local, trans([-pivot[0], -pivot[1], -pivot[2]]));
      m = mul(m, local);
    }
    visiting.delete(bone);
    mats[bone] = m;
    return m;
  }
  for (const bone of Object.keys(rig)) matFor(bone);
  return mats;
}
/* Linear-blend skinning of the body verts. Unweighted verts stay put
 * and are counted, never silently dropped. */
function poseBody(parsed, weights, rig, pose) {
  const mats = boneMatrices(rig, parsed.pivots, pose);
  const n = parsed.bodyVertCount, out = new Array(n);
  let unweighted = 0, maxMove = 0;
  for (let i = 0; i < n; i++) {
    const v = parsed.verts[i], list = weights.perVert.get(i);
    if (!list || !list.length) { out[i] = v.slice(); unweighted++; continue; }
    const p = [0, 0, 0];
    for (const [bone, w] of list) {
      const q = applyMat(mats[bone] || I4(), v);
      p[0] += q[0] * w; p[1] += q[1] * w; p[2] += q[2] * w;
    }
    out[i] = p;
    maxMove = Math.max(maxMove, Math.hypot(p[0]-v[0], p[1]-v[1], p[2]-v[2]));
  }
  return { verts: out, mats, unweighted, maxMoveDm: maxMove };
}
function dominantBone(weights, idx) {
  const list = weights.perVert.get(idx);
  if (!list || !list.length) return null;
  return list.reduce((a, b) => (b[1] > a[1] ? b : a))[0];
}
function smoothNormals(verts, faces) {
  const n = verts.map(() => [0, 0, 0]);
  for (const f of faces) {
    const a = verts[f[0]], b = verts[f[1]], c = verts[f[2]];
    const u = [b[0]-a[0], b[1]-a[1], b[2]-a[2]], v = [c[0]-a[0], c[1]-a[1], c[2]-a[2]];
    const cr = [u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]];
    for (const i of f) { n[i][0] += cr[0]; n[i][1] += cr[1]; n[i][2] += cr[2]; }
  }
  return n.map(v => { const l = Math.hypot(...v) || 1; return v.map(x => x / l); });
}
/* Garment zoning by dominant bone + bind-space region. This is the
 * separable-reality law applied to the seed: body stays one mesh,
 * clothing is named zones over it, swappable without touching skin. */
function zoneOf(bone, c) { // c = bind centroid, dm
  if (!bone) return 'skin';
  if (/^(foot|ball)_/.test(bone)) return c[1] < -8.08 ? 'sole' : 'shoe';
  if (/^(thigh|calf)_/.test(bone)) return 'jeans';
  if (bone === 'pelvis') return c[1] < 0.55 ? 'jeans' : 'jacket';
  if (/^(spine|clavicle)/.test(bone)) {
    return 'jacket';
  }
  if (/^(upperarm|lowerarm)_/.test(bone)) return 'jacket';
  return 'skin'; // head, neck, hands, fingers
}
const ZONE_OFFSET_DM = { jacket: 0.13, tee: 0.07, jeans: 0.11, shoe: 0.09, sole: 0.05, skin: 0, lips: 0.012, brows: 0.02, hair: 0.13 };
function segmentZones(parsed, weights, posedVerts) {
  const normals = smoothNormals(posedVerts, parsed.bodyFaces);
  const zones = {};
  const addFace = (zone, face) => {
    const z = zones[zone] = zones[zone] || { verts: [], faces: [], remap: new Map() };
    const off = ZONE_OFFSET_DM[zone] || 0;
    z.faces.push(face.map(i => {
      if (!z.remap.has(i)) {
        const v = posedVerts[i], nv = normals[i];
        z.remap.set(i, z.verts.length);
        z.verts.push([v[0] + nv[0] * off, v[1] + nv[1] * off, v[2] + nv[2] * off]);
      }
      return z.remap.get(i);
    }));
  };
  for (const face of parsed.bodyFaces) {
    const c = [0, 0, 0];
    face.forEach(i => { const v = parsed.verts[i]; c[0] += v[0]/4; c[1] += v[1]/4; c[2] += v[2]/4; });
    const bone = dominantBone(weights, face[0]);
    let zone = zoneOf(bone, c);
    if (bone === 'head' && Math.abs(c[0]) < 0.3 && c[1] > 6.68 && c[1] < 6.86 && c[2] > 1.5) zone = 'lips';
    addFace(zone, face);
    // Hair cap: scalp faces duplicated into the hair zone, offset out.
    if (bone === 'head' && c[1] > 7.45 && (c[2] < 0.9 || c[1] > 7.95)) addFace('hair', face);
    if (bone === 'head' && c[1] > 6.9 && c[1] <= 7.45 && c[2] < -0.3) addFace('hair', face);
  }
  for (const z of Object.values(zones)) delete z.remap;
  return zones;
}
/* obj dm (x left, y up, z front, ground y=-8.183) -> Bob metres
 * (x left, y back, z up; subject faces -y). Orientation preserved. */
const toBob = v => [v[0] * 0.1, -v[2] * 0.1, (v[1] + 8.183) * 0.1];
const fmt = v => toBob(v).map(x => +x.toFixed(4)).join(',');
function meshLiteral(zone) {
  const vs = zone.verts.map(v => '(' + fmt(v) + ')').join(',');
  const fs = zone.faces.map(f => '(' + f.join(',') + ')').join(',');
  return 'mesh([' + vs + '],[' + fs + '])';
}
const ZONE_MAT = {
  skin: 'mat("skin", color=(0.36,0.235,0.17), roughness=0.5, rough_var=0.5, wear=0.1, subsurface=0.45, sss_radius=(0.0068,0.003,0.0015), sss_color=(0.5,0.22,0.16), shader="noise", color2=(0.34,0.22,0.158), scale=880, bump=0.08)',
  lips: 'mat("lips", color=(0.34,0.17,0.14), roughness=0.42, clearcoat=0.35, subsurface=0.6)',
  brows: 'mat("hair", color=(0.03,0.026,0.022), roughness=0.7)',
  hair: 'mat("hair", color=(0.02,0.017,0.015), roughness=0.78, sheen=0.05) | fur(length=0.004, density=3.2, thick=0.0005, lift=0.55, clump=0.55, curl=0.65, jitter=0.6, lie=(0,0.25,-1), color=(0.02,0.017,0.015), tip=(0.03,0.026,0.022))',
  jacket: 'mat("fabric", color=(0.16,0.155,0.12), roughness=0.9, sheen=0.55, shader="noise", color2=(0.125,0.12,0.095), scale=300, bump=0.35, wear=0.35, rough_var=0.4)',
  tee: 'mat("fabric", color=(0.56,0.54,0.5), roughness=0.94, sheen=0.4, shader="noise", color2=(0.48,0.46,0.43), scale=340, bump=0.25, wear=0.2)',
  jeans: 'mat("fabric", color=(0.13,0.17,0.27), roughness=0.93, sheen=0.35, shader="noise", color2=(0.1,0.135,0.215), scale=300, bump=0.4, wear=0.4, rough_var=0.4)',
  shoe: 'mat("canvas", color=(0.1,0.1,0.11), roughness=0.85, sheen=0.3, wear=0.35)',
  sole: 'mat("rubber", color=(0.82,0.8,0.76), roughness=0.65, wear=0.4)',
};
/* Build the Bob proof scene. The returned text embeds CC0 mesh data:
 * write it only inside the cache, never into the repository. */
function buildBobScene(seed, opts) {
  opts = opts || {};
  const parsed = parseObj(seed.objText);
  const weights = parseWeights(seed.weights, parsed.bodyVertCount);
  const posed = poseBody(parsed, weights, seed.rig, opts.pose);
  const zones = segmentZones(parsed, weights, posed.verts);
  const parts = [];
  for (const [name, zone] of Object.entries(zones))
    parts.push(name + ' = ' + meshLiteral(zone) + ' | ' + ZONE_MAT[name]);
  // Eyeballs at the posed helper eye pivots, iris offset toward front.
  const eyeParts = [];
  for (const side of ['l', 'r']) {
    const pivot = parsed.pivots[side + '-eye'];
    const centre = applyMat(posed.mats.head, pivot);
    const b = toBob([centre[0], centre[1], centre[2] + 0.02]);
    eyeParts.push('sphere(0.0125, segs=24, rings=16, at=(' + b.map(x => +x.toFixed(4)).join(',') + ')) | mat("eye", color=(0.3,0.28,0.25), roughness=0.5, clearcoat=0.2)');
    const iris = toBob([centre[0], centre[1], centre[2] + 0.14]);
    eyeParts.push('sphere(0.0085, segs=20, rings=12) | scale(1,0.45,1) | move(' + iris.map(x => +x.toFixed(4)).join(',') + ') | mat("iris", color=(0.05,0.03,0.02), roughness=0.45, clearcoat=0.2)');
  }
  const spp = opts.spp || 12, size = opts.size || [1920, 1080];
  const scene = [
    '# FORGE v0.4 human proof: MPFB2 CC0 seed (pinned ' + PINNED_COMMIT.slice(0, 12) + '),',
    '# clean-room parse/skin/zone in src/mpfb-seed.js. Generated file: cache only, never vendored.',
    'smooth(55)',
    ...parts,
    'eyes = join(' + eyeParts.join(',\n  ') + ')',    'floor = box(14, 16, 0.1, z0=-0.1, at=(0, 2.5, 0)) | mat("concrete", color=(0.52,0.5,0.47), roughness=0.55, shader="noise", color2=(0.46,0.44,0.41), scale=26, bump=0.25, clearcoat=0.25)',
    'backwall = box(14, 0.2, 6, z0=0, at=(0, 4.6, 0)) | mat("concrete", color=(0.68,0.66,0.62), roughness=0.85, shader="noise", color2=(0.62,0.6,0.56), scale=18, bump=0.15)',
    'light("area", at=(-2.4, -3.0, 3.0), look=(0, 0, 1.0), size=2.2, power=650, color=(1,0.96,0.9))',
    'light("area", at=(2.6, -2.2, 1.6), look=(0, 0, 1.0), size=2.4, power=220, color=(0.82,0.88,1))',
    'light("area", at=(0.4, 2.8, 3.2), look=(0, 0, 1.2), size=1.8, power=320, color=(1,0.9,0.78))',
    'world(physical=2.6, sun=(-0.55,-0.7,0.55), fog=0.002)',
    'camera((0.82, -2.62, 1.44), (0, 0, 0.86), fov=38, aperture=0.015, focus=2.8)',
    'render(size=(' + size[0] + ', ' + size[1] + '), spp=' + spp + ', bounces=5, ground=false, lens=0.35, bloom=0.18, exposure=0.02)',
    '',
  ].join('\n');
  const zoneStats = {};
  for (const [name, zone] of Object.entries(zones))
    zoneStats[name] = { verts: zone.verts.length, faces: zone.faces.length };
  return { scene, stats: {
    bodyVerts: parsed.bodyVertCount, bodyFaces: parsed.bodyFaces.length,
    helperGroupsStripped: parsed.helperGroups.length,
    rigBones: Object.keys(seed.rig).length,
    weightBones: weights.bones.length, coveredVerts: weights.coveredVerts,
    weightEntries: weights.entries, maxWeightSumErr: +weights.maxSumErr.toFixed(6),
    weightsLicence: weights.licence,
    unweightedVerts: posed.unweighted, maxMoveDm: +posed.maxMoveDm.toFixed(3),
    zones: zoneStats, sceneBytes: Buffer.byteLength(scene),
  } };
}
module.exports = { PINNED_COMMIT, FILES, LICENCE, cacheDir, fetchSeed, loadSeed,
  parseObj, parseWeights, boneMatrices, poseBody, segmentZones, buildBobScene,
  DEFAULT_POSE, BONE_PIVOT, toBob, sha256 };
