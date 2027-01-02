"""Measure editable skin/rig mechanics on the pinned NASA photo silhouette.

This is a structural study of a coarse inferred surface, not anatomical,
identity, garment-fit, real-time, or production-visual proof.
"""
import argparse
import json
from pathlib import Path
import tempfile
import time

from .image_seed import ingest
from .measure_image_seed import prepare_views, SOURCE_SHA256, SOURCE_URL
from .scenegraph import compile_graph
from .scenegraph_edits import graph_document
from .rig_fit import rig_node
from .skin_kernel import auto_bind, motion_gate
from .world_runtime import evaluate_world
from .dissection import DissectionJournal


def build(source,root):
    graph,seed=ingest(prepare_views(source,root),depth_cells=8,cell_m=.01,mask_mode="luma")
    doc=graph_document(graph)
    inst=graph.outputs[0]
    geom=graph.nodes[inst].inputs[0]
    def node(id,kind,params,inputs=()):
        return {"id":id,"kind":kind,"params":params,"inputs":list(inputs)}
    landmarks=[
        {"id":"root","parent":None,"position":[0,0,0],"aim":"upper"},
        {"id":"upper","parent":"root","position":[0,.12,0],"aim":None}]
    import math
    motion={"duration":1,"tracks":[{"joint":"upper","keys":[
        {"time":0,"translation":[0,.12,0],"rotation":[0,0,0,1]},
        {"time":1,"translation":[0,.12,0],
         "rotation":[0,0,math.sin(math.pi/24),math.cos(math.pi/24)]}]}]}
    doc["nodes"].extend([rig_node("rig",landmarks),
        node("motion","motion",motion,["rig"]),
        node("body","body",{},[inst,"rig"]),
        node("character","character",{},["body","motion"]),
        node("stage","group",{},[inst]),
        node("camera","camera",{"position":[0,.15,1],"look_at":[0,.15,0],
             "up":[0,1,0],"fov_deg":40,"width":256,"height":256}),
        node("sky","environment",{"radiance":[1,1,1]}),
        node("world","world",{"time_seconds":.5},["stage","camera","sky","character"])])
    doc["outputs"]=["world"]
    base=compile_graph(doc)
    skin=auto_bind(base,inst,"rig","skin",influences=2)
    doc["nodes"].append(skin)
    next(n for n in doc["nodes"] if n["id"]=="body")["inputs"].append("skin")
    bound=compile_graph(doc)
    return bound,seed,geom,inst


def measure(source):
    start=time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="forge-character-study-") as td:
        root=Path(td)
        bound,seed,geom,inst=build(source,root)
        skin=bound.nodes["skin"].spec()
        landmarks=bound.nodes["rig"].spec()["params"]["fit"]["landmarks"]
        gate=motion_gate(bound,"skin","motion",[0,.25,.5,.75,1],
                         min_stretch=.5,max_stretch=1.5,max_step_m=.05)
        frame=evaluate_world(bound)
        journal=DissectionJournal(root/"journal")
        rev=journal.create(bound)
        # Only the motion changes; geometry, skin and rig remain independently owned.
        head=journal.apply(rev,[{"op":"set_parameter","node":"motion",
            "path":["tracks",0,"keys",1,"rotation"],"value":[0,0,0,1]}])
        edited=journal.checkout(head)
        history=journal.verify_history(head)
        retained={k:bound.nodes[k].content_hash==edited.nodes[k].content_hash
                  for k in (geom,inst,"rig","skin","body")}
        return {"protocol":"forge.character-binding-study/1",
                "source_url":SOURCE_URL,"source_sha256":SOURCE_SHA256,
                "source":"NASA public-domain photo, coarse manually outlined 32x32 crop",
                "seed_vertices":seed["vertices"],"seed_triangles":seed["triangles"],
                "seed_depth":"inferred extrusion; not measured anatomy",
                "rig_joints":len(landmarks),"skin_vertices":len(skin["params"]["weights"]),
                "sampled_motion":gate,"projected_parts":sorted(frame.deformed_parts),
                "unchanged_after_motion_edit":retained,"history_verified":history["verified"],
                "history_revisions":history["revisions"],
                "wall_seconds":time.perf_counter()-start,
                "physical_timed_instant":"FAIL","realism":"FAIL","identity":"UNVERIFIED",
                "garment_fit":"UNVERIFIED","frontier_comparator":"UNMEASURED",
                "scope":"Structural skin mechanics with supplied landmarks; no anatomical inference, "
                        "cloth simulation, identity certification, or live-frame proof."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    result=measure(a.source)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")


if __name__=="__main__":main()
