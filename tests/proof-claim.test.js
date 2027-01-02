'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('fs'),os=require('os'),
 path=require('path'),zlib=require('zlib'),crypto=require('crypto');
const {evaluateProofClaim,pngInfo,beautyPipe,stats,sha}=require('../src/proof-claim');
function crc(b){let c=0xffffffff;for(const x of b){c^=x;for(let i=0;i<8;i++)c=(c>>>1)^((c&1)?0xedb88320:0);}return(c^0xffffffff)>>>0;}
function chunk(t,b){const a=Buffer.from(t),n=Buffer.alloc(4),c=Buffer.alloc(4);n.writeUInt32BE(b.length);
 c.writeUInt32BE(crc(Buffer.concat([a,b])));return Buffer.concat([n,a,b,c]);}
function png(w,h){let hdr=Buffer.alloc(13);hdr.writeUInt32BE(w);hdr.writeUInt32BE(h,4);hdr[8]=8;hdr[9]=2;
 return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',hdr),
 chunk('IDAT',zlib.deflateSync(Buffer.alloc((1+w*3)*h))),chunk('IEND',Buffer.alloc(0))]);}
test('full PNG is decoded, truncated or corrupt data is rejected',()=>{
 const p=png(16,12);assert.deepEqual(pngInfo(p),{width:16,height:12});
 assert.throws(()=>pngInfo(p.subarray(0,p.length-1)));
 const bad=Buffer.from(p);bad[41]^=1;assert.throws(()=>pngInfo(bad),/CRC/);
});
test('preview tier and aggregate director scores cannot pass proof',()=>{
 assert.equal(beautyPipe('render(size=(384,216), spp=1, bounces=1, fast=true)'),false);
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'forge-claim-test-'));
 try{
  const files={'scene.pipe':Buffer.from('render(size=(384,216), spp=1, bounces=1, fast=true)'),
    'render.png':png(16,12),'render.log':Buffer.from('test')};
  for(const [k,v] of Object.entries(files))fs.writeFileSync(path.join(root,k),v);
  fs.writeFileSync(path.join(root,'capture.json'),JSON.stringify({protocol:'forge.beauty-capture/1',
   backend:'director',tier:'instant',directorScore:100,physicsScore:56,files:Object.fromEntries(
     Object.entries(files).map(([k,v])=>[k,sha(v)]))}));
  const r=evaluateProofClaim(root);assert.equal(r.passed,false);assert.equal(r.gates.beauty_tier,false);
  assert.equal(r.gates.full_resolution_decoded,false);assert.equal(r.gates.independent_signature,false);
  assert.equal(r.gates.physics,false);
 }finally{fs.rmSync(root,{recursive:true,force:true});}
});
test('timing quantiles use nearest rank and include worst at 20 runs',()=>{
 const s=stats(Array.from({length:20},(_,i)=>i+1));assert.equal(s.p95,19);assert.equal(s.p99,20);
});
test('linked evidence and self-signed review without pinned trust fail closed',()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'forge-claim-link-'));
 try{
  fs.writeFileSync(path.join(root,'capture.json'),JSON.stringify({protocol:'forge.beauty-capture/1',
    files:{'../escape':'0'.repeat(64)}}));
  const kp=crypto.generateKeyPairSync('ed25519'),raw=Buffer.from('{}');
  fs.writeFileSync(path.join(root,'review.json'),raw);
  fs.writeFileSync(path.join(root,'review.sig'),crypto.sign(null,raw,kp.privateKey));
  assert.equal(evaluateProofClaim(root).gates.independent_signature,false);
  assert.equal(evaluateProofClaim(root).gates.artifact_integrity,false);
 }finally{fs.rmSync(root,{recursive:true,force:true});}
});
