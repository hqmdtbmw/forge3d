"""Read-only hierarchical verification of supported persistent dissection edits.

The caller must independently trust the parent revision and audited checkpoint.
The journal's semantic radix root is verified exactly, as is its incremental
asset-closure root. The legacy flat scene hash is *linked*, not recomputed:
use verify_history for full scene/engine/physical asset auditing.
"""
from __future__ import annotations

import copy
import json
from types import SimpleNamespace

from .dissection import Radix, _hash
from .scenegraph import canonical, digest
from . import merkle_arrays, mesh_pages
from .dissection_grid import grid_edit, grid_wire
from .dissection_arrays import instance_edit, instance_wire


class ReadThroughOverlay:
    """Content-addressed scratch objects; never mutate the journal on verify."""
    def __init__(self, source):
        self.source=source
        self.local={}

    def get(self, key):
        _hash(key)
        return copy.deepcopy(self.local[key]) if key in self.local else self.source.get(key)

    def put(self, value):
        key=digest(value)
        # Match the journal's JSON round trip (e.g. radix leaf tuples become lists).
        self.local[key]=json.loads(canonical(value))
        return key

    def verify_published(self, *roots):
        """Verify newly reachable objects exist without walking trusted subtrees."""
        todo=list(roots);seen=set()
        while todo:
            key=todo.pop()
            if key in seen or key not in self.local:continue
            seen.add(key)
            expected=self.local[key]
            if self.source.get(key)!=expected:raise ValueError("published sparse object mismatch")
            if expected["t"]=="branch":todo.extend(expected["children"].values())
            elif expected["t"]=="leaf":todo.extend(v for _,v in expected["entries"])
        return len(seen)


def _local_graph(spec):
    # These three bounded wire/edit functions only access the selected node.
    return SimpleNamespace(nodes={spec["id"]:SimpleNamespace(spec=lambda:copy.deepcopy(spec))})


def _transition(j,parent,child):
    ops=child["operations"]
    if not isinstance(ops,list) or len(ops)!=1 or not isinstance(ops[0],dict):
        raise ValueError("sparse verifier requires one typed persistent operation")
    op=ops[0];kind=op.get("op");node=op.get("node")
    if kind not in ("edit_grid_samples","edit_instance_scales","edit_paged_mesh_vertices"):
        raise ValueError("unsupported sparse operation")
    if not isinstance(node,str) or child["view"] is None:
        raise ValueError("sparse operation requires a revision-bound wire")
    before=j.spec(parent,node)
    local=_local_graph(before)
    wire=j.objects.get(child["view"])
    if not isinstance(wire,dict) or wire.get("revision")!=parent or wire.get("node")!=node:
        raise ValueError("sparse wire binding mismatch")
    after=copy.deepcopy(before)
    if kind=="edit_paged_mesh_vertices":
        if (set(op)!={"op","node","changes","result"} or before["kind"]!="paged_mesh" or
            wire.get("t")!="paged-mesh-wire/1"):
            raise ValueError("invalid sparse mesh operation")
        old=before["params"]["descriptor"]
        expected_wire=mesh_pages.wire(old,node,parent,[v["index"] for v in wire["vertices"]],j.blobs)
        if wire!=expected_wire:raise ValueError("sparse mesh wire differs from parent")
        allowed={(v["index"],v["id"]) for v in wire["vertices"]}
        changes=op["changes"]
        if (not isinstance(changes,list) or any(not isinstance(c,dict) or type(c.get("index"))!=int
            or not isinstance(c.get("id"),str) or (c["index"],c["id"]) not in allowed for c in changes)):
            raise ValueError("sparse edit escapes wire")
        new=mesh_pages.edit(old,changes,j.blobs,persist=False)
        refs,pages,_=mesh_pages.delta(old,new,j.blobs)
        after["params"]["descriptor"]=new
        field="descriptor"
    elif kind=="edit_grid_samples":
        if set(op)!={"op","node","window","changes","result"} or wire.get("t")!="grid-wire/1":
            raise ValueError("invalid sparse grid operation")
        if wire!=grid_wire(local,parent,node,op["window"],j.blobs):
            raise ValueError("sparse grid wire differs from parent")
        field="height"
        old=before["params"]["payload"][field]
        if old.get("storage")!=merkle_arrays.HEIGHT:raise ValueError("sparse grid requires paged storage")
        new=grid_edit(local,node,op["window"],op["changes"],j.blobs,persist=False)
        refs,pages=merkle_arrays.delta(old,new,j.blobs)
        after["params"]["payload"][field]=new
    else:
        if set(op)!={"op","node","field","window","changes","result"} or wire.get("t")!="instance-wire/1":
            raise ValueError("invalid sparse instance operation")
        field=op["field"]
        if wire!=instance_wire(local,parent,node,field,op["window"],j.blobs):
            raise ValueError("sparse instance wire differs from parent")
        old=before["params"]["payload"][field]
        if old.get("storage")!=merkle_arrays.INSTANCE:raise ValueError("sparse instance requires paged storage")
        new=instance_edit(local,node,field,op["window"],op["changes"],j.blobs,persist=False)
        refs,pages=merkle_arrays.delta(old,new,j.blobs)
        after["params"]["payload"][field]=new
    if new!=op["result"] or new==old:
        raise ValueError("sparse result differs from independent edit replay")
    patch_field="descriptor" if kind=="edit_paged_mesh_vertices" else "payload"
    patch_value=after["params"][patch_field]
    patches=[{"op":"set","node":node,"path":["params",patch_field],"value":patch_value}]
    return node,field,old,new,after,patches,refs,pages


def verify_sparse_step(j, trusted_parent, revision, *, trusted_checkpoint):
    """Verify a single child without materializing the graph or full asset catalog.

    A trusted parent must have been audited externally or be the result of a
    previously verified step. The checkpoint must be independently audited
    and pinned outside the candidate. This is not a full historical audit.
    """
    _hash(trusted_checkpoint)
    with j._engine_scope():
        parent=j.revision(trusted_parent); child=j.revision(revision)
        j._require_engine(parent)
        if (child["parent"]!=trusted_parent or child["engine"]!=parent["engine"] or
            child["outputs"]!=parent["outputs"] or child["settings"]!=parent["settings"]):
            raise ValueError("sparse child does not bind unchanged parent context")
        try:cp=j.objects.get(trusted_checkpoint)
        except ValueError as exc:raise ValueError("invalid trusted closure checkpoint") from exc
        if not isinstance(cp,dict) or set(cp)!={"t","revision","catalog","index"} or cp["t"]!="closure-checkpoint/1":
            raise ValueError("invalid trusted closure checkpoint")
        if cp["revision"]==trusted_parent:
            if cp["catalog"]!=parent["assets"]:
                raise ValueError("trusted checkpoint mismatch")
            index_root=cp["index"]
        else:
            prior=j.objects.get(parent["assets"])
            if prior.get("t")!="asset-closure/2" or prior["checkpoint"]!=trusted_checkpoint:
                raise ValueError("trusted checkpoint mismatch")
            index_root=prior["index"]

        node,field,old,new,after,patches,refs,pages=_transition(j,trusted_parent,child)
        overlay=ReadThroughOverlay(j.objects)
        index=Radix(overlay)
        spec_hash=overlay.put({"t":"spec/1","v":after})
        expected_tree=index.change(parent["tree"],node,spec_hash)
        if child["tree"]!=expected_tree:
            raise ValueError("sparse semantic tree differs from independently replayed edit")
        # Check the actual published path is present, not just its claimed root.
        if j.spec(revision,node)!=after:
            raise ValueError("sparse child spec mismatch")
        receipt=j._receipt(revision); previous=j._receipt(trusted_parent)
        fields={"protocol","base_hash","parent_receipt","patches","result_hash","receipt_hash"}
        if (not isinstance(receipt,dict) or set(receipt)!=fields or
            receipt["protocol"]!="forge.kernel-transaction/1" or
            digest({k:v for k,v in receipt.items() if k!="receipt_hash"})!=receipt["receipt_hash"] or
            receipt["base_hash"]!=parent["source_hash"] or receipt["result_hash"]!=child["source_hash"] or
            receipt["parent_receipt"]!=(previous["receipt_hash"] if previous else None) or
            receipt["patches"]!=patches):
            raise ValueError("sparse kernel receipt mismatch")

        added=[]
        for sha,size in sorted(refs.items()):
            entry={"t":"verified-asset/1","object":sha,"bytes":size}
            found=index.lookup(index_root,sha)
            if found is not None:
                if overlay.get(found)!=entry:raise ValueError("conflicting indexed asset")
            else:
                index_root=index.change(index_root,sha,overlay.put(entry))
                added.append({"object":sha,"bytes":size})
        expected={"t":"asset-closure/2","checkpoint":trusted_checkpoint,
                  "parent_revision":trusted_parent,"parent_assets":parent["assets"],"index":index_root,
                  "added":added,"transition":{"node":node,"field":field,"before":old,"after":new,
                      "changed_pages":pages,"source_hash":parent["source_hash"],"result_hash":child["source_hash"]}}
        if j.objects.get(child["assets"])!=expected:
            raise ValueError("sparse asset closure differs from independently verified transition")
        published=overlay.verify_published(expected_tree,index_root)
        return {"verified":True,"protocol":"forge.sparse-closure-proof/1","parent":trusted_parent,
                "revision":revision,"checkpoint":trusted_checkpoint,"semantic_root":expected_tree,
                "asset_index":index_root,"changed_pages":pages,"new_objects":len(added),
                "new_bytes":sum(x["bytes"] for x in added),"published_objects_checked":published,
                "legacy_flat_source_hash":"LINKED_NOT_REBUILT",
                "untouched_physical_objects":"NOT_REAUDITED",
                "scope":"exact semantic radix and changed asset closure; not full scene, history or physical proof"}
