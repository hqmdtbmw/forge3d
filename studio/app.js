import * as T from 'three';
import {GLTFExporter} from 'three/addons/exporters/GLTFExporter.js';
import {compile} from './character.js';

const $=id=>document.getElementById(id);
const renderer=new T.WebGLRenderer({canvas:$('view'),alpha:true,antialias:true,preserveDrawingBuffer:true});
renderer.setSize(384,384,false);
const scene=new T.Scene(), camera=new T.OrthographicCamera(-1.3,1.3,1.3,-1.3,.1,10);
camera.position.set(0,1,4);
const light=new T.DirectionalLight(0xfff2de,2);
light.position.set(3,5,4);
scene.add(light,new T.HemisphereLight(0xf8ffff,0x8394b2,1.8));
// Warm the material pipeline during studio startup, before any upload.
const warm=new T.Mesh(new T.BoxGeometry(),new T.MeshStandardMaterial());
scene.add(warm);
renderer.compile(scene,camera);
scene.remove(warm);
warm.geometry.dispose();
warm.material.dispose();
let dirty=false;
let asset,mixer,mode='walk',serial=0;
const clock=new T.Clock();
function draw(){
  const delta=Math.min(clock.getDelta(),.05);
  if(!dirty && (!mixer || mode==='rest')) return;
  dirty=false;
  if(mixer) mixer.update(delta);
  renderer.render(scene,camera);
}
renderer.setAnimationLoop(draw);
function motion(name){
  mixer.stopAllAction();
  dirty=true; mode=name;
  if(name!=='rest') mixer.clipAction(asset.clips.find(c=>c.name===name)).play();
}
async function load(file){
  const id=++serial;
  $('save').disabled=true;
  dirty=true;
  if(asset) {
    scene.remove(asset.root);
    asset.root.traverse(m=>{if(m.isMesh){m.geometry.dispose();m.material.dispose();}});
    asset=mixer=null;
  }
  try{
    const bitmap=await createImageBitmap(file);
    if(id!==serial){bitmap.close();return;}
    const {width,height}=bitmap;
    if(width*height>2048**2){bitmap.close();throw Error('Maximum 4 megapixels');}
    const ctx=new OffscreenCanvas(width,height).getContext('2d');
    ctx.drawImage(bitmap,0,0);bitmap.close();
    asset=compile(ctx.getImageData(0,0,width,height));
    mixer=new T.AnimationMixer(asset.root);
    scene.add(asset.root);
    motion('walk');
    $('save').disabled=false;
    $('state').value='Walking · six parts';
  }catch(error){if(id===serial) $('state').value=error.message;}
}
$('file').onchange=e=>load(e.target.files[0]);
$('demo').onclick=()=>load(sample());
$('command').oninput=e=>{
  if(!asset) return;
  const text=e.target.value.trim().toLowerCase();
  if(['walk','jump','rest'].includes(text)) motion(text);
  else if(/^turn -?\d{1,3}$/.test(text)) asset.root.rotation.y=Number(text.slice(5))*Math.PI/180;
  else return;
  dirty=true; $('state').value=text;
};
$('save').onclick=async()=>{
  const current=asset, prior=mode;
  motion('rest');
  const copy=current.root.clone();
  motion(prior);
  const bytes=await new GLTFExporter().parseAsync(copy,{binary:true,animations:current.clips});
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([bytes],{type:'model/gltf-binary'}));
  link.download='robot.glb'; link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),10000);
};

function sample(){
  const c=new OffscreenCanvas(256,256), ctx=c.getContext('2d');
  for(const [x,y,w,h,color] of [[89,12,78,54,'#ffa33d'],[83,72,90,83,'#3280c9'],
    [48,75,29,77,'#ffa33d'],[179,75,29,77,'#ffa33d'],
    [87,162,37,82,'#326080'],[132,162,37,82,'#326080']]){
    ctx.fillStyle=color;ctx.beginPath();ctx.roundRect(x,y,w,h,6);ctx.fill();
  }
  ctx.fillStyle='#152a44';ctx.fillRect(104,30,48,14);
  return c;
}
