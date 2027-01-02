"""Compare full mesh closure audit with one pinned incremental edit.

The pinned photograph yields an inferred silhouette surface; this is a
structural I/O study, not a visual, physical-device or billion-scale proof.
"""
import argparse
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from . import mesh_pages as mp
from .image_seed import ingest
from .measure_image_seed import prepare_views,SOURCE_URL,SOURCE_SHA256
from .scenegraph import compile_graph
from .scenegraph_edits import graph_document
from .dissection import DissectionJournal
from .dissection_assets import archive_graph
from .closure_delta import audit_checkpoint,verify_step


class TracedBlobs:
    def __init__(self,base):self.base=base;self.reset()
    def __getattr__(self,k):return getattr(self.base,k)
    def reset(self):self.calls=0;self.bytes=0;self.unique={}
    def verify(self,sha,size):
        self.calls+=1;self.bytes+=size;self.unique[sha]=size
        return self.base.verify(sha,size)
    def report(self):
        return {"verification_calls":self.calls,"verified_bytes_including_repeats":self.bytes,
                "unique_objects":len(self.unique),"unique_bytes":sum(self.unique.values())}


class TracedObjects:
    def __init__(self,base):self.base=base;self.reset()
    def __getattr__(self,k):return getattr(self.base,k)
    def reset(self):self.calls=0;self.bytes=0;self.unique={}
    def get(self,h):
        size=self.base.path(h).stat().st_size
        self.calls+=1;self.bytes+=size;self.unique[h]=size
        return self.base.get(h)
    def report(self):
        return {"get_calls":self.calls,"bytes_including_repeats":self.bytes,
                "unique_objects":len(self.unique),"unique_bytes":sum(self.unique.values())}


def measure(source):
    with tempfile.TemporaryDirectory(prefix="forge-mesh-pages-") as td:
        root=Path(td)
        graph,seed=ingest(prepare_views(source,root),depth_cells=8,cell_m=.01,mask_mode="luma")
        doc=graph_document(graph)
        mesh=next(n for n in doc["nodes"] if n["kind"]=="mesh")
        p=mesh["params"]
        j=DissectionJournal(root/"journal")
        d=mp.create(p,j.blobs,page_size=128)
        mesh["kind"]="paged_mesh";mesh["params"]={"descriptor":d}
        g=compile_graph(doc);base=j.create(g)
        checkpoint=j.index_closure(base)
        audit_checkpoint(j,base,checkpoint["checkpoint"])
        # Pick one identified outer vertex; tiny edit avoids a face inversion.
        i=max(range(len(p["vertices"])),key=lambda i:p["vertices"][i][0])
        point=list(p["vertices"][i]);point[0]+=1e-6
        changes=[{"index":i,"id":p["vertex_ids"][i],"point":point}]
        trace=TracedBlobs(j.blobs);j.blobs=trace
        meta=TracedObjects(j.objects);j.objects=meta;j.index.objects=meta
        from . import dissection
        with patch.object(dissection,"engine_archive",wraps=dissection.engine_archive) as engine_check:
            start=time.perf_counter()
            wire=j.pin_paged_mesh(base,mesh["id"],[i])
            head=j.apply_paged_mesh(base,wire,changes)
            fast=verify_step(j,base,head,trusted_checkpoint=checkpoint["checkpoint"])
            incremental=dict(trace.report(),journal_metadata=meta.report(),
                engine_manifest_rebuilds=engine_check.call_count,wall_seconds=time.perf_counter()-start)
            trace.reset();meta.reset();engine_check.reset_mock();start=time.perf_counter()
            full=archive_graph(j.checkout(head),(),trace)
            full_scan=dict(trace.report(),journal_metadata=meta.report(),
                engine_manifest_rebuilds=engine_check.call_count,wall_seconds=time.perf_counter()-start)
        return {"protocol":"forge.mesh-pages-study/1","source_url":SOURCE_URL,
                "source_sha256":SOURCE_SHA256,"vertices":seed["vertices"],"triangles":seed["triangles"],
                "page_size":128,"edited_vertices":1,"checkpoint_objects":checkpoint["audited_objects"],
                "full_audit":full_scan,"incremental_wire_commit_and_verify":incremental,
                "transition":fast,"full_catalog_objects":len(full["objects"]),
                "scope":"Instrumented CAS verify and journal object get calls/bytes, including repeats; "
                        "excludes internal put/link/stat I/O, initial import/checkpoint and OS cache effects. "
                        "Full vs incremental are different "
                        "operations on the same edited mesh. Source is a coarse photo-derived inferred surface.",
                "physical_timed_instant":"FAIL","realism":"FAIL","billion_scale":"UNMEASURED"}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();r=measure(a.source)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")


if __name__=="__main__":main()
