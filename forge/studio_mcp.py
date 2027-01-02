"""Typed local studio tools over newline-delimited MCP-style JSON-RPC.

The server owns all paths. Clients submit data and semantic IDs, never code,
commands, filesystem paths or Blender scripts. Projects use the canonical
dissection journal; render/export artifacts are immutable and hash-addressed.
"""
from __future__ import annotations
import argparse
import base64
import binascii
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import sys
import tempfile
import uuid

from . import blender_adapter,blender_pbr,character_glb,character_glb_verify,image_seed
from . import character_pbr,character_pbr_verify,character_render_verify,rgbd_assets,rgbd_fusion
from . import pbr_glb,pbr_glb_verify,reference_verifier,rig_fit,skin_kernel,garment_pattern
from .dissection import DissectionJournal
from .merkle_arrays import put_bytes
from .scenegraph import canonical,compile_graph,digest
from .scenegraph_edits import graph_document

MAX_MESSAGE=24*1024*1024
MAX_UPLOAD=12*1024*1024
MAX_ARTIFACT=256*1024*1024
MAX_CHUNK=1024*1024
ID=re.compile(r"[0-9a-f]{32}\Z")
SHA=re.compile(r"[0-9a-f]{64}\Z")
VERSIONS=("2025-06-18","2025-03-26","2024-11-05")


def obj(props,required=()):
    return {"type":"object","properties":props,"required":list(required),"additionalProperties":False}


S={"type":"string"}
PROJECT={"type":"string","pattern":"^[0-9a-f]{32}$"}
HASH={"type":"string","pattern":"^[0-9a-f]{64}$"}
NUM={"type":"number"}
INT={"type":"integer"}
BOOL={"type":"boolean"}
VIEW=obj({"image":S,"mask":S},("image",))
CONFIG=obj({"width":{"type":"integer","minimum":16,"maximum":1024},
            "height":{"type":"integer","minimum":16,"maximum":1024},
            "samples":{"type":"integer","minimum":1,"maximum":64},
            "view":{"type":"array","items":NUM,"minItems":3,"maxItems":3},
            "process":{"type":"string","enum":["fresh","persistent"]}})
POSE_CONFIG=obj({k:v for k,v in CONFIG["properties"].items() if k!="process"})
TARGET={"project":PROJECT,"revision":HASH}
VEC2={"type":"array","items":NUM,"minItems":2,"maxItems":2}
VEC3={"type":"array","items":NUM,"minItems":3,"maxItems":3}
NULL_ID={"type":["string","null"]}
NODE=obj({"id":S,"kind":S,"params":{"type":"object"},"inputs":{"type":"array","items":S}},
         ("id","kind","params","inputs"))
SCENE=obj({"version":{"const":1},"nodes":{"type":"array","minItems":1,"maxItems":20000,"items":NODE},
           "outputs":{"type":"array","minItems":1,"items":S},"settings":{"type":"object"}},
          ("version","nodes","outputs"))
LANDMARK=obj({"id":S,"parent":NULL_ID,"position":VEC3,"aim":NULL_ID},("id","parent","position","aim"))
POINT=obj({"id":S,"xy":VEC2},("id","xy"))
PANEL=obj({"id":S,"points":{"type":"array","minItems":3,"items":POINT},
           "triangles":{"type":"array","items":{"type":"array","items":S,"minItems":3,"maxItems":3}},
           "vertex_map":{"type":"object","additionalProperties":S}},("id","points","triangles","vertex_map"))
EDGE=obj({"panel":S,"edge":{"type":"array","items":S,"minItems":2,"maxItems":2}},("panel","edge"))
SEAM=obj({"id":S,"a":EDGE,"b":EDGE,"ease_m":NUM},("id","a","b","ease_m"))
PATTERN=obj({"units":{"const":"metres"},"tolerance_m":NUM,"panels":{"type":"array","items":PANEL},
             "seams":{"type":"array","items":SEAM}},("units","tolerance_m","panels","seams"))
OP={"oneOf":[
    obj({"op":{"const":"set_parameter"},"node":S,"path":{"type":"array","items":{"type":["string","integer"]}},
         "value":{}},("op","node","path","value")),
    obj({"op":{"const":"replace_input"},"node":S,"index":INT,"target":S},("op","node","index","target")),
    obj({"op":{"const":"set_inputs"},"node":S,"inputs":{"type":"array","items":S}},("op","node","inputs")),
    obj({"op":{"const":"add_node"},"spec":NODE},("op","spec")),
    obj({"op":{"const":"remove_node"},"node":S},("op","node"))]}
OPS={"type":"array","maxItems":128,"items":OP}
MAT4={"type":"array","minItems":4,"maxItems":4,
      "items":{"type":"array","minItems":4,"maxItems":4,"items":NUM}}
RATIONAL={"type":"array","items":INT,"minItems":2,"maxItems":2}
CAMERA=obj({"position":VEC3,"look_at":VEC3,"up":VEC3,"fov_deg":NUM,
            "width":INT,"height":INT},("position","look_at","up","fov_deg","width","height"))
VIDEO_CUT=obj({"frame":INT,"camera":CAMERA},("frame","camera"))
VIDEO_TIMELINE=obj({"fps":RATIONAL,"start":RATIONAL,"frames":INT,
                    "width":INT,"height":INT,"samples":INT,
                    "cuts":{"type":"array","maxItems":240,"items":VIDEO_CUT}},
                   ("fps","start","frames","width","height","samples","cuts"))
REFERENCE_VIEW=obj({"id":S,"role":{"type":"string","enum":["fit","holdout"]},"camera":CAMERA,
                    "reference_sha256":HASH,"reference_png_base64":S},
                   ("id","role","camera","reference_sha256","reference_png_base64"))
REFERENCE_PROPOSAL=obj({"source_hash":HASH,"patches":{"type":"array","minItems":1,"maxItems":64,
    "items":obj({"op":{"const":"set"},"node":S,"path":{"type":"array","items":{"type":"string"}},
                 "value":{}},("op","node","path","value"))}},("source_hash","patches"))
RGBD_SOURCE=obj({"name":S,"url":S,"license":S,"attribution":S},("name","url","license","attribution"))
RGBD_CONFIG=obj({"bounds":{"type":"array","minItems":2,"maxItems":2,"items":VEC3},
                 "voxel_m":NUM,"truncation_m":NUM,"min_weight":INT,"depth_range_m":VEC2,"depth_units_per_m":NUM,
                 "color_tolerance_m":NUM,"max_time_delta_s":NUM},
                ("bounds","voxel_m","truncation_m","min_weight","depth_range_m","depth_units_per_m","color_tolerance_m","max_time_delta_s"))
RGBD_FRAME=obj({"id":S,"depth":S,"rgb":S,"intrinsics":{"type":"array","items":NUM,"minItems":4,"maxItems":4},
                "camera_to_world":MAT4,"timestamps":obj({"depth":NUM,"rgb":NUM,"pose":NUM},("depth","rgb","pose"))},
               ("id","depth","rgb","intrinsics","camera_to_world","timestamps"))
TOOLS=[
    {"name":"forge_studio_capabilities","description":"Describe typed studio operations, budgets and unpassed gates.",
     "inputSchema":obj({})},
    {"name":"forge_studio_open","description":"Create a project from a canonical scene and hash-keyed base64 blobs.",
     "inputSchema":obj({"scene":SCENE,"assets":{"type":"object","additionalProperties":S}},("scene",))},
    {"name":"forge_studio_seed","description":"Create an editable visual-hull seed from registered PNG views; hidden geometry is inferred.",
     "inputSchema":obj({"views":obj({"front":VIEW,"side":VIEW,"top":VIEW},("front",)),
        "depth_cells":{"type":"integer","minimum":2},"cell_m":{"type":"number","exclusiveMinimum":0},
        "mask_mode":{"type":"string","enum":["alpha","luma"]},
        "threshold":{"type":"integer","minimum":0,"maximum":255},
        "min_iou":{"type":"number","minimum":0,"maximum":1}},("views",))},
    {"name":"forge_studio_rgbd","description":"Fuse calibrated, synchronized RGB-D PNG frames into an editable, source-pinned surface.",
     "inputSchema":obj({"source":RGBD_SOURCE,"config":RGBD_CONFIG,
                        "frames":{"type":"array","minItems":1,"maxItems":32,"items":RGBD_FRAME}},
                       ("source","config","frames"))},
    {"name":"forge_studio_rgbd_verify","description":"Reconstruct a source-pinned RGB-D surface and compare its current node.",
     "inputSchema":obj(dict(TARGET,node=S),("project","revision","node"))},
    {"name":"forge_studio_seed_verify","description":"Rebuild the original seed from pinned source images and verify its base revision.",
     "inputSchema":obj({"project":PROJECT},("project",))},
    {"name":"forge_studio_inspect","description":"Page through semantic node IDs, types and dependencies at a revision.",
     "inputSchema":obj(dict(TARGET,offset={"type":"integer","minimum":0},
         limit={"type":"integer","minimum":1,"maximum":500}),("project","revision"))},
    {"name":"forge_studio_node","description":"Inspect one typed node; large payloads are explicitly summarized.",
     "inputSchema":obj(dict(TARGET,node=S),("project","revision","node"))},
    {"name":"forge_studio_edit","description":"Apply a revision-checked atomic batch of semantic operations.",
     "inputSchema":obj(dict(TARGET,operations=dict(OPS,minItems=1)),("project","revision","operations"))},
    {"name":"forge_studio_rig_fit","description":"Add a landmark-derived rig and optional separately bound skin seed.",
     "inputSchema":obj(dict(TARGET,rig_id=S,landmarks={"type":"array","minItems":1,"maxItems":512,"items":LANDMARK},
        instance=S,skin_id=S,influences={"type":"integer","minimum":1,"maximum":4},
        attach_operations=OPS),
        ("project","revision","rig_id","landmarks"))},
    {"name":"forge_studio_garment","description":"Add a separate garment and validated panel/seam pattern.",
     "inputSchema":obj(dict(TARGET,garment_id=S,pattern_id=S,instance=S,rig=S,skin=S,
                             pattern=PATTERN,
                             attach_operations=OPS),
        ("project","revision","garment_id","pattern_id","instance","rig","pattern"))},
    {"name":"forge_studio_render","description":"Render a pinned static scene with a fixed Blender worker; optionally compare a PNG reference.",
     "inputSchema":obj(dict(TARGET,config=CONFIG,reference_png_base64=S),("project","revision"))},
    {"name":"forge_studio_verify_pose","description":"Compare a posed GLB import with the canonical Blender render and a wrong-time control.",
     "inputSchema":obj(dict(TARGET,character=S,motion=S,seconds={"type":"number","minimum":0},config=POSE_CONFIG),
                       ("project","revision","character","motion","seconds"))},
    {"name":"forge_studio_export_video","description":"Render a canonical world timeline to lossless silent FFV1 video and an editable source bundle.",
     "inputSchema":obj(dict(TARGET,timeline=VIDEO_TIMELINE),("project","revision","timeline"))},
    {"name":"forge_studio_reference_views","description":"Fit typed PBR edits on reference views, then independently score held-out views. Returns an editable evidence bundle, not a realism certificate.",
     "inputSchema":obj(dict(TARGET,views={"type":"array","minItems":2,"maxItems":6,"items":REFERENCE_VIEW},
        proposals={"type":"array","maxItems":4,"items":REFERENCE_PROPOSAL},
        limits={"type":"object"},samples={"type":"integer","minimum":1,"maximum":64}),
        ("project","revision","views"))},
    {"name":"forge_studio_export","description":"Export a verified editable static PBR or skinned character GLB.",
     "inputSchema":obj(dict(TARGET,profile={"type":"string","enum":["static_pbr","character","character_pbr"]},
        character=S,motion=S),("project","revision","profile"))},
    {"name":"forge_studio_read","description":"Read a bounded chunk of an artifact by its project-scoped ID.",
     "inputSchema":obj({"project":PROJECT,"artifact":HASH,"offset":{"type":"integer","minimum":0},
        "length":{"type":"integer","minimum":1,"maximum":MAX_CHUNK}},("project","artifact"))},
]


def fields(value,allowed,required):
    if not isinstance(value,dict) or set(value)-set(allowed) or not set(required)<=set(value):
        raise ValueError("invalid tool arguments")


def sha(raw):return hashlib.sha256(raw).hexdigest()


def decode(value,limit=MAX_UPLOAD):
    if not isinstance(value,str) or len(value)>4*((limit+2)//3):
        raise ValueError("base64 upload exceeds budget")
    try:raw=base64.b64decode(value,validate=True)
    except (ValueError,binascii.Error) as exc:raise ValueError("invalid base64") from exc
    if not raw or len(raw)>limit:raise ValueError("empty or oversized upload")
    return raw


def png_dimensions(raw,max_pixels):
    # Check IHDR before handing untrusted bytes to an image decoder.
    if (len(raw)<33 or raw[:8]!=b"\x89PNG\r\n\x1a\n" or
        raw[8:12]!=b"\x00\x00\x00\x0d" or raw[12:16]!=b"IHDR"):
        raise ValueError("expected PNG with IHDR")
    w,h=struct.unpack(">II",raw[16:24])
    if min(w,h)<2 or w*h>max_pixels:raise ValueError("PNG dimensions exceed budget")
    return w,h


class Studio:
    def __init__(self,workspace,blender="blender"):
        self.root=Path(workspace).resolve();self.projects=self.root/"projects"
        self.projects.mkdir(parents=True,exist_ok=True);self.blender=blender
        if self.projects.resolve()!=self.projects:raise ValueError("unsafe project root")

        self.renderer=None
    def close(self):
        if self.renderer:
            self.renderer.close();self.renderer=None


    def project(self,key):
        if not isinstance(key,str) or not ID.fullmatch(key):raise ValueError("invalid project ID")
        p=self.projects/key
        if p.resolve()!=p or not p.is_dir():raise ValueError("unknown project")
        return p,DissectionJournal(p/"journal")

    def new(self,build):
        key=uuid.uuid4().hex;dest=self.projects/key
        with tempfile.TemporaryDirectory(prefix=".new-",dir=self.projects) as td:
            root=Path(td)/"project";root.mkdir();j=DissectionJournal(root/"journal")
            result=build(root,j)
            if dest.exists():raise ValueError("project collision")
            root.rename(dest)
        return dict(result,project=key)

    def open(self,a):
        fields(a,("scene","assets"),("scene",))
        assets=a.get("assets",{})
        if not isinstance(assets,dict) or len(assets)>128:raise ValueError("invalid asset inventory")
        def build(root,j):
            total=0
            for key,value in assets.items():
                if not isinstance(key,str) or not SHA.fullmatch(key):raise ValueError("invalid asset hash")
                raw=decode(value,MAX_UPLOAD-total);total+=len(raw)
                if sha(raw)!=key:raise ValueError("asset hash mismatch")
                put_bytes(raw,j.blobs,True)
            g=compile_graph(a["scene"]);rev=j.create(g)
            return {"revision":rev,"source_hash":g.source_hash}
        return self.new(build)

    def seed(self,a):
        fields(a,("views","depth_cells","cell_m","mask_mode","threshold","min_iou"),("views",))
        views=a["views"]
        fields(views,("front","side","top"),("front",))
        uploads={};total=0
        for name,row in views.items():
            fields(row,("image","mask"),("image",));uploads[name]={}
            for field,value in row.items():
                raw=decode(value,MAX_UPLOAD-total);total+=len(raw)
                png_dimensions(raw,image_seed.MAX_CELLS)
                uploads[name][field]=raw
        config={k:v for k,v in a.items() if k!="views"}
        def build(root,j):
            with tempfile.TemporaryDirectory(prefix=".views-",dir=root) as td:
                paths={};refs={}
                for name,row in uploads.items():
                    paths[name]={};refs[name]={}
                    for field,raw in row.items():
                        ref=put_bytes(raw,j.blobs,True);path=Path(td)/(ref["object"]+".png")
                        path.write_bytes(raw);paths[name][field]=path;refs[name][field]=ref
                g,report=image_seed.ingest(paths,**config)
            rev=j.create(g)
            body={"protocol":"forge.studio-seed/1","revision":rev,"source_hash":g.source_hash,
                  "views":refs,"config":config,"report":report}
            record=dict(body,evidence_hash=digest(body))
            (root/"seed.json").write_bytes(canonical(record))
            return {"revision":rev,"source_hash":g.source_hash,"seed":record}
        return self.new(build)

    def rgbd(self,a):
        fields(a,("source","config","frames"),("source","config","frames"))
        if not isinstance(a["frames"],list) or not 1<=len(a["frames"])<=32:raise ValueError("invalid RGB-D frames")
        uploads=[];total=0
        for row in a["frames"]:
            fields(row,("id","depth","rgb","intrinsics","camera_to_world","timestamps"),
                   ("id","depth","rgb","intrinsics","camera_to_world","timestamps"))
            data={}
            for key in ("depth","rgb"):
                raw=decode(row[key],MAX_UPLOAD-total);total+=len(raw);png_dimensions(raw,1_000_000)
                data[key]=raw
            uploads.append((row,data))
        def build(root,j):
            with tempfile.TemporaryDirectory(prefix=".rgbd-",dir=root) as td:
                frames=[]
                for i,(row,data) in enumerate(uploads):
                    f={k:row[k] for k in ("id","intrinsics","camera_to_world","timestamps")}
                    for key,raw in data.items():
                        path=Path(td)/(str(i)+"-"+key+".png");path.write_bytes(raw);f[key]=path
                    frames.append(f)
                prov=rgbd_assets.write_manifest(a["source"],a["config"],frames,j.blobs)
            g,report=rgbd_fusion.reconstruct(prov,j.blobs);rev=j.create(g)
            return {"revision":rev,"source_hash":g.source_hash,"provenance":prov,"fusion":report}
        return self.new(build)

    def rgbd_verify(self,a):
        fields(a,("project","revision","node"),("project","revision","node"))
        p,j,g=self.checked(a);node=g.nodes[a["node"]]
        if node.kind not in ("mesh","surface"):raise ValueError("expected RGB-D surface")
        actual=node.spec();prov=actual["params"].get("provenance")
        if not prov or prov.get("protocol")!=rgbd_assets.PROVENANCE:raise ValueError("missing RGB-D provenance")
        expected,report=rgbd_fusion.reconstruct(prov,j.blobs)
        match=actual==expected.nodes[actual["id"]].spec()
        return {"verified":match,"node":node.id,"original_reconstruction":report,
                "scope":"Source reconstruction of this node only; later edits may differ."}

    def seed_verify(self,a):
        fields(a,("project",),("project",));p,j=self.project(a["project"])
        rec=json.loads((p/"seed.json").read_bytes())
        body={k:v for k,v in rec.items() if k!="evidence_hash"}
        if rec.get("protocol")!="forge.studio-seed/1" or digest(body)!=rec.get("evidence_hash"):
            raise ValueError("seed evidence hash mismatch")
        with tempfile.TemporaryDirectory(prefix=".verify-",dir=p) as td:
            paths={}
            for name,row in rec["views"].items():
                if name not in ("front","side","top"):raise ValueError("invalid seed view")
                paths[name]={}
                for field,ref in row.items():
                    if field not in ("image","mask"):raise ValueError("invalid seed field")
                    raw=j.blobs.verify(ref["object"],ref["bytes"]).read_bytes()
                    path=Path(td)/(sha(raw)+".png");path.write_bytes(raw);paths[name][field]=path
            graph,report=image_seed.ingest(paths,**rec["config"])
        base=j.checkout(rec["revision"])
        if graph.source_hash!=rec["source_hash"] or base.source_hash!=graph.source_hash or report!=rec["report"]:
            raise ValueError("seed reconstruction differs from pinned evidence")
        return {"verified":True,"revision":rec["revision"],"source_hash":graph.source_hash,
                "silhouette_pass":report["silhouette_pass"],"realism_pass":False}

    def checked(self,a):
        p,j=self.project(a["project"])
        if not isinstance(a["revision"],str) or not SHA.fullmatch(a["revision"]):
            raise ValueError("invalid revision")
        return p,j,j.checkout(a["revision"])

    def edit(self,a):
        fields(a,("project","revision","operations"),("project","revision","operations"))
        p,j,g=self.checked(a);ops=a["operations"]
        if not isinstance(ops,list) or not 1<=len(ops)<=128 or any(
            not isinstance(o,dict) or o.get("op") not in ("set_parameter","replace_input","set_inputs","add_node","remove_node")
            for o in ops):raise ValueError("unsupported edit operation")
        if any(o["op"]=="set_inputs" for o in ops):
            # The journal's receipt-import path already supports atomic
            # structural patches. Preserve the typed request as a CAS object
            # rather than changing the pinned kernel engine or its history.
            from .dissection import plan_operations
            from .kernel_transactions import commit
            normal=[o for o in ops if o["op"]!="set_inputs"]
            structural=[o for o in ops if o["op"]=="set_inputs"]
            if any(set(o)!={"op","node","inputs"} or not isinstance(o["inputs"],list)
                   for o in structural) or len({o["node"] for o in structural})!=len(structural):
                raise ValueError("invalid or duplicate input-list operation")
            if any(o.get("op")=="replace_input" and o.get("node") in {x["node"] for x in structural}
                   for o in normal):
                raise ValueError("cannot mix input replacement modes on one node")
            patches=plan_operations(g,normal) if normal else []
            patches.extend({"op":"set","node":o["node"],"path":["inputs"],"value":o["inputs"]}
                           for o in structural)
            previous=j._receipt(a["revision"])
            result=commit(g,patches,expected_source_hash=g.source_hash,
                          parent_receipt=previous["receipt_hash"] if previous else None)
            request_hash=j.objects.put({"t":"studio-operations/1","operations":ops})
            rev=j.apply(a["revision"],[{"op":"import_kernel_receipt","receipt":result.receipt,
                                       "source_ref":"forge.studio-tools/1:"+request_hash}])
        else:
            rev=j.apply(a["revision"],ops)
        return {"project":a["project"],"revision":rev,"source_hash":j.revision(rev)["source_hash"]}

    def _propose_or_attach(self,a,ops):
        attach=a.get("attach_operations")
        if attach is None:
            # Domain nodes must be reachable from a valid world. Return an
            # explicit proposal, never publish an orphaned or invalid rig.
            return {"project":a["project"],"base_revision":a["revision"],
                    "status":"proposal","operations":ops,
                    "note":"Attach to the world/character in one atomic edit."}
        if not isinstance(attach,list) or not 1<=len(attach)<=128-len(ops):
            raise ValueError("invalid attachment operations")
        return self.edit({"project":a["project"],"revision":a["revision"],"operations":ops+attach})

    def rig(self,a):
        fields(a,("project","revision","rig_id","landmarks","instance","skin_id","influences","attach_operations"),
               ("project","revision","rig_id","landmarks"))
        p,j,g=self.checked(a);rig=rig_fit.rig_node(a["rig_id"],a["landmarks"])
        if rig["id"] in g.nodes:raise ValueError("rig ID already exists")
        ops=[{"op":"add_node","spec":rig}]
        if ("instance" in a)!=("skin_id" in a):raise ValueError("instance and skin_id must be supplied together")
        if "instance" in a:
            # The rig is a validated candidate, not yet a legal world node.
            # The kernel binder only reads node kind/spec; final compilation
            # and world reachability are checked by the atomic journal commit.
            from types import SimpleNamespace
            node=SimpleNamespace(kind="rig",spec=lambda:rig)
            candidate=SimpleNamespace(nodes=dict(g.nodes,**{rig["id"]:node}))
            skin=skin_kernel.auto_bind(candidate,a["instance"],rig["id"],a["skin_id"],
                                       influences=a.get("influences",4))
            ops.append({"op":"add_node","spec":skin})
        return self._propose_or_attach(a,ops)

    def garment(self,a):
        fields(a,("project","revision","garment_id","pattern_id","instance","rig","skin","pattern","attach_operations"),
               ("project","revision","garment_id","pattern_id","instance","rig","pattern"))
        p,j,g=self.checked(a)
        inst=g.nodes[a["instance"]]
        if inst.kind!="instance" or g.nodes[a["rig"]].kind!="rig":raise ValueError("invalid garment bindings")
        geom=inst.inputs[0]
        garment_pattern.bind(a["pattern"],g.nodes[geom].spec())
        if "skin" in a and (g.nodes[a["skin"]].kind!="skin" or
                             g.nodes[a["skin"]].inputs!=(a["instance"],a["rig"])):
            raise ValueError("garment skin does not bind this instance and rig")
        pat={"id":a["pattern_id"],"kind":"pattern","params":a["pattern"],"inputs":[geom]}
        part={"id":a["garment_id"],"kind":"garment","params":{},
              "inputs":[a["instance"],a["rig"]]+([a["skin"]] if "skin" in a else [])+[a["pattern_id"]]}
        return self._propose_or_attach(a,[{"op":"add_node","spec":pat},{"op":"add_node","spec":part}])

    def artifact(self,p,j,revision,raw,mime,kind):
        if not 0<len(raw)<=MAX_ARTIFACT:raise ValueError("artifact exceeds budget")
        ref=put_bytes(raw,j.blobs,True)
        body={"protocol":"forge.studio-artifact/1","revision":revision,"kind":kind,
              "mime":mime,"object":ref["object"],"bytes":ref["bytes"]}
        key=digest(body);folder=p/"artifacts";folder.mkdir(exist_ok=True)
        dest=folder/(key+".json")
        try:
            with dest.open("xb") as f:f.write(canonical(body))
        except FileExistsError:
            if dest.read_bytes()!=canonical(body):raise ValueError("artifact manifest conflict")
        return dict(body,id=key)

    def render(self,a):
        fields(a,("project","revision","config","reference_png_base64"),("project","revision"))
        p,j,g=self.checked(a);cfg=a.get("config",{})
        fields(cfg,("width","height","samples","view","process"),())
        process=cfg.get("process","fresh")
        if process not in ("fresh","persistent"):raise ValueError("invalid render process mode")
        authored=g.scene_settings().get("camera",{})
        w=cfg.get("width",authored.get("width",256));h=cfg.get("height",authored.get("height",256));samples=cfg.get("samples",16)
        if (type(w)!=int or type(h)!=int or not 16<=w<=1024 or not 16<=h<=1024 or
            type(samples)!=int or not 1<=samples<=64):raise ValueError("invalid render budget")
        reference=decode(a["reference_png_base64"]) if "reference_png_base64" in a else None
        if reference is not None and png_dimensions(reference,reference_verifier.MAX_PIXELS)!=(w,h):
            raise ValueError("reference dimensions must match render dimensions")
        with tempfile.TemporaryDirectory(prefix=".render-",dir=p) as td:
            root=Path(td);out=root/"result"
            if any(g.nodes[k].kind=="pbr_material" for k in g.reachable()):
                if g.world_ids() and "view" in cfg:
                    raise ValueError("canonical world requires a camera_cut, not a view override")
                kw={"view":cfg["view"]} if "view" in cfg else {}
                if process=="persistent":
                    from .persistent_pbr import PersistentRenderer
                    if self.renderer and self.renderer.jobs>=self.renderer.max_jobs:self.close()
                    if self.renderer is None:
                        self.renderer=PersistentRenderer(blender=self.blender).__enter__()
                    try:
                        receipt=self.renderer.render(g,j.blobs,out,width=w,height=h,samples=samples,**kw)
                    except BaseException:
                        self.close();raise
                elif g.world_ids():
                    from .camera_pbr import render_world
                    receipt=render_world(g,j.blobs,out,blender=self.blender,width=w,height=h,samples=samples)
                else:
                    receipt=blender_pbr.render(g,j.blobs,out,blender=self.blender,width=w,height=h,samples=samples,**kw)
                png=out/"canonical.png"
            else:
                if process!="fresh":raise ValueError("persistent process requires PBR materials")
                if "view" in cfg:raise ValueError("legacy solid renderer does not accept view override")
                receipt=blender_adapter.execute(g,out,blender=self.blender,width=w,height=h,
                                                samples=samples,artifacts=("png",))
                png=out/"render.png"
            score=None
            if reference is not None:
                ref=root/"reference.png";ref.write_bytes(reference)
                score=reference_verifier.compare(png,ref)
            artifact=self.artifact(p,j,a["revision"],png.read_bytes(),"image/png","render")
            ref_art=self.artifact(p,j,a["revision"],reference,"image/png","reference") if reference else None
        return {"artifact":artifact,"reference":ref_art,"receipt":receipt,"comparison":score,
                "physical_timed_instant":"FAIL","realism":"FAIL"}

    def verify_pose(self,a):
        fields(a,("project","revision","character","motion","seconds","config"),
               ("project","revision","character","motion","seconds"))
        p,j,g=self.checked(a);cfg=a.get("config",{})
        fields(cfg,("width","height","samples","view"),())
        with tempfile.TemporaryDirectory(prefix=".pose-",dir=p) as td:
            out=Path(td)/"result"
            report=character_render_verify.compare_pose(g,j.blobs,a["character"],a["motion"],a["seconds"],
                                                        out,blender=self.blender,**cfg)
            artifacts={name:self.artifact(p,j,a["revision"],(out/name).read_bytes(),mime,kind)
                       for name,mime,kind in (
                           ("canonical.png","image/png","canonical-pose"),
                           ("reference.png","image/png","imported-pose"),
                           ("wrong-time.png","image/png","negative-pose"),
                           ("character.glb","model/gltf-binary","glb"))}
        return {"report":report,"artifacts":artifacts}

    def export_video(self,a):
        fields(a,("project","revision","timeline"),("project","revision","timeline"))
        p,j,g=self.checked(a)
        from . import video_timeline
        spec=a["timeline"]
        fields(spec,("fps","start","frames","width","height","samples","cuts"),
               ("fps","start","frames","width","height","samples","cuts"))
        plan=dict(spec,protocol=video_timeline.PROTOCOL,source_hash=g.source_hash)
        video_timeline.validate(g,plan,max_frames=240)
        with tempfile.TemporaryDirectory(prefix=".video-",dir=p) as td:
            root=Path(td);out=root/"export";archive=root/"bundle.zip"
            report=video_timeline.export(g,j.blobs,plan,out,blender=self.blender,max_frames=240)
            check=video_timeline.bundle(g,j.blobs,out,archive,max_bytes=MAX_ARTIFACT,max_frames=240)
            paths=(out/"video.mkv",out/"timeline.json",archive)
            if any(not 0<x.stat().st_size<=MAX_ARTIFACT for x in paths):
                raise ValueError("video artifact exceeds studio budget")
            video=self.artifact(p,j,a["revision"],paths[0].read_bytes(),"video/x-matroska","lossless-video")
            manifest=self.artifact(p,j,a["revision"],paths[1].read_bytes(),"application/json","video-timeline")
            bundle=self.artifact(p,j,a["revision"],paths[2].read_bytes(),"application/zip","editable-video-bundle")
        return {"video":video,"manifest":manifest,"bundle":bundle,"verification":check,
                "video_check":report["video_check"],"timing":report["timing"],
                "physical_timed_instant":"FAIL","realism":"FAIL"}

    def reference_views(self,a):
        fields(a,("project","revision","views","proposals","limits","samples"),("project","revision","views"))
        p,j,g=self.checked(a)
        from . import multiview_verifier as mv
        views=a["views"]
        if not isinstance(views,list) or not 2<=len(views)<=mv.MAX_VIEWS:raise ValueError("invalid view count")
        with tempfile.TemporaryDirectory(prefix=".reference-views-",dir=p) as td:
            root=Path(td);spec=[];total=0
            for i,v in enumerate(views):
                fields(v,("id","role","camera","reference_sha256","reference_png_base64"),
                       ("id","role","camera","reference_sha256","reference_png_base64"))
                raw=decode(v["reference_png_base64"]);total+=len(raw)
                if total>MAX_UPLOAD:raise ValueError("combined reference upload exceeds budget")
                if mv.sha(raw)!=v["reference_sha256"]:raise ValueError("reference hash mismatch")
                png_dimensions(raw,mv.ref.MAX_PIXELS)
                path=root/(str(i)+".png");path.write_bytes(raw)
                spec.append({k:v[k] for k in ("id","role","camera","reference_sha256")}|{"path":path})
            out=root/"result"
            report=mv.run(g,j.blobs,spec,out,proposals=a.get("proposals",[]),limits=a.get("limits"),
                          samples=a.get("samples",8),blender=self.blender)
            archive=root/"evidence.zip"
            check=mv.bundle(g,j.blobs,out,archive,expected_hash=report["report_hash"],max_bytes=MAX_ARTIFACT)
            manifest=self.artifact(p,j,a["revision"],(out/"report.json").read_bytes(),"application/json","reference-report")
            evidence=self.artifact(p,j,a["revision"],archive.read_bytes(),"application/zip","reference-evidence")
        return {"report":manifest,"bundle":evidence,"verification":check,"selected":report["selected"],
                "passed":report["passed"],"physical_timed_instant":"FAIL","realism":"FAIL"}

    def export(self,a):
        fields(a,("project","revision","profile","character","motion"),("project","revision","profile"))
        p,j,g=self.checked(a)
        if a["profile"]=="static_pbr":
            if "character" in a or "motion" in a:raise ValueError("unexpected character arguments")
            raw=pbr_glb.encode(g,j.blobs);check=pbr_glb_verify.verify(g,j.blobs,raw)
        elif a["profile"]=="character":
            if "character" not in a or "motion" not in a:raise ValueError("character and motion required")
            raw=character_glb.encode(g,a["character"],a["motion"])
            check=character_glb_verify.verify(g,a["character"],a["motion"],raw)
        elif a["profile"]=="character_pbr":
            if "character" not in a or "motion" not in a:raise ValueError("character and motion required")
            raw=character_pbr.encode(g,j.blobs,a["character"],a["motion"])
            check=character_pbr_verify.verify(g,j.blobs,a["character"],a["motion"],raw)
        else:raise ValueError("unsupported export profile")
        return {"artifact":self.artifact(p,j,a["revision"],raw,"model/gltf-binary","glb"),"verification":check}

    def read(self,a):
        fields(a,("project","artifact","offset","length"),("project","artifact"))
        p,j=self.project(a["project"]);key=a["artifact"]
        if not isinstance(key,str) or not SHA.fullmatch(key):raise ValueError("invalid artifact ID")
        manifest=json.loads((p/"artifacts"/(key+".json")).read_bytes())
        if digest(manifest)!=key or manifest.get("protocol")!="forge.studio-artifact/1":
            raise ValueError("artifact manifest mismatch")
        offset=a.get("offset",0);length=a.get("length",MAX_CHUNK)
        if type(offset)!=int or type(length)!=int or not 0<=offset<=manifest["bytes"] or not 1<=length<=MAX_CHUNK:
            raise ValueError("invalid artifact range")
        path=j.blobs.verify(manifest["object"],manifest["bytes"])
        with path.open("rb") as f:f.seek(offset);chunk=f.read(length)
        return {"artifact":key,"offset":offset,"next_offset":offset+len(chunk),"bytes":manifest["bytes"],
                "base64":base64.b64encode(chunk).decode("ascii")}

    def call(self,name,a):
        if name=="forge_studio_capabilities":
            fields(a,(),())
            return {"protocol":"forge.studio-tools/1","tools":[t["name"] for t in TOOLS],
                    "limits":{"message_bytes":MAX_MESSAGE,"upload_bytes":MAX_UPLOAD,"chunk_bytes":MAX_CHUNK},
                    "seed":"registered orthographic visual hull; hidden geometry inferred",
                    "physical_timed_instant":"FAIL","realism":"FAIL"}
        if name=="forge_studio_open":return self.open(a)
        if name=="forge_studio_seed":return self.seed(a)
        if name=="forge_studio_rgbd":return self.rgbd(a)
        if name=="forge_studio_rgbd_verify":return self.rgbd_verify(a)
        if name=="forge_studio_seed_verify":return self.seed_verify(a)
        if name=="forge_studio_edit":return self.edit(a)
        if name=="forge_studio_rig_fit":return self.rig(a)
        if name=="forge_studio_garment":return self.garment(a)
        if name=="forge_studio_render":return self.render(a)
        if name=="forge_studio_export_video":return self.export_video(a)
        if name=="forge_studio_reference_views":return self.reference_views(a)
        if name=="forge_studio_export":return self.export(a)
        if name=="forge_studio_verify_pose":return self.verify_pose(a)
        if name=="forge_studio_read":return self.read(a)
        if name in ("forge_studio_inspect","forge_studio_node"):
            allowed=("project","revision","offset","limit") if name.endswith("inspect") else ("project","revision","node")
            fields(a,allowed,("project","revision") if name.endswith("inspect") else ("project","revision","node"))
            p,j,g=self.checked(a)
            if name.endswith("node"):
                n=g.nodes[a["node"]];spec=n.spec();size=len(canonical(spec))
                return {"id":n.id,"kind":n.kind,"inputs":list(n.inputs),"content_hash":n.content_hash,
                        "spec":spec if size<=MAX_CHUNK else None,"spec_bytes":size,"truncated":size>MAX_CHUNK}
            off=a.get("offset",0);limit=a.get("limit",100)
            if type(off)!=int or type(limit)!=int or off<0 or not 1<=limit<=500:raise ValueError("invalid page")
            keys=sorted(g.nodes);rows=[{"id":k,"kind":g.nodes[k].kind,"inputs":list(g.nodes[k].inputs),
                                       "content_hash":g.nodes[k].content_hash} for k in keys[off:off+limit]]
            return {"source_hash":g.source_hash,"outputs":list(g.outputs),"count":len(keys),"nodes":rows}
        raise ValueError("unknown studio tool")


def dispatch(msg,studio):
    def error(code,message,ident=None):return {"jsonrpc":"2.0","id":ident,"error":{"code":code,"message":message}}
    if not isinstance(msg,dict) or msg.get("jsonrpc")!="2.0" or not isinstance(msg.get("method"),str):
        return error(-32600,"Invalid request")
    if "id" not in msg:return None
    ident=msg["id"];method=msg["method"];p=msg.get("params",{})
    def response(result):return {"jsonrpc":"2.0","id":ident,"result":result}
    if not isinstance(p,dict):return error(-32602,"Invalid params",ident)
    if method=="initialize":
        v=p.get("protocolVersion")
        return response({"protocolVersion":v if v in VERSIONS else VERSIONS[0],
                         "capabilities":{"tools":{"listChanged":False}},
                         "serverInfo":{"name":"forge-studio","version":"0.1.0"}})
    if method=="ping":return response({})
    if method=="tools/list":return response({"tools":TOOLS})
    if method=="tools/call":
        try:
            fields(p,("name","arguments"),("name",))
            result=studio.call(p["name"],p.get("arguments",{}))
            return response({"content":[{"type":"text","text":canonical(result).decode()}],"isError":False})
        except (ValueError,KeyError,TypeError,RuntimeError,OSError,TimeoutError) as exc:
            return response({"content":[{"type":"text","text":str(exc)}],"isError":True})
    return error(-32601,"Method not found",ident)


def serve(stdin,stdout,studio):
    from .scenegraph import _pairs
    def bad_constant(x):raise ValueError("nonfinite JSON")
    while True:
        line=stdin.buffer.readline(MAX_MESSAGE+1)
        if not line:break
        if len(line)>MAX_MESSAGE:
            while line and not line.endswith(b"\n"):line=stdin.buffer.readline(MAX_MESSAGE+1)
            result={"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Message too large"}}
        else:
            try:result=dispatch(json.loads(line,object_pairs_hook=_pairs,parse_constant=bad_constant),studio)
            except (ValueError,UnicodeDecodeError,RecursionError):
                result={"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Parse error"}}
        if result is not None:stdout.write(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n");stdout.flush()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--workspace",type=Path,required=True)
    p.add_argument("--blender",default="blender");a=p.parse_args()
    studio=Studio(a.workspace,a.blender)
    try:serve(sys.stdin,sys.stdout,studio)
    finally:studio.close()


if __name__=="__main__":main()
