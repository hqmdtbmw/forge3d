#!/usr/bin/env node
'use strict';
/* Real Blender process and native PNG; optical and quality acceptance are
 * independently signed. A single host run can never pass the proof gate. */
const fs=require('fs'),path=require('path'),cp=require('child_process');
const {performance}=require('perf_hooks');
const {fileSha,evaluateProofClaim}=require('../src/proof-claim');
const argv=process.argv.slice(2),opt={action:'build'};
for(let i=0;i<argv.length;i++){
 const k=argv[i];if(!['--assets','--blender','--out','--action'].includes(k)||!argv[i+1])throw Error('invalid argument '+k);
 opt[k.slice(2)]=argv[++i];
}
if(!opt.assets||!opt.blender||!opt.out||!['build','edit','camera'].includes(opt.action))
 throw Error('usage: node tools/human-beauty-capture.js --assets CACHE --blender EXE --out NEW_DIR [--action build|edit|camera]');
const root=path.resolve(__dirname,'..'),out=path.resolve(opt.out),assets=path.resolve(opt.assets);
const scan=true,pinName='human-scan-pins.json',scriptName='render-human-scan.py';
const pinsPath=path.join(root,'assets',pinName),script=path.join(root,'tools',scriptName);
const pins=JSON.parse(fs.readFileSync(pinsPath,'utf8'));
for(const name of Object.keys(pins.files)){
 if(fileSha(assets,name)!==pins.files[name])throw Error('asset pin mismatch '+name);
}
if(fs.existsSync(out))throw Error('output must be new');
fs.mkdirSync(out,{recursive:true});
const start=performance.now(),started=new Date().toISOString();
console.log(JSON.stringify({event:'trigger',started,action:opt.action,tier:'final'}));
fs.copyFileSync(script,path.join(out,scriptName));
fs.copyFileSync(pinsPath,path.join(out,pinName));
if(scan)for(const n of ['human_scan.py','human_rig.py'])fs.copyFileSync(path.join(root,'forge',n),path.join(out,n));
const command=[path.resolve(opt.blender),'-b','--factory-startup','--disable-autoexec','-t','4',
 '--python-exit-code','1','--python',script,'--','--assets',assets,'--pins',pinsPath,'--out',out,'--action',opt.action];
console.log(JSON.stringify({event:'render_start',command}));
const r=cp.spawnSync(command[0],command.slice(1),{encoding:'utf8',maxBuffer:32*1024*1024,timeout:3600000,
 env:{PATH:'/usr/bin:/bin',HOME:out,LANG:'C.UTF-8',OPENBLAS_NUM_THREADS:'1',OMP_NUM_THREADS:'4'}});
const ended=new Date().toISOString(),wall=performance.now()-start;
const log=JSON.stringify({started,ended,command,exit_code:r.status,error:r.error?.message||null,wall_ms:wall})+
 '\nSTDOUT\n'+(r.stdout||'')+'\nSTDERR\n'+(r.stderr||'');
fs.writeFileSync(path.join(out,'render.log'),log);
const files={};
for(const name of ['scene.blend','render.png','render.log','render-settings.json',scriptName,pinName,...(scan?['human_scan.py','human_rig.py','ATTRIBUTION.txt']:[])])
 if(fs.existsSync(path.join(out,name)))files[name]=fileSha(out,name);
const manifest={protocol:'forge.beauty-capture/1',backend:'blender',tier:'final',execution:'fresh-blender-process',
 source_profile:'real-scan',action:opt.action,started,ended,wall_ms:wall,exit_code:r.status===null?-1:r.status,argv:command,
 source_commit:pins.commit,source_assets:pins.files,files,physical:'FAIL',realism:'FAIL',
 note:'Fresh Blender process; OS caches uncontrolled. No optical capture or independent review.'};
fs.writeFileSync(path.join(out,'capture.json'),JSON.stringify(manifest,null,2)+'\n');
const claim=evaluateProofClaim(out);fs.writeFileSync(path.join(out,'claim.json'),JSON.stringify(claim,null,2)+'\n');
console.log(JSON.stringify({event:'done',wall_ms:wall,exit_code:manifest.exit_code,claim_passed:claim.passed,gates:claim.gates}));
process.exitCode=manifest.exit_code===0?0:2;
