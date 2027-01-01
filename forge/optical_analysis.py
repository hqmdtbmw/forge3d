"""Analyze independently recorded physical-screen footage, without attesting it.

A hardware-synchronized timestamp CSV and trigger record are required. Video
container timestamps and software requestAnimationFrame are not substitutes.
This tool emits *candidate* observations only; #41 still requires independent
review, raw evidence and the pinned #21/#26 signature chain.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageChops, ImageStat


def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()


def _integer(x, name, minimum=0):
    if type(x) is not int or x<minimum:raise ValueError("invalid "+name)
    return x


def _rectify(corners, screen_size, camera_size):
    if (not isinstance(corners,list) or len(corners)!=4 or
        any(not isinstance(p,list) or len(p)!=2 for p in corners)):
        raise ValueError("four screen corners required: TL, TR, BR, BL")
    src=np.asarray(corners,dtype=float)
    if not np.isfinite(src).all():raise ValueError("invalid screen corners")
    cw,ch=camera_size;w,h=screen_size
    if (np.any(src[:,0]<0) or np.any(src[:,0]>=cw) or np.any(src[:,1]<0) or np.any(src[:,1]>=ch)):
        raise ValueError("screen corners outside camera frame")
    cross=[]
    for i in range(4):
        a,b,c=src[i],src[(i+1)%4],src[(i+2)%4]
        u,v=b-a,c-b;cross.append(u[0]*v[1]-u[1]*v[0])
    if not (min(cross)>0 or max(cross)<0):raise ValueError("screen quad must be convex")
    dst=[(0,0),(w-1,0),(w-1,h-1),(0,h-1)]
    mat=[];rhs=[]
    for (x,y),(u,v) in zip(dst,src):
        mat.extend(([x,y,1,0,0,0,-u*x,-u*y],[0,0,0,x,y,1,-v*x,-v*y]))
        rhs.extend((u,v))
    try: coeff=np.linalg.solve(np.asarray(mat),np.asarray(rhs))
    except np.linalg.LinAlgError as exc:raise ValueError("degenerate screen calibration") from exc
    if not np.isfinite(coeff).all():raise ValueError("invalid perspective transform")
    a,b,c,d,e,f,g,h=coeff
    # Rectification must not invent screen pixels by upscaling a distant
    # camera view. Check local sampling at corners and centre.
    for x,y in [*dst,((w-1)/2,(h-1)/2)]:
        den=g*x+h*y+1
        if abs(den)<1e-12:raise ValueError("singular screen projection")
        u=(a*x+b*y+c)/den;v=(d*x+e*y+f)/den
        jac=np.array([[(a-g*u)/den,(b-h*u)/den],[(d-g*v)/den,(e-h*v)/den]])
        if np.linalg.svd(jac,compute_uv=False).min()<1-1e-6:
            raise ValueError("camera undersamples the screen; no upscaled proof")
    return tuple(float(x) for x in coeff)


def _match(screen, target, rect):
    x,y,w,h=rect
    crop=screen.crop((x,y,x+w,y+h))
    diff=ImageChops.difference(crop.convert("RGB"),target.convert("RGB"))
    for top in range(0,h,64):
        for left in range(0,w,64):
            tile=diff.crop((left,top,min(w,left+64),min(h,top+64)))
            if sum(ImageStat.Stat(tile).mean)/3>10:return False
    return True


def analyze_frames(frames, timestamps, target, calibration, trigger, camera_size):
    """Analyze exposure-end timestamps in the externally synchronized clock.

    Returns actual rectified screen images, not reconstructed scene pixels.
    The caller must preserve raw footage and independently validate calibration.
    """
    if calibration.get("protocol")!="forge.optical-calibration/1" or trigger.get("protocol")!="forge.optical-trigger/1":
        raise ValueError("calibrated optical and hardware-trigger records required")
    if not isinstance(trigger.get("run_id"),str) or not trigger["run_id"].strip():
        raise ValueError("run ID required")
    size=calibration["screen_size"];rect=calibration["scene_rect"]
    if (not isinstance(size,list) or len(size)!=2 or
        any(type(v) is not int or v<2 for v in size)):
        raise ValueError("invalid screen dimensions")
    if (not isinstance(rect,list) or len(rect)!=4 or any(type(v) is not int for v in rect)
        or min(rect)<0 or rect[2:]!=list(target.size) or rect[0]+rect[2]>size[0]
        or rect[1]+rect[3]>size[1] or size[0]*size[1]-rect[2]*rect[3]<256):
        raise ValueError("scene must fit at full size with room for clock/log")
    hold=_integer(calibration["settle_window_ns"],"settle window",100_000_000)
    max_gap=_integer(calibration["max_frame_gap_ns"],"maximum frame gap",1)
    exposure=_integer(calibration["exposure_ns"],"exposure",1)
    sync=_integer(trigger["sync_uncertainty_ns"],"sync uncertainty")
    t0=_integer(trigger["trigger_ns"],"trigger",1)
    if not isinstance(trigger.get("clock_id"),str) or not trigger["clock_id"].strip():
        raise ValueError("external clock ID required")
    if not timestamps or any(type(t) is not int or t<=0 for t in timestamps):
        raise ValueError("invalid hardware timestamps")
    gaps=[b-a for a,b in zip(timestamps,timestamps[1:])]
    if not gaps or min(gaps)<=0 or max(gaps)>max_gap:
        raise ValueError("hardware timestamps are not continuous")
    coeff=_rectify(calibration["screen_corners"],size,camera_size)
    first=None;settled=None;first_img=None;settled_img=None;streak=None;pre=0;n=0
    for n,frame in enumerate(frames,1):
        if n>len(timestamps):raise ValueError("more frames than hardware timestamps")
        if frame.size!=tuple(camera_size):raise ValueError("camera frame dimensions changed")
        ts=timestamps[n-1]
        screen=frame.convert("RGB").transform(tuple(size),Image.Transform.PERSPECTIVE,coeff,
                         resample=Image.Resampling.BICUBIC)
        correct=_match(screen,target,rect)
        if ts<t0:
            pre+=1
            if correct:raise ValueError("target already visible before the trigger")
            continue
        if correct:
            if first is None:first,first_img=ts,screen.copy()
            if streak is None:streak=ts
            if settled is None and ts-streak>=hold:
                settled,settled_img=ts,screen.copy()
        else:
            streak=None;settled=None;settled_img=None
    if n!=len(timestamps):raise ValueError("fewer frames than hardware timestamps")
    if pre<2 or first is None or settled is None:
        raise ValueError("missing pre-trigger baseline or stable correct screen")
    uncertainty=max(gaps)+exposure+sync
    return {"trigger_ns":t0,"first_ns":first,"settled_ns":settled,
            "uncertainty_ns":uncertainty,"clock_id":trigger["clock_id"],
            "frames":n,"baseline_frames":pre,"scene_rect":rect,
            "first_image":first_img,"settled_image":settled_img}


def _timestamps(path):
    with Path(path).open(newline="",encoding="utf-8") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=["frame_index","exposure_end_ns"]:
            raise ValueError("CSV needs frame_index,exposure_end_ns")
        rows=list(reader)
    out=[]
    for i,r in enumerate(rows):
        if int(r["frame_index"])!=i:raise ValueError("nonconsecutive frame indices")
        out.append(int(r["exposure_end_ns"]))
    return out


def video_frames(path, ffmpeg="ffmpeg", ffprobe="ffprobe"):
    """Decode local video in presentation order; timestamps come from hardware CSV."""
    path=Path(path).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in {".mkv",".mp4",".mov",".avi"}:
        raise ValueError("expected a local recorded video")
    probe=subprocess.run([ffprobe,"-v","error","-protocol_whitelist","file,pipe",
        "-select_streams","v:0","-show_entries","stream=width,height","-of","json",str(path)],
        capture_output=True,text=True,check=True)
    streams=json.loads(probe.stdout)["streams"]
    if len(streams)!=1:raise ValueError("expected one selected video stream")
    w,h=streams[0]["width"],streams[0]["height"]
    if not 1<=w<=16384 or not 1<=h<=16384 or w*h>64_000_000:
        raise ValueError("video dimensions outside decoder budget")
    def generate():
        with tempfile.TemporaryFile() as err:
            p=subprocess.Popen([ffmpeg,"-v","error","-protocol_whitelist","file,pipe","-noautorotate","-i",str(path),
                "-map","0:v:0","-vsync","0","-f","rawvideo","-pix_fmt","rgb24","pipe:1"],
                stdout=subprocess.PIPE,stderr=err)
            try:
                need=w*h*3
                while True:
                    data=p.stdout.read(need)
                    if not data:break
                    while len(data)<need:
                        more=p.stdout.read(need-len(data))
                        if not more:raise ValueError("truncated decoded video frame")
                        data+=more
                    yield Image.frombytes("RGB",(w,h),data)
                if p.wait()!=0:
                    err.seek(0);raise ValueError("video decode failed: "+err.read(4096).decode(errors="replace"))
            finally:
                if p.poll() is None:p.kill();p.wait()
                p.stdout.close()
    return (w,h),generate()


def analyze(video,timestamps,calibration,trigger,target,out,*,ffmpeg="ffmpeg",ffprobe="ffprobe"):
    paths=[Path(p).resolve(strict=True) for p in (video,timestamps,calibration,trigger,target)]
    video,timestamps,calibration,trigger,target=paths
    out=Path(out).absolute()
    if out.exists():raise FileExistsError(out)
    input_hashes={k:sha(p) for k,p in zip(("video","timestamps","calibration","trigger","target"),paths)}
    config=json.loads(calibration.read_text())
    hardware=json.loads(trigger.read_text())
    times=_timestamps(timestamps)
    camera_size,frames=video_frames(video,ffmpeg,ffprobe)
    try:
        with Image.open(target) as expected:
            result=analyze_frames(frames,times,expected,config,hardware,camera_size)
    finally:
        frames.close()
    if input_hashes!={k:sha(p) for k,p in zip(("video","timestamps","calibration","trigger","target"),paths)}:
        raise ValueError("optical input changed during analysis")
    out.parent.mkdir(parents=True,exist_ok=True)
    temp=Path(tempfile.mkdtemp(prefix=".optical-",dir=out.parent))
    try:
        first=result.pop("first_image");settled=result.pop("settled_image")
        first.save(temp/"first.png");settled.save(temp/"settled.png")
        report={"protocol":"forge.optical-analysis-unattested/1","physical_verified":False,
            **result,"inputs":input_hashes,
            "captures":{"first.png":sha(temp/"first.png"),"settled.png":sha(temp/"settled.png")},
            "run_id":hardware.get("run_id"),
            "note":"Independent evaluator must verify raw optical data, calibration, clocks, logs and freshness."}
        (temp/"analysis.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
        if out.exists():raise FileExistsError(out)
        temp.rename(out)
    except BaseException:
        shutil.rmtree(temp,ignore_errors=True);raise
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("video","timestamps","calibration","trigger","target","out"):
        p.add_argument("--"+k,required=True,type=Path)
    p.add_argument("--ffmpeg",default="ffmpeg");p.add_argument("--ffprobe",default="ffprobe")
    a=p.parse_args()
    try:
        print(analyze(a.video,a.timestamps,a.calibration,a.trigger,a.target,a.out,
                      ffmpeg=a.ffmpeg,ffprobe=a.ffprobe));return 0
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        print(json.dumps({"physical_verified":False,"error":str(exc)}));return 1

if __name__=="__main__":raise SystemExit(main())
