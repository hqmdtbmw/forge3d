'use strict';
const assert=require('assert'); const z=require('../src/zoom.js');
const a=z.audit();
assert.strictEqual(a.gate,true,JSON.stringify(a.defects));
assert.strictEqual(a.rungs.length,7);
assert.ok(a.ordersOfMagnitude>11,'valley->atomic >11 orders: '+a.ordersOfMagnitude);
for(const r of a.rungs){assert.ok(r.sharp,r.id+' sharp');assert.ok(r.alive>=90,r.id+' alive');}
for(let i=1;i<z.LADDER.length;i++)
  assert.strictEqual(z.LADDER[i].parent,z.LADDER[i-1].id,'continuous ladder');
const w=z.whole('flower');
assert.ok(w.orbitable&&w.interior&&!w.modelledPerView&&w.sides.length===6);
const hashes=new Set([0,90,180,270].map(d=>JSON.stringify(z.orbit('flower',d).camera.pos)));
assert.strictEqual(hashes.size,4,'orbit gives 4 distinct whole views');
// instant live reality: render exists at creation, camera/edit/animate live
const live=z.liveProof();
assert.strictEqual(live.gate,true,JSON.stringify(live.history));
assert.ok(live.createToFirstFrameMs<3000,'create=render '+live.createToFirstFrameMs+'ms');
assert.ok(live.orbit90.ms<3000&&live.top.ms<3000&&live.zoomOut.ms<3000,'camera anywhere live');
assert.ok(live.editRed.ms<3000,'edit live');
assert.strictEqual(live.animate.uniqueHashes,11,'animation actually moves');
assert.ok(live.screenshot.bytes>1000,'screenshot anywhere');
console.log('zoom.test.js PASS orders='+a.ordersOfMagnitude+' createMs='+
  live.createToFirstFrameMs+' orbitMs='+live.orbit90.ms+' editMs='+live.editRed.ms);
