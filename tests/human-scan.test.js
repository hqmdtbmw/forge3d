'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {evaluateProofClaim}=require('../src/proof-claim');
test('a missing physical capture cannot be certified by a score',()=>{
 const r=evaluateProofClaim(require('os').tmpdir());
 assert.equal(r.passed,false);
 assert.equal(r.gates.physics,false);
 assert.equal(r.gates.optical_timing,false);
});

const fs=require('fs'),path=require('path'),os=require('os'),crypto=require('crypto');
const {sha}=require('../src/proof-claim');
test('human contact gate checks scene binding and active contact, not whole-foot roll',()=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'forge-human-contact-unit-'));
 const kp=crypto.generateKeyPairSync('ed25519');
 const put=(n,v)=>{const b=Buffer.isBuffer(v)?v:Buffer.from(JSON.stringify(v));
   fs.writeFileSync(path.join(dir,n),b);return sha(b);};
 try{
  const scene=put('scene.blend',Buffer.from('synthetic unit fixture'));
  const motion=put('motion.json',{unit_fixture:true});
  const frames=Array.from({length:31},(_,i)=>({time_s:i/30,
   L:{stance:i<16,sole:[0,1,2,3].map(j=>({id:j,p:[j*.01+(j===3?i*.01:0),0,j===3?.1:(i<16?0:.1)]}))},
   R:{stance:i>=16,sole:[0,1,2,3].map(j=>({id:j+10,p:[j*.01,0,i>=16?0:.1]}))}}));
  function evaluate(sceneHash,slide){
   const rows=JSON.parse(JSON.stringify(frames));
   if(slide)rows[4].L.sole[0].p[0]+=.02;
   const contact=put('contact.json',{protocol:'forge.human-contact-samples/1',scene_sha256:sceneHash,
     motion_file:'motion.json',motion_sha256:motion,ground_z:0,frames:rows});
   const cap=put('capture.json',{protocol:'forge.beauty-capture/1',files:{'scene.blend':scene}});
   const review=Buffer.from(JSON.stringify({protocol:'forge.beauty-review/1',challenge:'unit-only',
      capture_sha256:cap,reviewer:'unit fixture',files:{'contact.json':contact,'motion.json':motion},
      physics_file:'contact.json',physics_reviewed:true,no_interpenetration:true}));
   put('review.json',review);put('review.sig',crypto.sign(null,review,kp.privateKey));
   const pub=Buffer.from(kp.publicKey.export({type:'spki',format:'pem'}));put('public.pem',pub);
   return evaluateProofClaim(dir,{trust:{public_key:path.join(dir,'public.pem'),
       public_key_sha256:sha(pub),challenge:'unit-only'}}).gates.physics;
  }
  assert.equal(evaluate(scene,false),true);
  assert.equal(evaluate('0'.repeat(64),false),false);
  assert.equal(evaluate(scene,true),false);
 }finally{fs.rmSync(dir,{recursive:true,force:true});}
});
