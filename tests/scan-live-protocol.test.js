'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const P=require('../tools/scan-live-protocol');
test('only typed operation/cache combinations are accepted',()=>{
 assert.deepEqual(P.request({operation:'edit',cache:'warm'}),{operation:'edit',cache:'warm'});
 for(const x of [{operation:'edit',cache:'warm',cmd:'x'},{operation:'shell',cache:'cold'},null])
  assert.throws(()=>P.request(x));
});
test('run IDs cannot escape the station directory',()=>{
 assert.equal(P.id('12345678-1234-4234-8234-123456789abc'),'12345678-1234-4234-8234-123456789abc');
 for(const x of ['../scene','x',null])assert.throws(()=>P.id(x));
});
test('full-quality host receipts never attest physical proof',()=>{
 const expected={id:'id',operation:'edit',cache:'warm',scene_sha:'a'.repeat(64),body_manifest_sha:'c'.repeat(64),source_obj_sha:'d'.repeat(64),source_motion_sha:'e'.repeat(64)};
 const r={protocol:'forge.live-render-receipt/1',id:'id',operation:'edit',cache:'warm',
  reference_scene_sha256:expected.scene_sha,body_profile:'cc0-inferred',
  body_manifest_sha256:expected.body_manifest_sha,source_obj_sha256:'d'.repeat(64),source_motion_sha256:'e'.repeat(64),output_sha256:'b'.repeat(64),resolution:[1920,1080],
  samples:32,bounces:6,denoise:true,host_elapsed_ms:10,physical_verified:false};
 assert.equal(P.frameReceipt(r,expected),r);
 for(const change of [{samples:1},{resolution:[960,540]},{physical_verified:true},{cache:'cold'},{body_profile:'scan-only'},{body_manifest_sha256:'f'.repeat(64)},{source_obj_sha256:'f'.repeat(64)}])
  assert.throws(()=>P.frameReceipt({...r,...change},expected));
});

test('the actual decoded frame must match its digest and native resolution',()=>{
 const fs=require('fs'),os=require('os'),path=require('path'),zlib=require('zlib'),crypto=require('crypto');
 const crc=b=>{let c=0xffffffff;for(const x of b){c^=x;for(let i=0;i<8;i++)c=(c>>>1)^((c&1)?0xedb88320:0);}return(c^0xffffffff)>>>0;};
 const chunk=(t,b)=>{let n=Buffer.alloc(4),c=Buffer.alloc(4),a=Buffer.from(t);n.writeUInt32BE(b.length);c.writeUInt32BE(crc(Buffer.concat([a,b])));return Buffer.concat([n,a,b,c]);};
 const png=(w,h)=>{let hd=Buffer.alloc(13);hd.writeUInt32BE(w);hd.writeUInt32BE(h,4);hd[8]=8;hd[9]=2;
  return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',hd),chunk('IDAT',zlib.deflateSync(Buffer.alloc((1+w*3)*h))),chunk('IEND',Buffer.alloc(0))]);};
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'forge-frame-check-')),file=path.join(root,'frame.png');
 const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
 try{
  let b=png(1920,1080);fs.writeFileSync(file,b);assert.deepEqual(P.validateFrame(file,sha(b)),{width:1920,height:1080});
  assert.throws(()=>P.validateFrame(file,'0'.repeat(64)),/digest/);
  b=png(48,48);fs.writeFileSync(file,b);assert.throws(()=>P.validateFrame(file,sha(b)),/full-size/);
  b=Buffer.from(b.subarray(0,b.length-1));fs.writeFileSync(file,b);assert.throws(()=>P.validateFrame(file,sha(b)));
 }finally{fs.rmSync(root,{recursive:true,force:true});}
});
