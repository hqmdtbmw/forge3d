// Independent Khronos glTF Validator. Install gltf-validator@2.0.0-dev.3.10
// outside the repository and expose it through NODE_PATH.
const fs = require("node:fs");
const validator = require("gltf-validator");
if (process.argv.length !== 3) {
  console.error("usage: node tools/validate-pbr-glb.cjs scene.glb");
  process.exit(2);
}
const path = process.argv[2];
validator.validateBytes(new Uint8Array(fs.readFileSync(path)), {
  uri: "scene.glb",
  maxIssues: 1000
}).then(report => {
  console.log(JSON.stringify({
    validator: report.validatorVersion,
    issues: report.issues,
    info: report.info
  }, null, 2));
  process.exitCode = report.issues.numErrors || report.issues.numWarnings ? 1 : 0;
}).catch(error => {
  console.error(error);
  process.exitCode = 2;
});
