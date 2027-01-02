'use strict';
/* Fail-closed acceptance for beauty-tier captures. A renderer's self-score,
 * preview timings or a PNG header alone are never physical proof. */
const fs = require('fs'), path = require('path'), crypto = require('crypto'), zlib = require('zlib');
const SHA = /^[0-9a-f]{64}$/;
const COHORTS = ['cold_build','warm_build','cold_edit','warm_edit','cold_camera','warm_camera'];
const AXES = ['identity','anatomy','skin','eyes_hair','garments','motion','lighting','composition'];
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
function file(root, name) {
  if (typeof name !== 'string' || !name || path.isAbsolute(name) ||
      name.split(/[\\/]/).some(p => !p || p === '.' || p === '..')) throw Error('invalid evidence path');
  let p = fs.realpathSync(root);
  for (const part of name.split(/[\\/]/)) {
    p = path.join(p, part);
    if (fs.lstatSync(p).isSymbolicLink()) throw Error('linked evidence path');
  }
  if (!fs.statSync(p).isFile()) throw Error('not a regular evidence file');
  return p;
}
const read = (root, name) => fs.readFileSync(file(root, name));
function fileSha(root,name) {
  const p=file(root,name);if(fs.statSync(p).size>512*1024*1024)throw Error('evidence exceeds size budget');
  const fd=fs.openSync(p,'r'),h=crypto.createHash('sha256'),buf=Buffer.alloc(1024*1024);
  try { let n;while((n=fs.readSync(fd,buf,0,buf.length,null))>0)h.update(buf.subarray(0,n)); }
  finally {fs.closeSync(fd);}return h.digest('hex');
}
function crc32(b) {
  let c = 0xffffffff;
  for (const x of b) { c ^= x; for (let i=0;i<8;i++) c = (c >>> 1) ^ ((c & 1) ? 0xedb88320 : 0); }
  return (c ^ 0xffffffff) >>> 0;
}
function pngInfo(raw) {
  if (raw.length > 64*1024*1024 || raw.length < 45 ||
      !raw.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10]))) throw Error('invalid PNG');
  let at=8, info, chunks=[], end=false;
  while (at+12 <= raw.length) {
    const n=raw.readUInt32BE(at), stop=at+12+n;
    if (stop>raw.length) throw Error('truncated PNG');
    const type=raw.toString('ascii',at+4,at+8), data=raw.subarray(at+8,at+8+n);
    if (crc32(raw.subarray(at+4,at+8+n))!==raw.readUInt32BE(at+8+n)) throw Error('PNG CRC mismatch');
    if (type==='IHDR') {
      if (info || at!==8 || n!==13) throw Error('invalid IHDR');
      const w=data.readUInt32BE(0), h=data.readUInt32BE(4), depth=data[8], color=data[9];
      const channels={0:1,2:3,4:2,6:4}[color];
      if (!w || !h || w*h>16e6 || depth!==8 || !channels || data[10] || data[11] || data[12])
        throw Error('unsupported PNG encoding');
      info={width:w,height:h,channels};
    } else if (type==='IDAT') chunks.push(data);
    else if (type==='IEND') { if(n || stop!==raw.length) throw Error('invalid PNG end'); end=true; break; }
    at=stop;
  }
  if (!info || !end || !chunks.length) throw Error('incomplete PNG');
  const stride=1+info.width*info.channels, size=stride*info.height;
  const pixels=zlib.inflateSync(Buffer.concat(chunks),{maxOutputLength:size});
  if (pixels.length!==size) throw Error('PNG scanline length mismatch');
  for(let y=0;y<info.height;y++) if(pixels[y*stride]>4) throw Error('invalid PNG filter');
  return {width:info.width,height:info.height};
}
function stats(xs) {
  if (!xs.length || xs.some(x=>!Number.isFinite(x)||x<0)) throw Error('invalid timings');
  const a=xs.slice().sort((x,y)=>x-y), q=p=>a[Math.ceil(p*a.length)-1], n=a.length;
  return {min:a[0],median:n%2?a[(n-1)/2]:(a[n/2-1]+a[n/2])/2,p95:q(.95),p99:q(.99),max:a[n-1]};
}
function beautyPipe(text) {
  const lines=text.split(/\r?\n/).filter(x=>/^render\(/.test(x));
  if (lines.length!==1) return false;
  const s=lines[0], size=/size=\(\s*1920\s*,\s*1080\s*\)/.test(s);
  const spp=/\bspp=(\d+)/.exec(s), bounce=/\bbounces=(\d+)/.exec(s);
  return size && spp && +spp[1]>=12 && bounce && +bounce[1]>=5 &&
    /\bdenoise=true\b/.test(s) && !/\bfast=true\b/.test(s);
}
function validBodyCollision(a,sceneSha) {
  // Visibility masks are never evidence of physical clearance. A continuous
  // collision evaluator and independent signed review must both pass.
  return !!a && a.protocol==='forge.inferred-body-audit/2' &&
    a.scene_sha256===sceneSha && a.unmasked_for_collision===true &&
    a.sampled_no_intersections===true && a.continuous_collision==='PASS';
}
function validGaitProxy(a,sceneSha) {
  if(!a || a.protocol!=='forge.gait-anatomy-proxy/1' || a.scene_sha256!==sceneSha ||
     a.implementation_sha256?.audit!==sha(fs.readFileSync(path.join(__dirname,'../tools/audit-human-anatomy.py'))) ||
     a.implementation_sha256?.geometry!==sha(fs.readFileSync(path.join(__dirname,'../forge/gait_anatomy.py'))) ||
     a.sample_hz!==120 || !Array.isArray(a.rows) || a.rows.length<121 ||
     a.frames!==a.rows.length || a.proxy_pass!==true) return false;
  return a.rows.every((r,i)=>Number.isFinite(r.time_s) && Math.abs(r.time_s-i/120)<1e-6 &&
    Number.isFinite(r.minimum_capsule_clearance_m) && r.minimum_capsule_clearance_m>=-.005 &&
    ['L','R'].every(s=>Number.isFinite(r.knee_flexion_deg?.[s]) &&
      r.knee_flexion_deg[s]>=0 && r.knee_flexion_deg[s]<=150));
}
function evaluateProofClaim(root, options={}) {
  const gates={}, details={};
  const check=(name,fn)=>{try { const result=fn(); gates[name]=!!result; } catch(e) {
    gates[name]=false; details[name]=String(e.message||e); }};
  let manifest, reportHash, review;
  check('manifest',()=>{const raw=read(root,'capture.json'); reportHash=sha(raw);
    manifest=JSON.parse(raw); return manifest.protocol==='forge.beauty-capture/1';});
  if(!manifest) manifest={};
  const hashes=manifest.files||{};
  check('artifact_integrity',()=>{for(const [name,h] of Object.entries(hashes))
    if(!SHA.test(h)||fileSha(root,name)!==h) return false;
    const source=manifest.source_profile==='real-scan'
      ? ['render-human-scan.py','human-scan-pins.json','human_scan.py','human_rig.py','ATTRIBUTION.txt']
      : ['render-human-beauty.py','human-beauty-pins.json'];
    const required=['scene.blend','render.png','render.log','render-settings.json',...source];
    return required.every(n=>SHA.test(hashes[n]||''));});
  check('beauty_tier',()=>{
    if(manifest.tier!=='final'||!Array.isArray(manifest.argv)||
      manifest.argv.some(x=>['--fast','--preview'].includes(x)))return false;
    if(manifest.backend==='blender') {
      const s=JSON.parse(read(root,'render-settings.json'));
      const p=JSON.parse(read(root,manifest.source_profile==='real-scan'?'human-scan-pins.json':'human-beauty-pins.json'));
      return s.protocol==='forge.blender-beauty-settings/1' && s.engine==='CYCLES' &&
        s.width===1920 && s.height===1080 && s.percentage===100 && s.samples>=32 &&
        s.bounces>=6 && s.denoise===true && s.source_commit===p.commit &&
        !!hashes['scene.blend'] && s.packed_images>0;
    }
    return false; // Preview, director scores and unreviewed Bob pipes cannot certify this profile.
  });
  check('full_resolution_decoded',()=>{const p=pngInfo(read(root,'render.png'));
    details.resolution=[p.width,p.height];return p.width===1920 && p.height===1080;});
  check('fresh_process',()=>manifest.exit_code===0 &&
    manifest.backend==='blender' &&
    (manifest.execution==='fresh-blender-process' ||
      (manifest.execution==='fresh-blender-pipeline' && !!hashes['processes.json'] &&
       (()=>{const p=JSON.parse(read(root,'processes.json'));
          const required=['forge/__init__.py','forge/human_scan.py','forge/human_rig.py',
            'forge/scan_binding.py','forge/scan_segmentation.py','forge/render_admission.py',
            'assets/human-scan-pins.json','assets/cmu-walk-pins.json','tools/render-human-scan.py',
            'tools/retarget-human-walk.py','tools/render-human-frames.py','tools/scan-walk-capture.py',
            'src/proof-claim.js','tools/evaluate-proof-claim.js'];
          const withBody=manifest.body_profile==='cc0-inferred';
          if(withBody) {
            if(!['body-core-report.json','motion-report.json','_work/base/scene.blend','_work/scene-core.blend']
                .every(n=>SHA.test(hashes[n]||'')) ||
              !['forge/parametric_body.py','forge/wardrobe_coverage.py','forge/blender_wardrobe.py','assets/makehuman-core-pins.json','tools/import-human-body.py']
                .every(n=>SHA.test(p.source_files?.[n]||'') && fileSha(root,'_work/source/'+n)===p.source_files[n]))return false;
            const body=JSON.parse(read(root,'body-core-report.json'));
            const motion=JSON.parse(read(root,'motion-report.json'));
            const pins=JSON.parse(read(root,'_work/source/assets/makehuman-core-pins.json'));
            if(body.protocol!=='forge.inferred-body/1' || body.wardrobe?.protocol!=='forge.wardrobe-visibility/1' || body.source_commit!==pins.commit ||
               body.source_scene_sha256!==hashes['_work/base/scene.blend'] ||
               body.output_sha256!==hashes['_work/scene-core.blend'] ||
               motion.source_scene_sha256!==body.output_sha256 ||
               motion.output_sha256!==hashes['scene.blend'])return false;
          }
          return p.protocol==='forge.scan-walk-processes/1' && Array.isArray(p.steps) &&
            p.steps.map(s=>s.stage).join(',')===(withBody?'compile,underbody,retarget,render,encode':'compile,retarget,render,encode') &&
            p.steps.every(s=>s.exit_code===0 && !!hashes[s.log] && hashes[s.log]===s.log_sha256) &&
            required.every(n=>SHA.test(p.source_files?.[n]||'') &&
              fileSha(root,'_work/source/'+n)===p.source_files[n]);
       })())) &&
    Number.isFinite(manifest.wall_ms) && manifest.wall_ms>0 &&
    Number.isFinite(Date.parse(manifest.started)) && Date.parse(manifest.ended)>=Date.parse(manifest.started));
  check('independent_signature',()=>{
    const t=options.trust;
    if(!t || !SHA.test(t.public_key_sha256||'') || !t.challenge) return false;
    const pub=fs.readFileSync(t.public_key);
    if(sha(pub)!==t.public_key_sha256) return false;
    const raw=read(root,'review.json'), sig=read(root,'review.sig');
    if(!crypto.verify(null,raw,crypto.createPublicKey(pub),sig)) return false;
    review=JSON.parse(raw);
    if(review.protocol!=='forge.beauty-review/1' || review.challenge!==t.challenge ||
       review.capture_sha256!==reportHash || !review.reviewer || !review.files) return false;
    for(const [name,h] of Object.entries(review.files))
      if(!SHA.test(h)||fileSha(root,name)!==h) return false;
    return true;
  });
  if(!gates.independent_signature) review=null;
  check('physical_clock_log_full_scene',()=>!!review && review.physical===true &&
    review.clock_visible===true && review.log_visible===true && review.full_scene===true &&
    review.no_replay===true && review.calibration && review.device_id);
  check('human_quality',()=>!!review && SHA.test(options.trust?.reference_sha256||'') &&
    review.reference_sha256===options.trust.reference_sha256 && review.files[review.reference_file]===review.reference_sha256 &&
    AXES.every(k=>Number.isFinite(review.quality?.[k]) && review.quality[k]>=8 && review.quality[k]<=10));
  check('separable_parts',()=>{
    if(!review || !gates.beauty_tier) return false;
    const s=JSON.parse(read(root,'render-settings.json'));
    return s.hidden_body_reconstruction==='PASS' && s.motion_validation==='PASS' &&
      ['body','garment','hair','rig','motion'].every(k=>
        Array.isArray(review.parts?.[k]) && review.parts[k].length>0) &&
      review.independent_part_swap===true;
  });
  check('physics',()=>{
    // A sphere/plane analytic test cannot certify a human's gait. Require
    // scene-bound, independently reviewed, world-space sole samples instead.
    if(!review || !review.files[review.physics_file]) return false;
    if(manifest.body_profile==='cc0-inferred') {
      if(!review.body_collision_reviewed || !review.files[review.body_collision_file] ||
         !validBodyCollision(JSON.parse(read(root,review.body_collision_file)),hashes['scene.blend']) ||
         !review.anatomy_reviewed || !review.files[review.anatomy_file] ||
         !validGaitProxy(JSON.parse(read(root,review.anatomy_file)),hashes['scene.blend']))
        return false;
    }
    const p=JSON.parse(read(root,review.physics_file));
    if(p.protocol!=='forge.human-contact-samples/1' ||
       p.scene_sha256!==hashes['scene.blend'] ||
       !SHA.test(p.motion_sha256||'') || review.files[p.motion_file]!==p.motion_sha256 ||
       !Number.isFinite(p.ground_z) || !Array.isArray(p.frames) || p.frames.length<30)
      return false;
    let maxPen=0,maxSlip=0,prev=null;const stances={L:0,R:0},swings={L:0,R:0};
    for(const f of p.frames) {
      if(!Number.isFinite(f.time_s) || (prev && f.time_s<=prev.time_s)) return false;
      for(const side of ['L','R']) {
        const foot=f[side];
        if(!foot || typeof foot.stance!=='boolean' || !Array.isArray(foot.sole) || foot.sole.length<3)
          return false;
        (foot.stance?stances:swings)[side]++;
        const byId=new Map();
        for(const sample of foot.sole) {
          if(!Number.isSafeInteger(sample.id) || byId.has(sample.id) ||
             !Array.isArray(sample.p) || sample.p.length!==3 || sample.p.some(x=>!Number.isFinite(x)))
            return false;
          byId.set(sample.id,sample.p);
          maxPen=Math.max(maxPen,p.ground_z-sample.p[2]);
        }
        if(prev && foot.stance && prev[side].stance) {
          const old=new Map(prev[side].sole.map(x=>[x.id,x.p]));
          let matched=0;
          for(const [id,v] of byId) if(old.has(id)) {
            const u=old.get(id),dt=f.time_s-prev.time_s;
            // A rolling foot can move above the floor. Only the same
            // observed sole points in contact at both samples define slip.
            if(v[2]>p.ground_z+.015 || u[2]>p.ground_z+.015)continue;
            matched++;maxSlip=Math.max(maxSlip,Math.hypot(v[0]-u[0],v[1]-u[1])/dt);
          }
          if(matched<3) return false;
        }
      }
      prev=f;
    }
    details.human_contact={max_penetration_m:maxPen,max_stance_slip_m_s:maxSlip,stances,swings};
    return p.frames.at(-1).time_s-p.frames[0].time_s>=1 && stances.L>=3 && stances.R>=3 &&
      swings.L>=3 && swings.R>=3 && maxPen<=.003 && maxSlip<=.02 &&
      review.physics_reviewed===true && review.no_interpenetration===true;
  });
  check('optical_timing',()=>{
    if(!review || !gates.physical_clock_log_full_scene) return false;
    const seen=new Set(), result={};
    for(const k of COHORTS) {
      const rows=review.cohorts?.[k]; if(!Array.isArray(rows)||rows.length<20) return false;
      const first=[],settled=[];
      for(const r of rows) {
        if(!r.id||seen.has(r.id)||!review.files[r.raw_capture]||!review.files[r.log] ||
           ![r.trigger_ns,r.first_ns,r.settled_ns,r.uncertainty_ns].every(Number.isSafeInteger) ||
           r.uncertainty_ns<0 || r.first_ns<r.trigger_ns || r.settled_ns<r.first_ns ||
           r.physical!==true || r.fresh!==true || !SHA.test(r.output_sha256||'') ||
           review.files[r.output]!==r.output_sha256 || !SHA.test(r.source_sha256||'') ||
           review.files[r.source]!==r.source_sha256) return false;
        seen.add(r.id);
        first.push((r.first_ns-r.trigger_ns+r.uncertainty_ns)/1e6);
        settled.push((r.settled_ns-r.trigger_ns+r.uncertainty_ns)/1e6);
      }
      result[k]={first_ms:stats(first),settled_ms:stats(settled)};
    }
    details.optical=result;
    return Object.values(result).every(r=>r.first_ms.p95<=1000&&r.first_ms.p99<=1000&&
      r.settled_ms.p95<=1000&&r.settled_ms.p99<=1000);
  });
  check('frontier_cost_export',()=>!!review && !!review.baseline?.model &&
    !!review.baseline?.version && !!review.files[review.baseline?.evidence_file] &&
    review.baseline?.same_brief===true && review.baseline?.same_profile===true &&
    Number.isFinite(review.ai_cost?.amount) && review.ai_cost.amount>=0 &&
    !!review.ai_cost.currency && !!review.files[review.ai_cost.evidence_file] && !!review.model_tier && review.lowest_qualifying_tier===true &&
    review.export?.frames===108000 && review.export?.fps===30 &&
    !!review.files[review.export.evidence_file] && Number.isFinite(review.export.seconds) && review.export.seconds>0 && review.export.seconds<=1800);
  return {protocol:'forge.proof-claim/1',passed:Object.values(gates).every(Boolean),gates,details,
    capture_sha256:reportHash||null,
    note:'All gates are required. Director scores, preview renders and host timers are not optical evidence.'};
}
module.exports={evaluateProofClaim,pngInfo,beautyPipe,stats,COHORTS,AXES,sha,fileSha,validBodyCollision,validGaitProxy};
