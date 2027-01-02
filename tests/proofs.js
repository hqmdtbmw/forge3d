'use strict';
/* Render proof stills at native 1920x1080, SSAA x2, and print measured numbers. */
const fs = require('fs'), path = require('path');
const FORGE = require('../src/forge.js');
const root = path.join(__dirname, '..');
const jobs = [ // [scene, time, supersample]
  ['city', 0, 1], ['mechanism', 0, 2], ['character', 0, 2], ['elements', 1.3, 1], ['rain-drain', 2.5, 1]
];
for (const [name, time, ss] of jobs) {
  const file = path.join(root, 'scenes', name + '.json');
  const scene = JSON.parse(fs.readFileSync(file, 'utf8'));
  const t0 = Date.now();
  const img = FORGE.renderScene(scene, { width: 1920, height: 1080, time, supersample: ss });
  const out = path.join(root, 'proofs', name + '.png');
  fs.writeFileSync(out, FORGE.encodePNG(img));
  const chk = FORGE.checkScene(scene, img.evaluated);
  console.log(JSON.stringify({ proof: name, out, recipeBytes: fs.statSync(file).size,
    pngBytes: fs.statSync(out).size, triangles: Math.round(img.evaluated.triangles),
    instances: img.evaluated.instances, meshes: img.evaluated.meshes.length,
    score: chk.score, warnings: chk.warnings.map(w => w.code), renderMs: Date.now() - t0 }));
}
