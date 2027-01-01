import fs from 'node:fs';
import assert from 'node:assert/strict';
import validator from 'gltf-validator';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import * as T from 'three';

const bytes=fs.readFileSync(process.argv[2]);
const report=await validator.validateBytes(new Uint8Array(bytes));
assert.equal(report.issues.numErrors,0,JSON.stringify(report.issues.messages));
const {scene,animations}=await new GLTFLoader().parseAsync(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),'');
assert.deepEqual(animations.map(a=>a.name),['walk','jump']);
const robot=scene.getObjectByName('Robot');
assert.equal(robot.children.length,6);
for(const [name,width,height,color] of [["head",78,54,0xffa33d],["body",90,83,0x3280c9],["armL",29,77,0xffa33d],["armR",29,77,0xffa33d],["legL",37,82,0x326080],["legR",37,82,0x326080]]){
  const part=robot.getObjectByName(name);
  const size=new T.Box3().setFromObject(part,true).getSize(new T.Vector3());
  assert.ok(Math.abs(size.x-width*1.6/232)<1e-5 && Math.abs(size.y-height*1.6/232)<1e-5 && size.z>0);
  assert.equal(part.material.color.getHex(),color);
}
const visor=robot.getObjectByName('headMark0');
assert.equal(visor.parent.name,'head');
assert.equal(visor.material.color.getHex(),0x152a44);
assert.ok(visor.position.z>0);
const mixer=new T.AnimationMixer(scene);
let samples=0;
for(const clip of animations){
  mixer.stopAllAction();
  mixer.clipAction(clip).play();
  for(let i=0;i<120;i++){
    const t=i/120;
    mixer.setTime(t);
    const box=new T.Box3().setFromObject(robot,true);
    assert.ok(box.min.y>=-1e-5 && box.max.y<2.3 && box.min.x>-1.3 && box.max.x<1.3);
    const expected=clip.name==='jump' && t<.6?9.81*t*(.6-t)/2:0;
    assert.ok(Math.abs(box.min.y-expected)<.0004);
    const feet=['legL','legR'].map(n=>new T.Box3().setFromObject(robot.getObjectByName(n),true));
    assert.ok(!feet[0].intersectsBox(feet[1]));
    samples++;
  }
}
console.log({bytes:bytes.length,samples,errors:report.issues.numErrors,warnings:report.issues.numWarnings});
