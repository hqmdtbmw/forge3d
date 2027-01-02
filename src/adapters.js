/* FORGE upstream adapters — separate-process bridges.
 * Licence architecture (docs/LICENCES.md): Bob and Sculta are MIT, openSculpt
 * is GPL-3.0-or-later. FORGE core is clean-room and copies no upstream code.
 * When an upstream binary is installed, FORGE can hand it work as a separate
 * process (its output is the user's); nothing GPL is linked into the core.
 * v0.1 ships detection + recipe translation drafts; execution is opt-in via
 * --upstream and never runs install scripts. */
'use strict';
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process');

const UPSTREAMS = {
  bob:        { bin: 'bob',        repo: 'Bndrwe/bob',                 licence: 'MIT',
                role: 'path-traced photoreal render, physics, rigs — FORGE delegates final beauty renders' },
  sculta:     { bin: 'sculta',     repo: 'wrong-nebula/sculta',         licence: 'MIT',
                role: 'watertight B-rep booleans, analytic STEP — FORGE delegates CAD-grade parts' },
  opensculpt: { bin: 'opensculpt', repo: 'ig-shadow-walker/openSculpt', licence: 'GPL-3.0-or-later',
                role: 'brush sculpting, retopo, UV/paint — separate process only, never linked' }
};
function findBin(name) {
  const bundled = path.join(__dirname, '..', 'upstream', name, 'dist', name + '-linux-x86_64');
  try { fs.accessSync(bundled, fs.constants.X_OK); return bundled; } catch (e) { /* PATH next */ }
  for (const dir of (process.env.PATH || '').split(path.delimiter)) {
    const p = path.join(dir, name);
    try { fs.accessSync(p, fs.constants.X_OK); return p; } catch (e) { /* keep looking */ }
  }
  return null;
}
function detect() {
  const out = {};
  for (const [k, u] of Object.entries(UPSTREAMS))
    out[k] = Object.assign({}, u, { path: findBin(u.bin), installed: !!findBin(u.bin) });
  return out;
}
/* Translate the FORGE recipe subset into each upstream's declarative style.
 * Draft translators: they emit the pipe-language shape documented upstream;
 * pin exact syntax against the installed binary's `spec` output before use. */
function toBobPipe(scene) {
  const lines = ['# FORGE -> Bob draft translation'];
  for (const n of scene.nodes || []) {
    if (n.type === 'box') lines.push(`box(${(n.size || [1,1,1]).join(', ')}) | move(${(n.pos || [0,0,0]).join(', ')})`);
    else if (n.type === 'sphere') lines.push(`sphere(${n.r || 0.5}) | move(${(n.pos || [0,0,0]).join(', ')})`);
    else if (n.type === 'cylinder') lines.push(`cylinder(${n.r || 0.5}, ${n.h || 1}) | move(${(n.pos || [0,0,0]).join(', ')})`);
    else lines.push(`# ${n.type} (${n.id || ''}): no direct Bob primitive — export GLB from FORGE and import`);
  }
  return lines.join('\n');
}
function toScultaPipe(scene) {
  const lines = ['# FORGE -> Sculta draft translation'];
  for (const n of scene.nodes || []) {
    if (n.type === 'box') lines.push(`box(${(n.size || [1,1,1]).join(', ')}) | translate(${(n.pos || [0,0,0]).join(', ')})`);
    else if (n.type === 'cylinder') lines.push(`cylinder(r=${n.r || 0.5}, h=${n.h || 1}) | translate(${(n.pos || [0,0,0]).join(', ')})`);
    else lines.push(`# ${n.type} (${n.id || ''}): delegate via GLB import`);
  }
  return lines.join('\n');
}
function runUpstream(name, args, input) {
  const u = UPSTREAMS[name]; if (!u) throw new Error('unknown upstream ' + name);
  const bin = findBin(u.bin);
  if (!bin) throw new Error(u.bin + ' not installed — FORGE core works without it; install upstream yourself to enable delegation');
  return execFileSync(bin, args, { input, timeout: 120000 }).toString();
}
module.exports = { UPSTREAMS, detect, toBobPipe, toScultaPipe, runUpstream };
