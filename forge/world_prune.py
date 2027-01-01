"""Build smaller editable Blender asset libraries without changing used meshes.

The source is a pinned world closure. Only the explicitly used object datablocks
are written; Blender preserves their dependent meshes/materials. Fingerprints
are compared in two fresh Blender processes. Pixel equivalence and independent
realism approval remain separate mandatory gates.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from .world_assets import file_hash
from .world_closure import closure, PRUNABLE_OBJECTS
from .world_graph import digest

ROOT=Path(__file__).resolve().parents[1]
OBJECTS=PRUNABLE_OBJECTS
SCOPE=["vertex positions","edges","loop indices","polygon layout","material indices",
       "smooth flags","UV layers","material node types, unlinked inputs and links",
       "image paths","object transforms","modifier types","vertex group names"]

def invoke(blender, source, report, names, out=None):
    cmd=[blender,"-b","-noaudio","--factory-startup","--python-exit-code","1","-t","4",
         "-P",str(ROOT/"forge/blend_prune.py"),"--","--source",str(source),
         "--report",str(report),"--objects",*names]
    if out:cmd+=["--out",str(out)]
    p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False)
    if p.returncode:
        raise RuntimeError("Blender subset failed: "+p.stdout[-1500:].decode(errors="replace"))
    return json.loads(Path(report).read_text())

def prune(graph, assets, destination, blender="blender"):
    assets,destination=Path(assets).resolve(),Path(destination).absolute()
    if destination.exists():raise FileExistsError(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    original=closure(graph,assets)
    if not set(OBJECTS)<=set(original["inventory"]):
        raise ValueError("world does not use the supported tree libraries")
    version=subprocess.check_output([blender,"--version"],text=True).splitlines()[0]
    with tempfile.TemporaryDirectory(prefix=".prune-",dir=destination.parent) as tmp:
        tmp=Path(tmp); package=tmp/"package";package.mkdir()
        for name in original["inventory"]:
            dest=package/name;dest.parent.mkdir(parents=True,exist_ok=True)
            if name not in OBJECTS:shutil.copyfile(assets/name,dest)
        derived={}
        for i,(name,names) in enumerate(OBJECTS.items()):
            out=package/name;out.parent.mkdir(parents=True,exist_ok=True)
            before=invoke(blender,assets/name,tmp/f"source-{i}.json",names,out)
            after=invoke(blender,out,tmp/f"target-{i}.json",names)
            if before!=after:raise ValueError("subset fingerprint mismatch: "+name)
            sha,size=file_hash(out)
            derived[name]={"source_sha256":original["inventory"][name]["sha256"],
                "source_bytes":original["inventory"][name]["bytes"],
                "derived_sha256":sha,"derived_bytes":size,"objects":names,
                "source_fingerprint_sha256":digest(before),
                "derived_fingerprint_sha256":digest(after)}
        manifest={"protocol":"forge.world-derived-assets/1","source_root":original["root"],
          "source_inventory_sha256":original["inventory_sha256"],
          "source_closure_bytes":original["bytes"],"blender_version":version,
          "pruner_sha256":file_hash(ROOT/"forge/blend_prune.py")[0],
          "fingerprint_scope":SCOPE,"derived":derived,
          "derived_closure_bytes":original["bytes"]-sum(v["source_bytes"]-v["derived_bytes"]
                                                         for v in derived.values()),
          "visual_equivalence":"unverified; requires held-out renders and independent review"}
        (package/"derivations.json").write_text(json.dumps(manifest,indent=2)+"\n")
        if destination.exists():raise FileExistsError(destination)
        package.rename(destination)
    return manifest

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--graph",required=True);p.add_argument("--assets",required=True)
    p.add_argument("--out",required=True);p.add_argument("--blender",default="blender")
    a=p.parse_args()
    m=prune(a.graph,a.assets,a.out,a.blender)
    print(json.dumps({"source_bytes":m["source_closure_bytes"],
                      "derived_bytes":m["derived_closure_bytes"],
                      "visual_equivalence":m["visual_equivalence"]},indent=2))

if __name__=="__main__":main()
