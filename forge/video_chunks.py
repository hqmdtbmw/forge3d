"""Resumable, independently verifiable chunks for long canonical video timelines.

A chunk is a real lossless video export, not a simulated frame count. The
scheduler never labels reused chunks as newly rendered.
"""
from __future__ import annotations
from decimal import Decimal,localcontext
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time

import numpy as np
from . import video_timeline as video
from .camera_projection import frame as camera_frame
from .scenegraph import canonical,digest

PROTOCOL="forge.chunked-video/1"


def validate(world,p):
    keys={"protocol","source_hash","fps","start","frames","width","height","samples","cuts","chunk_frames"}
    if not isinstance(p,dict) or set(p)!=keys or p["protocol"]!=PROTOCOL or not world.world_ids() or p["source_hash"]!=world.source_hash:
        raise ValueError("invalid or unbound chunked timeline")
    fps=video.fraction(p["fps"],"fps",positive=True);start=video.fraction(p["start"],"start")
    if (not 1<=fps<=120 or type(p["frames"])!=int or not 1<=p["frames"]<=10_000_000 or
        type(p["chunk_frames"])!=int or not 1<=p["chunk_frames"]<=240 or
        any(type(p[k])!=int for k in ("width","height","samples")) or
        not 16<=p["width"]<=1024 or not 16<=p["height"]<=1024 or not 1<=p["samples"]<=64):
        raise ValueError("invalid chunked timeline budget")
    cam=world.scene_settings()["camera"];camera_frame(cam,p["width"],p["height"])
    if not isinstance(p["cuts"],list) or len(p["cuts"])>p["frames"]:raise ValueError("invalid cuts")
    last=-1
    for cut in p["cuts"]:
        if (not isinstance(cut,dict) or set(cut)!={"frame","camera"} or type(cut["frame"])!=int or
            not last<cut["frame"]<p["frames"]):raise ValueError("invalid cut order")
        camera_frame(cut["camera"],p["width"],p["height"])
        if cam==cut["camera"]:raise ValueError("redundant camera cut")
        cam=cut["camera"];last=cut["frame"]
    count=(p["frames"]+p["chunk_frames"]-1)//p["chunk_frames"]
    if count>100000:raise ValueError("chunk index budget exceeded; use larger chunks")
    return fps,start,count


def subplan(world,p,index):
    fps,start,count=validate(world,p)
    if type(index)!=int or not 0<=index<count:raise ValueError("chunk index out of range")
    first=index*p["chunk_frames"];end=min(p["frames"],first+p["chunk_frames"])
    base=world.scene_settings()["camera"];at=base;cuts=[]
    for c in p["cuts"]:
        if c["frame"]<=first:at=c["camera"]
        elif c["frame"]<end:cuts.append({"frame":c["frame"]-first,"camera":c["camera"]})
        else:break
    if at!=base:cuts.insert(0,{"frame":0,"camera":at})
    t=start+Fraction(first,1)/fps
    out={"protocol":video.PROTOCOL,"source_hash":world.source_hash,"fps":p["fps"],
         "start":[t.numerator,t.denominator],"frames":end-first,"width":p["width"],
         "height":p["height"],"samples":p["samples"],"cuts":cuts}
    video.validate(world,out,max_frames=p["chunk_frames"])
    return out


def manifest(world,p):
    _,_,count=validate(world,p)
    body={"protocol":"forge.chunk-workspace/1","plan":p,"chunks":count,"source_hash":world.source_hash}
    return dict(body,hash=digest(body))


def create(world,p,output):
    m=manifest(world,p);dest=Path(output).absolute()
    if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".forge-chunks-",dir=dest.parent) as td:
        root=Path(td)/"workspace";root.mkdir();(root/"chunks").mkdir();(root/"locks").mkdir()
        (root/"workspace.json").write_bytes(canonical(m))
        if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
        root.rename(dest)
    return m


def open_workspace(world,root,expected_hash):
    root=Path(root).resolve(strict=True);path=video.confined(root,"workspace.json")
    m=json.loads(path.read_bytes())
    if (not isinstance(expected_hash,str) or len(expected_hash)!=64 or
        m.get("hash")!=expected_hash or m!=manifest(world,m["plan"])):
        raise ValueError("workspace manifest or external anchor mismatch")
    for name in ("chunks","locks"):
        p=video.confined(root,name)
        if not p.is_dir():raise ValueError("invalid workspace directory")
    return root,m


def chunk_name(i):return f"chunk-{i:08d}"


def verify_chunk(world,blobs,root,index,*,expected_hash,ffmpeg="ffmpeg",ffprobe="ffprobe"):
    root,m=open_workspace(world,root,expected_hash);plan=subplan(world,m["plan"],index)
    folder=video.confined(root,"chunks",chunk_name(index))
    info=json.loads(video.confined(folder,"chunk.json").read_bytes())
    body={k:v for k,v in info.items() if k!="hash"}
    if (set(info)!={"protocol","index","workspace_hash","plan_hash","export_hash","hash"} or
        info.get("hash")!=digest(body) or body.get("protocol")!="forge.video-chunk/1" or
        body.get("index")!=index or body.get("plan_hash")!=digest(plan) or
        body.get("workspace_hash")!=m["hash"]):raise ValueError("chunk binding mismatch")
    export=video.confined(folder,"export")
    # A valid export from another chunk is not evidence for this chunk.
    # Bind the actual executable timeline, not only the wrapper's plan hash.
    timeline=json.loads(video.confined(export,"timeline.json").read_bytes())
    if timeline.get("plan")!=plan:
        raise ValueError("chunk timeline does not match expected subplan")
    check=video.verify_export(world,blobs,export,ffmpeg=ffmpeg,ffprobe=ffprobe,max_frames=m["plan"]["chunk_frames"])
    if check["manifest_hash"]!=body.get("export_hash"):raise ValueError("chunk export mismatch")
    return check


def render_chunk(world,blobs,root,index,*,expected_hash,blender="blender",ffmpeg="ffmpeg",ffprobe="ffprobe"):
    root,m=open_workspace(world,root,expected_hash);plan=subplan(world,m["plan"],index);name=chunk_name(index)
    dest=video.confined(root,"chunks",name)
    lock=video.confined(root,"locks",name)
    lock.mkdir()  # Exclusive. A crashed worker's lock is never stolen implicitly.
    try:
        if dest.exists():
            check=verify_chunk(world,blobs,root,index,expected_hash=expected_hash,ffmpeg=ffmpeg,ffprobe=ffprobe)
            return {"status":"verified-reuse","index":index,"verification":check}
        with tempfile.TemporaryDirectory(prefix=".forge-chunk-",dir=dest.parent) as td:
            work=Path(td)/"chunk";work.mkdir()
            result=video.export(world,blobs,plan,work/"export",blender=blender,ffmpeg=ffmpeg,
                                ffprobe=ffprobe,max_frames=m["plan"]["chunk_frames"])
            check=video.verify_export(world,blobs,work/"export",ffmpeg=ffmpeg,ffprobe=ffprobe,
                                      max_frames=m["plan"]["chunk_frames"])
            body={"protocol":"forge.video-chunk/1","index":index,"workspace_hash":m["hash"],
                  "plan_hash":digest(plan),"export_hash":check["manifest_hash"]}
            (work/"chunk.json").write_bytes(canonical(dict(body,hash=digest(body))))
            if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
            work.rename(dest)
        return {"status":"rendered","index":index,"verification":check,"video_sha256":result["video_sha256"]}
    finally:lock.rmdir()


def _duration(frames,fps):
    with localcontext() as ctx:
        ctx.prec=24
        return format(Decimal(frames*fps.denominator)/Decimal(fps.numerator),".15f")


def join(world,blobs,root,output,*,expected_hash,ffmpeg="ffmpeg",ffprobe="ffprobe",timeout=3600):
    if type(timeout) not in (int,float) or not math.isfinite(timeout) or timeout<=0:
        raise ValueError("positive join timeout required")
    root,m=open_workspace(world,root,expected_hash);fps,_,count=validate(world,m["plan"])
    dest=Path(output).absolute()
    if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter()
    with tempfile.TemporaryDirectory(prefix=".forge-chunk-join-",dir=dest.parent) as td:
        temp=Path(td);parts=[]
        for i in range(count):
            check=verify_chunk(world,blobs,root,i,expected_hash=expected_hash,ffmpeg=ffmpeg,ffprobe=ffprobe)
            folder=video.confined(root,"chunks",chunk_name(i))
            src=video.confined(folder,"export","video.mkv")
            local=temp/f"part-{i:08d}.mkv"
            try:os.link(src,local)
            except OSError:shutil.copyfile(src,local)
            n=subplan(world,m["plan"],i)["frames"]
            parts.append({"index":i,"frames":n,"export_hash":check["manifest_hash"],
                          "video_sha256":video.sha(src),"file":local.name})
        listing=temp/"list.ffconcat"
        listing.write_text("ffconcat version 1.0\n"+"".join(
            f"file {p['file']}\nduration {_duration(p['frames'],fps)}\n" for p in parts))
        result=subprocess.run([ffmpeg,"-v","error","-xerror","-nostdin","-protocol_whitelist","file,pipe",
            "-f","concat","-safe","1","-i",str(listing),"-map","0:v:0","-an","-c:v","copy","-f","matroska",
            str(temp/"video.mkv")],capture_output=True,timeout=timeout)
        if result.returncode:raise RuntimeError("concat failed: "+result.stderr.decode(errors="replace")[-2000:])
        check=verify_joined(world,blobs,root,temp/"video.mkv",m,ffmpeg=ffmpeg,ffprobe=ffprobe,timeout=timeout)
        body={"protocol":"forge.chunk-join/1","workspace_hash":m["hash"],"parts":parts,
              "video_sha256":video.sha(temp/"video.mkv"),"verification":check,
              "wall_seconds":time.perf_counter()-start,"physical_timed_instant":"FAIL","realism":"FAIL"}
        pub=temp/"published";pub.mkdir();shutil.move(temp/"video.mkv",pub/"video.mkv")
        (pub/"join.json").write_bytes(canonical(dict(body,hash=digest(body))))
        if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
        pub.rename(dest)
    return dict(body,hash=digest(body))


def verify_joined(world,blobs,root,joined,m,*,ffmpeg="ffmpeg",ffprobe="ffprobe",timeout=3600):
    """Decode the joined stream against every source frame, in bounded memory."""
    if type(timeout) not in (int,float) or not math.isfinite(timeout) or timeout<=0:
        raise ValueError("positive verification timeout required")
    p=m["plan"];fps,_,count=validate(world,p);w,h,n=p["width"],p["height"],p["frames"]
    joined=Path(joined).resolve(strict=True)
    info=subprocess.run([ffprobe,"-v","error","-protocol_whitelist","file,pipe","-show_streams",
        "-show_entries","stream=codec_type,codec_name,width,height,avg_frame_rate,time_base","-of","json",str(joined)],
        capture_output=True,timeout=min(timeout,600))
    streams=json.loads(info.stdout).get("streams",[]) if info.returncode==0 else []
    if (len(streams)!=1 or streams[0].get("codec_type")!="video" or streams[0].get("codec_name")!="ffv1" or
        (streams[0].get("width"),streams[0].get("height"))!=(w,h) or Fraction(streams[0]["avg_frame_rate"])!=fps):
        raise ValueError("joined stream mismatch")
    tick=Fraction(streams[0]["time_base"])
    cmd=[ffprobe,"-v","error","-protocol_whitelist","file,pipe","-read_intervals","%+#"+str(n+1),
         "-select_streams","v:0","-show_frames","-show_entries","frame=best_effort_timestamp_time",
         "-of","default=noprint_wrappers=1:nokey=1",str(joined)]
    with tempfile.TemporaryFile() as err:
        probe=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=err,text=True)
        def stop_probe():
            try:
                if probe.poll() is None:probe.kill()
            except ProcessLookupError:pass
        watchdog=threading.Timer(timeout,stop_probe);watchdog.daemon=True;watchdog.start()
        try:
            index=0
            for line in probe.stdout:
                if not line.strip():continue
                if index>=n or abs(Fraction(line.strip())-Fraction(index,1)/fps)>tick+Fraction(1,10**6):
                    raise ValueError("joined timestamps differ from timeline")
                index+=1
            if index!=n or probe.wait(timeout=30):raise ValueError("joined timestamp probe failed")
        finally:
            watchdog.cancel();probe.stdout.close()
            if probe.poll() is None:probe.kill();probe.wait()
    cmd=[ffmpeg,"-v","error","-xerror","-nostdin","-protocol_whitelist","file,pipe","-i",str(joined),
         "-map","0:v:0","-an","-vsync","0","-frames:v",str(n+1),"-threads","1",
         "-f","rawvideo","-pix_fmt","rgb24","-"]
    with tempfile.TemporaryFile() as err:
        proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=err)
        def stop():
            try:
                if proc.poll() is None:proc.kill()
            except ProcessLookupError:pass
        timer=threading.Timer(timeout,stop);timer.daemon=True;timer.start()
        try:
            frame_index=0
            for ci in range(count):
                folder=video.confined(Path(root).resolve(),"chunks",chunk_name(ci),"export","frames")
                for local in range(subplan(world,p,ci)["frames"]):
                    size=w*h*3;parts=[];remaining=size
                    while remaining:
                        b=proc.stdout.read(remaining)
                        if not b:break
                        parts.append(b);remaining-=len(b)
                    if remaining:raise ValueError("joined video ended early")
                    expected=video.pixels(video.confined(folder,f"frame-{local:06d}.png"),w,h)
                    actual=np.frombuffer(b"".join(parts),dtype=np.uint8).reshape(h,w,3)
                    if not np.array_equal(expected,actual):raise ValueError(f"joined frame {frame_index} differs")
                    frame_index+=1
            if proc.stdout.read(1) or proc.wait(timeout=30):raise ValueError("joined video has extra frames or failed")
        finally:
            timer.cancel();proc.stdout.close()
            if proc.poll() is None:proc.kill();proc.wait()
    return {"frames":n,"width":w,"height":h,"fps":str(fps),"pixel_exact":True,"time_base":str(tick)}


def verify_join(world,blobs,root,output,*,expected_hash,ffmpeg="ffmpeg",ffprobe="ffprobe",timeout=3600):
    root,m=open_workspace(world,root,expected_hash)
    out=Path(output).resolve(strict=True)
    data=json.loads(video.confined(out,"join.json").read_bytes())
    body={k:v for k,v in data.items() if k!="hash"}
    if (set(body)!={"protocol","workspace_hash","parts","video_sha256","verification","wall_seconds",
                    "physical_timed_instant","realism"} or body["protocol"]!="forge.chunk-join/1" or
        data.get("hash")!=digest(body) or body["workspace_hash"]!=m["hash"] or
        body["physical_timed_instant"]!="FAIL" or body["realism"]!="FAIL"):
        raise ValueError("joined manifest binding mismatch")
    _,_,count=validate(world,m["plan"])
    if len(body["parts"])!=count:raise ValueError("joined chunk count mismatch")
    for i,part in enumerate(body["parts"]):
        check=verify_chunk(world,blobs,root,i,expected_hash=expected_hash,ffmpeg=ffmpeg,ffprobe=ffprobe)
        src=video.confined(root,"chunks",chunk_name(i),"export","video.mkv")
        expected={"index":i,"frames":subplan(world,m["plan"],i)["frames"],
                  "export_hash":check["manifest_hash"],"video_sha256":video.sha(src),"file":f"part-{i:08d}.mkv"}
        if part!=expected:raise ValueError("joined chunk binding mismatch")
    joined=video.confined(out,"video.mkv")
    if video.sha(joined)!=body["video_sha256"]:raise ValueError("joined video hash mismatch")
    check=verify_joined(world,blobs,root,joined,m,ffmpeg=ffmpeg,ffprobe=ffprobe,timeout=timeout)
    if check!=body["verification"]:raise ValueError("joined verification mismatch")
    return {"verified":True,"join_hash":data["hash"],"video":check}


def main():
    import argparse
    from .dissection import DissectionJournal
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--journal",type=Path,required=True);p.add_argument("--revision",required=True)
    p.add_argument("--workspace",type=Path,required=True);p.add_argument("--workspace-hash")
    sub=p.add_subparsers(dest="action",required=True)
    init=sub.add_parser("init");init.add_argument("--plan",type=Path,required=True)
    render=sub.add_parser("render");render.add_argument("--index",type=int,required=True)
    check=sub.add_parser("verify-chunk");check.add_argument("--index",type=int,required=True)
    combine=sub.add_parser("join");combine.add_argument("--out",type=Path,required=True)
    verify=sub.add_parser("verify-join");verify.add_argument("--out",type=Path,required=True)
    p.add_argument("--blender",default="blender");p.add_argument("--timeout",type=float,default=3600,
        help="per FFmpeg/FFprobe phase timeout in seconds")
    a=p.parse_args()
    if not (a.journal/"objects").is_dir() or not (a.journal/"blobs").is_dir():p.error("existing journal required")
    if a.action!="init" and not a.workspace_hash:p.error("an externally retained workspace hash is required")
    j=DissectionJournal(a.journal);world=j.checkout(a.revision)
    if a.action=="init":r=create(world,json.loads(a.plan.read_bytes()),a.workspace)
    elif a.action=="render":r=render_chunk(world,j.blobs,a.workspace,a.index,expected_hash=a.workspace_hash,blender=a.blender)
    elif a.action=="verify-chunk":r=verify_chunk(world,j.blobs,a.workspace,a.index,expected_hash=a.workspace_hash)
    elif a.action=="join":r=join(world,j.blobs,a.workspace,a.out,expected_hash=a.workspace_hash,timeout=a.timeout)
    else:r=verify_join(world,j.blobs,a.workspace,a.out,expected_hash=a.workspace_hash,timeout=a.timeout)
    print(json.dumps(r,indent=2,sort_keys=True))


if __name__=="__main__":main()
