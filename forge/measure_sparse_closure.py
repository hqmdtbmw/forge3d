"""Compare full-graph and sparse authenticated closure verification.

The mesh is derived from the pinned NASA photograph; extra disconnected
materials are synthetic semantic-index load, not additional real geometry.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import tempfile
import time

from . import mesh_pages
from .closure_delta import verify_step, audit_checkpoint
from .sparse_closure import verify_sparse_step
from .dissection import DissectionJournal
from .image_seed import ingest
from .measure_image_seed import prepare_views, SOURCE_URL, SOURCE_SHA256
from .scenegraph import compile_graph
from .scenegraph_edits import graph_document


class TraceObjects:
    def __init__(self,base):self.base=base;self.reset()
    def __getattr__(self,k):return getattr(self.base,k)
    def reset(self):self.calls=0;self.bytes=0;self.unique={};self.types=Counter()
    def get(self,h):
        p=self.base.path(h);size=p.stat().st_size
        value=self.base.get(h)
        self.calls+=1;self.bytes+=size;self.unique[h]=size
        self.types[value.get("t","other") if isinstance(value,dict) else "other"]+=1
        return value
    def report(self):
        return {"reads":self.calls,"bytes_including_repeats":self.bytes,
                "unique_objects":len(self.unique),"unique_bytes":sum(self.unique.values()),
                "reads_by_type":dict(sorted(self.types.items()))}


class TraceBlobs:
    def __init__(self,base):self.base=base;self.reset()
    def __getattr__(self,k):return getattr(self.base,k)
    def reset(self):self.calls=0;self.bytes=0;self.unique={}
    def verify(self,h,n):
        p=self.base.verify(h,n);self.calls+=1;self.bytes+=n;self.unique[h]=n;return p
    def report(self):
        return {"reads":self.calls,"bytes_including_repeats":self.bytes,
                "unique_objects":len(self.unique),"unique_bytes":sum(self.unique.values())}


def measure(source,extra_counts):
    with tempfile.TemporaryDirectory(prefix="forge-sparse-study-") as td:
        root=Path(td)
        graph,seed=ingest(prepare_views(source,root),depth_cells=8,cell_m=.01,mask_mode="luma")
        original=graph_document(graph);mesh=next(n for n in original["nodes"] if n["kind"]=="mesh")
        vertices=mesh["params"]["vertices"];ids=mesh["params"]["vertex_ids"]
        i=max(range(len(vertices)),key=lambda k:vertices[k][0])
        point=list(vertices[i]);point[0]+=1e-6
        rows=[]
        for count in extra_counts:
            import copy
            j=DissectionJournal(root/("journal-"+str(count)))
            doc=copy.deepcopy(original)
            target=next(n for n in doc["nodes"] if n["id"]==mesh["id"])
            target["params"]={"descriptor":mesh_pages.create(mesh["params"],j.blobs,page_size=128)}
            target["kind"]="paged_mesh"
            doc["nodes"] += [{"id":f"unused.material.{k}","kind":"material",
                "params":{"albedo":[(k%101)/100,0.2,0.4]},"inputs":[]} for k in range(count)]
            parent=j.create(compile_graph(doc))
            checkpoint=j.index_closure(parent)["checkpoint"]
            audit_checkpoint(j,parent,checkpoint)
            wire=j.pin_paged_mesh(parent,mesh["id"],[i])
            child=j.apply_paged_mesh(parent,wire,[{"index":i,"id":ids[i],"point":point}])
            obj=TraceObjects(j.objects);blob=TraceBlobs(j.blobs)
            j.objects=obj;j.index.objects=obj;j.blobs=blob
            checkout=j.checkout
            checked=Counter()
            def count_checkout(*args,**kwargs):
                g=checkout(*args,**kwargs);checked["calls"]+=1;checked["nodes"]+=len(g.nodes);return g
            j.checkout=count_checkout
            def run(fn):
                obj.reset();blob.reset();checked.clear();start=time.perf_counter()
                result=fn(j,parent,child,trusted_checkpoint=checkpoint)
                return {"verified":result["verified"],"wall_seconds":time.perf_counter()-start,
                        "scene_checkouts":dict(checked),"journal":obj.report(),"cas":blob.report(),
                        "new_objects":result["new_objects"],"new_bytes":result["new_bytes"]}
            full=run(verify_step);sparse=run(verify_sparse_step)
            if not (full["verified"] and sparse["verified"] and full["new_bytes"]==sparse["new_bytes"]
                    and not sparse["scene_checkouts"]):
                raise ValueError("sparse verification disagrees with full verifier")
            rows.append({"synthetic_extra_material_nodes":count,"scene_nodes":len(doc["nodes"]),
                         "full":full,"sparse":sparse})
        return {"protocol":"forge.sparse-closure-study/1","source_url":SOURCE_URL,
                "source_sha256":SOURCE_SHA256,"vertices":seed["vertices"],"triangles":seed["triangles"],
                "cases":rows,"physical_timed_instant":"FAIL","realism":"FAIL",
                "billion_scale":"UNMEASURED","frontier_comparator":"UNMEASURED",
                "scope":"Actual verifier reads including repeats; graph padding is synthetic and disconnected. "
                        "Full and sparse checks have different scope: sparse links the legacy flat source hash "
                        "but does not rebuild it or re-audit untouched physical blobs. Excludes initial "
                        "checkpoint, commit, OS cache and write I/O. No visual or device proof."}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--counts",type=int,nargs="+",default=[0,128,1024,4096])
    a=p.parse_args()
    if a.out.exists() or a.out.is_symlink() or any(not 0<=n<=15000 for n in a.counts):
        p.error("new output and bounded nonnegative counts required")
    r=measure(a.source,a.counts)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")


if __name__=="__main__":main()
