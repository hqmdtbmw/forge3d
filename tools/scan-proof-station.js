#!/usr/bin/env node
'use strict';
/* Local-only station. A separate physical camera/trigger and independent
 * review are required; browser callbacks are never optical timestamps. */
const http=require('http'),fs=require('fs'),path=require('path'),crypto=require('crypto'),cp=require('child_process');
const P=require('./scan-live-protocol');
const root=path.resolve(__dirname,'..');
function required(k){if(!process.env[k])throw Error('missing '+k);return path.resolve(process.env[k]);}
const blender=required('FORGE_BLENDER'),assets=required('FORGE_HUMAN_ASSETS'),motion=required('FORGE_MOTION'),
 scene=required('FORGE_REFERENCE_SCENE'),bodyAssets=required('FORGE_BODY_ASSETS'),out=required('FORGE_STATION_ROOT');
const port=Number(process.env.FORGE_STATION_PORT||4175),threads=Number(process.env.FORGE_THREADS||4);
if(!Number.isInteger(port)||port<1024||port>65535||!Number.isInteger(threads)||threads<1||threads>32||
 out===root||out.startsWith(root+path.sep))throw Error('invalid station configuration');
fs.mkdirSync(out,{recursive:true,mode:0o700});
const bodyManifestSha=P.shaFile(path.join(root,'assets/makehuman-core-pins.json'));
const scanPins=JSON.parse(fs.readFileSync(path.join(root,'assets/human-scan-pins.json'))),
 motionPins=JSON.parse(fs.readFileSync(path.join(root,'assets/cmu-walk-pins.json')));
const sourceObjSha=scanPins.files['HSR0042-Body-011_LOD1.obj'],sourceMotionSha=motionPins.sha256;
const sceneSha=P.shaFile(scene),token=crypto.randomBytes(24).toString('hex'),runs=new Map();
const host='http://127.0.0.1:'+port,worker=path.join(root,'tools/scan-proof-worker.py');
const args=mode=>['-b','-t',String(threads),'--disable-autoexec','--python-exit-code','1','--python',worker,'--',
 '--mode',mode,'--scene',scene,'--scene-sha',sceneSha,'--assets',assets,'--motion',motion,'--body-assets',bodyAssets,'--out-root',out];
let warm=null,ready=false,busy=false,armed=null,activeRun=null,count=0;
const json=(res,status,x)=>{res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(x));};
function record(run,e){
 const row={...e,server_utc:new Date().toISOString()};
 fs.appendFileSync(path.join(out,run.id+'.events.jsonl'),JSON.stringify(row)+'\n',{mode:0o600});
 run.events.push(row);for(const c of run.clients)c.write('data: '+JSON.stringify(row)+'\n\n');
}
function consume(child,run,kind){
 let buf='';
 child.stdout.on('data',b=>{buf+=b.toString();let lines=buf.split('\n');buf=lines.pop();
  for(const l of lines){
   const current=run||activeRun;
   if(current)fs.appendFileSync(path.join(out,current.id+'.process.log'),l+'\n',{mode:0o600});
   if(!l.startsWith('FORGE_LIVE '))continue;
   let e;try{e=JSON.parse(l.slice(11));}catch{continue;}
   if(e.event==='ready'){if(kind==='warm')ready=true;continue;}
   if(e.event==='error'&&kind==='warm'){const r=runs.get(e.id);if(r)record(r,e);
    busy=false;ready=false;activeRun=null;continue;}
   if(e.event==='available'){if(kind==='warm'){
     ready=true;busy=false;const r=runs.get(e.id);if(r)record(r,e);activeRun=null;
   }continue;}
   const r=runs.get(e.id);if(!r)continue;
   if(e.event==='frame'){
    try{
     const dir=path.join(out,P.id(e.id)),receipt=P.frameReceipt(JSON.parse(fs.readFileSync(path.join(dir,'receipt.json'))),r);
     if(e.output_sha256!==receipt.output_sha256)throw Error('frame event digest mismatch');
     P.validateFrame(path.join(dir,'render.png'),receipt.output_sha256);
     r.frame=true;record(r,{event:'frame',id:r.id,operation:r.operation,cache:r.cache,
       output_sha256:receipt.output_sha256,host_elapsed_ms:receipt.host_elapsed_ms,
       receipt_sha256:P.shaFile(path.join(dir,'receipt.json')),source_obj_sha256:receipt.source_obj_sha256,
       source_motion_sha256:receipt.source_motion_sha256,body_manifest_sha256:receipt.body_manifest_sha256,physical_verified:false});
    }catch(err){record(r,{event:'error',message:err.message});}
   }else record(r,e);
  }
 });
 child.stderr.on('data',b=>{if(run)record(run,{event:'stderr',text:b.toString().slice(0,500)});
  else if(kind==='warm')process.stderr.write(b);});
 child.on('error',err=>{if(run)record(run,{event:'error',message:err.message});ready=false;busy=false;});
 child.on('close',(code,signal)=>{
  if(kind==='warm'){ready=false;busy=false;if(activeRun)record(activeRun,{event:'error',message:'warm worker exited '+(signal||code)});
   activeRun=null;return;}
  busy=false;activeRun=null;if(run)record(run,{event:'done',id:run.id,exit_code:code,signal:signal||null,frame:!!run.frame});
 });
}
function startWarm(){
 warm=cp.spawn(blender,args('serve'),{cwd:root,stdio:['pipe','pipe','pipe']});consume(warm,null,'warm');
}
startWarm();
function body(req){return new Promise((resolve,reject)=>{let b='';req.on('data',c=>{b+=c;if(b.length>2048){reject(Error('body too large'));req.destroy();}});
 req.on('end',()=>{try{resolve(JSON.parse(b));}catch(e){reject(e);}});req.on('error',reject);});}
const page=`<!doctype html><meta charset="utf-8"><title>FORGE physical capture station</title>
<style>*{box-sizing:border-box}body{margin:0;background:#171717;color:#fff;font:16px system-ui}
header{height:104px;padding:8px 12px;display:flex;align-items:center;gap:12px;border-bottom:1px solid #777}
main{padding:8px;display:grid;grid-template-columns:1920px 500px;gap:12px}
#frame{width:1920px;height:1080px;display:block;background:#303030;object-fit:contain}
aside{width:500px;height:1080px;background:#242424;padding:12px;overflow:hidden}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.35 monospace}button,select{font:inherit;padding:8px}
#clock,#elapsed{font:22px monospace}.warn{color:#ffbd61}</style>
<header><strong>iBOGin Labs / FORGE</strong>
<select id="op"><option>build</option><option>edit</option><option>camera</option></select>
<select id="cache"><option>cold</option><option>warm</option></select>
<button id="arm">Arm next</button><button id="go" disabled>Trigger armed run</button>
<button id="cancel" disabled>Disarm</button>
<span id="clock"></span><span id="elapsed">0 ms</span></header>
<main><img id="frame" alt=""><aside><strong>Run log</strong><p id="wall-start">Start UTC: not triggered</p><p id="wall-end">End UTC: pending</p><p class="warn" id="fit"></p>
<p class="warn">Host/UI timestamps are not physical evidence. Record the complete display with a synchronized camera.</p>
<pre id="log"></pre></aside></main>
<script>
const token='TOKEN',img=document.querySelector('#frame'),log=document.querySelector('#log'),
 clock=document.querySelector('#clock'),elapsed=document.querySelector('#elapsed'),
 arm=document.querySelector('#arm'),go=document.querySelector('#go'),fit=document.querySelector('#fit');
let id=null,start=null,end=null,stream=null,info={};
function line(x){
 if(x.event==='armed'){info.id=x.id;info.mode=(x.operation||document.querySelector('#op').value)+' / '+(x.cache||document.querySelector('#cache').value);}
 if(x.event==='trigger_ui')document.querySelector('#wall-start').textContent='Start UTC: '+x.utc;
 if(x.event==='trigger'){info.command=x.command;info.count=x.run_count;info.scene=x.scene_sha256;
  info.source=x.source_obj_sha256;info.motion=x.source_motion_sha256;info.body=x.body_manifest_sha256;}
 if(x.event==='frame'){info.output=x.output_sha256;info.receipt=x.receipt_sha256;info.host=x.host_elapsed_ms;
  info.gate='HOST FRAME VERIFIED / PHYSICAL FAIL';}
 if(x.event==='ui_submitted'){document.querySelector('#wall-end').textContent='End UTC (UI): '+new Date().toISOString();
  info.ui=x.first_ui_ms+' / '+x.settled_ui_ms+' ms';}
 if(x.event==='error'||x.error){info.gate='FAIL: '+(x.message||x.error||'unknown');}
 if(x.event==='stderr'||(x.event==='done'&&(!x.frame||x.exit_code!==0)))info.gate='FAIL: worker did not deliver a verified frame';
 log.textContent=['Run: '+(info.id||'-'),'Mode: '+(info.mode||'-'),'Count: '+(info.count||'-'),
  'Command: '+(info.command||'-'),'Scene: '+(info.scene||'-'),'Source OBJ: '+(info.source||'-'),
  'Motion: '+(info.motion||'-'),'Body manifest: '+(info.body||'-'),'Output: '+(info.output||'-'),
  'Receipt: '+(info.receipt||'-'),'Host ms: '+(info.host||'-'),'UI first/settled: '+(info.ui||'-'),
  'Gate: '+(info.gate||'PENDING / PHYSICAL FAIL')].join('\\n');
}
function viewport(){let r=img.getBoundingClientRect(),a=document.querySelector('aside').getBoundingClientRect();
 return devicePixelRatio===1&&r.width===1920&&r.height===1080&&r.left>=0&&r.top>=0&&
 a.right<=innerWidth&&r.bottom<=innerHeight&&a.bottom<=innerHeight&&
 a.scrollHeight<=a.clientHeight&&document.documentElement.scrollWidth<=innerWidth;}
function tick(){clock.textContent=new Date().toISOString();if(start!==null)elapsed.textContent=((end??performance.now())-start).toFixed(1)+' ms';
 fit.textContent=viewport()?'Native frame and log fit this viewport':'FAIL: native frame/log clipped or pixel ratio is not 1';
 requestAnimationFrame(tick);}requestAnimationFrame(tick);
async function post(url,data){let r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json','X-Forge-Token':token},
 body:JSON.stringify(data)});let x=await r.json();if(!r.ok)throw Error(x.error);return x;}
arm.onclick=async()=>{try{if(stream)stream.close();img.removeAttribute('src');log.textContent='';start=end=null;info={};
 document.querySelector('#wall-start').textContent='Start UTC: not triggered';
 document.querySelector('#wall-end').textContent='End UTC: pending';
 let x=await post('/arm',{operation:document.querySelector('#op').value,cache:document.querySelector('#cache').value});
 id=x.id;line({event:'armed',id,utc:new Date().toISOString(),instruction:'Wait for physical baseline, then trigger.'});
 go.disabled=false;go.focus();arm.disabled=true;document.querySelector('#cancel').disabled=false;
 }catch(e){line({error:e.message});}};
document.querySelector('#cancel').onclick=async()=>{try{await post('/cancel',{id});
 id=null;go.disabled=true;arm.disabled=false;document.querySelector('#cancel').disabled=true;line({event:'disarmed'});
 }catch(e){line({error:e.message});}};
go.onclick=async()=>{try{if(!id||!viewport())throw Error('full native viewport required');
 const runId=id;start=performance.now();end=null;go.disabled=true;document.querySelector('#cancel').disabled=true;line({event:'trigger_ui',id:runId,utc:new Date().toISOString()});
 let uiDone=false,workerDone=false;
 function finish(){if(uiDone&&workerDone){stream.close();arm.disabled=false;id=null;}}
 stream=new EventSource('/events/'+runId);stream.onmessage=e=>{let v=JSON.parse(e.data);line(v);
  if(v.event==='frame'){
   img.onload=()=>requestAnimationFrame(()=>requestAnimationFrame(()=>{
    const first=performance.now()-start;
    setTimeout(async()=>{try{end=performance.now();const row={id:runId,first_ui_ms:first,
      settled_ui_ms:end-start,viewport_complete:viewport(),native:[img.naturalWidth,img.naturalHeight]};
      line({event:'ui_submitted',...row});await post('/ui',row);
     }catch(err){line({error:err.message});}finally{uiDone=true;finish();}},300);
   }));
   img.onerror=()=>{line({error:'frame load failed'});uiDone=true;finish();};
   img.src='/frame/'+runId+'?nonce='+Date.now();
  }
  if(v.event==='available'||v.event==='done'){workerDone=true;if(!v.frame&&v.event==='done')uiDone=true;finish();}
  if(v.event==='error'){workerDone=uiDone=true;finish();}
 };
 await post('/trigger',{id:runId});
 }catch(e){line({error:e.message});go.disabled=false;}};
</script>`.replace('TOKEN',token);
function validRun(id){return runs.get(P.id(id));}
function payload(req){return new Promise((resolve,reject)=>{let b='';req.on('data',x=>{b+=x;if(b.length>2048){reject(Error('body too large'));req.destroy();}});
 req.on('end',()=>{try{resolve(JSON.parse(b));}catch(e){reject(e);}});req.on('error',reject);});}
const server=http.createServer(async(req,res)=>{
 try{
 const u=new URL(req.url,host),p=u.pathname;
 if(req.method==='GET'&&p==='/'){res.writeHead(200,{'Content-Type':'text/html','Cache-Control':'no-store',
  'Content-Security-Policy':"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self'; connect-src 'self'"});res.end(page);return;}
 if(req.method==='POST'){
  if(req.headers.origin!==host||req.headers['x-forge-token']!==token)return json(res,403,{error:'origin/token required'});
  const x=await payload(req);
  if(p==='/arm'){
   const op=P.request(x);
   if(busy||armed||(op.cache==='warm'&&!ready))return json(res,409,{error:'station busy or warming'});
   const id=crypto.randomUUID(),r={id,...op,scene_sha:sceneSha,body_manifest_sha:bodyManifestSha,source_obj_sha:sourceObjSha,source_motion_sha:sourceMotionSha,clients:new Set(),events:[],frame:false};
   runs.set(id,r);armed=r;record(r,{event:'armed',id,...op,scene_sha256:sceneSha,physical_verified:false});
   return json(res,201,{id});
  }
  if(p==='/cancel'){
   const r=validRun(x.id);if(!r||armed!==r)return json(res,409,{error:'not armed'});
   armed=null;record(r,{event:'cancelled',id:r.id});return json(res,200,{cancelled:true});
  }
  if(p==='/trigger'){
   const r=validRun(x.id);if(!r||armed!==r||busy)return json(res,409,{error:'not armed'});
   armed=null;busy=true;activeRun=r;count++;record(r,{event:'trigger',id:r.id,operation:r.operation,cache:r.cache,run_count:count,
     command:'scan-proof-worker.py',scene_sha256:sceneSha,source_obj_sha256:sourceObjSha,source_motion_sha256:sourceMotionSha,body_manifest_sha256:bodyManifestSha,physical_verified:false});
   if(r.cache==='warm'){
    if(!ready)return json(res,409,{error:'warm worker unavailable'});
    ready=false;warm.stdin.write(JSON.stringify({id:r.id,operation:r.operation})+'\n');
   }else{
    const child=cp.spawn(blender,[...args('once'),'--id',r.id,'--op',r.operation],{cwd:root,stdio:['ignore','pipe','pipe']});
    consume(child,r,'cold');
   }
   return json(res,202,{id:r.id});
  }
  if(p==='/ui'){
   const r=validRun(x.id);
   if(!r||!r.frame||![x.first_ui_ms,x.settled_ui_ms].every(Number.isFinite)||x.first_ui_ms<0||
      x.settled_ui_ms<x.first_ui_ms||typeof x.viewport_complete!=='boolean')
     return json(res,400,{error:'invalid UI event'});
   record(r,{event:'ui_submitted',id:r.id,first_ui_ms:x.first_ui_ms,settled_ui_ms:x.settled_ui_ms,viewport_complete:x.viewport_complete,
     native:x.native,physical_verified:false});return json(res,200,{recorded:true,physical_verified:false});
  }
  return json(res,404,{error:'not found'});
 }
 let m=/^\/events\/([0-9a-f-]{36})$/.exec(p);
 if(req.method==='GET'&&m){const r=validRun(m[1]);if(!r)return json(res,404,{error:'unknown run'});
  res.writeHead(200,{'Content-Type':'text/event-stream','Cache-Control':'no-store','Connection':'keep-alive'});
  for(const e of r.events)res.write('data: '+JSON.stringify(e)+'\n\n');
  r.clients.add(res);req.on('close',()=>r.clients.delete(res));return;}
 m=/^\/frame\/([0-9a-f-]{36})$/.exec(p);
 if(req.method==='GET'&&m){const r=validRun(m[1]);if(!r||!r.frame)return json(res,404,{error:'no fresh frame'});
  const f=path.join(out,r.id,'render.png');res.writeHead(200,{'Content-Type':'image/png','Cache-Control':'no-store'});
  fs.createReadStream(f).pipe(res);return;}
 return json(res,404,{error:'not found'});
 }catch(e){if(!res.headersSent)json(res,400,{error:e.message});else res.end();}
});
server.listen(port,'127.0.0.1',()=>console.log('Open '+host+' in a native-pixel full-screen browser; physical evidence remains FAIL.'));
process.on('SIGINT',()=>{if(warm)warm.kill();server.close();process.exit(0);});
