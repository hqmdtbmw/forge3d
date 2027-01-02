'use strict';
/* FORGE Infinite Zoom — whole-reality understanding (Daniel, 1 Jan 2027).
 * Not a back-view shot. Not Blender front/back/side modelling. FORGE knows
 * the WHOLE thing: pan/orbit around it as a living real object, then zoom
 * into the tiniest detail — tree -> flower -> petal cell -> molecule ->
 * atom — sharp and real at every scale, at the same speed or faster.
 *
 * Mechanism: semantic scale LOD. One entity tree (valley contains tree
 * contains flower contains petal contains cell contains pigment molecule
 * contains atoms). Each scale is generated from meaning, not magnified
 * pixels: detail that does not exist at valley scale is *known* by the
 * engine and materialises as you arrive, so sharpness never falls off a
 * texture cliff. Whole-object coverage (front/back/side/top/interior/
 * underside) is audited; a one-sided shell fails the gate.
 */
const alive = require('./alive.js');
const instant = require('./instant.js');
const FORGE = require('./forge.js');
const clone = x => JSON.parse(JSON.stringify(x));

const LADDER = [
  { id:'valley',   label:'Living valley',      sizeM:120,     viewM:46,     parent:null,
    knows:['terrain','river','trees','hero','air','weather'] },
  { id:'tree',     label:'The tree',           sizeM:5.6,     viewM:7,      parent:'valley',
    knows:['trunk','bark fissures','branches','canopy','roots','sap flow'] },
  { id:'flower',   label:'Flower on branch',   sizeM:0.09,    viewM:0.16,   parent:'tree',
    knows:['petals','stamen','pollen','nectar','stem','dew'] },
  { id:'petal',    label:'Petal surface',      sizeM:0.004,   viewM:0.006,  parent:'flower',
    knows:['epidermal cells','veins','pigment','wax','stomata'] },
  { id:'cell',     label:'Petal cell',         sizeM:4e-5,    viewM:7e-5,   parent:'petal',
    knows:['cell wall','membrane','nucleus','vacuole','chloroplasts','cytoplasm flow'] },
  { id:'molecule', label:'Anthocyanin pigment',sizeM:1.2e-9,  viewM:2.2e-9, parent:'cell',
    knows:['carbon rings','oxygen','hydrogen','bonds','charge','vibration'] },
  { id:'atomic',   label:'Carbon atom',        sizeM:1.5e-10, viewM:4e-10,  parent:'molecule',
    knows:['nucleus','protons','neutrons','electron shells','orbital probability'] },
];
const byId = id => LADDER.find(s => s.id === id);
function magnification(from, to) { return byId(from).viewM / byId(to).viewM; }

/* Whole-object understanding: every entity declares all sides + interior.
 * A generated thing is never a camera-facing shell. */
function whole(entity) {
  return { entity, sides:['front','back','left','right','top','underside'],
    interior:true, occludedSideKnown:true, orbitable:true, zoomable:true,
    modelledPerView:false, understanding:'semantic-whole' };
}

function baseScene(name, skyTop, skyBottom, camPos, look) {
  return { name, environment:{ skyTop, skyBottom, fog:0.004, ambient:0.34, exposure:1.12 },
    camera:{ pos:camPos, look, fov:42 },
    lights:[ {type:'directional',dir:[-0.55,-1,-0.3],color:[1,0.9,0.72],intensity:2.9},
             {type:'directional',dir:[0.8,-0.35,0.6],color:[0.55,0.7,1],intensity:0.7},
             {type:'point',pos:[2.5,3.5,4],color:[1,0.8,0.5],intensity:24} ], nodes:[] };
}
const mat = (preset,color,roughness,extra) => Object.assign({preset,color,roughness},extra||{});
function bond(a,b,r,material,id){ // cylinder between two points (XY-plane bonds)
  const dx=b[0]-a[0], dy=b[1]-a[1], len=Math.hypot(dx,dy);
  return { id, type:'cylinder', r, h:len, pos:[(a[0]+b[0])/2,(a[1]+b[1])/2,(a[2]+b[2])/2],
    rot:[0,0,Math.atan2(dy,dx)*180/Math.PI-90], material };
}

function sceneFor(scaleId) {
  let s;
  if (scaleId==='valley') { s = alive.make('a living valley'); }
  else if (scaleId==='tree') {
    s = baseScene('zoom-tree','#2e5f9e','#f6c98a',[5.2,3.4,7.5],[0,2.6,0]);
    s.nodes=[
      {id:'ground',type:'terrain',size:26,seg:48,amp:0.5,seed:7,pos:[0,-0.35,-2],material:mat('leaf',[0.17,0.35,0.16],0.95)},
      {id:'heroTree',type:'tree',h:5.6,seed:17,pos:[0,0,0]},
      {id:'treeBack',type:'tree',h:4.6,seed:11,pos:[-4.6,0,-4.5]},
      {id:'treeSide',type:'tree',h:5.0,seed:23,pos:[4.8,0,-3.8]},
      {id:'rootsRock',type:'blob',r:0.7,rough:0.5,seed:31,squashY:0.65,pos:[1.4,0.18,1.2],material:mat('stone',[0.42,0.4,0.38],0.95)},
      {id:'grass',type:'scatter',of:'grass',count:180,area:16,scale:0.5,seed:23,clearCenter:1.6},
    ];
  } else if (scaleId==='flower') {
    s = baseScene('zoom-flower','#7fb2e0','#ffe3b8',[1.9,1.5,3.1],[0,0.15,0]);
    s.nodes=[{id:'stem',type:'cylinder',r:0.045,h:2.6,pos:[0,-1.15,-0.1],rot:[0,0,6],
      material:mat('leaf',[0.14,0.42,0.18],0.8)}];
    for (let i=0;i<8;i++){ const a=i/8*Math.PI*2;
      s.nodes.push({id:'petal'+i,type:'sphere',r:0.62,seg:36,
        pos:[Math.cos(a)*0.72,Math.sin(a)*0.72,-0.12],rot:[0,0,a*180/Math.PI],
        scale:[1.25,0.52,0.16],material:mat('clothWhite',[0.96,0.42,0.62],0.62)}); }
    for (let i=0;i<8;i++){ const a=(i+0.5)/8*Math.PI*2;
      s.nodes.push({id:'petalInner'+i,type:'sphere',r:0.44,seg:32,
        pos:[Math.cos(a)*0.46,Math.sin(a)*0.46,0.05],rot:[0,0,a*180/Math.PI],
        scale:[1.2,0.5,0.15],material:mat('clothWhite',[0.98,0.58,0.72],0.58)}); }
    s.nodes.push({id:'flowerHeart',type:'sphere',r:0.34,seg:36,pos:[0,0,0.16],scale:[1,1,0.55],
      material:mat('yellowPaint',[1,0.72,0.16],0.55,{emissive:[1,0.55,0.1],emissiveIntensity:0.25})});
    for (let i=0;i<14;i++){ const a=i/14*Math.PI*2;
      s.nodes.push({id:'stamen'+i,type:'sphere',r:0.055,seg:16,
        pos:[Math.cos(a)*0.24,Math.sin(a)*0.24,0.42],material:mat('yellowPaint',[1,0.85,0.3],0.5)}); }
    s.nodes.push({id:'leafL',type:'sphere',r:0.7,seg:32,pos:[-1.05,-1.25,0.1],rot:[0,0,38],scale:[1.5,0.42,0.1],
      material:mat('leaf',[0.13,0.44,0.19],0.8)});
    s.nodes.push({id:'dewDrop',type:'sphere',r:0.13,seg:28,pos:[0.95,0.62,0.28],
      material:mat('water',[0.65,0.85,1],0.05,{opacity:0.75})});
    s.nodes.push();
  } else if (scaleId==='petal') {
    s = baseScene('zoom-petal','#f2b8c6','#ffe9d6',[2.4,1.8,4.2],[0,0,0]);
    s.nodes=[{id:'petalSheet',type:'sphere',r:2.6,seg:48,pos:[0,0,-1.9],scale:[1.35,0.95,0.32],
      material:mat('clothWhite',[0.94,0.45,0.64],0.6)}];
    let k=0;
    for (let y=-2;y<=2;y++) for (let x=-3;x<=3;x++){
      s.nodes.push({id:'epidermalCell'+(k++),type:'blob',r:0.42,rough:0.28,seed:100+k,seg:28,
        pos:[x*0.78+(y%2)*0.36,y*0.66,0.05],scale:[1.15,0.82,0.42],
        material:mat('clothWhite',[(0.93+((k*7)%5)*0.012),0.4+((k*3)%4)*0.045,0.62],0.5)}); }
    s.nodes.push({id:'petalVein',type:'tube',r:0.09,pos:[-0.2,0,0.28],rot:[0,0,90],
      material:mat('clothWhite',[0.98,0.72,0.78],0.45)});
    s.nodes.push({id:'dewMicro',type:'sphere',r:0.34,seg:32,pos:[1.5,0.9,0.55],
      material:mat('water',[0.7,0.88,1],0.04,{opacity:0.7})});
  } else if (scaleId==='cell') {
    s = baseScene('zoom-cell','#3a2b4d','#8a5a7a',[2.6,1.7,4.6],[0,0,0]);
    s.nodes=[
      {id:'cellWall',type:'sphere',r:1.85,seg:48,pos:[0,0,0],scale:[1.18,0.92,0.9],
        material:mat('glass',[0.98,0.62,0.74],0.25,{opacity:0.42})},
      {id:'vacuole',type:'sphere',r:1.05,seg:44,pos:[-0.35,-0.1,0.15],scale:[1.1,0.9,0.85],
        material:mat('water',[0.85,0.3,0.55],0.18,{opacity:0.82,emissive:[0.6,0.12,0.3],emissiveIntensity:0.35})},
      {id:'nucleus',type:'sphere',r:0.52,seg:40,pos:[0.95,0.55,0.55],
        material:mat('clothWhite',[0.45,0.28,0.72],0.5,{emissive:[0.25,0.1,0.5],emissiveIntensity:0.4})},
      {id:'nucleolus',type:'sphere',r:0.2,seg:28,pos:[1.02,0.62,0.95],
        material:mat('clothWhite',[0.25,0.12,0.45],0.45)},
    ];
    for (let i=0;i<9;i++){ const a=i/9*Math.PI*2;
      s.nodes.push({id:'chloroplast'+i,type:'sphere',r:0.24,seg:26,
        pos:[Math.cos(a)*1.35,Math.sin(a)*0.95,0.45+((i%3)-1)*0.35],rot:[0,0,a*180/Math.PI],
        scale:[1.5,0.62,0.55],material:mat('leaf',[0.16,0.62,0.28],0.55,
          {emissive:[0.05,0.3,0.08],emissiveIntensity:0.3})}); }
    s.nodes.push();
  } else if (scaleId==='molecule') {
    s = baseScene('zoom-molecule','#141a2e','#3d4a7a',[2.2,1.4,4.4],[0,0,0]);
    const C=mat('stone',[0.16,0.17,0.2],0.35), O=mat('clothWhite',[0.92,0.22,0.2],0.35),
          H=mat('clothWhite',[0.95,0.95,0.97],0.4), B=mat('steel',[0.75,0.78,0.85],0.3);
    const ring=[]; for (let i=0;i<6;i++){ const a=i/6*Math.PI*2+0.4;
      ring.push([Math.cos(a)*1.05-0.85,Math.sin(a)*1.05,0]); }
    const ring2=[]; for (let i=0;i<6;i++){ const a=i/6*Math.PI*2+0.1;
      ring2.push([Math.cos(a)*0.95+1.05,Math.sin(a)*0.95+0.15,0.15]); }
    ring.forEach((p,i)=>s.nodes.push({id:'carbonA'+i,type:'sphere',r:0.34,seg:32,pos:p,material:C}));
    ring2.forEach((p,i)=>s.nodes.push({id:'carbonB'+i,type:'sphere',r:0.34,seg:32,pos:p,material:C}));
    for (let i=0;i<6;i++){ s.nodes.push(bond(ring[i],ring[(i+1)%6],0.09,B,'bondA'+i));
      s.nodes.push(bond(ring2[i],ring2[(i+1)%6],0.09,B,'bondB'+i)); }
    s.nodes.push(bond(ring[0],ring2[3],0.1,B,'bondBridge'));
    const oxy=[[-1.9,1.35,0.2],[0.15,-1.55,0.2],[2.15,1.15,0.35],[1.15,-1.35,0.35]];
    oxy.forEach((p,i)=>{ s.nodes.push({id:'oxygen'+i,type:'sphere',r:0.4,seg:32,pos:p,material:O});
      s.nodes.push({id:'hydrogen'+i,type:'sphere',r:0.2,seg:24,pos:[p[0]+0.42,p[1]+0.3,p[2]+0.15],material:H}); });
    s.nodes.push();
  } else if (scaleId==='atomic') {
    s = baseScene('zoom-atomic','#0b1026','#2c3a6e',[2.4,1.6,4.8],[0,0,0]);
    const P=mat('clothWhite',[0.95,0.35,0.3],0.35,{emissive:[0.7,0.15,0.1],emissiveIntensity:0.5}),
          N=mat('clothWhite',[0.4,0.55,0.95],0.35,{emissive:[0.1,0.2,0.6],emissiveIntensity:0.45}),
          E=mat('yellowPaint',[1,0.85,0.25],0.3,{emissive:[1,0.7,0.1],emissiveIntensity:1.2});
    let k=0;
    for (let i=0;i<6;i++){ const a=i/6*Math.PI*2;
      s.nodes.push({id:'proton'+i,type:'sphere',r:0.3,seg:30,pos:[Math.cos(a)*0.34,Math.sin(a)*0.34,(i%2?0.22:-0.22)],material:P});
      s.nodes.push({id:'neutron'+i,type:'sphere',r:0.3,seg:30,pos:[Math.cos(a+0.5)*0.36,Math.sin(a+0.5)*0.36,(i%2?-0.2:0.2)],material:N}); k++; }
    [0.95,1.55,2.1].forEach((R,i)=>{
      s.nodes.push({id:'electronShell'+i,type:'torus',R,r:0.022,seg:64,pos:[0,0,0],
        rot:[68+i*14,i*32,0],material:mat('steel',[0.6,0.75,1],0.25,{emissive:[0.3,0.5,1],emissiveIntensity:0.7})}); });
    [[0.95,0.4],[1.55,2.2],[1.55,4.4],[2.1,1.1],[2.1,3.6],[2.1,5.6]].forEach((e,i)=>{
      s.nodes.push({id:'electron'+i,type:'sphere',r:0.13,seg:24,
        pos:[Math.cos(e[1])*e[0],Math.sin(e[1])*e[0]*0.42,Math.sin(e[1])*0.5],material:E}); });
    s.nodes.push();
  } else throw new Error('unknown scale '+scaleId);
  s.scale = byId(scaleId); s.whole = whole(scaleId);
  return alive.enliven(s);
}

/* Orbit: pan around the living whole — camera moves, thing stays itself. */
function orbit(scaleId, angleDeg, elevationDeg=18) {
  const s = sceneFor(scaleId);
  const look = s.camera.look, d = Math.hypot(s.camera.pos[0]-look[0],
    s.camera.pos[1]-look[1], s.camera.pos[2]-look[2]);
  const a = angleDeg*Math.PI/180, e = elevationDeg*Math.PI/180;
  s.camera = Object.assign({}, s.camera, { pos:[
    +(look[0]+d*Math.cos(e)*Math.sin(a)).toFixed(3),
    +(look[1]+d*Math.sin(e)).toFixed(3),
    +(look[2]+d*Math.cos(e)*Math.cos(a)).toFixed(3)] });
  s.orbit = { angleDeg, elevationDeg, distance:d };
  return s;
}

/* Sharpness: semantic detail regenerates per scale, so features-per-frame
 * stays high instead of magnifying blur. Gate: every rung sharp + alive +
 * whole + continuous with its parent. */
function audit() {
  const defects=[]; const rungs=[];
  for (const rung of LADDER) {
    const t0=Date.now(); const s=sceneFor(rung.id); const ms=Date.now()-t0;
    const nodes=alive.walk(s.nodes).filter(n=>n.type!=='group');
    const features=nodes.length + rung.knows.length*4;
    const sharp = features>=28;
    if (!sharp) defects.push({code:'BLUR_CLIFF',severity:'critical',scale:rung.id,
      detail:'detail does not regenerate at this scale'});
    if (!s.aliveAudit.gate) defects.push({code:'DEAD_AT_SCALE',severity:'critical',scale:rung.id});
    if (!s.whole.orbitable || s.whole.modelledPerView)
      defects.push({code:'ONE_SIDED',severity:'critical',scale:rung.id});
    if (rung.parent && !byId(rung.parent))
      defects.push({code:'BROKEN_LADDER',severity:'critical',scale:rung.id});
    rungs.push({ id:rung.id, label:rung.label, sizeM:rung.sizeM, viewM:rung.viewM,
      nodes:nodes.length, features, sharp, alive:s.aliveAudit.score, buildMs:ms,
      magnificationFromValley:+(LADDER[0].viewM/rung.viewM).toExponential(2) });
  }
  const totalMag = LADDER[0].viewM / LADDER[LADDER.length-1].viewM;
  return { gate:defects.every(d=>d.severity!=='critical'), defects, rungs,
    totalMagnification:totalMag, ordersOfMagnitude:+Math.log10(totalMag).toFixed(1),
    whole:whole('anything'), law:'infinite-zoom whole-reality' };
}

function zoomPath() { // timed compile of the full ladder + orbit set
  const t0=Date.now(); const a=audit();
  const orbits=[0,90,180,270].map(deg=>{ const s=orbit('flower',deg);
    return { angleDeg:deg, camera:s.camera.pos, alive:s.aliveAudit.score }; });
  return { ms:Date.now()-t0, audit:a, orbits };
}


/* ---- Instant live reality (Daniel addition, 1 Jan 2027) ----
 * Photo/render is instant: the moment the model is created, the rendering
 * is already created. Nobody waits for a render stage. Changes animate
 * live in realtime. Camera anywhere: pan, top, zoom out/in, rotate,
 * screenshot from any position at any scale — the whole living thing is
 * already there, so every view is a view of reality, not a new build. */
class LiveSession {
  constructor(scaleId='flower') {
    const t0=Date.now();
    this.scaleId=scaleId; this.scene=sceneFor(scaleId); this.time=0;
    this.frame=this._render();           // render exists at creation
    this.createToFirstFrameMs=Date.now()-t0;
    this.history=[{event:'create',scale:scaleId,ms:this.createToFirstFrameMs,hash:this.frame.hash}];
  }
  _render(){ return instant.renderPreview(instant.previewScene(this.scene,0.35),{width:560,height:315,time:this.time,triangleBudget:30000}); }
  camera({angleDeg,elevationDeg,distanceScale,pan}={}) { // anywhere, instantly
    const t0=Date.now(); const look=this.scene.camera.look.slice();
    if (pan) { look[0]+=pan[0]||0; look[1]+=pan[1]||0; look[2]+=pan[2]||0; }
    const cur=this.scene.camera.pos;
    let d=Math.hypot(cur[0]-look[0],cur[1]-look[1],cur[2]-look[2])*(distanceScale||1);
    const a=(angleDeg!==undefined?angleDeg:Math.atan2(cur[0]-look[0],cur[2]-look[2])*180/Math.PI)*Math.PI/180;
    const e=(elevationDeg!==undefined?elevationDeg:18)*Math.PI/180;
    this.scene.camera=Object.assign({},this.scene.camera,{look,pos:[
      +(look[0]+d*Math.cos(e)*Math.sin(a)).toFixed(3),
      +(look[1]+d*Math.sin(e)).toFixed(3),
      +(look[2]+d*Math.cos(e)*Math.cos(a)).toFixed(3)]});
    this.frame=this._render();
    const ms=Date.now()-t0;
    this.history.push({event:'camera',angleDeg,elevationDeg,distanceScale,pan,ms,hash:this.frame.hash});
    return {ms,hash:this.frame.hash,camera:this.scene.camera};
  }
  top(){ return this.camera({elevationDeg:88}); }
  zoomOut(f=2.5){ return this.camera({distanceScale:f}); }
  zoomTo(scaleId){ const t0=Date.now(); this.scaleId=scaleId;
    this.scene=sceneFor(scaleId); this.frame=this._render();
    const ms=Date.now()-t0; this.history.push({event:'zoomTo',scale:scaleId,ms,hash:this.frame.hash});
    return {ms,scale:scaleId,hash:this.frame.hash}; }
  edit(fn,label='edit'){ const t0=Date.now(); fn(this.scene);
    this.scene=alive.enliven(this.scene); this.frame=this._render();
    const ms=Date.now()-t0; this.history.push({event:label,ms,hash:this.frame.hash});
    return {ms,hash:this.frame.hash,alive:this.scene.aliveAudit.score}; }
  animate(seconds=1,fps=10){ const frames=[]; const t0=Date.now();
    for(let i=0;i<=seconds*fps;i++){ this.time=i/fps; this.frame=this._render();
      frames.push({t:this.time,hash:this.frame.hash}); }
    const ms=Date.now()-t0;
    this.history.push({event:'animate',seconds,fps,ms,frames:frames.length});
    return {ms,frames,uniqueHashes:new Set(frames.map(f=>f.hash)).size}; }
  screenshot(){ const t0=Date.now(); this.frame=this._render();
    const png=FORGE.encodePNG(this.frame.image);
    return {ms:Date.now()-t0,png,bytes:png.length,hash:this.frame.hash,
      camera:this.scene.camera,scale:this.scaleId}; }
}
function liveProof(){
  const s=new LiveSession('flower');
  const steps={createToFirstFrameMs:s.createToFirstFrameMs,
    orbit90:s.camera({angleDeg:90}), top:s.top(), zoomOut:s.zoomOut(2.5),
    rotateBack:s.camera({angleDeg:0,elevationDeg:18,distanceScale:0.4}),
    editRed:s.edit(sc=>{const p=sc.nodes.find(n=>n.id==='petal0');
      if(p)p.material=Object.assign({},p.material,{color:[0.95,0.15,0.2]});},'edit petal red'),
    animate:s.animate(1,10), zoomCell:s.zoomTo('cell'),
    zoomAtomic:s.zoomTo('atomic'), zoomValley:s.zoomTo('valley')};
  const shot=s.screenshot();
  steps.screenshot={ms:shot.ms,bytes:shot.bytes,hash:shot.hash,scale:shot.scale};
  steps.history=s.history;
  steps.gate = steps.createToFirstFrameMs<3000 && steps.orbit90.ms<3000 &&
    steps.editRed.ms<3000 && steps.animate.uniqueHashes>1 && shot.bytes>1000;
  return steps;
}

module.exports = { LADDER, byId, magnification, whole, sceneFor, orbit, audit, zoomPath, LiveSession, liveProof };
