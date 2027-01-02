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
 const expected={id:'id',operation:'edit',cache:'warm',scene_sha:'a'.repeat(64)};
 const r={protocol:'forge.live-render-receipt/1',id:'id',operation:'edit',cache:'warm',
  reference_scene_sha256:expected.scene_sha,output_sha256:'b'.repeat(64),resolution:[1920,1080],
  samples:32,bounces:6,denoise:true,host_elapsed_ms:10,physical_verified:false};
 assert.equal(P.frameReceipt(r,expected),r);
 for(const change of [{samples:1},{resolution:[960,540]},{physical_verified:true},{cache:'cold'}])
  assert.throws(()=>P.frameReceipt({...r,...change},expected));
});
