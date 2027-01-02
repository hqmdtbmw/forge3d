"""Inductively verifiable, append-only asset closure index.

A checkpoint is made by a full audit of an existing v1 catalog. Subsequent
supported revisions retain historical objects and verify only changed Merkle
paths/pages. The independent history verifier re-derives the checkpoint from
the audited catalog and every transition. It never trusts a claimed delta.
Physical availability/corruption of untouched blobs is checked by a full
audit or on read, not by a fast edit.
"""
from __future__ import annotations

import copy
import os
from pathlib import Path
import tempfile

from .dissection_assets import verify_catalog
from . import merkle_arrays as pages


def _entry(j,h,n):
    return j.objects.put({"t":"verified-asset/1","object":h,"bytes":n})


def _index(j, catalog):
    return j.index.build({h:_entry(j,h,n) for h,n in sorted(catalog["objects"].items())})


def _pointer(j, revision):
    from .dissection import _hash
    path=j.root/"closure-checkpoints"/_hash(revision)
    if path.is_symlink() or not path.resolve().is_relative_to(j.root):
        raise ValueError("closure checkpoint escapes journal")
    return path


def checkpoint(j, revision):
    """One-time full audit and index build, never a scene revision."""
    from .dissection import _hash, _sync_dir
    _hash(revision)
    r=j.revision(revision)
    catalog=j.objects.get(r["assets"])
    if catalog.get("t")!="asset-closure/1":
        raise ValueError("checkpoint requires a v1 asset catalog")
    verify_catalog(j.checkout(revision),catalog,j.blobs)
    root=_index(j,catalog)
    h=j.objects.put({"t":"closure-checkpoint/1","revision":revision,
                     "catalog":r["assets"],"index":root})
    path=_pointer(j,revision)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix=".checkpoint-",dir=path.parent)
    temp=Path(name)
    try:
        with os.fdopen(fd,"w",encoding="ascii") as f:
            f.write(h+"\n");f.flush();os.fsync(f.fileno())
        try:
            os.link(temp,path)
        except FileExistsError:
            if path.read_text(encoding="ascii").strip()!=h:
                raise ValueError("conflicting closure checkpoint")
        _sync_dir(path.parent)
    finally:
        temp.unlink(missing_ok=True)
    return {"checkpoint":h,"revision":revision,"index":root,
            "audited_objects":len(catalog["objects"]),
            "audited_bytes":sum(catalog["objects"].values())}


def _read_checkpoint(j,h,revision,*,audit=False):
    cp=j.objects.get(h)
    r=j.revision(revision)
    if (not isinstance(cp,dict) or set(cp)!={"t","revision","catalog","index"}
            or cp["t"]!="closure-checkpoint/1" or cp["revision"]!=revision
            or cp["catalog"]!=r["assets"]):
        raise ValueError("closure checkpoint binding mismatch")
    if audit:
        cat=j.objects.get(cp["catalog"])
        if cat.get("t")!="asset-closure/1":
            raise ValueError("invalid checkpoint catalog")
        if _index(j,cat)!=cp["index"]:
            raise ValueError("closure checkpoint index differs from audited catalog")
    return cp


def audit_checkpoint(j,revision,checkpoint_hash):
    """Full audit once; retain the returned hash in a separate trust store."""
    r=j.revision(revision)
    cat=j.objects.get(r["assets"])
    verify_catalog(j.checkout(revision),cat,j.blobs)
    cp=_read_checkpoint(j,checkpoint_hash,revision,audit=True)
    return {"verified":True,"checkpoint":checkpoint_hash,"revision":revision,"index":cp["index"]}


def anchor(j, assets_hash):
    cat=j.objects.get(assets_hash)
    if cat.get("t")=="asset-closure/1":
        return cat
    if cat.get("t")!="asset-closure/2":
        raise ValueError("invalid asset closure")
    cp=j.objects.get(cat["checkpoint"])
    return j.objects.get(cp["catalog"])


def materialize(j, revision):
    """Explicit full live-closure inventory, preserving the anchor's missing set."""
    from .dissection_assets import archive_graph
    r=j.revision(revision)
    a=anchor(j,r["assets"])
    return archive_graph(j.checkout(revision),(),j.blobs,require_external=a["policy"]=="require",
                         external_snapshot=a["external"])


def _target(before,after,ops):
    if len(ops)!=1:
        return None
    op=ops[0]
    if op.get("op")=="edit_grid_samples":
        node,field=op["node"],"height"
    elif op.get("op")=="edit_instance_scales":
        node,field=op["node"],op["field"]
    elif op.get("op")=="edit_paged_mesh_vertices":
        node,field=op["node"],"descriptor"
    else:
        return None
    old=before.nodes[node].spec()
    new=after.nodes[node].spec()
    if old["kind"]=="paged_mesh" and new["kind"]=="paged_mesh":
        a,b=old["params"]["descriptor"],new["params"]["descriptor"]
        old["params"]["descriptor"]=copy.deepcopy(b)
        if old!=new or a==b:raise ValueError("invalid paged mesh transition")
        return node,field,a,b
    if old["kind"]!="layer" or new["kind"]!="layer":
        raise ValueError("invalid closure target")
    a,b=old["params"]["payload"][field],new["params"]["payload"][field]
    if a.get("storage") not in (pages.HEIGHT,pages.INSTANCE):
        return None
    old["params"]["payload"][field]=copy.deepcopy(b)
    if old!=new or a==b:
        raise ValueError("closure target changed outside the selected payload")
    return node,field,a,b


def advance(j, parent_revision, before, after, operations, *, checkpoint_hash=None, audit=False,
            trusted_checkpoint=None):
    """Return a deterministic v2 catalog, or None for an unsupported transition."""
    target=_target(before,after,operations)
    if target is None:
        return None
    prior=j.revision(parent_revision)
    if checkpoint_hash is None:
        path=_pointer(j,parent_revision)
        if path.is_file():checkpoint_hash=path.read_text(encoding="ascii").strip()
    if trusted_checkpoint is not None and checkpoint_hash!=trusted_checkpoint:
        raise ValueError("trusted closure checkpoint mismatch")
    cp=j.objects.get(checkpoint_hash) if checkpoint_hash is not None else None
    if cp is not None and not isinstance(cp,dict):raise ValueError("invalid closure checkpoint")
    if cp is not None and cp.get("revision")==parent_revision:
        # A caller may pin a separately audited checkpoint hash. Without that
        # external trust anchor, independently rebuild the metadata index.
        cp=_read_checkpoint(j,checkpoint_hash,parent_revision,
                            audit=audit and trusted_checkpoint is None)
        root=cp["index"]
    else:
        prev=j.objects.get(prior["assets"])
        if prev.get("t")=="asset-closure/1":
            if checkpoint_hash is not None:raise ValueError("closure checkpoint binding mismatch")
            return None
        if prev.get("t")!="asset-closure/2":
            raise ValueError("unsupported parent closure")
        if checkpoint_hash is not None and checkpoint_hash!=prev["checkpoint"]:
            raise ValueError("closure checkpoint changed")
        checkpoint_hash=prev["checkpoint"]
        root=prev["index"]
    node,field,old,new=target
    if field=="descriptor" and before.nodes[node].kind=="paged_mesh":
        from .mesh_pages import delta
        refs,changed,_=delta(old,new,j.blobs)
    else:
        refs,changed=pages.delta(old,new,j.blobs)
    added=[]
    for sha,size in sorted(refs.items()):
        existing=j.index.lookup(root,sha)
        if existing is not None:
            e=j.objects.get(existing)
            if e!={"t":"verified-asset/1","object":sha,"bytes":size}:
                raise ValueError("conflicting indexed asset")
        else:
            root=j.index.change(root,sha,_entry(j,sha,size))
            added.append({"object":sha,"bytes":size})
    return {"t":"asset-closure/2","checkpoint":checkpoint_hash,
            "parent_revision":parent_revision,"parent_assets":prior["assets"],"index":root,
            "added":added,"transition":{"node":node,"field":field,
            "before":old,"after":new,"changed_pages":changed,
            "source_hash":before.source_hash,"result_hash":after.source_hash}}


def verify_transition(j,parent_revision,before,after,operations,catalog,*,trusted_checkpoint=None):
    if (not isinstance(catalog,dict) or set(catalog)!={"t","checkpoint","parent_revision",
            "parent_assets","index","added","transition"} or catalog["t"]!="asset-closure/2"
            or catalog["parent_revision"]!=parent_revision):
        raise ValueError("invalid incremental closure")
    expected=advance(j,parent_revision,before,after,operations,
                     checkpoint_hash=catalog["checkpoint"],audit=True,
                     trusted_checkpoint=trusted_checkpoint)
    if expected is None or expected!=catalog:
        raise ValueError("incremental closure differs from independently verified transition")
    return {(r["object"],r["bytes"]) for r in catalog["added"]}


def verify_step(j, trusted_parent, revision, *, trusted_checkpoint=None):
    """Verify one child against an already trusted, audited parent revision.

    For a v1 parent, reconstruct the checkpoint *metadata* index from the
    parent-bound catalog unless an externally audited checkpoint is pinned.
    For v2, the trusted parent binds the prior index.
    This does not re-hash untouched blobs; use verify_history for full audit.
    """
    with j._engine_scope():
        return _verify_step(j,trusted_parent,revision,trusted_checkpoint=trusted_checkpoint)


def _verify_step(j,trusted_parent,revision,*,trusted_checkpoint=None):
    from .dissection import plan_operations
    from .kernel_transactions import replay
    parent=j.revision(trusted_parent)
    child=j.revision(revision)
    if child["parent"]!=trusted_parent or child["engine"]!=parent["engine"]:
        raise ValueError("incremental child does not bind trusted parent")
    catalog=j.objects.get(child["assets"])
    if catalog.get("t")!="asset-closure/2":
        raise ValueError("child has no incremental closure")
    before=j.checkout(trusted_parent)
    view=child["view"]
    if view is None:
        raise ValueError("incremental edit lacks pinned wire")
    else:
        raw=j.objects.get(view)
        if raw.get("t")=="grid-wire/1":
            j._check_grid_operation(trusted_parent,before,child["operations"],view)
        elif raw.get("t")=="instance-wire/1":
            j._check_instance_operation(trusted_parent,before,child["operations"],view)
        elif raw.get("t")=="paged-mesh-wire/1":
            j._check_paged_mesh_operation(trusted_parent,child["operations"],view)
        else:
            raise ValueError("unsupported incremental wire")
    receipt=j._receipt(revision)
    previous=j._receipt(trusted_parent)
    if receipt is None or plan_operations(before,child["operations"])!=receipt["patches"]:
        raise ValueError("incremental kernel receipt mismatch")
    result=replay(before,[receipt],parent_receipt=previous["receipt_hash"] if previous else None,
                  expected_head=receipt["receipt_hash"])
    after=j.checkout(revision)
    if result.source_hash!=after.source_hash:
        raise ValueError("incremental graph replay mismatch")
    added=verify_transition(j,trusted_parent,before,after,child["operations"],catalog,
                            trusted_checkpoint=trusted_checkpoint)
    return {"verified":True,"trusted_parent":trusted_parent,"revision":revision,
            "new_objects":len(added),"new_bytes":sum(n for _,n in added),
            "changed_pages":catalog["transition"]["changed_pages"],
            "scope":"logical transition and changed blobs; untouched physical availability not re-audited"}
