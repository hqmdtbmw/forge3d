'use strict';const assert=require('assert');const C=require('../src/cloth-fluid.js');
/* soak wicks anisotropically: along weave farther than across */
{const c=C.createCloth({fabric:'nylon'});C.soak(c,22,17,0.9,3);
 for(let t=0;t<180;t++)C.step(c,1/60);
 const along=c.p[c.idx(22,24)].wet,across=c.p[c.idx(29,17)].wet,a=C.audit(c);
 console.log('wick along='+along.toFixed(3)+' across='+across.toFixed(3),a);
 assert.ok(along>across*1.3,'capillary wicking anisotropic along fibres');
 assert.ok(a.wetCells>80,'wetness field spreads');}
/* pull tears above strain threshold, propagates, thread residue spawns */
{const c=C.createCloth({fabric:'nylon'});C.soak(c,22,17,0.8,6);C.stain(c,20,15,0.9,4);
 C.grab(c,22,17,4);
 let firstTear=-1;for(let t=0;t<240;t++){const k=t/240;C.pull(c,0.01*k,-0.05*k,0.085*k);C.step(c,1/60);
  if(firstTear<0&&c.torn>0)firstTear=t;}
 const a=C.audit(c);console.log('tear firstFrame='+firstTear,a);
 assert.ok(c.torn>=8,'tear propagates, torn='+c.torn);
 assert.ok(c.threads.length>=16,'snagged thread residue spawns');
 assert.ok(a.beadCells>0,'skin beading in torn wet zone');
 assert.ok(a.stainCells>10,'viscous stain field persists/stretches');
 assert.ok(a.maxCompressionMm>0.5,'soft tissue compresses mm='+a.maxCompressionMm);
 assert.ok(a.maxRedness>0.1,'pressure redness');}
/* gentle pull does NOT tear (threshold is real) */
{const c=C.createCloth({fabric:'denim'});C.grab(c,22,17,5);
 for(let t=0;t<120;t++){C.pull(c,0,0,0.012*t/120);C.step(c,1/60);}
 console.log('gentle denim torn='+c.torn);assert.strictEqual(c.torn,0);}
/* deterministic */
{const run=()=>{const c=C.createCloth({seed:3});C.grab(c,22,17,4);
  for(let t=0;t<90;t++){C.pull(c,0,-0.02,0.06*t/90);C.step(c,1/60);}return C.audit(c);};
 assert.deepStrictEqual(run(),run());console.log('deterministic PASS');}
console.log('cloth-fluid PASS');
