/* FORGE cloth+fluid — clean-room from YT AZ39ELgQkec study + forge-cloth-fluid skill.
 * Cloth is a material system, not a mesh: XPBD small-steps stretch/shear/bend
 * with per-fabric compliance, strain-threshold tearing that propagates along
 * weave with snagged thread residue, anisotropic capillary wicking, separate
 * skin-beading vs nylon-soaking wetness fields, viscous stain transfer/stretch,
 * soft-tissue compression + pressure redness under fabric. Deterministic. */
(function (global) {
'use strict';
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
function rng(seed){let s=(seed>>>0)||1;return()=>{s^=s<<13;s^=s>>>17;s^=s<<5;s^=s>>>=0;return s/4294967296;};}
const FABRICS={
 nylon:{tearStrain:0.34,compliance:2.2e-6,bendCompliance:8e-5,wickAlong:0.42,wickAcross:0.16,capacity:0.85,wetDarken:0.55,cling:0.8,weave:[0,-1],thread:0.9},
 satin:{tearStrain:0.22,compliance:1.2e-6,bendCompliance:4e-5,wickAlong:0.30,wickAcross:0.12,capacity:0.7,wetDarken:0.4,cling:0.6,weave:[1,0],thread:0.7},
 denim:{tearStrain:0.55,compliance:5e-7,bendCompliance:1.5e-5,wickAlong:0.2,wickAcross:0.08,capacity:1.0,wetDarken:0.35,cling:0.3,weave:[1,1],thread:1.4},
 silk:{tearStrain:0.18,compliance:3e-6,bendCompliance:1.2e-4,wickAlong:0.5,wickAcross:0.2,capacity:0.75,wetDarken:0.5,cling:0.9,weave:[0,-1],thread:0.5}};
function createCloth(o){o=o||{};const nx=o.nx||44,ny=o.ny||34,fabric=FABRICS[o.fabric||'nylon'];
 const R=o.radius||0.085,H=o.height||0.34,rand=rng(o.seed||7);
 const p=[];for(let j=0;j<ny;j++)for(let i=0;i<nx;i++){const th=(i/(nx-1)-0.5)*1.9,y=(j/(ny-1)-0.5)*H;
  p.push({i,j,th,y,r:R+0.004,x:Math.sin(th)*(R+0.004),z:Math.cos(th)*(R+0.004),px:0,py:y,pz:0,
   wet:0,stain:0,skinWet:0,damage:0,pin:(j===0||j===ny-1),grab:0});}
 p.forEach(q=>{q.px=q.x;q.pz=q.z;});
 const idx=(i,j)=>j*nx+i,cons=[];
 const add=(a,b,type)=>{const A=p[a],B=p[b];cons.push({a,b,type,rest:Math.hypot(B.x-A.x,B.y-A.y,B.z-A.z),alive:true,lambda:0,strain:0});};
 for(let j=0;j<ny;j++)for(let i=0;i<nx;i++){if(i<nx-1)add(idx(i,j),idx(i+1,j),'stretch');
  if(j<ny-1)add(idx(i,j),idx(i,j+1),'stretch');
  if(i<nx-1&&j<ny-1){add(idx(i,j),idx(i+1,j+1),'shear');add(idx(i+1,j),idx(i,j+1),'shear');}
  if(i<nx-2)add(idx(i,j),idx(i+2,j),'bend');if(j<ny-2)add(idx(i,j),idx(i,j+2),'bend');}
 return {nx,ny,fabric,fabricName:o.fabric||'nylon',R,H,p,cons,idx,threads:[],torn:0,time:0,rand,
  grab:null,compression:new Float32Array(nx*ny),redness:new Float32Array(nx*ny)};}
function grab(c,i,j,radius){c.grab={i,j,radius:radius||4,dx:0,dy:0,dz:0};
 c.p.forEach(q=>{const d=Math.hypot(q.i-i,q.j-j);q.grab=d<radius?Math.cos(d/radius*Math.PI/2)**2:0;});}
function pull(c,dx,dy,dz){if(c.grab){c.grab.dx=dx;c.grab.dy=dy;c.grab.dz=dz;}}
function soak(c,i,j,amount,radius){radius=radius||5;c.p.forEach(q=>{const d=Math.hypot(q.i-i,q.j-j);
 if(d<radius){const a=amount*Math.cos(d/radius*Math.PI/2)**2;
  q.wet=clamp(q.wet+a,0,c.fabric.capacity);q.skinWet=clamp(q.skinWet+a*0.35,0,1);}});}
function stain(c,i,j,amount,radius){radius=radius||4;c.p.forEach(q=>{const d=Math.hypot(q.i-i,q.j-j);
 if(d<radius)q.stain=clamp(q.stain+amount*Math.cos(d/radius*Math.PI/2)**2,0,1);});}
function step(c,dt){dt=dt||1/60;const sub=4,h=dt/sub,f=c.fabric;
 for(let s=0;s<sub;s++){c.time+=h;
  for(const q of c.p){if(q.pin)continue;const vx=(q.x-q.px)*0.92,vy=(q.y-q.py)*0.92,vz=(q.z-q.pz)*0.92;
   q.px=q.x;q.py=q.y;q.pz=q.z;q.x+=vx;q.y+=vy-0.15*h*h;q.z+=vz;
   if(q.grab>0&&c.grab){const tx=Math.sin(q.th)*(c.R+0.004)+c.grab.dx*q.grab,
     ty=((q.j/(c.ny-1))-0.5)*c.H+c.grab.dy*q.grab,tz=Math.cos(q.th)*(c.R+0.004)+c.grab.dz*q.grab;
    q.x+=(tx-q.x)*0.55;q.y+=(ty-q.y)*0.55;q.z+=(tz-q.z)*0.55;}}
  for(const k of c.cons)k.lambda=0;
  for(let it=0;it<2;it++)for(const k of c.cons){if(!k.alive)continue;const A=c.p[k.a],B=c.p[k.b];
   let dx=B.x-A.x,dy=B.y-A.y,dz=B.z-A.z;const d=Math.hypot(dx,dy,dz)||1e-9;k.strain=(d-k.rest)/k.rest;
   const alpha=(k.type==='bend'?f.bendCompliance:f.compliance)/(h*h);
   const wa=A.pin?0:1,wb=B.pin?0:1;if(!wa&&!wb)continue;
   const dl=-(d-k.rest+k.lambda*alpha)/(wa+wb+alpha);k.lambda+=dl;
   dx/=d;dy/=d;dz/=d;A.x-=dx*dl*wa;A.y-=dy*dl*wa;A.z-=dz*dl*wa;B.x+=dx*dl*wb;B.y+=dy*dl*wb;B.z+=dz*dl*wb;}
  /* soft-tissue collision: skin radius compresses under fabric pressure */
  for(const q of c.p){const rad=Math.hypot(q.x,q.z),pressure=clamp((c.R+0.004-rad)*60,0,1)+q.grab*0.5;
   const id=c.idx(q.i,q.j);c.compression[id]=clamp(pressure,0,1)*0.006; /* up to 6mm */
   c.redness[id]=clamp(c.redness[id]+(clamp(pressure,0,1)-c.redness[id])*0.04,0,1);
   const skinR=c.R-c.compression[id],minR=skinR+0.0015*(1-f.cling*q.wet/f.capacity);
   if(rad<minR&&rad>1e-6){q.x*=minR/rad;q.z*=minR/rad;}}
  /* tearing: strain over threshold (lowered by damage = propagation along weave) */
  for(const k of c.cons){if(!k.alive||k.type!=='stretch')continue;const A=c.p[k.a],B=c.p[k.b];
   const d=Math.hypot(B.x-A.x,B.y-A.y,B.z-A.z),strain=(d-k.rest)/k.rest;k.strain=strain;
   const thresh=f.tearStrain*(1-0.55*Math.max(A.damage,B.damage));
   if(strain>thresh){k.alive=false;c.torn++;
    for(const q of[A,B]){q.damage=clamp(q.damage+0.45,0,1);
     /* snagged thread residue: curve along weave flowing into hole */
     const dirx=(B.x-A.x)/(d||1),diry=(B.y-A.y)/(d||1),dirz=(B.z-A.z)/(d||1),len=0.01+c.rand()*0.03;
     c.threads.push({x:q.x,y:q.y,z:q.z,dx:dirx*(q===A?1:-1),dy:diry*(q===A?1:-1)-0.4,dz:dirz*(q===A?1:-1),
      len,curl:(c.rand()-0.5)*2,wet:q.wet});}
    /* damage spreads to weave neighbours -> tear propagates, hole grows */
    for(const q of[A,B])for(const[di,dj]of[[1,0],[-1,0],[0,1],[0,-1]]){
     const ii=q.i+di,jj=q.j+dj;if(ii>=0&&jj>=0&&ii<c.nx&&jj<c.ny)
      c.p[c.idx(ii,jj)].damage=clamp(c.p[c.idx(ii,jj)].damage+0.28,0,1);}}}
 }
 /* fields once per frame: anisotropic capillary wicking + viscous stain */
 const wet2=c.p.map(q=>q.wet),st2=c.p.map(q=>q.stain);
 for(const q of c.p){let dw=0,ds=0;
  for(const[di,dj,along]of[[1,0,0],[-1,0,0],[0,1,1],[0,-1,1]]){const ii=q.i+di,jj=q.j+dj;
   if(ii<0||jj<0||ii>=c.nx||jj>=c.ny)continue;const n=c.p[c.idx(ii,jj)];
   dw+=(along?f.wickAlong:f.wickAcross)*(n.wet-q.wet)*dt*14;
   ds+=0.05*(n.stain-q.stain)*dt; /* viscous: slow */
   /* torn edges wick faster (exposed fibre ends) */
   if(q.damage>0.3)dw+=0.10*q.damage*Math.max(0,n.wet-q.wet)*dt;}
  wet2[c.idx(q.i,q.j)]=clamp(q.wet+dw,0,f.capacity);
  st2[c.idx(q.i,q.j)]=clamp(q.stain+ds,0,1);
  /* skin: beading (low soak, droplets) vs nylon soaking; transfer both ways */
  q.skinWet=clamp(q.skinWet+ (q.wet*0.9-q.skinWet)*dt*0.8 + q.stain*dt*0.15,0,1);}
 c.p.forEach((q,i)=>{q.wet=wet2[i];q.stain=st2[i];});
 return c;}
function audit(c){const alive=c.cons.filter(k=>k.alive).length;
 const maxStrain=Math.max(...c.cons.filter(k=>k.alive).map(k=>k.strain||0));
 const wet=c.p.filter(q=>q.wet>0.01).length,stained=c.p.filter(q=>q.stain>0.05).length;
 const beads=c.p.filter(q=>q.skinWet>0.10&&q.damage>0.3).length;
 return {torn:c.torn,threads:c.threads.length,aliveConstraints:alive,maxStrain:+maxStrain.toFixed(3),
  wetCells:wet,stainCells:stained,beadCells:beads,
  maxCompressionMm:+(Math.max(...c.compression)*1000).toFixed(2),
  maxRedness:+Math.max(...c.redness).toFixed(3),
  meanWet:+(c.p.reduce((a,q)=>a+q.wet,0)/c.p.length).toFixed(4)};}
const api={FABRICS,createCloth,grab,pull,soak,stain,step,audit};
if(typeof module!=='undefined'&&module.exports)module.exports=api;global.ForgeClothFluid=api;
})(typeof window!=='undefined'?window:globalThis);
