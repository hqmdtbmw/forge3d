#!/usr/bin/env python3
"""Report physical-proof prerequisites; never attest hardware or a pass."""
import argparse,glob,hashlib,json,os,shutil,sys
from pathlib import Path

def inspect(env=None,devices=None,which=None):
    env=os.environ if env is None else env
    devices=glob.glob("/dev/video*") if devices is None else devices
    which=shutil.which if which is None else which
    display=bool(env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"))
    tools={n:bool(which(n)) for n in ("ffmpeg","ffprobe","node")}
    blockers=[]
    if not display:blockers.append("no graphical display session detected")
    if not devices:blockers.append("no V4L2 camera device detected")
    for n,ok in tools.items():
        if not ok:blockers.append("missing "+n)
    blockers.extend(("native-pixel screen calibration not verified",
      "independent exposure-end/trigger clock synchronization not verified",
      "no fresh raw optical recording or independent reviewer signature"))
    return {"protocol":"forge.physical-preflight/1","display_session_detected":display,
      "v4l2_candidates":list(devices),"tools":tools,"blockers":blockers,
      "physical_verified":False,"timed_instant":"FAIL","realism":"FAIL",
      "note":"Device presence alone cannot establish a physical proof."}

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);a=p.parse_args()
    result=inspect()
    if a.out:
        if a.out.exists():raise FileExistsError(a.out)
        a.out.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
    return 2 if result["blockers"] else 0
if __name__=="__main__":raise SystemExit(main())
