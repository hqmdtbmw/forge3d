'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {evaluateProofClaim}=require('../src/proof-claim');
test('a missing physical capture cannot be certified by a score',()=>{
 const r=evaluateProofClaim(require('os').tmpdir());
 assert.equal(r.passed,false);
 assert.equal(r.gates.physics,false);
 assert.equal(r.gates.optical_timing,false);
});
