'use strict';
// Check the actual generated page's script, not just the server's JS syntax.
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const path=require('node:path'),vm=require('node:vm');
const src=fs.readFileSync(path.join(__dirname,'../tools/scan-proof-station.js'),'utf8');
const literal=/const page=([`][\s\S]*?[`])\.replace\('TOKEN',token\)/.exec(src);
test('station emits syntactically valid browser JavaScript',()=>{
 assert.ok(literal,'station page template not found');
 const page=vm.runInNewContext(literal[1]);
 const script=/<script>([\s\S]*?)<\/script>/.exec(page);
 assert.ok(script);assert.doesNotThrow(()=>new vm.Script(script[1]));
});
test('full-size scene and evidence panel remain separate',()=>{
 assert.ok(literal);const page=vm.runInNewContext(literal[1]);
 assert.match(page,/#frame\{width:1920px;height:1080px/);
 assert.match(page,/grid-template-columns:1920px 500px/);
 for(const id of ['frame','clock','elapsed','log','arm','go','cancel','wall-start','wall-end'])assert.ok(page.includes('id="'+id+'"'));
 assert.match(page,/devicePixelRatio===1/);assert.match(page,/a.scrollHeight<=a.clientHeight/);
});
