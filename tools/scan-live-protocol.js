'use strict';
const fs=require('fs'),crypto=require('crypto');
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
    !/^[0-9a-f]{64}$/.test(r.output_sha256||'')||r.resolution?.[0]!==1920||r.resolution?.[1]!==1080||
    !Number.isSafeInteger(r.samples)||r.samples<32||!Number.isSafeInteger(r.bounces)||r.bounces<6||
    !Number.isFinite(r.host_elapsed_ms)||r.host_elapsed_ms<=0||r.denoise!==true||r.physical_verified!==false)
  throw Error('invalid full-quality host receipt');
 return r;
}
module.exports={request,id,shaFile,frameReceipt};
