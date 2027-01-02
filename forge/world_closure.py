"""Enumerate the cold, pinned asset closure of a semantic world.

glTF buffers and images are followed explicitly. Blender files may link
external images, so their whole pinned directory is conservatively retained.
No source data or reference photo is required to render an already built graph.
"""
from __future__ import annotations
import json
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit
from .world_assets import file_hash
from .world_graph import digest, load_graph

PRUNABLE_OBJECTS={
    "fir_full/fir_tree_01_1k.blend":[f"fir_tree_01_{v}_LOD{n}" for n in (1,2) for v in "abc"],
    "tree_small_full/tree_small_02_1k.blend":["tree_small_02_LOD1"],
}


def _relative(parent, uri):
    p=urlsplit(uri)
    if p.scheme == "data": return None
    if p.scheme or p.netloc or p.query or p.fragment:
        raise ValueError("external glTF URI is not pinned: "+uri)
    rel=PurePosixPath(unquote(p.path))
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError("unsafe glTF URI: "+uri)
    return str(PurePosixPath(parent)/rel)


def closure(graph, assets, verify=True, derivations=None):
    graph, assets=Path(graph),Path(assets)
    manifest=json.loads((graph/"assets.json").read_text())["assets"]
    g=load_graph(graph)
    b=g["nodes"]["world/materials"]["attributes"]["bindings"]
    names=set(b["terrain"][k] for k in ("ground","grass","rock"))
    for role in ("trees","broadleaf","grass","ferns","rocks"):
        name=b[role]["asset"];names.add(name)
        path=PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or "\\" in name:
            raise ValueError("unsafe asset: "+name)
        if path.suffix.lower()==".blend":
            # Conservatively include all pinned siblings and subdirectories.
            prefix=str(path.parent)+"/"
            names.update(k for k in manifest if k.startswith(prefix))
        elif path.suffix.lower()==".gltf":
            if name not in manifest: raise ValueError("unlisted glTF: "+name)
            if file_hash(assets/name)!=(manifest[name]["sha256"],manifest[name]["bytes"]):
                raise ValueError("changed glTF: "+name)
            data=json.loads((assets/name).read_text())
            for group in ("buffers","images"):
                for item in data.get(group,[]):
                    if "uri" in item:
                        child=_relative(path.parent,item["uri"])
                        if child is not None:names.add(child)
        else:
            raise ValueError("unsupported asset container: "+name)
    original_inventory={}
    for name in sorted(names):
        p=PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or "\\" in name: raise ValueError("unsafe asset: "+name)
        if name not in manifest: raise ValueError("unlisted dependency: "+name)
        spec=manifest[name]
        original_inventory[name]={"sha256":spec["sha256"],"bytes":spec["bytes"]}
    inventory={k:dict(v) for k,v in original_inventory.items()}
    derived_pin=None
    if derivations is not None:
        d=json.loads(Path(derivations).read_text())
        if (d.get("protocol")!="forge.world-derived-assets/1" or d.get("source_root")!=g["root"]
                or d.get("source_inventory_sha256")!=digest(original_inventory)
                or d.get("pruner_sha256")!=file_hash(Path(__file__).with_name("blend_prune.py"))[0]
                or set(d.get("derived",{}))!=set(PRUNABLE_OBJECTS)):
            raise ValueError("invalid derived asset provenance")
        for name,entry in d["derived"].items():
            if (entry["source_sha256"]!=inventory[name]["sha256"]
                    or entry["source_bytes"]!=inventory[name]["bytes"]
                    or entry["objects"]!=PRUNABLE_OBJECTS[name]
                    or entry["source_fingerprint_sha256"]!=entry["derived_fingerprint_sha256"]):
                raise ValueError("invalid subset provenance: "+name)
            inventory[name]={"sha256":entry["derived_sha256"],"bytes":entry["derived_bytes"]}
        if sum(x["bytes"] for x in inventory.values())!=d["derived_closure_bytes"]:
            raise ValueError("derived closure size mismatch")
        derived_pin=file_hash(derivations)[0]
    for name,spec in inventory.items():
        if verify and file_hash(assets/name)!=(spec["sha256"],spec["bytes"]):
            raise ValueError("asset mismatch: "+name)
    return {"protocol":"forge.world-asset-closure/1","root":g["root"],
            "inventory":inventory,"bytes":sum(x["bytes"] for x in inventory.values()),
            "inventory_sha256":digest(inventory),
            "derived_manifest_sha256":derived_pin,
            "note":"Conservative pinned .blend siblings; glTF image/buffer dependencies traversed."}
