'use strict';
const fs=require('fs'),crypto=require('crypto');
const {pngInfo}=require('../src/proof-claim');
const OPS=new Set(['build','edit','camera']),MODES=new Set(['cold','warm']);
function request(x){
 if(!x || !OPS.has(x.operation) || !MODES.has(x.cache) || Object.keys(x).some(k=>!['operation','cache'].includes(k)))
   throw Error('invalid operation or cache');
 return {operation:x.operation,cache:x.cache};
}
function id(x){if(typeof x!=='string'||!(/^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/).test(x))throw Error('invalid run id');return x;}
function shaFile(p){const h=crypto.createHash('sha256'),fd=fs.openSync(p,'r'),b=Buffer.alloc(1<<20);
 try{let n;while((n=fs.readSync(fd,b,0,b.length,null))>0)h.update(b.subarray(0,n));}finally{fs.closeSync(fd);}return h.digest('hex');}
function frameReceipt(r,expected){
 if(!r||r.protocol!=='forge.live-render-receipt/1'||r.id!==expected.id||r.operation!==expected.operation||
    r.cache!==expected.cache||r.reference_scene_sha256!==expected.scene_sha||
    r.body_profile!=='cc0-inferred'||r.body_manifest_sha256!==expected.body_manifest_sha||
    r.source_obj_sha256!==expected.source_obj_sha||r.source_motion_sha256!==expected.source_motion_sha||
    !/^[0-9a-f]{64}$/.test(r.output_sha256||'')||r.resolution?.[0]!==1920||r.resolution?.[1]!==1080||
    !Number.isSafeInteger(r.samples)||r.samples<32||!Number.isSafeInteger(r.bounces)||r.bounces<6||
    !Number.isFinite(r.host_elapsed_ms)||r.host_elapsed_ms<=0||r.denoise!==true||r.physical_verified!==false)
  throw Error('invalid full-quality host receipt');
 return r;
}
function validateFrame(file,expectedSha){
 const st=fs.lstatSync(file);
 if(!st.isFile()||st.size>64*1024*1024)throw Error('invalid frame file');
 const bytes=fs.readFileSync(file);
 if(crypto.createHash('sha256').update(bytes).digest('hex')!==expectedSha)throw Error('frame digest mismatch');
 const size=pngInfo(bytes);
 if(size.width!==1920||size.height!==1080)throw Error('not a full-size decoded frame');
 return size;
}
module.exports={request,id,shaFile,frameReceipt,validateFrame};
