"""Extend the #26 signed world proof with kernel/camera/optical timing gates.

This module never creates or signs evidence. check_kernel is a structural
check only; verify_signed requires the independent #21/#26 verification chain.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import statistics
from .kernel_transactions import commit, camera_cut
from .scenegraph import compile_graph
from .semantic_domains import PARTS

COHORTS=("cold_build","warm_build","cold_edit","warm_edit","cold_camera","warm_camera")


def _sha(path):
    h=hashlib.sha256();size=0
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block);size+=len(block)
    return h.hexdigest(),size


def _asset(root,files,name):
    if not isinstance(name,str) or not name or name not in files:
        raise ValueError("missing evidence file")
    p=PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or "\\" in name:
        raise ValueError("unsafe evidence path")
    root=Path(root).resolve(strict=True)
    path=(root/str(p)).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("evidence outside bundle")
    spec=files[name]
    if _sha(path)!=(spec["sha256"],spec["bytes"]):
        raise ValueError("evidence hash mismatch: "+name)
    return path


def _stats(values):
    a=sorted(values);p=lambda q:a[math.ceil(q*len(a))-1]
    return {"min_ms":a[0],"median_ms":statistics.median(a),"p95_ms":p(.95),
            "p99_ms":p(.99),"max_ms":a[-1]}


def _image_check(output,capture,rect,size):
    from PIL import Image,ImageChops,ImageStat
    if (not isinstance(rect,list) or len(rect)!=4 or any(type(v) is not int for v in rect)
            or min(rect)<0 or rect[2:]!=size):
        raise ValueError("capture must contain the complete output at native size")
    x,y,w,h=rect
    with Image.open(output) as ref, Image.open(capture) as image:
        if list(ref.size)!=size or x+w>image.width or y+h>image.height:
            raise ValueError("cropped or wrong-resolution capture")
        if image.width*image.height-w*h<256:
            raise ValueError("no space for visible clock/log")
        diff=ImageChops.difference(ref.convert("RGB"),image.crop((x,y,x+w,y+h)).convert("RGB"))
        mae=sum(ImageStat.Stat(diff).mean)/3
        # A global mean alone can hide a missing small object.
        for top in range(0,h,64):
            for left in range(0,w,64):
                tile=diff.crop((left,top,min(w,left+64),min(h,top+64)))
                if sum(ImageStat.Stat(tile).mean)/3>10:
                    raise ValueError("captured scene has a failing 64px tile")
    if mae>10:
        raise ValueError("captured scene differs from full output")
    return mae


def check_kernel(bundle, root):
    """Structural checks; a pass here alone is never a physical release pass."""
    files=bundle["files"]
    cache={}
    def path(name):
        if name not in cache:cache[name]=_asset(root,files,name)
        return cache[name]
    from .scenegraph import _pairs
    read=lambda name:json.loads(path(name).read_text(),object_pairs_hook=_pairs)
    m=read(bundle["kernel_capture"])
    if m.get("protocol")!="forge.kernel-visible/1":
        raise ValueError("unsupported kernel capture protocol")
    source=path(m["source_file"])
    if _sha(source)[0]!=bundle["input_sha256"]:
        raise ValueError("kernel source is not the pinned proof input")
    graph=compile_graph(source.read_text())
    if not graph.world_ids() or graph.source_hash!=m["source_hash"]:
        raise ValueError("kernel source revision mismatch")
    part=m["edited_part"]
    if part not in graph.nodes or graph.nodes[part].kind not in PARTS:
        raise ValueError("edit must identify a separate semantic part")
    edit=commit(graph,m["edit_patches"],expected_source_hash=graph.source_hash).graph
    if edit.nodes[part].content_hash==graph.nodes[part].content_hash:
        raise ValueError("part edit has no effect")
    if any(edit.nodes[k].content_hash!=n.content_hash for k,n in graph.nodes.items()
           if n.kind in PARTS|{"instance"} and k not in {part,graph.nodes[part].inputs[0]}):
        raise ValueError("part edit changed another part or instance")
    inst=graph.nodes[part].inputs[0]
    allowed={inst,*graph.nodes[inst].inputs}
    if any(k not in edit.nodes or (n.spec()!=edit.nodes[k].spec() and k not in allowed)
           for k,n in graph.nodes.items()):
        raise ValueError("part edit changed unrelated source state")
    reachable=set();todo=[part]
    while todo:
        k=todo.pop()
        if k not in reachable:
            reachable.add(k);todo.extend(edit.nodes[k].inputs)
    if any(k not in reachable or edit.nodes[k].kind not in
           {"sphere","box","cylinder","union","intersection","difference","material"}
           for k in set(edit.nodes)-set(graph.nodes)):
        raise ValueError("part edit added unrelated source state")
    if edit.scene_settings()!=graph.scene_settings():
        raise ValueError("part edit changed camera or environment")
    cut=camera_cut(graph,m["camera"]).graph
    old=graph.scene_settings()["camera"];new=cut.scene_settings()["camera"]
    if old["position"]==new["position"] and old["look_at"]==new["look_at"]:
        raise ValueError("camera proof must change viewpoint")
    if any(cut.nodes[k].content_hash!=n.content_hash for k,n in graph.nodes.items() if n.kind in PARTS):
        raise ValueError("camera cut changed a semantic part")
    if set(bundle["cohorts"])!=set(COHORTS[:4]) or set(m["camera_cohorts"])!=set(COHORTS[4:]):
        raise ValueError("incomplete build/edit/camera cohorts")
    cohorts={**bundle["cohorts"],**m["camera_cohorts"]}
    size=bundle["resolution"]
    if len(size)!=2 or any(type(n) is not int or n<1 for n in size):
        raise ValueError("invalid resolution")
    seen_ids=set();seen_names=set();seen_media=set();summary={}
    observations=m["observations"]
    for cohort in COHORTS:
        runs=cohorts[cohort]
        if not isinstance(runs,list) or len(runs)<20:
            raise ValueError("at least 20 physical runs required: "+cohort)
        first=[];settled=[];first_upper=[];settled_upper=[]
        expected=edit if cohort.endswith("edit") else cut if cohort.endswith("camera") else graph
        for r in runs:
            ident=r["run_id"]
            if ident in seen_ids or ident not in observations:
                raise ValueError("duplicate or missing run observation")
            seen_ids.add(ident);obs=observations[ident]
            if (r["input_sha256"]!=bundle["input_sha256"] or
                r["profile_sha256"]!=bundle["profile_sha256"] or
                obs["source_hash"]!=expected.source_hash):
                raise ValueError("run source/profile/revision mismatch")
            for name in (r["output"],r["capture"],r["log"],obs["settled_capture"],obs["trace"],obs["raw_capture"]):
                path(name)
                if name in seen_names:raise ValueError("reused run evidence: "+name)
                seen_names.add(name)
            for name in (r["capture"],obs["settled_capture"],obs["raw_capture"]):
                sha=files[name]["sha256"]
                if sha in seen_media:raise ValueError("replayed capture bytes")
                seen_media.add(sha)
            t0,t1,t2=(r[k] for k in ("trigger_ns","first_ns","settled_ns"))
            if any(type(t) is not int for t in (t0,t1,t2)) or not 0<t0<=t1<=t2:
                raise ValueError("invalid physical timing")
            log=read(r["log"]);trace=read(obs["trace"])
            from datetime import datetime
            try:
                start=datetime.fromisoformat(log["start_utc"].replace("Z","+00:00"))
                end=datetime.fromisoformat(log["end_utc"].replace("Z","+00:00"))
                if start.utcoffset() is None or end.utcoffset() is None or end<start:
                    raise ValueError("run log needs ordered timezone-aware wall times")
            except (KeyError,TypeError,AttributeError) as exc:
                raise ValueError("run log lacks wall-clock timestamps") from exc
            if (not isinstance(log.get("command"),list) or not log["command"] or
                not all(isinstance(v,str) and v for v in log["command"]) or
                not isinstance(log.get("gates"),dict) or not log["gates"] or
                not all(v is True for v in log["gates"].values())):
                raise ValueError("run log lacks command or passing gate results")
            if (log.get("run_id")!=ident or log.get("output_sha256")!=files[r["output"]]["sha256"]
                or log.get("cache_mode")!=cohort.split("_")[0]
                or log.get("input_sha256")!=bundle["input_sha256"]
                or log.get("source_hash")!=expected.source_hash
                or any(log.get(k)!=r[k] for k in ("trigger_ns","first_ns","settled_ns"))):
                raise ValueError("run log does not bind timing and output")
            required={"protocol":"forge.optical-timing/1","method":"optical-display/1",
                      "run_id":ident,"source_hash":expected.source_hash,
                      "profile_sha256":bundle["profile_sha256"],
                      "output_sha256":files[r["output"]]["sha256"],
                      "first_capture_sha256":files[r["capture"]]["sha256"],
                      "settled_capture_sha256":files[obs["settled_capture"]]["sha256"],
                      "raw_capture_sha256":files[obs["raw_capture"]]["sha256"],
                      "log_sha256":files[r["log"]]["sha256"],
                      "trigger_ns":t0,"first_ns":t1,"settled_ns":t2}
            uncertainty=trace.get("uncertainty_ns")
            if (any(trace.get(k)!=v for k,v in required.items()) or
                not isinstance(trace.get("clock_id"),str) or not trace["clock_id"].strip() or
                type(uncertainty) is not int or uncertainty<0):
                raise ValueError("optical trace does not bind this run")
            review=trace.get("independent_review",{})
            if not isinstance(review.get("reviewer"),str) or not review["reviewer"].strip() or any(review.get(k) is not True for k in
                ("physical_display","clock_visible","log_visible","full_scene_visible","no_replay")):
                raise ValueError("independent physical/visible review missing")
            for name in (r["capture"],obs["settled_capture"]):
                _image_check(path(r["output"]),path(name),trace["scene_rect"],size)
            first.append((t1-t0)/1e6);settled.append((t2-t0)/1e6)
            first_upper.append((t1-t0+uncertainty)/1e6)
            settled_upper.append((t2-t0+uncertainty)/1e6)
        summary[cohort]={"first":_stats(first),"settled":_stats(settled),
                         "first_upper":_stats(first_upper),"settled_upper":_stats(settled_upper)}
        if any(s["p95_ms"]>1000 or s["p99_ms"]>1000 for s in summary[cohort].values()):
            raise ValueError("timed-instant gate failed: "+cohort)
    if set(observations)!=seen_ids:
        raise ValueError("unbound kernel observations")
    return summary


def verify_signed(bundle_path,policy_path,record_path,attestation_path,public_key_path,
                  captures_dir,policy_pin,key_pin,challenge):
    # Snapshot the signed bundle bytes. Verify that exact snapshot as #21's
    # selected artifact, then reuse #26's checker against the same bytes.
    from tempfile import TemporaryDirectory
    from .release_gate import verify, parse, read_bytes
    from .world_proof import check_bundle
    bundle_path=Path(bundle_path).resolve(strict=True)
    bb=read_bytes(bundle_path);pb=read_bytes(policy_path);rb=read_bytes(record_path)
    envelope=parse(read_bytes(attestation_path))
    public_key=read_bytes(public_key_path,16384)
    with TemporaryDirectory(prefix="forge-proof-snapshot-") as td:
        snapshot=Path(td)/"bundle.json";snapshot.write_bytes(bb)
        result=verify(pb,rb,envelope,public_key,captures_dir,snapshot,
                      policy_pin=policy_pin,key_pin=key_pin,challenge=challenge)
    if not result.get("attested_gate_pass") or not result.get("artifact_verified"):
        raise ValueError("signed world proof did not pass")
    bundle,policy,record=parse(bb),parse(pb),parse(rb)
    world=check_bundle(bundle,bundle_path.parent,policy)
    selected=[r for r in record["candidates"] if r["model"]["id"]==record["selected"]]
    if len(selected)!=1 or selected[0]["size"]["dependency_bytes"]!=sum(
            bundle["files"][n]["bytes"] for n in bundle["runtime_files"]):
        raise ValueError("signed runtime closure size mismatch")
    timing=check_kernel(bundle,bundle_path.parent)
    return {"passed":True,"kernel_timing":timing,"world_timing":world,
            "attestation":result["attestation"]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("bundle","policy","record","attestation","public-key","captures-dir",
              "policy-pin","key-pin","challenge"):
        p.add_argument("--"+k,required=True)
    a=p.parse_args()
    try:
        r=verify_signed(a.bundle,a.policy,a.record,a.attestation,a.public_key,
                        a.captures_dir,a.policy_pin,a.key_pin,a.challenge)
        print(json.dumps(r,indent=2));return 0
    except (ValueError,OSError,KeyError,TypeError,ImportError) as exc:
        print(json.dumps({"passed":False,"error":str(exc)}));return 1

if __name__=="__main__":raise SystemExit(main())
