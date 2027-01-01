import test from 'node:test';
import assert from 'node:assert/strict';
import {compile,parts} from './character.js';

function sample(){
  const data=new Uint8Array(64*64*4);
  const rect=(x,y,w,h,color)=>{
    for(let i=x;i<x+w;i++) for(let j=y;j<y+h;j++) data.set([color,0,0,255],4*(64*j+i));
  };
  rect(26,2,12,10,100);
  rect(22,15,20,20,120);
  rect(15,16,5,17,140);
  rect(44,16,5,17,160);
  rect(23,38,8,24,180);
  rect(33,38,8,24,200);
  return {width:64,height:64,data,rect};
}

test('different proportions and colors drive the mesh and both clips',()=>{
  const {root,clips}=compile(sample());
  assert.equal(root.getObjectByName('armR').material.color.getHex(),160*65536);
  assert.equal(root.children.length,6);
  assert.deepEqual(clips.map(c=>c.name),['walk','jump']);
});

test('reject merged limbs, ambiguous textures and missing parts',()=>{
  const joined=sample();
  joined.rect(30,44,4,6,200);
  assert.throws(()=>parts(joined),/outline/);
  const detailed=sample();
  detailed.rect(26,2,6,10,0);
  assert.throws(()=>parts(detailed),/surface/);
  const empty=sample();
  empty.data.fill(0);
  assert.throws(()=>parts(empty),/six/);
});

test('preserve a contrasting inset visor as a moving head detail',()=>{
  const image=sample();
  image.rect(29,6,6,2,20);
  const head=compile(image).root.getObjectByName('head');
  assert.equal(head.children.length,1);
  const visor=head.children[0];
  assert.equal(visor.material.color.getHex(),20*65536);
  assert.ok(visor.position.z>0);
});
