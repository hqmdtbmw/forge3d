import * as T from 'three';
import {RoundedBoxGeometry} from 'three/addons/geometries/RoundedBoxGeometry.js';

// Flood the opaque silhouette. Coordinates and surface colors come from pixels.
export function parts({width:w,height:h,data}) {
  const seen=new Uint8Array(w*h), regions=[];
  for(let i=0;i<w*h;i++){
    if(seen[i] || data[4*i+3]<128) continue;
    const queue=[i], colors=new Map();
    let left=w,top=h,right=0,bottom=0;
    seen[i]=1;
    for(const p of queue){
      const x=p%w, y=Math.floor(p/w);
      left=Math.min(left,x); top=Math.min(top,y);
      right=Math.max(right,x); bottom=Math.max(bottom,y);
      const rgb=data[p*4]*65536+data[p*4+1]*256+data[p*4+2];
      let patch=colors.get(rgb);
      if(!patch){
        patch={rgb,left:x,top:y,right:x,bottom:y,count:0};
        colors.set(rgb,patch);
      }
      patch.count++;
      patch.left=Math.min(patch.left,x); patch.right=Math.max(patch.right,x);
      patch.top=Math.min(patch.top,y); patch.bottom=Math.max(patch.bottom,y);
      for(const n of [p-w,p+w,x>0?p-1:-1,x<w-1?p+1:-1]){
        if(n>=0 && n<w*h && !seen[n] && data[n*4+3]>=128){
          seen[n]=1; queue.push(n);
        }
      }
    }
    if(queue.length<8) continue;
    const [base,...other]=[...colors.values()].sort((a,b)=>b.count-a.count);
    const inset=Math.min(right-left+1,bottom-top+1)*.72*.19;
    const details=other.filter(p=>p.count>=4 &&
      p.count===(p.right-p.left+1)*(p.bottom-p.top+1) &&
      Math.min(p.left-left,right-p.right,p.top-top,bottom-p.bottom)>=inset);
    const explained=base.count+details.reduce((n,p)=>n+p.count,0);
    if(details.length>32 || queue.length < .85*(right-left+1)*(bottom-top+1) || explained < .9*queue.length)
      throw Error("Unsupported outline or detailed surface. Use flat, nearly rectangular parts.");
    regions.push({x:(left+right+1)/2,y:(top+bottom+1)/2,
      w:right-left+1,h:bottom-top+1,color:base.rgb,details});
    if(regions.length>6) break;
  }
  if(regions.length!==6) throw Error('Expected six distinct robot parts.');
  regions.sort((a,b)=>a.y-b.y);
  const byX=(a,b)=>a.x-b.x;
  const [head]=regions, [armL,body,armR]=regions.slice(1,4).sort(byX);
  const [legL,legR]=regions.slice(4).sort(byX);
  if(Math.abs(head.x-body.x)>body.w/2 || armL.x>=body.x || armR.x<=body.x ||
     legL.x>=body.x || legR.x<=body.x || legL.y<=body.y || legR.y<=body.y ||
     Math.abs(legL.y+legL.h/2-legR.y-legR.h/2)>1)
    throw Error('Ambiguous front view or uneven feet.');
  return {head,body,armL,armR,legL,legR};
}

export function compile(image){
  const shapes=parts(image), root=new T.Group();
  root.name='Robot';
  const bottom=shapes.legL.y+shapes.legL.h/2;
  const scale=1.6/(bottom-shapes.head.y+shapes.head.h/2);
  for(const [name,p] of Object.entries(shapes)){
    const w=p.w*scale,h=p.h*scale,d=Math.min(w,h)*.72;
    const mesh=new T.Mesh(new RoundedBoxGeometry(w,h,d,2,d*.19),
      new T.MeshStandardMaterial({color:p.color,roughness:.42,metalness:.12}));
    mesh.name=name;
    mesh.position.set((p.x-shapes.body.x)*scale,(bottom-p.y)*scale,0);
    // Attach each inset to the rigid part so it inherits the exported clips.
    for(const [i,r] of p.details.entries()){
      const mark=new T.Mesh(new T.PlaneGeometry((r.right-r.left+1)*scale,
        (r.bottom-r.top+1)*scale),new T.MeshStandardMaterial({color:r.rgb}));
      mark.name=name+'Mark'+i;
      mark.position.set(((r.left+r.right+1)/2-p.x)*scale,
        (p.y-(r.top+r.bottom+1)/2)*scale,d*.501);
      mesh.add(mark);
    }
    root.add(mesh);
  }
  // A modular robot with linear actuators. Stance moves at belt speed;
  // the raised foot follows a smooth return arc.
  const times=Array.from({length:61},(_,i)=>i/60);
  const tracks=root.children.filter(m=>/arm|leg/.test(m.name)).map(m=>{
    const values=times.flatMap(t=>{
      const u=(t+(m.name.endsWith('L')?0:.5))%1;
      const {x,y}=m.position;
      if(m.name.startsWith('arm')) return [x,y,-.12*Math.cos(2*Math.PI*u)];
      const swing=Math.max(0,2*u-1);
      return [x,y+.06*Math.sin(Math.PI*swing)**2,
        u<.5?.1-.4*u:-.1*Math.cos(Math.PI*swing)];
    });
    return new T.VectorKeyframeTrack(m.name+'.position',times,values);
  });
  const jump=times.flatMap(t=>[0,t<.6?4.905*t*(.6-t):0,0]);
  return {root,clips:[new T.AnimationClip('walk',1,tracks),
    new T.AnimationClip('jump',1,[new T.VectorKeyframeTrack('Robot.position',times,jump)])]};
}
