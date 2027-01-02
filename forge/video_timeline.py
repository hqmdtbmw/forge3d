"""Editable canonical-world timeline to lossless, independently decoded video.

The first profile is silent FFV1/Matroska. It preserves RGB pixels exactly;
it does not claim realtime export, a physical device pass or visual realism.
"""
from __future__ import annotations
from contextlib import ExitStack
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import time
import threading
import zipfile

import numpy as np
from PIL import Image

from . import blender_pbr
from .camera_projection import frame as camera_frame
from .kernel_transactions import commit,replay
from .persistent_pbr import PersistentRenderer
from .scenegraph import canonical,digest
from .world_runtime import evaluate_world

PROTOCOL="forge.video-timeline/1"


def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()


def confined(root,*parts):
    root=Path(root).resolve(strict=True);path=root
    for part in parts:
        if not isinstance(part,str) or Path(part).name!=part or part in (".",".."):
            raise ValueError("invalid artifact path")
        path=path/part
        if path.is_symlink():raise ValueError("linked artifact path")
    if not path.resolve().is_relative_to(root):raise ValueError("artifact outside export")
    return path


def fraction(pair,label,*,positive=False):
    if (not isinstance(pair,list) or len(pair)!=2 or any(type(v)!=int for v in pair) or
        pair[1]<=0 or abs(pair[0])>10**12 or pair[1]>10**9):
        raise ValueError("invalid "+label+" rational")
    value=Fraction(*pair)
    if [value.numerator,value.denominator]!=pair or value<0 or (positive and value==0):
        raise ValueError("noncanonical "+label+" rational")
    return value


def validate(graph,plan,*,max_frames=240):
    if type(max_frames)!=int or not 1<=max_frames<=10000:raise ValueError("invalid frame budget")
    keys={"protocol","source_hash","fps","start","frames","width","height","samples","cuts"}
    if not isinstance(plan,dict) or set(plan)!=keys or plan["protocol"]!=PROTOCOL:
        raise ValueError("invalid timeline plan")
    if not graph.world_ids() or plan["source_hash"]!=graph.source_hash:
        raise ValueError("timeline requires its pinned canonical world")
    fps=fraction(plan["fps"],"fps",positive=True);start=fraction(plan["start"],"start")
    if not 1<=fps<=120 or type(plan["frames"])!=int or not 1<=plan["frames"]<=max_frames:
        raise ValueError("timeline exceeds frame or fps budget")
    if (any(type(plan[k])!=int for k in ("width","height","samples")) or
        not 16<=plan["width"]<=1024 or not 16<=plan["height"]<=1024 or not 1<=plan["samples"]<=64):
        raise ValueError("invalid render budget")
    camera=graph.scene_settings()["camera"]
    camera_frame(camera,plan["width"],plan["height"])
    if not isinstance(plan["cuts"],list) or len(plan["cuts"])>plan["frames"]:
        raise ValueError("invalid cuts")
    previous=-1
    for cut in plan["cuts"]:
        if not isinstance(cut,dict) or set(cut)!={"frame","camera"}:
            raise ValueError("invalid cut")
        index=cut["frame"]
        if type(index)!=int or not previous<index<plan["frames"]:
            raise ValueError("cuts must be unique, sorted, and in range")
        camera_frame(cut["camera"],plan["width"],plan["height"])
        if cut["camera"]==camera:raise ValueError("cut does not change camera")
        camera=cut["camera"];previous=index
    return fps,start


def frame_graph(graph,plan,index,*,max_frames=240):
    fps,start=validate(graph,plan,max_frames=max_frames)
    if type(index)!=int or not 0<=index<plan["frames"]:raise ValueError("frame outside timeline")
    ids=graph.world_ids();world=graph.outputs[0]
    t=start+Fraction(index,1)/fps
    camera=graph.scene_settings()["camera"]
    for cut in plan["cuts"]:
        if cut["frame"]>index:break
        camera=cut["camera"]
    patches=[{"op":"set","node":world,"path":["params","time_seconds"],"value":float(t)}]
    current=graph.nodes[ids["camera"]].spec()["params"]
    patches.extend({"op":"set","node":ids["camera"],"path":["params",key],"value":value}
                   for key,value in sorted(camera.items()) if value!=current[key])
    result=commit(graph,patches,expected_source_hash=graph.source_hash)
    return result.graph,result.receipt,[t.numerator,t.denominator]


def pixels(path,width,height):
    if path.is_symlink() or not path.is_file():raise ValueError("missing or linked frame")
    with Path(path).open("rb") as f:
        header=f.read(25)
    if len(header)<25 or header[:8]!=b"\x89PNG\r\n\x1a\n" or header[24]!=8:
        raise ValueError("frame must be an 8-bit PNG")
    with Image.open(path) as im:
        if im.format!="PNG" or im.mode not in ("RGB","RGBA"):
            raise ValueError("frame must be an 8-bit RGB/RGBA PNG")
        if im.size!=(width,height):raise ValueError("frame resolution mismatch")
        a=np.asarray(im.convert("RGBA")).copy()
    if np.any(a[:,:,3]!=255):raise ValueError("lossless RGB profile cannot discard alpha")
    return a[:,:,:3].copy()


def encode(frames,output,fps,ffmpeg):
    cmd=[ffmpeg,"-v","error","-xerror","-nostdin","-protocol_whitelist","file,pipe",
         "-framerate",str(fps),"-start_number","0","-i",str(frames/"frame-%06d.png"),
         "-map","0:v:0","-an","-c:v","ffv1","-level","3","-pix_fmt","bgr0",
         "-threads","2","-f","matroska",str(output)]
    result=subprocess.run(cmd,capture_output=True,timeout=600)
    if result.returncode:raise RuntimeError("FFV1 encoding failed: "+result.stderr.decode(errors="replace")[-2000:])


def verify_video(root,plan,*,ffmpeg="ffmpeg",ffprobe="ffprobe"):
    video=confined(root,"video.mkv");fps=Fraction(*plan["fps"]);w,h=plan["width"],plan["height"];n=plan["frames"]
    if video.is_symlink() or not video.is_file():raise ValueError("missing or linked video")
    if video.stat().st_size>n*w*h*6+1024*1024:raise ValueError("video exceeds lossless size budget")
    cmd=[ffprobe,"-v","error","-protocol_whitelist","file,pipe",
         "-read_intervals","%+#"+str(n+1),"-show_streams","-show_frames","-show_entries",
         "stream=codec_type,codec_name,width,height,avg_frame_rate,time_base:frame=best_effort_timestamp_time",
         "-of","json",str(video)]
    p=subprocess.run(cmd,capture_output=True,timeout=600)
    if p.returncode:raise ValueError("ffprobe failed")
    info=json.loads(p.stdout);streams=info.get("streams",[]);frames=info.get("frames",[])
    if (len(streams)!=1 or streams[0].get("codec_type")!="video" or streams[0].get("codec_name")!="ffv1" or
        (streams[0].get("width"),streams[0].get("height"))!=(w,h) or
        Fraction(streams[0]["avg_frame_rate"])!=fps or len(frames)!=n):
        raise ValueError("video stream properties mismatch")
    tick=Fraction(streams[0]["time_base"])
    for i,f in enumerate(frames):
        pts=Fraction(f["best_effort_timestamp_time"])
        if abs(pts-Fraction(i,1)/fps)>tick+Fraction(1,10**6):
            raise ValueError("video frame timestamp mismatch")
    cmd=[ffmpeg,"-v","error","-xerror","-nostdin","-protocol_whitelist","file,pipe","-i",str(video),
         "-map","0:v:0","-an","-vsync","0","-frames:v",str(n+1),"-threads","1","-f","rawvideo","-pix_fmt","rgb24","-"]
    with tempfile.TemporaryFile() as err:
        p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=err)
        def stop():
            try:
                if p.poll() is None:p.kill()
            except ProcessLookupError:pass
        watchdog=threading.Timer(600,stop);watchdog.daemon=True;watchdog.start()
        try:
            for i in range(n):
                size=w*h*3;parts=[];remaining=size
                while remaining:
                    b=p.stdout.read(remaining)
                    if not b:break
                    parts.append(b);remaining-=len(b)
                if remaining:raise ValueError("decoded video ended early")
                ref=pixels(confined(root,"frames",f"frame-{i:06d}.png"),w,h)
                decoded=np.frombuffer(b"".join(parts),dtype=np.uint8).reshape(h,w,3)
                if not np.array_equal(ref,decoded):raise ValueError(f"decoded video differs at frame {i}")
            if p.stdout.read(1):raise ValueError("decoded video has extra frames")
            if p.wait(timeout=30):raise ValueError("video decode failed")
        finally:
            watchdog.cancel()
            p.stdout.close()
            if p.poll() is None:p.kill();p.wait()
    return {"codec":"ffv1","frames":n,"width":w,"height":h,"fps":str(fps),
            "time_base":str(tick),"pixel_exact":True}


def export(graph,blobs,plan,output,*,blender="blender",ffmpeg="ffmpeg",ffprobe="ffprobe",max_frames=240):
    fps,_=validate(graph,plan,max_frames=max_frames)
    started=time.perf_counter()
    dest=Path(output).absolute()
    if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".forge-video-",dir=dest.parent) as td:
        root=Path(td)/"result";(root/"frames").mkdir(parents=True);(root/"receipts").mkdir()
        rows=[]
        with ExitStack() as stack:
            renderer=stack.enter_context(PersistentRenderer(blender=blender))
            for i in range(plan["frames"]):
                if renderer.jobs>=renderer.max_jobs:
                    stack.close()
                    renderer=stack.enter_context(PersistentRenderer(blender=blender))
                g,txn,t=frame_graph(graph,plan,i,max_frames=max_frames)
                work=Path(td)/"render"
                receipt=renderer.render(g,blobs,work,width=plan["width"],height=plan["height"],samples=plan["samples"])
                image=root/"frames"/f"frame-{i:06d}.png"
                shutil.move(str(work/"canonical.png"),image)
                (root/"receipts"/f"frame-{i:06d}.json").write_bytes(canonical(receipt))
                pixels(image,plan["width"],plan["height"])
                rows.append({"frame":i,"time":t,"world_hash":g.source_hash,"transaction":txn,
                             "png_sha256":sha(image),"render_receipt_hash":digest(receipt)})
                shutil.rmtree(work)
        rendered=time.perf_counter()
        encode(root/"frames",root/"video.mkv",fps,ffmpeg)
        encoded=time.perf_counter()
        check=verify_video(root,plan,ffmpeg=ffmpeg,ffprobe=ffprobe)
        verified=time.perf_counter()
        body={"protocol":"forge.video-export/1","plan":plan,"frames":rows,"video_sha256":sha(root/"video.mkv"),
              "video_check":check,"audio":"none","timing":{"render_seconds":rendered-started,
              "encode_seconds":encoded-rendered,"decode_verify_seconds":verified-encoded,
              "before_manifest_publish_seconds":verified-started},
              "physical_timed_instant":"FAIL","realism":"FAIL"}
        (root/"timeline.json").write_bytes(canonical(dict(body,manifest_hash=digest(body))))
        if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
        root.rename(dest)
    return dict(body,manifest_hash=digest(body))


def verify_export(graph,blobs,root,*,ffmpeg="ffmpeg",ffprobe="ffprobe",max_frames=240):
    root=Path(root).resolve(strict=True)
    manifest=confined(root,"timeline.json")
    data=json.loads(manifest.read_bytes());body={k:v for k,v in data.items() if k!="manifest_hash"}
    if (set(data)!={"protocol","plan","frames","video_sha256","video_check","audio",
                   "physical_timed_instant","realism","manifest_hash","timing"} or
        data.get("protocol")!="forge.video-export/1" or digest(body)!=data.get("manifest_hash") or
        data.get("audio")!="none" or data.get("physical_timed_instant")!="FAIL" or data.get("realism")!="FAIL"):
        raise ValueError("timeline manifest hash mismatch")
    plan=data["plan"];validate(graph,plan,max_frames=max_frames)
    video=confined(root,"video.mkv")
    if video.stat().st_size>plan["frames"]*plan["width"]*plan["height"]*6+1024*1024:
        raise ValueError("video exceeds lossless size budget")
    if len(data["frames"])!=plan["frames"] or sha(video)!=data["video_sha256"]:
        raise ValueError("video inventory mismatch")
    for i,row in enumerate(data["frames"]):
        expected,txn,t=frame_graph(graph,plan,i,max_frames=max_frames)
        if (set(row)!={"frame","time","world_hash","transaction","png_sha256","render_receipt_hash"} or
            row["frame"]!=i or row["time"]!=t or row["transaction"]!=txn or row["world_hash"]!=expected.source_hash):
            raise ValueError("frame semantic replay mismatch")
        if sha(confined(root,"frames",f"frame-{i:06d}.png"))!=row["png_sha256"]:
            raise ValueError("frame hash mismatch")
        receipt=json.loads(confined(root,"receipts",f"frame-{i:06d}.json").read_bytes())
        projection=evaluate_world(expected,blobs=blobs).projection
        with tempfile.TemporaryDirectory(prefix="forge-video-plan-check-") as td:
            work=Path(td)/"plan"
            staged=blender_pbr.stage(projection,blobs,work,width=plan["width"],
                                     height=plan["height"],samples=plan["samples"])
            if (digest(receipt)!=row["render_receipt_hash"] or
                receipt.get("protocol")!="forge.blender-persistent-render/1" or
                receipt["source_hash"]!=expected.source_hash or receipt["projection_hash"]!=projection.source_hash or
                receipt["plan_hash"]!=staged["hash"] or
                receipt["worker"]["images"]["canonical.png"]!=row["png_sha256"]):
                raise ValueError("frame render receipt mismatch")
            (work/"worker.json").write_bytes(canonical(receipt["worker"]))
            shutil.copyfile(confined(root,"frames",f"frame-{i:06d}.png"),work/"canonical.png")
            _,projection_check=blender_pbr.verify_worker_result(staged,work)
            if projection_check!=receipt["projection_check"]:
                raise ValueError("frame camera verification mismatch")

    check=verify_video(root,plan,ffmpeg=ffmpeg,ffprobe=ffprobe)
    if check!=data["video_check"]:raise ValueError("video verification mismatch")
    return {"verified":True,"manifest_hash":data["manifest_hash"],"video":check,
            "physical_timed_instant":"FAIL","realism":"FAIL"}


def bundle(graph,blobs,root,output,*,max_bytes=256*1024*1024,max_frames=240):
    """Package editable source closure and verified frame/video outputs, without extracting."""
    from .dissection_assets import archive_graph
    from .scenegraph_edits import graph_document
    if type(max_bytes)!=int or max_bytes<1:raise ValueError("invalid bundle budget")
    root=Path(root).resolve(strict=True)
    verified=verify_export(graph,blobs,root,max_frames=max_frames)
    catalog=archive_graph(graph,(),blobs)
    data=json.loads(confined(root,"timeline.json").read_bytes())
    files={"timeline.json":confined(root,"timeline.json"),"video.mkv":confined(root,"video.mkv")}
    for i in range(data["plan"]["frames"]):
        for folder,ext in (("frames","png"),("receipts","json")):
            name=f"frame-{i:06d}.{ext}";files[folder+"/"+name]=confined(root,folder,name)
    for h,size in catalog["objects"].items():files["source/objects/"+h]=blobs.verify(h,size)
    inline={"source/scene.json":canonical(graph_document(graph)),"source/catalog.json":canonical(catalog)}
    if sum(p.stat().st_size for p in files.values())+sum(map(len,inline.values()))>max_bytes:
        raise ValueError("uncompressed video bundle exceeds artifact budget")
    dest=Path(output).absolute()
    if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".forge-video-bundle-",dir=dest.parent) as td:
        tmp=Path(td)/"bundle.zip"
        with zipfile.ZipFile(tmp,"w",allowZip64=True) as z:
            def info(name,compressed):
                x=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
                x.external_attr=0o100644<<16;x.compress_type=zipfile.ZIP_DEFLATED if compressed else zipfile.ZIP_STORED
                return x
            for name,raw in sorted(inline.items()):z.writestr(info(name,True),raw)
            for name,path in sorted(files.items()):
                with z.open(info(name,name.endswith(".json")), "w",force_zip64=True) as out, path.open("rb") as src:
                    shutil.copyfileobj(src,out,1024*1024)
        if tmp.stat().st_size>max_bytes:raise ValueError("video bundle exceeds artifact budget")
        with zipfile.ZipFile(tmp) as z:
            if set(z.namelist())!=set(files)|set(inline) or len(z.namelist())!=len(files)+len(inline):
                raise ValueError("video bundle inventory mismatch")
            for name,raw in inline.items():
                if z.read(name)!=raw:raise ValueError("video bundle source mismatch")
            for name,path in files.items():
                h=hashlib.sha256()
                with z.open(name) as src:
                    for block in iter(lambda:src.read(1024*1024),b""):h.update(block)
                if h.hexdigest()!=sha(path):raise ValueError("video bundle file mismatch")
        if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
        tmp.rename(dest)
    return {"sha256":sha(dest),"bytes":dest.stat().st_size,"source_hash":graph.source_hash,
            "manifest_hash":verified["manifest_hash"],"verified":True}


def restore_bundle(archive,destination,*,max_bytes=256*1024*1024,max_frames=240,ffmpeg="ffmpeg",ffprobe="ffprobe"):
    """Restore a bounded bundle without extractall, then verify its source and video."""
    from .dissection import DissectionJournal
    from .dissection_assets import verify_catalog
    from .scenegraph import compile_graph
    dest=Path(destination).absolute()
    if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
    if (type(max_bytes)!=int or max_bytes<1 or type(max_frames)!=int or
        not 1<=max_frames<=10000):raise ValueError("invalid bundle budget")
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".forge-video-restore-",dir=dest.parent) as td:
        root=Path(td)/"restored";root.mkdir()
        journal=DissectionJournal(root/"journal");out=root/"export";out.mkdir()
        with zipfile.ZipFile(archive) as z:
            entries=z.infolist();names=[x.filename for x in entries]
            if (len(names)!=len(set(names)) or len(names)>100000+2*max_frames+4 or
                sum(x.file_size for x in entries)>max_bytes or
                any(x.is_dir() or x.flag_bits&1 or stat.S_ISLNK(x.external_attr>>16) or
                    x.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) for x in entries)):
                raise ValueError("invalid or oversized video bundle")
            required={"source/scene.json","source/catalog.json","timeline.json","video.mkv"}
            if not required<=set(names):raise ValueError("incomplete video bundle")
            scene=compile_graph(z.read("source/scene.json").decode())
            catalog=json.loads(z.read("source/catalog.json"));manifest=json.loads(z.read("timeline.json"))
            plan=manifest["plan"];validate(scene,plan,max_frames=max_frames)
            if (not isinstance(catalog,dict) or not isinstance(catalog.get("objects"),dict) or
                any(len(h)!=64 or any(c not in "0123456789abcdef" for c in h) or
                    type(n)!=int or n<0 for h,n in catalog["objects"].items())):
                raise ValueError("invalid source catalog")
            expected=set(required)
            for i in range(plan["frames"]):
                expected.update((f"frames/frame-{i:06d}.png",f"receipts/frame-{i:06d}.json"))
            expected.update("source/objects/"+h for h in catalog["objects"])
            if set(names)!=expected:raise ValueError("unexpected video bundle inventory")
            for h,size in catalog["objects"].items():
                name="source/objects/"+h
                if z.getinfo(name).file_size!=size:raise ValueError("source object size mismatch")
                temp=Path(td)/"object"
                with z.open(name) as src,temp.open("wb") as target:shutil.copyfileobj(src,target,1024*1024)
                journal.blobs.put_file(temp,h,size);temp.unlink()
            verify_catalog(scene,catalog,journal.blobs)
            for name in sorted(expected-{"source/scene.json","source/catalog.json"}-
                               {"source/objects/"+h for h in catalog["objects"]}):
                target=out/name;target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(name) as src,target.open("wb") as f:shutil.copyfileobj(src,f,1024*1024)
        check=verify_export(scene,journal.blobs,out,ffmpeg=ffmpeg,ffprobe=ffprobe,max_frames=max_frames)
        revision=journal.create(scene)
        (root/"restore.json").write_bytes(canonical({"protocol":"forge.video-restore/1",
            "revision":revision,"source_hash":scene.source_hash,"verification":check}))
        if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
        root.rename(dest)
    return {"revision":revision,"source_hash":scene.source_hash,"verification":check}


def main():
    import argparse
    from .dissection import DissectionJournal
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--journal",type=Path);p.add_argument("--revision")
    p.add_argument("--plan",type=Path);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--restore-bundle",type=Path,help="restore and verify an editable bundle into a new directory")
    p.add_argument("--verify",action="store_true",help="verify an existing export instead of rendering")
    p.add_argument("--blender",default="blender");p.add_argument("--max-frames",type=int,default=240)
    a=p.parse_args()
    if a.restore_bundle:
        if a.journal or a.revision or a.plan or a.verify:p.error("restore does not take journal/revision/plan/verify")
        print(json.dumps(restore_bundle(a.restore_bundle,a.out,max_frames=a.max_frames),indent=2,sort_keys=True));return
    if not a.journal or not a.revision or not a.plan:p.error("journal, revision and plan are required")
    if not (a.journal/"objects").is_dir() or not (a.journal/"blobs").is_dir():
        p.error("existing journal required")
    j=DissectionJournal(a.journal);graph=j.checkout(a.revision);plan=json.loads(a.plan.read_bytes())
    if a.verify:
        existing=json.loads(confined(a.out.resolve(strict=True),"timeline.json").read_bytes())
        if existing["plan"]!=plan:raise ValueError("verification plan differs from exported plan")
        result=verify_export(graph,j.blobs,a.out,max_frames=a.max_frames)
    else:
        if plan.get("source_hash")!=graph.source_hash:raise ValueError("plan source mismatch")
        result=export(graph,j.blobs,plan,a.out,blender=a.blender,max_frames=a.max_frames)
    print(json.dumps(result,indent=2,sort_keys=True))


if __name__=="__main__":main()
