"""Capture a real backend via a local Chromium compositor, with visible evidence.

No rendering is simulated. A command must create a NEW full-size PNG plus its
.receipt.json. Chromium frames are sampled, so measured first-visible times are
upper bounds for a virtual compositor, never physical-screen measurements.
"""
from __future__ import annotations
import argparse
import asyncio
import base64
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import re
import subprocess
import threading
import time
from urllib.parse import urlparse

from PIL import Image, ImageChops, ImageStat
from .world_assets import file_hash
from .world_graph import digest
from .world_bench import stats

ROOT = Path(__file__).resolve().parents[1]
COLORS = {"build-first": (10, 200, 90), "build-settled": (11, 119, 221),
          "edit-first": (230, 120, 10), "edit-settled": (171, 72, 223)}
X, Y = 24, 64

def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

HTML = r"""<!doctype html><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;background:#14171b;color:#e9edf2;font:14px monospace}
#mark{position:absolute;left:24px;top:16px;width:32px;height:32px;background:#45505b}
#title{position:absolute;left:68px;top:23px;font-weight:bold}
#scene{position:absolute;left:24px;top:64px;display:none;image-rendering:auto}
#side{position:absolute;top:16px;left:__SIDE__px;width:520px;font-size:12px;line-height:1.35}
#side pre{white-space:pre-wrap;overflow-wrap:anywhere;margin:4px 0 10px}
.label{color:#a8b8ca;font-size:11px;letter-spacing:.06em}
#foot{position:absolute;top:__FOOT__px;left:24px;width:__WIDTH__px;white-space:pre-wrap;overflow-wrap:anywhere}
</style><div id="mark"></div><div id="title">FORGE / iBOGin Labs / live capture</div>
<img id="scene"><div id="side">
<div class="label">ELAPSED · UTC</div><pre id="clock"></pre>
<div class="label">START / END UTC</div><pre id="times"></pre>
<div class="label">COMMAND · RUN · MODE</div><pre id="cmd"></pre>
<div class="label">INPUT SHA256</div><pre id="input"></pre>
<div class="label">OUTPUT SHA256</div><pre id="output"></pre>
<div class="label">GATES</div><pre id="gates"></pre>
<div class="label">RUN LOG</div><pre id="log"></pre></div>
<div id="foot"></div><script>
const W=__W__,H=__H__, marks={"build-first":"rgb(10,200,90)",
"build-settled":"rgb(11,119,221)","edit-first":"rgb(230,120,10)",
"edit-settled":"rgb(171,72,223)"};
let stage="idle", run=0, start=0, busy=false, wanted="", triggerTimes={};
const el=id=>document.getElementById(id);
function now(){return performance.timeOrigin+performance.now()}
function clock(){el("clock").textContent=(start?((now()-start)/1000).toFixed(3):"0.000")+" s\n"+new Date().toISOString()}
setInterval(clock,50);clock();
function mark(s){stage=s;el("mark").style.background=marks[s]||"#45505b"}
window.stage=()=>stage;
window.go=async (phase,n)=>{
 if(busy)throw Error("busy");busy=true;run=n;wanted=phase;mark("waiting");
 el("scene").style.display="none";el("scene").removeAttribute("src");
 const stamp=now();start=stamp;triggerTimes[phase+"-"+n]=stamp;
 const r=await fetch("/trigger",{method:"POST",headers:{"Content-Type":"application/json"},
 body:JSON.stringify({phase,run:n,trigger_epoch_ms:stamp})});
 if(!r.ok)throw Error(await r.text());return stamp;
};
async function poll(){
 try{
  const s=await (await fetch("/state",{cache:"no-store"})).json();
  el("times").textContent=(s.start_utc||"pending")+"\n"+(s.end_utc||"pending");
  el("cmd").textContent=JSON.stringify(s.command||[])+"\nrun "+s.run+" / process-cold";
  el("input").textContent=s.input_sha256||"pending";
  el("output").textContent=s.output_sha256||"pending";
  el("gates").textContent=s.gates||"pending";
  el("log").textContent=(s.log||[]).join("\n");
  el("foot").textContent=s.note||"Full-resolution output only. Virtual compositor; not a physical display.";
  if(s.error && busy && s.run===run && s.phase===wanted){mark("failed");busy=false;el("foot").textContent=s.error;return}
  if(s.ready && busy && s.run===run && s.phase===wanted){
    busy=false;const img=el("scene");img.width=W;img.height=H;
    img.src="/image?run="+run+"&phase="+s.phase+"&sha="+s.output_sha256;
    await img.decode();img.style.display="block";mark(s.phase+"-first");
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    mark(s.phase+"-settled");window.lastPresentation={phase:s.phase,run,epoch_ms:now()};
  }
 }catch(e){el("foot").textContent="Capture error: "+e}
 finally{setTimeout(poll,100)}
}poll();
</script>"""

def make_html(w, h):
    return (HTML.replace("__SIDE__", str(w+48)).replace("__FOOT__", str(h+80))
            .replace("__WIDTH__", str(w)).replace("__W__", str(w)).replace("__H__", str(h)))

class Session:
    def __init__(self, config, output):
        self.config, self.output = config, Path(output).absolute()
        self.output.mkdir(parents=True, exist_ok=False)
        self.lock = threading.Lock()
        self.state = {"run": 0, "ready": False, "log": []}
        self.history = []
        self.busy = False
        self.input = Path(config["graph"]).absolute()
        self.input_sha = file_hash(self.input / "graph.json")[0]

    def trigger(self, phase, run, stamp):
        with self.lock:
            if self.busy or phase not in ("build", "edit") or run < 1:
                raise ValueError("invalid or concurrent trigger")
            if phase == "edit" and not any(x["phase"]=="build" and x["run"]==run and x.get("ready")
                                          for x in self.history):
                raise ValueError("edit requires successful build for same run")
            dest = self.output / f"run-{run:04d}"
            dest.mkdir(exist_ok=True)
            image = dest / (phase + ".png")
            if image.exists():
                raise ValueError("refuse reused output")
            repl = {"{out}": str(image), "{graph}": str(self.input), "{run}": str(run)}
            cmd = [str(x) for x in self.config[phase+"_command"]]
            for k,v in repl.items():
                cmd = [x.replace(k,v) for x in cmd]
            if not cmd:
                raise ValueError("empty command")
            s = {"phase": phase, "run": run, "ready": False, "start_utc": utc(),
                 "trigger_epoch_ms": stamp, "command": cmd, "input_sha256": self.input_sha,
                 "log": ["trigger received", "starting fresh backend process"],
                 "note": "Full-resolution output only. Virtual compositor; not a physical display."}
            self.state = s
            self.busy = True
            threading.Thread(target=self._run, args=(s, image, cmd), daemon=True).start()

    def _run(self, s, image, cmd):
        try:
            challenge = self.config.get("collector_challenge")
            if challenge:
                # #21 owns the process receipt and signature protocol. It is an
                # explicit dependency for attested runs, never silently bypassed.
                from .capture_run import capture as process_capture, store_receipt
                r = process_capture(cmd, self.output, image.relative_to(self.output),
                                    f"world-{s['run']}-{s['phase']}",
                                    self.config.get("timeout_seconds", 1800), challenge)
                pin = store_receipt(r, self.output / "process-receipts")
                s["process_receipt_sha256"] = pin
                if r["status"] != "ok":
                    raise ValueError("attested backend process: "+r["status"])
            else:
                with image.with_suffix(".stdout.log").open("wb") as log:
                    p = subprocess.run(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
                if p.returncode:
                    raise ValueError("backend exit "+str(p.returncode))
            if file_hash(self.input / "graph.json")[0] != self.input_sha:
                raise ValueError("input graph changed during capture")
            with Image.open(image) as im:
                if im.size != (self.config["width"], self.config["height"]):
                    raise ValueError("output is not requested full resolution")
                im.verify()
            sha, size = file_hash(image)
            receipt = json.loads(image.with_suffix(".receipt.json").read_text())
            if receipt["output_sha256"] != sha:
                raise ValueError("output receipt hash mismatch")
            if receipt["input_root"] != json.loads((self.input/"graph.json").read_text())["root"]:
                raise ValueError("input root mismatch")
            if receipt["resolution"] != [self.config["width"], self.config["height"]]:
                raise ValueError("receipt resolution mismatch")
            gates = ("native backend: FAIL (external reference)" if not receipt.get("native_forge_backend")
                     else "native backend: reported; independent review required")
            gates += "\nrealism: UNREVIEWED\npaired AI: UNVERIFIED\n20-run visual cohorts: UNVERIFIED"
            with self.lock:
                s.update(ready=True, end_utc=utc(), output_sha256=sha, output_bytes=size,
                         image=str(image), receipt=receipt, gates=gates)
                s["log"] += ["backend exit 0", "PNG dimensions and SHA256 verified",
                             "scene root "+receipt["render_root"],
                             "edit check "+str(bool(receipt.get("edit_check")))]
        except Exception as e:
            with self.lock:
                s.update(error=repr(e), end_utc=utc(), ready=False)
                s["log"].append("FAIL "+repr(e))
        finally:
            with self.lock:
                self.history.append(dict(s))
                self.busy = False

    def snapshot(self):
        with self.lock:
            return dict(self.state)

def handler(session, width, height):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def reply(self, code, body, typ):
            self.send_response(code)
            self.send_header("Content-Type", typ)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/":
                return self.reply(200, make_html(width, height).encode(), "text/html; charset=utf-8")
            if path == "/state":
                return self.reply(200, json.dumps(session.snapshot()).encode(), "application/json")
            if path == "/image":
                s = session.snapshot()
                if s.get("ready"):
                    return self.reply(200, Path(s["image"]).read_bytes(), "image/png")
            return self.reply(404, b"not found", "text/plain")
        def do_POST(self):
            if self.path != "/trigger":
                return self.reply(404, b"not found", "text/plain")
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if size > 4096: raise ValueError("request too large")
                d = json.loads(self.rfile.read(size))
                session.trigger(d["phase"], int(d["run"]), float(d["trigger_epoch_ms"]))
                self.reply(200, b"ok", "text/plain")
            except Exception as e:
                self.reply(400, repr(e).encode(), "text/plain")
    return Handler

def match_frame(path, expected, phase):
    """Check full scene pixels as well as the compositor phase marker."""
    with Image.open(path) as im, Image.open(expected) as ref:
        im = im.convert("RGB")
        marker = im.getpixel((36, 28))
        label = min(COLORS, key=lambda k: sum((a-b)**2 for a,b in zip(marker,COLORS[k])))
        if not label.startswith(phase) or sum((a-b)**2 for a,b in zip(marker,COLORS[label])) > 1800:
            return None
        w,h = ref.size
        if im.width < X+w or im.height < Y+h:
            return None
        crop = im.crop((X,Y,X+w,Y+h))
        err = sum(ImageStat.Stat(ImageChops.difference(crop,ref.convert("RGB"))).mean)/3
        return {"phase": label, "mean_absolute_rgb_error": err} if err <= 10 else None

def encode_capture(root, rows):
    """Encode recorded compositor frames; repeated frames preserve elapsed time."""
    root=Path(root)
    if len(rows)<2 or any(r["epoch_s"] is None for r in rows):
        raise ValueError("timestamped frames required")
    lines=["ffconcat version 1.0"]
    for i,r in enumerate(rows):
        rel=Path(r["file"])
        if rel.parent != Path("frames") or not re.fullmatch(r"[0-9]{7}\.jpg", rel.name):
            raise ValueError("invalid frame path")
        lines.append("file '" + str(rel) + "'")
        if i+1<len(rows):
            dt=rows[i+1]["epoch_s"]-r["epoch_s"]
            if dt<=0: raise ValueError("non-monotonic capture timestamps")
            lines.append("duration %.6f" % dt)
    lines.append("file '" + str(rows[-1]["file"]) + "'")
    manifest=root/"frames.ffconcat"
    manifest.write_text("\n".join(lines)+"\n")
    out=root/"capture.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","concat","-safe","0","-i",str(manifest),
                    "-vf","fps=30,format=yuv420p","-c:v","libx264","-crf","16",
                    "-movflags","+faststart","-n",str(out)],check=True)
    return {"sha256":file_hash(out)[0],"bytes":out.stat().st_size,
            "note":"30 fps container; repeated frames preserve recorded elapsed time"}

async def capture(config, out, runs, chromium, video=False):
    from playwright.async_api import async_playwright
    if runs < 1: raise ValueError("positive runs required")
    w,h = int(config["width"]), int(config["height"])
    session = Session(config, out)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(session,w,h))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    frames = session.output / "frames"
    frames.mkdir()
    frame_rows = []
    triggers = {}
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(executable_path=chromium, headless=True,
                                               args=["--no-sandbox"])
            page = await browser.new_page(viewport={"width": w+600, "height": max(h+130, 900)},
                                          device_scale_factor=1)
            cdp = await page.context.new_cdp_session(page)
            async def frame(ev):
                await cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
                idx = len(frame_rows)
                path = frames / f"{idx:07d}.jpg"
                data=base64.b64decode(ev["data"])
                path.write_bytes(data)
                frame_rows.append({"file": str(path.relative_to(session.output)),
                                   "sha256": __import__("hashlib").sha256(data).hexdigest(),
                                   "epoch_s": ev["metadata"].get("timestamp")})
            cdp.on("Page.screencastFrame", frame)
            await page.goto(f"http://127.0.0.1:{server.server_port}/")
            await cdp.send("Page.startScreencast", {"format":"jpeg", "quality":95, "everyNthFrame":6})
            for n in range(1,runs+1):
                for phase in ("build", "edit"):
                    stamp = await page.evaluate("([p,n])=>window.go(p,n)", [phase,n])
                    triggers[(n,phase)] = stamp
                    await page.wait_for_function("s=>window.stage()===s || window.stage()==='failed'",
                                                 arg=phase+"-settled", timeout=1800000)
                    if await page.evaluate("window.stage()") == "failed":
                        raise RuntimeError("backend failed; inspect output logs")
                    await page.screenshot(path=str(session.output / f"run-{n:04d}"/(phase+"-settled.png")))
                    await page.wait_for_timeout(500)
            await cdp.send("Page.stopScreencast")
            await browser.close()
    finally:
        server.shutdown()
    history = session.history
    measurements = []
    for r in history:
        phase, n = r["phase"], r["run"]
        expected = r.get("image")
        hits = {}
        if expected:
            start = triggers[(n,phase)]
            stop = min((t for t in triggers.values() if t > start), default=float("inf"))
            for f in frame_rows:
                epoch = f["epoch_s"]
                if epoch is None or not start <= epoch*1000 < stop: continue
                m = match_frame(session.output / f["file"], expected, phase)
                if m:
                    label = m["phase"].split("-")[1]
                    if label not in hits:
                        hits[label] = dict(m, elapsed_ms=epoch*1000-triggers[(n,phase)],
                                           frame=f["file"])
                if "first" in hits and "settled" in hits: break
        # A settled frame is also a correct frame, but sampling may miss first.
        first = hits.get("first") or hits.get("settled")
        measurements.append({"run":n,"phase":phase,"first":first,"settled":hits.get("settled"),
                             "output_sha256":r.get("output_sha256"),
                             "trigger_epoch_ms":triggers[(n,phase)]})
    summary = {}
    for phase in ("build","edit"):
        for point in ("first","settled"):
            values = [r[point]["elapsed_ms"] for r in measurements
                      if r["phase"] == phase and r[point]]
            s=stats(values)
            if s and len(values)<20:
                s.update(p95_ms=None,p99_ms=None,note="fewer than 20 observed runs")
            summary[phase+"_"+point] = s
    frame_manifest_sha256=digest(frame_rows)
    encoded=encode_capture(session.output,frame_rows) if video else None
    report = {"protocol":"forge.virtual-capture/1","device":"headless Chromium virtual compositor",
              "physical_display_verified":False,"mode":"fresh backend process; OS cache uncontrolled",
              "sampling":"CDP everyNthFrame=6; first observed is an upper bound, not physical display latency",
              "resolution":[w,h],"runs":runs,"measurements":measurements,"summary":summary,
              "frame_manifest_sha256":frame_manifest_sha256,"video":encoded,
              "events":history,"proof_passed":False,
              "reason":"requires independent realism, physical display/device, paired AI, warm cohorts and all gates"}
    report["sha256"] = digest(report)
    (session.output / "capture.json").write_text(json.dumps(report,indent=2)+"\n")
    (session.output / "frames.json").write_text(json.dumps(frame_rows,indent=2)+"\n")
    return report

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--encode-video", action="store_true")
    a = p.parse_args()
    report = asyncio.run(capture(json.loads(Path(a.config).read_text()), a.out, a.runs,
                                 a.chromium, a.encode_video))
    print(json.dumps({"summary":report["summary"],"proof_passed":report["proof_passed"]},indent=2))

if __name__ == "__main__":
    main()
