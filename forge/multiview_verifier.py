"""Multi-view PBR reference fitting with a separately evaluated holdout.

The renderer and geometry are real. The references may be photographs or
renders; their provenance is caller supplied, never inferred from similarity.
This is an image gate, not an identity/physics/realism certificate.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import tempfile

from . import blender_pbr, camera_projection, reference_verifier as ref
from .kernel_transactions import camera_cut, commit
from .persistent_pbr import PersistentRenderer
from .scenegraph import canonical, digest
from .world_runtime import evaluate_world

NAME=re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}\Z")
SHA=re.compile(r"[0-9a-f]{64}\Z")
MAX_VIEWS=6
MAX_CANDIDATES=4


def sha(raw):return hashlib.sha256(raw).hexdigest()


def safe(root,*names):
    root=Path(root).resolve(strict=True);p=root
    for name in names:
        if not isinstance(name,str) or Path(name).name!=name or name in (".",".."):
            raise ValueError("invalid evidence path")
        p=p/name
        if p.is_symlink():raise ValueError("linked evidence path")
    if not p.resolve().is_relative_to(root):raise ValueError("evidence escapes root")
    return p


def prepare(graph,views,limits,samples):
    if not graph.world_ids() or not isinstance(views,list) or not 2<=len(views)<=MAX_VIEWS:
        raise ValueError("canonical world and 2–6 views required")
    if type(samples)!=int or not 1<=samples<=64:raise ValueError("invalid sample budget")
    limits=ref.thresholds(limits)
    camera=graph.scene_settings()["camera"]
    if "fov_deg" not in camera:raise ValueError("perspective canonical camera required")
    names=set();cameras=set();hashes=set();rows=[];roles=set()
    for v in views:
        if not isinstance(v,dict) or set(v)!={"id","role","camera","reference_sha256","path"}:
            raise ValueError("invalid view fields")
        name=v["id"];role=v["role"];cam=v["camera"];h=v["reference_sha256"]
        if (not isinstance(name,str) or not NAME.fullmatch(name) or name in names or
            role not in ("fit","holdout") or not isinstance(h,str) or not SHA.fullmatch(h) or h in hashes):
            raise ValueError("duplicate or invalid view identity/reference")
        if not isinstance(cam,dict) or set(cam)!=set(camera):
            raise ValueError("complete canonical camera required")
        w,height=cam["width"],cam["height"]
        if type(w)!=int or type(height)!=int or not 16<=w<=1024 or not 16<=height<=1024:
            raise ValueError("invalid view dimensions")
        camera_projection.frame(cam,w,height)
        ch=digest(cam)
        if ch in cameras:raise ValueError("duplicate camera")
        path=Path(v["path"])
        if path.is_symlink() or not path.is_file() or path.stat().st_size>ref.MAX_PNG_BYTES:
            raise ValueError("invalid reference file")
        raw=path.read_bytes()
        if sha(raw)!=h:raise ValueError("reference hash mismatch")
        rgb,_=ref.read_png(path)
        if rgb.shape[:2]!=(height,w):raise ValueError("reference dimensions differ from camera")
        names.add(name);cameras.add(ch);hashes.add(h);roles.add(role)
        rows.append({"id":name,"role":role,"camera":copy.deepcopy(cam),"reference_sha256":h,"raw":raw})
    if roles!={"fit","holdout"}:raise ValueError("at least one fit and one holdout view required")
    return rows,limits


def candidates_for(graph,proposals):
    if not isinstance(proposals,list) or len(proposals)>MAX_CANDIDATES:
        raise ValueError("invalid proposal budget")
    result=[graph]
    for p in proposals:
        if (not isinstance(p,dict) or set(p)!={"source_hash","patches"} or p["source_hash"]!=graph.source_hash
            or not isinstance(p["patches"],list) or not 1<=len(p["patches"])<=64):
            raise ValueError("proposal must bind the original world")
        for patch in p["patches"]:
            if (not isinstance(patch,dict) or set(patch)!={"op","node","path","value"} or patch["op"]!="set" or
                patch["node"] not in graph.nodes or graph.nodes[patch["node"]].kind in ("camera","world","environment") or
                not isinstance(patch["path"],list) or len(patch["path"])<2 or patch["path"][0]!="params"):
                raise ValueError("only existing non-camera parameter edits are allowed")
        g=commit(graph,p["patches"],expected_source_hash=graph.source_hash).graph
        if (set(g.nodes)!=set(graph.nodes) or g.outputs!=graph.outputs or
            any(g.nodes[k].kind!=graph.nodes[k].kind or g.nodes[k].inputs!=graph.nodes[k].inputs for k in g.nodes)):
            raise ValueError("proposal changed semantic identity or topology")
        result.append(g)
    if len({g.source_hash for g in result})!=len(result):raise ValueError("duplicate candidate")
    return result


def at_camera(graph,cam):
    return graph if graph.scene_settings()["camera"]==cam else camera_cut(graph,cam).graph


def choose(rows):
    # No holdout score is accepted by this selector.
    def rank(row):
        scores=row["scores"]
        return (not all(s["passed"] for s in scores),
                sum(s["metrics"]["linear_rmse"] for s in scores)/len(scores),row["index"])
    return min(rows,key=rank)["index"]


def run(graph,blobs,views,output,*,proposals=None,limits=None,samples=8,blender="blender"):
    rows,limits=prepare(graph,views,limits,samples)
    proposals=[] if proposals is None else proposals
    candidates=candidates_for(graph,proposals)
    dest=Path(output).absolute()
    if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".forge-multiview-",dir=dest.parent) as td:
        root=Path(td)/"bundle";root.mkdir();(root/"references").mkdir();(root/"renders").mkdir()
        for v in rows:(root/"references"/(v["id"]+".png")).write_bytes(v["raw"])
        fit=[v for v in rows if v["role"]=="fit"];hold=[v for v in rows if v["role"]=="holdout"]
        def render(i,view,renderer):
            scene=at_camera(candidates[i],view["camera"])
            folder=root/"renders"/f"candidate-{i:02d}"/view["id"]
            folder.parent.mkdir(exist_ok=True)
            cam=view["camera"]
            receipt=renderer.render(scene,blobs,folder,width=cam["width"],height=cam["height"],
                                    samples=samples,camera_mode="canonical")
            score=ref.compare(folder/"canonical.png",root/"references"/(view["id"]+".png"),limits=limits)
            return {"view":view["id"],"world_hash":scene.source_hash,"receipt_hash":digest(receipt),"score":score}
        fits=[]
        with PersistentRenderer(blender=blender) as renderer:
            for i,g in enumerate(candidates):
                measured=[render(i,v,renderer) for v in fit]
                fits.append({"index":i,"source_hash":g.source_hash,"views":measured})
            ranking=[{"index":r["index"],"scores":[x["score"] for x in r["views"]]} for r in fits]
            selected=choose(ranking)
            held=[render(selected,v,renderer) for v in hold]
        bindings=[{k:v[k] for k in ("id","role","camera","reference_sha256")} for v in rows]
        body={"protocol":"forge.multiview-reference/1","base_hash":graph.source_hash,
              "views":bindings,"limits":limits,"samples":samples,"proposals":proposals,
              "fit":fits,"selected":selected,"holdout":held,
              "passed":all(x["score"]["passed"] for x in fits[selected]["views"]+held),
              "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparator":"UNMEASURED",
              "scope":"Aligned image similarity only; holdouts do not select the candidate. "
                      "Reference origin and unseen identity/physics are not certified."}
        report=dict(body,report_hash=digest(body))
        (root/"report.json").write_bytes(canonical(report))
        if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
        root.rename(dest)
    return report


def verify_bundle(graph,blobs,folder,*,expected_hash):
    """Recompute scores and plan/projection bindings without trusting report scores.

    This verifies artifact consistency, not that a physical renderer produced
    them. The externally retained hash is required; use signed capture for
    physical provenance.
    """
    root=Path(folder).resolve(strict=True)
    report=json.loads(safe(root,"report.json").read_bytes())
    body={k:v for k,v in report.items() if k!="report_hash"}
    if (not isinstance(expected_hash,str) or not SHA.fullmatch(expected_hash) or
        report.get("report_hash")!=expected_hash or digest(body)!=expected_hash or
        body.get("protocol")!="forge.multiview-reference/1" or body.get("base_hash")!=graph.source_hash):
        raise ValueError("multiview report binding mismatch")
    raw_views=body["views"]
    if not isinstance(raw_views,list) or any(not isinstance(v,dict) or set(v)!={"id","role","camera","reference_sha256"}
                                            for v in raw_views):
        raise ValueError("invalid view inventory")
    # Validate names before constructing paths.
    if any(not isinstance(v["id"],str) or not NAME.fullmatch(v["id"]) for v in raw_views):
        raise ValueError("invalid view name")
    views=[dict(v,path=safe(root,"references",v["id"]+".png")) for v in raw_views]
    rows,limits=prepare(graph,views,body["limits"],body["samples"])
    candidates=candidates_for(graph,body["proposals"])
    def check(i,view,record):
        if (not isinstance(record,dict) or set(record)!={"view","world_hash","receipt_hash","score"} or
            record["view"]!=view["id"]):raise ValueError("multiview record mismatch")
        g=at_camera(candidates[i],view["camera"])
        folder=safe(root,"renders",f"candidate-{i:02d}",view["id"])
        png=safe(folder,"canonical.png")
        receipt=json.loads(safe(folder,"render.json").read_bytes())
        projection=evaluate_world(g,blobs=blobs).projection
        cam=view["camera"]
        with tempfile.TemporaryDirectory(prefix="forge-view-audit-") as td:
            work=Path(td)/"plan"
            plan=blender_pbr.stage(projection,blobs,work,width=cam["width"],height=cam["height"],
                                   samples=body["samples"],camera_mode="canonical")
            (work/"worker.json").write_bytes(canonical(receipt["worker"]))
            shutil.copyfile(png,work/"canonical.png")
            worker,projection_check=blender_pbr.verify_worker_result(plan,work)
        ids=g.world_ids()
        if (receipt.get("protocol")!="forge.blender-persistent-render/1" or receipt["source_hash"]!=g.source_hash or
            receipt["projection_hash"]!=projection.source_hash or receipt["plan_hash"]!=plan["hash"] or
            receipt["camera_id"]!=ids["camera"] or receipt["camera_hash"]!=g.nodes[ids["camera"]].content_hash or
            receipt["projection_check"]!=projection_check or worker!=receipt["worker"] or
            record["world_hash"]!=g.source_hash or record["receipt_hash"]!=digest(receipt)):
            raise ValueError("multiview render binding mismatch")
        score=ref.compare(png,safe(root,"references",view["id"]+".png"),limits=limits)
        if score!=record["score"]:raise ValueError("multiview score mismatch")
        return score
    fit=[v for v in rows if v["role"]=="fit"];hold=[v for v in rows if v["role"]=="holdout"]
    if not isinstance(body["fit"],list) or len(body["fit"])!=len(candidates):
        raise ValueError("candidate inventory mismatch")
    ranking=[]
    for i,item in enumerate(body["fit"]):
        if (set(item)!={"index","source_hash","views"} or item["index"]!=i or
            item["source_hash"]!=candidates[i].source_hash or len(item["views"])!=len(fit)):
            raise ValueError("candidate fit binding mismatch")
        scores=[check(i,v,r) for v,r in zip(fit,item["views"])]
        ranking.append({"index":i,"scores":scores})
    selected=choose(ranking)
    if body["selected"]!=selected or len(body["holdout"])!=len(hold):
        raise ValueError("holdout selection mismatch")
    held=[check(selected,v,r) for v,r in zip(hold,body["holdout"])]
    passed=all(s["passed"] for s in ranking[selected]["scores"]+held)
    if body["passed"]!=passed or body["physical_timed_instant"]!="FAIL" or body["realism"]!="FAIL":
        raise ValueError("multiview gate mismatch")
    return {"verified":True,"report_hash":expected_hash,"selected":selected,"passed":passed,
            "physical_timed_instant":"FAIL","realism":"FAIL"}


def bundle(graph,blobs,folder,output,*,expected_hash,max_bytes=256*1024*1024):
    """Package the editable source closure and captured views, after rechecking."""
    import zipfile
    from .dissection_assets import archive_graph
    from .scenegraph_edits import graph_document
    if type(max_bytes)!=int or max_bytes<1:raise ValueError("invalid bundle budget")
    root=Path(folder).resolve(strict=True)
    check=verify_bundle(graph,blobs,root,expected_hash=expected_hash)
    report=json.loads(safe(root,"report.json").read_bytes())
    catalog=archive_graph(graph,(),blobs)
    files={"report.json":safe(root,"report.json")}
    for v in report["views"]:files["references/"+v["id"]+".png"]=safe(root,"references",v["id"]+".png")
    for i,row in enumerate(report["fit"]):
        for item in row["views"]:
            for name in ("canonical.png","render.json"):
                key=f"renders/candidate-{i:02d}/{item['view']}/{name}"
                files[key]=safe(root,*key.split("/"))
    for item in report["holdout"]:
        for name in ("canonical.png","render.json"):
            key=f"renders/candidate-{report['selected']:02d}/{item['view']}/{name}"
            files[key]=safe(root,*key.split("/"))
    for h,n in catalog["objects"].items():files["source/objects/"+h]=blobs.verify(h,n)
    inline={"source/scene.json":canonical(graph_document(graph)),"source/catalog.json":canonical(catalog)}
    if sum(p.stat().st_size for p in files.values())+sum(map(len,inline.values()))>max_bytes:
        raise ValueError("multiview bundle exceeds budget")
    dest=Path(output).absolute()
    if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".forge-views-zip-",dir=dest.parent) as td:
        tmp=Path(td)/"bundle.zip"
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_STORED) as z:
            def info(name):
                x=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));x.external_attr=0o100644<<16;return x
            for name,raw in sorted(inline.items()):z.writestr(info(name),raw)
            for name,path in sorted(files.items()):
                with z.open(info(name),"w",force_zip64=True) as out,path.open("rb") as src:
                    shutil.copyfileobj(src,out,1024*1024)
        if tmp.stat().st_size>max_bytes:raise ValueError("multiview zip exceeds budget")
        if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
        tmp.rename(dest)
    from .blender_adapter import file_hash
    return {**file_hash(dest),
            "report_hash":check["report_hash"],"verified":True}


def audit_archive(archive,*,expected_hash,max_bytes=256*1024*1024):
    """Restore into a temporary store and verify without extracting arbitrary paths."""
    import stat
    import zipfile
    from .dissection import DissectionJournal
    from .dissection_assets import verify_catalog
    from .scenegraph import compile_graph
    if type(max_bytes)!=int or max_bytes<1:raise ValueError("invalid bundle budget")
    with tempfile.TemporaryDirectory(prefix="forge-view-restore-") as td,zipfile.ZipFile(archive) as z:
        root=Path(td);j=DissectionJournal(root/"journal");evidence=root/"evidence";evidence.mkdir()
        entries=z.infolist();names=[x.filename for x in entries]
        if (len(names)!=len(set(names)) or len(names)>4096 or sum(x.file_size for x in entries)>max_bytes or
            any(x.is_dir() or x.flag_bits&1 or stat.S_ISLNK(x.external_attr>>16) or
                x.compress_type!=zipfile.ZIP_STORED for x in entries)):
            raise ValueError("invalid or oversized multiview archive")
        required={"report.json","source/scene.json","source/catalog.json"}
        if not required<=set(names):raise ValueError("incomplete multiview archive")
        report=json.loads(z.read("report.json"));catalog=json.loads(z.read("source/catalog.json"))
        if (not isinstance(report,dict) or not isinstance(catalog,dict) or
            report.get("report_hash")!=expected_hash or not isinstance(report.get("views"),list) or
            not 2<=len(report["views"])<=MAX_VIEWS or not isinstance(report.get("proposals"),list) or
            len(report["proposals"])>MAX_CANDIDATES or not isinstance(catalog.get("objects"),dict)):
            raise ValueError("invalid multiview archive metadata")
        views=report["views"]
        if any(not isinstance(v,dict) or not isinstance(v.get("id"),str) or not NAME.fullmatch(v["id"])
               or v.get("role") not in ("fit","holdout") for v in views):
            raise ValueError("invalid archived view")
        selected=report.get("selected")
        if type(selected)!=int or not 0<=selected<=len(report["proposals"]):raise ValueError("invalid selection")
        expected=set(required)
        for v in views:
            expected.add("references/"+v["id"]+".png")
            indices=range(len(report["proposals"])+1) if v["role"]=="fit" else [selected]
            for i in indices:
                for name in ("canonical.png","render.json"):
                    expected.add(f"renders/candidate-{i:02d}/{v['id']}/{name}")
        objects=catalog["objects"]
        if any(not isinstance(h,str) or not SHA.fullmatch(h) or type(n)!=int or n<0 for h,n in objects.items()):
            raise ValueError("invalid source object catalog")
        expected.update("source/objects/"+h for h in objects)
        if set(names)!=expected:raise ValueError("unexpected multiview archive inventory")
        graph=compile_graph(z.read("source/scene.json").decode("utf-8"))
        for h,n in objects.items():
            key="source/objects/"+h
            if z.getinfo(key).file_size!=n:raise ValueError("archived object size mismatch")
            tmp=root/"object"
            with z.open(key) as src,tmp.open("wb") as out:shutil.copyfileobj(src,out,1024*1024)
            j.blobs.put_file(tmp,h,n);tmp.unlink()
        verify_catalog(graph,catalog,j.blobs)
        for name in sorted(expected-required-{"source/objects/"+h for h in objects}|{"report.json"}):
            target=evidence/name;target.parent.mkdir(parents=True,exist_ok=True)
            with z.open(name) as src,target.open("wb") as out:shutil.copyfileobj(src,out,1024*1024)
        return verify_bundle(graph,j.blobs,evidence,expected_hash=expected_hash)
