"""Rebuild the fixture, compare against raw OBJ wall faces and time live input."""

import argparse
import json
import platform
import shutil
import tempfile
from pathlib import Path
from time import perf_counter

from playwright.sync_api import sync_playwright

from .world import build, fixture


def walls(source):
    # Independent OBJ reader. No knowledge of cube groupings or compiler palette.
    vertices = []
    for line in source.read_text().splitlines():
        tag, *fields = line.split()
        if tag == "v":
            vertices.append(tuple(map(float, fields)))
        else:
            x, y, z = zip(*(vertices[int(i)-1] for i in fields))
            if min(y) == max(y):
                continue
            side = min(x) == max(x)
            u, v = (x, z) if side else (z, x)
            yield [side, u[0], min(v), max(v)]


COMPARE = """faces => {
  function raw(x,z,dx,dz){
    let best=Infinity, side;
    for(const face of faces){
      const vertical=face[0];
      const t=(face[1]-(vertical?x:z))/(vertical?dx:dz);
      if(t<=0 || t>=best) continue;
      const v=vertical?z+t*dz:x+t*dx;
      if(v>=face[2] && v<=face[3]){best=t;side=vertical;}
    }
    if(!Number.isFinite(best)) throw Error("open reference");
    return [best,side];
  }
  let changed=0, pixels=0;
  for(const [a,b,r] of [[1.5,1.5,.08],[3.7,2.1,1.2],[7.1,12.6,2.5],
                        [8.4,240.6,-1.43],[goal[0]+.5,goal[1]+.5,3.61]]){
    draw(a,b,r,raw);
    const ref=new Uint32Array(image.data.buffer.slice(0));
    draw(a,b,r);
    const actual=new Uint32Array(image.data.buffer);
    for(let k=0;k<ref.length;k++) changed+=ref[k]!==actual[k];
    pixels+=ref.length;
  }
  return {changed,pixels};
}"""

TIME = """async () => {
  reset();
  keys.add("ArrowUp");
  const times=[];
  for(let i=0;i<=180;i++){
    await new Promise(requestAnimationFrame);
    times.push(performance.now());
    if(i===30){keys.clear();keys.add("ArrowRight");}
  }
  keys.clear();
  const intervals=times.slice(1).map((t,i)=>t-times[i]).sort((a,b)=>a-b);
  if(x<=1.5 || angle===0) throw Error("input failed");
  return {fps:180000/(times[180]-times[0]), p95_ms:intervals[170]};
}"""


def run(out, export=False):
    src = out / "course.obj"
    with src.open("w") as f:
        f.writelines(fixture())
    t = perf_counter()
    build(src, out)
    report = {"compile_s": perf_counter()-t, "machine": platform.machine(),
              "bytes": {p: (out / p).stat().st_size for p in ("course.obj", "world.json", "play.html")}}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--disable-gpu"])
        report["chromium"] = browser.version
        page = browser.new_page()
        page.set_content((out / "play.html").read_text())
        faces = list(walls(src))
        report.update(page.evaluate(COMPARE, faces))
        # Compare exactly the same replay views while throttled without timing
        # the slow source oracle as part of the interactive frame loop.
        replay = """() => [[1.5,1.5,.08],[3.7,2.1,1.2],[7.1,12.6,2.5],
                         [8.4,240.6,-1.43],[goal[0]+.5,goal[1]+.5,3.61]]
                         .map(p=>{draw(...p);return canvas.toDataURL()})"""
        baseline = page.evaluate(replay)
        report.update(page.evaluate(TIME))
        session = page.context.new_cdp_session(page)
        session.send("Emulation.setCPUThrottlingRate", {"rate": 4})
        report["cpu_throttle_4x"] = page.evaluate(TIME)
        report["same_throttled_frames"] = baseline == page.evaluate(replay)
        session.send("Emulation.setCPUThrottlingRate", {"rate": 1})
        if export:
            import base64
            for eye, offset in (("left", -.032), ("right", .032)):
                data = page.evaluate("""offset => {
                  draw(1.5,1.5+offset,0);
                  return canvas.toDataURL().split(',')[1];
                }""", offset)
                (out / f"{eye}.png").write_bytes(base64.b64decode(data))
            for i in range(48):
                data = page.evaluate("""i=>{
                  canvas.width=960; canvas.height=540;
                  draw(1.5+i/18,1.5,.1+i/60);
                  return canvas.toDataURL().split(',')[1];
                }""", i)
                (out / f"frame{i:03}.png").write_bytes(base64.b64decode(data))
        browser.close()
    report["local_pass"] = (report["changed"] == 0 and report["fps"] >= 30
                            and report["p95_ms"] <= 1000/30
                            and report["bytes"]["play.html"] <= 5_000_000)
    slow = report["cpu_throttle_4x"]
    report["stress_pass"] = (report["local_pass"] and report["same_throttled_frames"]
                             and slow["fps"] >= 30
                             and slow["p95_ms"] <= 1000/30)
    report["cheap_device_verified"] = False
    print(json.dumps(report, indent=2))
    return report["stress_pass"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", type=Path, help="new directory for source, player and PNG sequence")
    args = parser.parse_args()
    if args.export:
        args.export.mkdir()
        passed = run(args.export, True)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            passed = run(Path(tmp))
    raise SystemExit(0 if passed else 1)
