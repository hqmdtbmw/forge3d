#!/usr/bin/env node
'use strict';
// Opt-in local integration test. This is a programmatic trigger, never a
// physical measurement. Run with the same FORGE_* environment as the station.
const fs=require('fs'),path=require('path'),cp=require('child_process'),crypto=require('crypto');
const {shaFile}=require('../tools/scan-live-protocol');
const port=Number(process.env.FORGE_STATION_PORT||4175),url='http://127.0.0.1:'+port;
const child=cp.spawn(process.execPath,[path.join(__dirname,'../tools/scan-proof-station.js')],
 {env:process.env,stdio:['ignore','pipe','pipe']});
let stderr='';child.stderr.on('data',b=>{stderr+=b;});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function main(){
 let page;for(let i=0;i<120;i++){if(child.exitCode!==null)throw Error('station exited: '+stderr);
  try{page=await (await fetch(url)).text();break;}catch{}await sleep(500);}
 if(!page)throw Error('station did not start');
 const token=/const token='([0-9a-f]+)'/.exec(page)?.[1];if(!token)throw Error('token missing');
 async function post(route,x){return fetch(url+route,{method:'POST',headers:{'content-type':'application/json',
  'x-forge-token':token,origin:url},body:JSON.stringify(x)});}
 let arm;for(let i=0;i<300;i++){arm=await post('/arm',{operation:'edit',cache:'warm'});
  if(arm.ok)break;await sleep(500);}
 if(!arm?.ok)throw Error('warm worker not ready: '+stderr);
 const {id}=await arm.json();const events=await fetch(url+'/events/'+id);
 if(!events.ok)throw Error('events failed');
 const trigger=await post('/trigger',{id});if(!trigger.ok)throw Error('trigger rejected');
 const reader=events.body.getReader(),decoder=new TextDecoder();let buf='',frame=null,done=false;
 while(!done){
  const {value,done:closed}=await reader.read();if(closed)throw Error('event stream closed');
  buf+=decoder.decode(value,{stream:true});const chunks=buf.split('\n\n');buf=chunks.pop();
  for(const c of chunks){if(!c.startsWith('data: '))continue;const e=JSON.parse(c.slice(6));
   if(e.event==='error')throw Error(e.message);if(e.event==='frame')frame=e;
   if(e.event==='available')done=true;
  }
 }
 if(!frame)throw Error('no fresh frame');
 const response=await fetch(url+'/frame/'+id);if(!response.ok)throw Error('frame missing');
 const bytes=Buffer.from(await response.arrayBuffer()),sha=crypto.createHash('sha256').update(bytes).digest('hex');
 if(sha!==frame.output_sha256)throw Error('frame hash mismatch');
 const receipt=JSON.parse(fs.readFileSync(path.join(process.env.FORGE_STATION_ROOT,id,'receipt.json')));
 if(receipt.physical_verified!==false||receipt.operation!=='edit'||receipt.cache!=='warm')throw Error('bad receipt');
 console.log(JSON.stringify({protocol:'forge.station-host-integration/1',id,operation:'warm_edit',
   output_sha256:sha,host_elapsed_ms:receipt.host_elapsed_ms,physical_verified:false,
   scope:'programmatic host integration only; no optical or UI timing'}));
 await reader.cancel();
}
const timer=setTimeout(()=>{console.error('timeout');child.kill('SIGTERM');process.exit(1);},600000);
main().then(()=>{clearTimeout(timer);child.kill('SIGINT');}).catch(e=>{
 clearTimeout(timer);console.error(e.stack);child.kill('SIGINT');process.exitCode=1;});
