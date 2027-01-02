#!/usr/bin/env node
'use strict';
/* Local capture station. Never treats browser RAF or host clocks as optical
 * presentation. Physical recordings and independent signed review are external. */
const http=require('http'),fs=require('fs'),path=require('path'),crypto=require('crypto'),cp=require('child_process');
const root=path.resolve(__dirname,'..');
const assets=process.env.FORGE_HUMAN_ASSETS, blender=process.env.FORGE_BLENDER;
const out=process.env.FORGE_CAPTURE_ROOT, port=Number(process.env.FORGE_CAPTURE_PORT||4174);
if(!assets||!blender||!out||!Number.isInteger(port)||port<1024||port>65535)
 throw Error('Set FORGE_HUMAN_ASSETS, FORGE_BLENDER, FORGE_CAPTURE_ROOT and optionally FORGE_CAPTURE_PORT');
const base=path.resolve(out);fs.mkdirSync(base,{recursive:true});
if(base.startsWith(root+path.sep)||base===root)throw Error('capture output must be outside repository');
const token=crypto.randomBytes(24).toString('hex'),runs=new Map();let active=false;
const allowed=new Set(['render.png','capture.json','claim.json','render.log','render-settings.json','scene.blend']);
function json(res,status,obj){res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(obj));}
function emit(run,event){const raw='data: '+JSON.stringify(event)+'\n\n';for(const c of run.clients)c.write(raw);}
const page=`<!doctype html><meta charset="utf-8"><title>FORGE beauty capture</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#181818;color:#fff;font:16px system-ui}
header{padding:12px;display:flex;align-items:center;gap:12px;border-bottom:1px solid #777}
button{font:inherit;padding:8px 16px}main{display:grid;grid-template-columns:1920px 400px;gap:12px;padding:8px}
#frame{width:1920px;height:1080px;background:#333;display:block;object-fit:contain}
aside{width:400px;height:1080px;overflow:auto;background:#242424;padding:12px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px monospace}
.bad{color:#ffbd61}#clock{font:24px monospace}#elapsed{font:24px monospace}
</style>
<header><strong>iBOGin Labs · FORGE capture</strong>
<button data-action="build">Build</button><button data-action="edit">Edit jacket</button>
<button data-action="camera">Camera cut</button><span id="clock"></span><span id="elapsed">0 ms</span></header>
<main><img id="frame" alt="No render yet"><aside><strong>Run log</strong>
<p id="fit" class="bad"></p><p class="bad">UI submission is not optical evidence. Record the complete physical display and independently review it.</p><pre id="log"></pre></aside></main>
<script>
const token='TOKEN', clock=document.querySelector('#clock'), elapsed=document.querySelector('#elapsed'),
 log=document.querySelector('#log'), img=document.querySelector('#frame'), fit=document.querySelector('#fit');
let start=0,id=null,busy=false;
function line(v){log.textContent+=JSON.stringify(v)+'\\n';}
function viewport(){const r=img.getBoundingClientRect();const ok=r.left>=0&&r.top>=0&&r.right<=innerWidth&&
 r.bottom<=innerHeight&&document.documentElement.scrollWidth<=innerWidth&&document.documentElement.scrollHeight<=innerHeight;
 fit.textContent=ok?'Full native frame fits viewport':'FAIL: viewport clips native frame or log';return ok;}
function tick(){clock.textContent=new Date().toISOString();if(start)elapsed.textContent=(performance.now()-start).toFixed(1)+' ms';
 viewport();requestAnimationFrame(tick);}requestAnimationFrame(tick);
async function event(kind){if(!id)return;const row={kind,ui_ms:performance.now()-start,utc:new Date().toISOString(),
 viewport_complete:viewport(),native_width:img.naturalWidth,native_height:img.naturalHeight};
 line(row);await fetch('/ui-event',{method:'POST',headers:{'Content-Type':'application/json','X-Forge-Token':token},
 body:JSON.stringify({id,...row})});}
for(const b of document.querySelectorAll('button'))b.onclick=async()=>{
 if(busy)return;busy=true;start=performance.now();id=null;img.removeAttribute('src');log.textContent='';
 const r=await fetch('/run',{method:'POST',headers:{'Content-Type':'application/json','X-Forge-Token':token},
 body:JSON.stringify({action:b.dataset.action})});
 const x=await r.json();if(!r.ok){line(x);busy=false;return;}id=x.id;
 line({event:'trigger',id,utc:new Date().toISOString(),action:b.dataset.action});
 const es=new EventSource('/events/'+id);
 es.onmessage=e=>{const msg=JSON.parse(e.data);line(msg);
  if(msg.event==='complete'){es.close();if(!msg.rendered){busy=false;return;}
   img.onload=()=>{requestAnimationFrame(()=>requestAnimationFrame(async()=>{await event('ui_submitted');busy=false;}));};
   img.onerror=()=>{line({event:'image_error'});busy=false;};img.src='/artifact/'+id+'/render.png?fresh='+Date.now();
  }};
 es.onerror=()=>{es.close();line({event:'stream_error'});busy=false;};
};
</script>`.replace('TOKEN',token);
function body(req){return new Promise((resolve,reject)=>{let b='';req.on('data',x=>{b+=x;if(b.length>2048){reject(Error('body too large'));req.destroy();}});
 req.on('end',()=>{try{resolve(JSON.parse(b));}catch(e){reject(e);}});req.on('error',reject);});}
function validId(id){return /^[0-9a-f-]{36}$/.test(id)&&runs.has(id);}
const server=http.createServer(async(req,res)=>{
 try{
  const url=new URL(req.url,'http://127.0.0.1:'+port),p=url.pathname;
  if(req.method==='GET'&&p==='/'){res.writeHead(200,{'Content-Type':'text/html','Cache-Control':'no-store',
   'Content-Security-Policy':"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self'; connect-src 'self'"});res.end(page);return;}
  if(req.method==='POST'){
   if(req.headers['x-forge-token']!==token || req.headers.origin!=='http://127.0.0.1:'+port)
    return json(res,403,{error:'origin/token required'});
   const x=await body(req);
   if(p==='/run'){
    if(active||!['build','edit','camera'].includes(x.action))return json(res,409,{error:'busy or invalid action'});
    active=true;const id=crypto.randomUUID(),dir=path.join(base,id),run={clients:new Set(),events:[],dir};runs.set(id,run);
    const emitLine=line=>{let e;try{e=JSON.parse(line);}catch{e={event:'log',text:line.slice(0,2000)};}
      run.events.push(e);emit(run,e);};
    const child=cp.spawn(process.execPath,[path.join(root,'tools/human-scan-capture.js'),'--assets',assets,
     '--blender',blender,'--out',dir,'--action',x.action],{cwd:root,env:process.env,stdio:['ignore','pipe','pipe']});
    let partial='';child.stdout.on('data',b=>{partial+=b.toString();let lines=partial.split('\n');partial=lines.pop();
      for(const line of lines)if(line)emitLine(line);});
    child.stderr.on('data',b=>emitLine(b.toString().slice(0,2000)));
    child.on('error',e=>emitLine('child error: '+e.message));
    child.on('close',code=>{active=false;const e={event:'complete',exit_code:code,
      rendered:code===0&&fs.existsSync(path.join(dir,'render.png'))};run.events.push(e);emit(run,e);});
    return json(res,202,{id});
   }
   if(p==='/ui-event'){
    if(!validId(x.id)||!['ui_submitted'].includes(x.kind)||!Number.isFinite(x.ui_ms)||x.ui_ms<0)
      return json(res,400,{error:'invalid UI event'});
    const run=runs.get(x.id);fs.appendFileSync(path.join(run.dir,'ui-events.jsonl'),JSON.stringify({
     ...x,server_utc:new Date().toISOString(),scope:'UI timing only, not optical'})+'\n');
    return json(res,200,{recorded:true,physical_verified:false});
   }
   return json(res,404,{error:'not found'});
  }
  let m=/^\/events\/([0-9a-f-]{36})$/.exec(p);
  if(req.method==='GET'&&m&&validId(m[1])){
   const run=runs.get(m[1]);res.writeHead(200,{'Content-Type':'text/event-stream','Cache-Control':'no-store',
    'Connection':'keep-alive'});for(const e of run.events)res.write('data: '+JSON.stringify(e)+'\n\n');
   run.clients.add(res);req.on('close',()=>run.clients.delete(res));return;
  }
  m=/^\/artifact\/([0-9a-f-]{36})\/([A-Za-z0-9.-]+)$/.exec(p);
  if(req.method==='GET'&&m&&validId(m[1])&&allowed.has(m[2])){
   const f=path.join(runs.get(m[1]).dir,m[2]);if(!fs.existsSync(f))return json(res,404,{error:'missing'});
   res.writeHead(200,{'Content-Type':m[2]==='render.png'?'image/png':'application/octet-stream',
    'Cache-Control':'no-store'});fs.createReadStream(f).pipe(res);return;
  }
  json(res,404,{error:'not found'});
 }catch(e){if(!res.headersSent)json(res,400,{error:e.message});else res.end();}
});
server.listen(port,'127.0.0.1',()=>console.log('Capture host: http://127.0.0.1:'+port+' (physical review required)'));
