"""Copy a pinned historical scene into a new engine-version journal.

The old engine is never executed or reinterpreted as current history. The
selected source revision, source code archive and asset bytes are hash-checked;
the current compiler must reproduce the exact canonical scene identity. The
original journal remains the authority for its historical execution receipts.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import tempfile

from .dissection import DissectionJournal,_exclusive_lock,_sync_dir
from .dissection_assets import archive_graph,verify_catalog
from .scenegraph import canonical,compile_graph,digest


def snapshot(j,revision):
    r=j.revision(revision)
    archive=j.objects.get(r["engine"])
    if (not isinstance(archive,dict) or archive.get("t")!="engine/1" or
        not isinstance(archive.get("modules"),dict) or not archive["modules"] or
        not isinstance(archive.get("runtime"),dict)):
        raise ValueError("invalid historical engine archive")
    for name,h in archive["modules"].items():
        if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_./-]+\.py",name) or ".." in name:
            raise ValueError("invalid archived engine module")
        obj=j.objects.get(h)
        if (not isinstance(obj,dict) or set(obj)!={"t","path","text"} or
            obj["t"]!="source-code/1" or obj["path"]!=name or not isinstance(obj["text"],str)):
            raise ValueError("invalid archived engine source")
    doc={"version":1,"nodes":[s for _,s in j.specs(revision)],"outputs":r["outputs"]}
    if r["settings"]:doc["settings"]=r["settings"]
    graph=compile_graph(doc)
    if graph.source_hash!=r["source_hash"]:
        raise ValueError("historical scene does not match its pinned hash")
    cat=j.objects.get(r["assets"])
    if not isinstance(cat,dict):raise ValueError("invalid historical asset catalog")
    if cat.get("t")=="asset-closure/1":
        verify_catalog(graph,cat,j.blobs)
        catalog=cat
    elif cat.get("t")=="asset-closure/2":
        if (set(cat)!={"t","checkpoint","parent_revision","parent_assets","index","added","transition"} or
            cat["parent_revision"]!=r["parent"] or r["parent"] is None or
            cat["parent_assets"]!=j.revision(r["parent"])["assets"]):
            raise ValueError("historical incremental closure binding mismatch")
        cp=j.objects.get(cat["checkpoint"])
        if (not isinstance(cp,dict) or set(cp)!={"t","revision","catalog","index"} or
            cp.get("t")!="closure-checkpoint/1" or j.revision(cp["revision"])["assets"]!=cp["catalog"]):
            raise ValueError("invalid historical closure checkpoint")
        anchor=j.objects.get(cp["catalog"])
        if not isinstance(anchor,dict) or anchor.get("t")!="asset-closure/1":
            raise ValueError("invalid historical closure anchor")
        for h,size in anchor["objects"].items():
            ref=j.index.lookup(cp["index"],h)
            if ref is None or j.objects.get(ref)!={"t":"verified-asset/1","object":h,"bytes":size}:
                raise ValueError("historical checkpoint index mismatch")
        catalog=archive_graph(graph,(),j.blobs,require_external=anchor["policy"]=="require",
                              external_snapshot=anchor["external"])
        for h,size in catalog["objects"].items():
            ref=j.index.lookup(cat["index"],h)
            if ref is None or j.objects.get(ref)!={"t":"verified-asset/1","object":h,"bytes":size}:
                raise ValueError("historical asset index does not cover current scene")
        verify_catalog(graph,catalog,j.blobs)
    else:raise ValueError("unsupported historical asset closure")
    return graph,r,catalog


def _open_existing(path):
    path=Path(path).resolve(strict=True)
    if not (path/"objects").is_dir() or not (path/"blobs").is_dir():
        raise ValueError("expected an existing dissection journal")
    return DissectionJournal(path)


def migrate(source,revision,destination):
    src=Path(source).resolve(strict=True);dest=Path(destination).absolute()
    dest=dest.parent.resolve()/dest.name
    if dest.exists() or dest.is_symlink() or dest.is_relative_to(src):
        raise ValueError("destination must be new and outside the source journal")
    old=_open_existing(src)
    graph,r,catalog=snapshot(old,revision)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".forge-migrate-",dir=dest.parent) as td:
        work=Path(td)/"journal";new=DissectionJournal(work)
        for h,size in catalog["objects"].items():
            new.blobs.put_file(old.blobs.verify(h,size),h,size)
        new_revision=new.create(graph,require_external=catalog["policy"]=="require")
        new_record=new.revision(new_revision)
        new_catalog=new.asset_catalog(new_revision)
        if new_catalog!=catalog:raise ValueError("migrated asset closure changed")
        body={"protocol":"forge.journal-migration/1","source_revision":revision,
              "source_engine":r["engine"],"source_assets":r["assets"],
              "target_revision":new_revision,"target_engine":new_record["engine"],
              "target_assets":new_record["assets"],"source_hash":graph.source_hash,
              "asset_objects":len(catalog["objects"]),"asset_bytes":sum(catalog["objects"].values()),
              "history_replayed":False,
              "scope":"Verified snapshot under the current compiler; retain the source journal for historical receipts."}
        receipt=dict(body,evidence_hash=digest(body))
        with (work/"migration.json").open("xb") as f:
            f.write(canonical(receipt));f.flush();os.fsync(f.fileno())
        _sync_dir(work)
        # Cooperating migrations cannot overwrite each other's destination.
        with _exclusive_lock(dest.parent/".forge-migration.lock"):
            if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
            work.rename(dest)
            _sync_dir(dest.parent)
    return receipt


def verify(source,destination):
    old=_open_existing(source);new=_open_existing(destination)
    path=new.root/"migration.json"
    if path.is_symlink() or not path.is_file() or path.stat().st_size>64*1024:
        raise ValueError("invalid migration receipt")
    rec=json.loads(path.read_bytes())
    keys={"protocol","source_revision","source_engine","source_assets","target_revision",
          "target_engine","target_assets","source_hash","asset_objects","asset_bytes",
          "history_replayed","scope","evidence_hash"}
    if not isinstance(rec,dict) or set(rec)!=keys:raise ValueError("invalid migration receipt fields")
    body={k:v for k,v in rec.items() if k!="evidence_hash"}
    if rec.get("protocol")!="forge.journal-migration/1" or digest(body)!=rec.get("evidence_hash"):
        raise ValueError("migration receipt hash mismatch")
    graph,r,catalog=snapshot(old,rec["source_revision"])
    target=new.checkout(rec["target_revision"]);tr=new.revision(rec["target_revision"])
    tc=new.asset_catalog(rec["target_revision"]);verify_catalog(target,tc,new.blobs)
    if (r["engine"]!=rec["source_engine"] or r["assets"]!=rec["source_assets"] or
        tr["engine"]!=rec["target_engine"] or tr["assets"]!=rec["target_assets"] or
        graph.source_hash!=rec["source_hash"] or target.source_hash!=graph.source_hash or
        tc!=catalog or len(catalog["objects"])!=rec["asset_objects"] or
        sum(catalog["objects"].values())!=rec["asset_bytes"] or rec["history_replayed"] is not False):
        raise ValueError("migration receipt does not match source and target")
    return {"verified":True,"evidence_hash":rec["evidence_hash"],
            "source_revision":rec["source_revision"],"target_revision":rec["target_revision"],
            "history_replayed":False}


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="op",required=True)
    m=sub.add_parser("migrate");m.add_argument("--source",type=Path,required=True)
    m.add_argument("--revision",required=True);m.add_argument("--destination",type=Path,required=True)
    v=sub.add_parser("verify");v.add_argument("--source",type=Path,required=True)
    v.add_argument("--destination",type=Path,required=True)
    a=p.parse_args()
    r=migrate(a.source,a.revision,a.destination) if a.op=="migrate" else verify(a.source,a.destination)
    print(json.dumps(r,indent=2,sort_keys=True))


if __name__=="__main__":main()
