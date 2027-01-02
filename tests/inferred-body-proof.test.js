'use strict';
// Synthetic contract fixture only: it cannot certify visual or physical quality.
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('fs'),path=require('path'),os=require('os'),crypto=require('crypto');
const {evaluateProofClaim}=require('../src/proof-claim');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');

test('inferred body must be hash-bound to the compiled and retargeted scene',()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'forge-body-chain-'));
 const put=(n,v)=>{const b=Buffer.isBuffer(v)?v:Buffer.from(typeof v==='string'?v:JSON.stringify(v));
   const f=path.join(root,n);fs.mkdirSync(path.dirname(f),{recursive:true});fs.writeFileSync(f,b);return sha(b);};
 try{
  const names=['forge/__init__.py','forge/human_scan.py','forge/human_rig.py',
   'forge/scan_binding.py','forge/scan_segmentation.py','forge/render_admission.py','forge/parametric_body.py',
   'forge/wardrobe_coverage.py','forge/blender_wardrobe.py',
   'assets/human-scan-pins.json','assets/cmu-walk-pins.json','assets/makehuman-core-pins.json',
   'tools/render-human-scan.py','tools/import-human-body.py','tools/retarget-human-walk.py',
   'tools/render-human-frames.py','tools/scan-walk-capture.py','src/proof-claim.js',
   'tools/evaluate-proof-claim.js'];
  const src={};for(const n of names)src[n]=put('_work/source/'+n,n==='assets/makehuman-core-pins.json'?{commit:'pinned'}:n);
  const files={};const base=files['_work/base/scene.blend']=put('_work/base/scene.blend','base');
  const core=files['_work/scene-core.blend']=put('_work/scene-core.blend','core');
  const scene=files['scene.blend']=put('scene.blend','retarget');
  const body={protocol:'forge.inferred-body/1',source_commit:'pinned',wardrobe:{protocol:'forge.wardrobe-visibility/1'},source_scene_sha256:base,output_sha256:core};
  files['body-core-report.json']=put('body-core-report.json',body);
  files['motion-report.json']=put('motion-report.json',{source_scene_sha256:core,output_sha256:scene});
  const steps=['compile','underbody','retarget','render','encode'].map(stage=>{
    const log='stage-'+stage+'.log',h=files[log]=put(log,stage);return {stage,exit_code:0,log,log_sha256:h};});
  files['processes.json']=put('processes.json',{protocol:'forge.scan-walk-processes/1',source_files:src,steps});
  const capture={protocol:'forge.beauty-capture/1',backend:'blender',execution:'fresh-blender-pipeline',
   body_profile:'cc0-inferred',exit_code:0,wall_ms:10,started:'2027-01-02T00:00:00Z',ended:'2027-01-02T00:00:01Z',files};
  put('capture.json',capture);
  assert.equal(evaluateProofClaim(root).gates.fresh_process,true);
  assert.equal(evaluateProofClaim(root).passed,false);
  body.wardrobe.protocol='wrong';
  files['body-core-report.json']=put('body-core-report.json',body);put('capture.json',capture);
  assert.equal(evaluateProofClaim(root).gates.fresh_process,false);
  body.wardrobe.protocol='forge.wardrobe-visibility/1';
  body.output_sha256='0'.repeat(64);
  files['body-core-report.json']=put('body-core-report.json',body);put('capture.json',capture);
  assert.equal(evaluateProofClaim(root).gates.fresh_process,false);
 }finally{fs.rmSync(root,{recursive:true,force:true});}
});

test('masked or sampled-only body checks cannot certify physical clearance',()=>{
 const {validBodyCollision}=require('../src/proof-claim');
 const x={protocol:'forge.inferred-body-audit/2',scene_sha256:'a'.repeat(64),
  unmasked_for_collision:true,sampled_no_intersections:true,continuous_collision:'PASS'};
 assert.equal(validBodyCollision(x,x.scene_sha256),true);
 for(const change of [{unmasked_for_collision:false},{sampled_no_intersections:false},
  {continuous_collision:'FAIL_NOT_TESTED'},{scene_sha256:'b'.repeat(64)}])
  assert.equal(validBodyCollision({...x,...change},x.scene_sha256),false);
});

test('gait proxy cannot pass on a declared score alone or mismatched scene',()=>{
 const {validGaitProxy}=require('../src/proof-claim');
 const a={protocol:'forge.gait-anatomy-proxy/1',scene_sha256:'a'.repeat(64),
   implementation_sha256:{audit:sha(fs.readFileSync(path.join(__dirname,'../tools/audit-human-anatomy.py'))),
     geometry:sha(fs.readFileSync(path.join(__dirname,'../forge/gait_anatomy.py')))},
   sample_hz:120,frames:121,proxy_pass:true,rows:Array.from({length:121},(_,i)=>({
    time_s:i/120,minimum_capsule_clearance_m:.01,knee_flexion_deg:{L:10,R:20}}))};
 assert.equal(validGaitProxy(a,a.scene_sha256),true);
 assert.equal(validGaitProxy(a,'b'.repeat(64)),false);
 a.rows[30].minimum_capsule_clearance_m=-.04;
 assert.equal(validGaitProxy(a,a.scene_sha256),false);
});
