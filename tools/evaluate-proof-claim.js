#!/usr/bin/env node
'use strict';
const fs=require('fs'),{evaluateProofClaim}=require('../src/proof-claim');
const args=process.argv.slice(2);
if(!args[0]||args.length>2)throw Error('usage: node tools/evaluate-proof-claim.js CAPTURE_DIR [TRUST_JSON]');
const trust=args[1]?JSON.parse(fs.readFileSync(args[1],'utf8')):undefined;
const result=evaluateProofClaim(args[0],{trust});
console.log(JSON.stringify(result,null,2));process.exitCode=result.passed?0:2;
