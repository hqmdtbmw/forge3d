"""Lossless metadata bridge for the existing forge.world-graph/1 package.

The semantic kernel owns edits. Original NPY files are immutable content-addressed
assets; export is a derived compatibility view, never a second editable state.
Requires the #25 world_graph module. No renderer capability is inferred.
"""
from pathlib import Path
import json
import shutil
from .scenegraph import compile_graph

STAGE = "world/layers"
CAMERA = "world/camera"
ENV = "world/light"
ROOT = "world/root"


def _api():
    try:
        from . import world_graph as api
    except ImportError as exc:
        raise ValueError("forge.world-graph/1 adapter requires the #25 world_graph module") from exc
    if api.PROTOCOL!="forge.world-graph/1":
        raise ValueError("unsupported legacy world protocol")
    return api


def _safe(root, relative):
    root=Path(root).resolve(strict=True)
    path=(root/relative).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("world package file escapes its root")
    return path


def _load_legacy(api, package):
    package=Path(package).resolve(strict=True)
    # Check fixed paths and every declared object before the legacy loader
    # follows it. Object names are derived from validated SHA-256 only.
    manifest=json.loads(_safe(package,"graph.json").read_text())
    _safe(package,"assets.json")
    for node in manifest.get("nodes",{}).values():
        for desc in node.get("payload",{}).values():
            sha=desc.get("object")
            if not isinstance(sha,str) or len(sha)!=64 or any(c not in "0123456789abcdef" for c in sha):
                raise ValueError("invalid object identity")
            _safe(package,"objects/"+sha+".npy")
    return api.load_graph(package)


def import_world(package):
    api=_api()
    legacy=_load_legacy(api,package)
    old=legacy["nodes"]
    if set(old)!=set(api.SPECS) or STAGE in old:
        raise ValueError("unexpected legacy node inventory")
    nodes=[]
    for ident,(kind,arrays,deps) in api.SPECS.items():
        n=old[ident]
        if ident==ROOT:
            nodes.append({"id":ROOT,"kind":"world","params":{
                "time_seconds":0,"legacy_attributes":n["attributes"]},
                "inputs":[STAGE,CAMERA,ENV]})
        elif ident==CAMERA:
            nodes.append({"id":ident,"kind":"camera","params":n["attributes"],"inputs":list(deps)})
        elif ident==ENV:
            nodes.append({"id":ident,"kind":"environment","params":n["attributes"],"inputs":list(deps)})
        else:
            nodes.append({"id":ident,"kind":"layer","params":{"type":kind,"payload":n["payload"],
                          "attributes":n["attributes"]},"inputs":list(deps)})
    deps=[x for x in api.SPECS[ROOT][2] if x not in (CAMERA,ENV)]
    nodes.append({"id":STAGE,"kind":"layer_set","params":{"format":api.PROTOCOL},"inputs":deps})
    return compile_graph({"version":1,"nodes":nodes,"outputs":[ROOT]})


def _validate_attributes(api, ident, before, after):
    if before==after:
        return before
    if ident not in api.ATTRIBUTE_FIELDS:
        raise ValueError("immutable legacy attributes changed: "+ident)
    changes={}
    for field in api.ATTRIBUTE_FIELDS[ident]:
        if ident=="world/materials":
            part,key=field.split(".")
            a,b=before["bindings"][part][key],after["bindings"][part][key]
        else:
            a,b=before[field],after[field]
        if a!=b:changes[field]=b
    normalized=api._edited_attributes(ident,before,changes) if changes else before
    if not changes or normalized!=after:
        raise ValueError("unsupported legacy attribute change: "+ident)
    return normalized


def export_world(graph, source_package, destination, *, object_store=None):
    """Materialize a #25-compatible view from the canonical graph and immutable CAS.

    The original package is an immutable source/asset store and validation
    baseline, not a second editable graph. New payload objects must already exist
    under its content-addressed objects directory.
    """
    api=_api()
    source=Path(source_package).resolve(strict=True)
    baseline=_load_legacy(api,source)["nodes"]
    store=Path(object_store).resolve(strict=True) if object_store is not None else None
    ids=graph.world_ids()
    if not ids or ids["stage"]!=STAGE or graph.outputs!=(ROOT,) or ids["camera"]!=CAMERA or ids["environment"]!=ENV:
        raise ValueError("not a #25-compatible canonical world; export would discard additional semantic state")
    if ids["bindings"] or set(graph.nodes)!=(set(api.SPECS)|{STAGE}):
        raise ValueError("legacy export would discard additional semantic nodes")
    world=graph.nodes[ROOT].spec()
    if world["params"]["time_seconds"]!=0:
        raise ValueError("legacy package has no timeline; export at time zero only")
    attrs={ROOT:world["params"].get("legacy_attributes")}
    if attrs[ROOT]!=baseline[ROOT]["attributes"]:
        raise ValueError("legacy root metadata changed")
    attrs[CAMERA]=graph.nodes[CAMERA].spec()["params"]
    attrs[ENV]=graph.nodes[ENV].spec()["params"]
    stage=graph.nodes[STAGE].spec()
    if stage["kind"]!="layer_set" or stage["inputs"]!=[x for x in api.SPECS[ROOT][2] if x not in (CAMERA,ENV)]:
        raise ValueError("legacy layer ordering changed")
    payloads={}
    for ident,(kind,arrays,deps) in api.SPECS.items():
        if ident==ROOT:continue
        if ident in (CAMERA,ENV):
            if graph.nodes[ident].inputs!=tuple(deps):
                raise ValueError("legacy dependency changed: "+ident)
        else:
            n=graph.nodes[ident].spec()
            if n["kind"]!="layer" or n["params"]["type"]!=kind or n["inputs"]!=list(deps):
                raise ValueError("legacy layer identity/dependencies changed: "+ident)
            attrs[ident]=n["params"]["attributes"]
            payloads.update(n["params"]["payload"])
    for ident in api.SPECS:
        attrs[ident]=_validate_attributes(api,ident,baseline[ident]["attributes"],attrs[ident])
    baseline_payloads={name:desc for node in baseline.values() for name,desc in node["payload"].items()}
    def write(root):
        import numpy as np
        shutil.copyfile(_safe(source,"assets.json"),root/"assets.json")
        (root/"objects").mkdir()
        resolved={}
        def resolve_tile(sha, size):
            if (not isinstance(sha,str) or len(sha)!=64
                    or any(c not in "0123456789abcdef" for c in sha)):
                raise ValueError("invalid height tile identity")
            for base in (source, store):
                if base is None:
                    continue
                for ext in (".json", ".npy"):
                    relative="objects/"+sha+ext
                    path=base/relative
                    if path.exists() or path.is_symlink():
                        found=_safe(base,relative)
                        if api.file_hash(found)!=(sha,size):
                            raise ValueError("height tile asset hash mismatch: "+sha)
                        return found
            raise FileNotFoundError("height tile asset: "+sha)
        for name,desc in payloads.items():
            if desc.get("storage") in ("height-tiles/2","instance-pages/1"):
                from .merkle_arrays import ArrayPages
                class ExportBlobs:
                    def verify(self,sha,size):
                        return resolve_tile(sha,size)
                resolved[name]=api._put_array(root,name,ArrayPages(desc,ExportBlobs()).materialize())
                continue
            if desc.get("storage")=="height-tiles/1":
                from .height_tiles import materialize
                if name!="height":
                    raise ValueError("height tiles bound to a non-height payload")
                resolved[name]=api._put_array(root,name,materialize(desc,resolve_tile))
                continue
            if desc.get("storage")=="instance-scale-overlay/1":
                from .world_overlay import materialize_overlay
                array=materialize_overlay(desc,source,store,baseline_payloads[name])
                resolved[name]=api._put_array(root,name,array)
                continue
            resolved[name]=desc
            sha=desc["object"]
            relative="objects/"+sha+".npy"
            # Original objects stay in the immutable source package. Edits may
            # reference new immutable objects in an explicit content store.
            # Never substitute a different object when a source is corrupt.
            if (source/relative).exists() or (source/relative).is_symlink():
                src=_safe(source,relative)
            elif store is not None:
                src=_safe(store,relative)
            else:
                raise FileNotFoundError(relative)
            if api.file_hash(src)!=(sha,desc["bytes"]):
                raise ValueError("legacy asset hash mismatch: "+sha)
            dst=root/"objects"/(sha+".npy")
            if not dst.exists():shutil.copyfile(src,dst)
        rebuilt=api._graph(api._rebuild_nodes(resolved,attrs))
        api._write_json(root/"graph.json",rebuilt)
        api.load_graph(root)  # validate the actual exported bytes and all dependencies
        arrays={name:np.load(root/"objects"/(desc["object"]+".npy"),mmap_mode="r",allow_pickle=False)
                for name,desc in resolved.items()}
        api._check_arrays(arrays)
    return api._safe_new_directory(destination,write)
