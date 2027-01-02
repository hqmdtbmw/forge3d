"""Measure semantic BVH query/refit parity on a pinned photo-derived mesh."""
import argparse
import json
from pathlib import Path
import tempfile
import time

from . import mesh_pages as mesh,mesh_spatial as spatial
from .mesh_spatial_verify import compare
from .image_seed import ingest
from .measure_image_seed import prepare_views,SOURCE_URL,SOURCE_SHA256
from .dissection import DissectionJournal
from .scenegraph import digest,compile_graph
from .scenegraph_edits import graph_document
from .mesh_spatial_wire import pick_wire
from .closure_delta import audit_checkpoint,verify_step
import numpy as np


def measure(source):
    with tempfile.TemporaryDirectory(prefix="forge-spatial-study-") as td:
        root=Path(td)
        g,seed=ingest(prepare_views(source,root),depth_cells=8,cell_m=.01,mask_mode="luma")
        geom=g.nodes[g.outputs[0]].inputs[0];p=g.nodes[geom].spec()["params"]
        journal=DissectionJournal(root/"journal");blobs=journal.blobs
        desc=mesh.create(p,blobs,page_size=128)
        doc=graph_document(g)
        node=next(n for n in doc["nodes"] if n["id"]==geom)
        node["kind"]="paged_mesh";node["params"]={"descriptor":desc}
        base=journal.create(compile_graph(doc))
        checkpoint=journal.index_closure(base)["checkpoint"]
        audit_checkpoint(journal,base,checkpoint)
        start=time.perf_counter();index=spatial.build(desc,blobs,leaf_size=32)
        build_s=time.perf_counter()-start
        initial_audit=spatial.verify_index(index,desc,blobs)
        v=p["vertices"]
        lo=[min(x[k] for x in v) for k in range(3)]
        hi=[max(x[k] for x in v) for k in range(3)]
        rays=[{"origin":[lo[0]+(x+.37)/12*(hi[0]-lo[0]),
                          lo[1]+(y+.61)/12*(hi[1]-lo[1]),hi[2]+.5],
               "direction":[.001,-.002,-1]} for y in range(12) for x in range(12)]
        start=time.perf_counter();before=compare(index,desc,blobs,rays)
        before_s=time.perf_counter()-start
        face=p["triangles"][len(p["triangles"])//2]
        a,b,c=(np.asarray(v[i],float) for i in face)
        normal=np.cross(b-a,c-a);normal/=np.linalg.norm(normal)
        pick=pick_wire(journal,base,geom,index,((a+b+c)/3+normal*1e-5).tolist(),(-normal).tolist())
        if pick["wire"] is None:raise ValueError("reference face pick missed")
        selected=journal.read_paged_mesh(pick["wire"])["vertices"]
        vertex=max(selected,key=lambda x:(x["point"][0],x["index"]))
        point=list(vertex["point"]);point[0]+=1e-6
        head=journal.apply_paged_mesh(base,pick["wire"],[
            {"index":vertex["index"],"id":vertex["id"],"point":point}])
        verify_step(journal,base,head,trusted_checkpoint=checkpoint)
        changed=journal.checkout(head).nodes[geom].spec()["params"]["descriptor"]
        start=time.perf_counter();updated=spatial.refit(index,desc,changed,blobs)
        refit_s=time.perf_counter()-start
        replay=spatial.verify_refit(index,desc,changed,updated,blobs)
        final_audit=spatial.audit_index(updated,changed,blobs)
        after=compare(updated,changed,blobs,rays)
        return {"protocol":"forge.mesh-spatial-study/1","source_url":SOURCE_URL,
                "source_sha256":SOURCE_SHA256,"vertices":seed["vertices"],
                "triangles":seed["triangles"],"leaf_size":32,"initial_audit":initial_audit,
                "identities":{"mesh_before":desc["manifest"]["object"],
                              "mesh_after":changed["manifest"]["object"],
                              "index_before":index["manifest"]["object"],
                              "index_after":updated["manifest"]["object"],"rays":digest(rays),
                              "picked_face":pick["hit"]["face_id"],"wire":pick["wire"],
                              "journal_revision":head},
                "refit_audit":final_audit,"refit":replay,"before":before,"after":after,
                "cpu_seconds":{"build":build_s,"refit":refit_s,"before_query_and_brute":before_s},
                "physical_timed_instant":"FAIL","realism":"FAIL","billion_scale":"UNMEASURED",
                "frontier_comparator":"UNMEASURED","model_calls_in_study":0,
                "scope":"CPU compiler queries on an inferred photo silhouette. BVH page caches "
                        "are reused within each ray batch; not a render, physical capture, "
                        "frontier comparison or device performance proof."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();r=measure(a.source)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if r["before"]["passed"] and r["after"]["passed"] else 2)


if __name__=="__main__":main()
