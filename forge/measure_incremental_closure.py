"""Measure CAS verification work for identical edits, full vs incremental.

Counts are actual calls to Blobs.verify and Objects.get/JsonStore.get, not
wall-clock proof. Temporary encoding, OS cache traffic and array arithmetic are
not counted as CAS hash bytes. No rendering or physical claim is made.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import platform
import sys
import numpy as np
from pathlib import Path
import tempfile
import time

from .dissection import DissectionJournal
from .dissection_assets import Blobs
from .merkle_arrays import JsonStore, ArrayPages
from . import merkle_arrays, dissection, dissection_assets
from .scenegraph import canonical
from .world_kernel_bridge import import_world


class CountBlobs(Blobs):
    def reset(self):
        self.calls=0
        self.bytes=0
        self.unique={}
    def __init__(self,root,sync_dir):
        super().__init__(root,sync_dir)
        self.reset()
    def verify(self,sha,size):
        path=super().verify(sha,size)
        self.calls+=1
        self.bytes+=size
        self.unique[sha]=size
        return path


def measure(package,assets,*,require_external=True):
    graph=import_world(package)
    with tempfile.TemporaryDirectory(prefix="forge-incremental-study-") as td:
        j=DissectionJournal(Path(td)/"journal")
        from .dissection import _sync_dir
        j.blobs=CountBlobs(j.root/"blobs",_sync_dir)
        base=j.create(graph,asset_roots=[package,*assets],require_external=require_external)
        h=j.page_array(base,"world/terrain","height",[64,64])
        p=j.page_array(h,"world/trees","trees",[256,7])
        slow=j.fork(p,"full_scan")
        # Forks share the same immutable stores; instrument both paths equally.
        slow.blobs,slow.objects,slow.index=j.blobs,j.objects,j.index
        height_old=ArrayPages(j.checkout(p).nodes["world/terrain"].spec()["params"]["payload"]["height"],j.blobs)
        row,col=520,410
        height_change=[{"row":row,"col":col,"value":float(height_old[row,col])+.25}]
        trees_old=ArrayPages(j.checkout(p).nodes["world/trees"].spec()["params"]["payload"]["trees"],j.blobs)
        scale_change=[{"row":17,"scale":float(trees_old[17,4])*1.125}]

        def run(label,action):
            j.blobs.reset()
            object_counts=Counter()
            original_get=j.objects.get
            original_json_get=JsonStore.get
            original_node=merkle_arrays.Vector._node
            original_page=merkle_arrays.read_page
            original_archive=dissection.archive_graph
            original_asset_archive=dissection_assets.archive_graph
            work=Counter()
            def node(vector,*args):
                work["merkle_nodes_validated"]+=1
                return original_node(vector,*args)
            def page(obj,*args):
                work["pages_validated:"+obj["protocol"]]+=1
                return original_page(obj,*args)
            def archive(fn):
                def wrapped(graph,*args,**kwargs):
                    work["full_closure_graph_nodes_scanned"]+=len(graph.nodes)
                    work["full_closure_scans"]+=1
                    return fn(graph,*args,**kwargs)
                return wrapped
            def get(h):
                value=original_get(h)
                typ=value.get("t","other") if isinstance(value,dict) else "other"
                object_counts[typ]+=1
                return value
            def json_get(store,ref):
                value=original_json_get(store,ref)
                typ=value.get("t",value.get("protocol","other")) if isinstance(value,dict) else "other"
                object_counts["blob-json:"+typ]+=1
                return value
            j.objects.get=get
            JsonStore.get=json_get
            merkle_arrays.Vector._node=node
            merkle_arrays.read_page=page
            dissection.archive_graph=archive(original_archive)
            dissection_assets.archive_graph=archive(original_asset_archive)
            t=time.perf_counter()
            try:
                result=action()
            finally:
                j.objects.get=original_get
                JsonStore.get=original_json_get
                merkle_arrays.Vector._node=original_node
                merkle_arrays.read_page=original_page
                dissection.archive_graph=original_archive
                dissection_assets.archive_graph=original_asset_archive
            return result,{"label":label,"work_nodes":dict(sorted(work.items())),
                "cas_verify_calls":j.blobs.calls,
                "cas_bytes_hashed":j.blobs.bytes,"unique_cas_objects_hashed":len(j.blobs.unique),
                "unique_cas_bytes_hashed":sum(j.blobs.unique.values()),
                "json_node_reads_by_type":dict(sorted(object_counts.items())),
                "wall_seconds":time.perf_counter()-t}

        def height_edit(journal,rev):
            v=journal.pin_grid(rev,"world/terrain",[row,col,2,2])
            return journal.apply_grid(rev,v,height_change)
        def tree_edit(journal,rev):
            v=journal.pin_instances(rev,"world/trees","trees",[17,1])
            return journal.apply_instances(rev,v,scale_change)

        slow_h,bh=run("full closure height",lambda:height_edit(slow,p))
        slow_t,bt=run("full closure instance",lambda:tree_edit(slow,slow_h))
        _,seal=run("one-time checkpoint",lambda:j.index_closure(p))
        fast_h,ah=run("incremental height",lambda:height_edit(j,p))
        fast_t,at=run("incremental instance",lambda:tree_edit(j,fast_h))
        if j.checkout(fast_t).source_hash!=slow.checkout(slow_t).source_hash:
            raise ValueError("incremental graph differs from full-closure graph")
        for rev in (slow_t,fast_t):
            if not j.verify_history(rev)["verified"]:
                raise ValueError("history failed")
        for row in (bh,bt):
            if not row["work_nodes"].get("full_closure_scans") or row["cas_bytes_hashed"]<=0:
                raise ValueError("full scan instrumentation did not run")
        for row in (ah,at):
            if row["work_nodes"].get("full_closure_scans",0):
                raise ValueError("incremental path performed a full closure scan")
        cat=j.asset_catalog(p)
        return {"protocol":"forge.incremental-closure-study/1",
            "engine_archive":j.revision(p)["engine"],
            "runtime":{"python":sys.version.split()[0],"numpy":np.__version__,
                       "platform":sys.platform,"machine":platform.machine()},
            "source_hash":graph.source_hash,"source_height_shape":list(height_old.shape),
            "source_instance_shape":list(trees_old.shape),
            "height_pages":height_old.nr*height_old.nc,"instance_pages":trees_old.nr*trees_old.nc,
            "baseline_catalog_objects":len(cat["objects"]),"baseline_catalog_bytes":sum(cat["objects"].values()),
            "full_scan":[bh,bt],"checkpoint":seal,"incremental":[ah,at],
            "same_canonical_graph":True,"both_histories_verified":True,
            "source_input_pins":{x["path"]:x["sha256"] for x in cat["external"]
                                  if x["present"] and x["path"].startswith("usgs/")},
            "external_assets_present":sum(x["present"] for x in cat["external"]),
            "external_assets_total":len(cat["external"]),
            "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparison":False,
            "benchmark_law":{"model_tier":"none; deterministic compiler","ai_api_calls":0,
                "largest_ai_comparator":"not measured","energy":"not measured",
                "build_preview_video_export":"not measured",
                "separability":"height/original height and instance rows remain separate"},
            "scope":"Same paged graph and edits, unsealed full-closure path versus sealed incremental path. "
                "CAS bytes are bytes hashed by successful Blobs.verify calls, including repeats; "
                "JSON node reads count Objects.get and JsonStore.get. Excludes temporary-file "
                "hashing, mmap arithmetic, OS caching, and compiler graph scans. "
                "Checkpoint and initial migration are separate full scans. Single local runs; "
                "not physical-device, display, visual, or billion-node evidence."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--package",type=Path,required=True)
    p.add_argument("--asset-root",type=Path,action="append",default=[])
    p.add_argument("--allow-missing-external",action="store_true")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=measure(a.package,a.asset_root,require_external=not a.allow_missing_external)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")


if __name__=="__main__":
    main()
