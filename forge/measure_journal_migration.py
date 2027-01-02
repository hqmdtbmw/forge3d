"""Measure snapshot migration on a pinned real asset with a simulated old runtime."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time

from .dissection import DissectionJournal
from .dissection_assets import file_digest
from .gltf_streams import bind
from .journal_migrate import migrate,verify
from .measure_gltf_seed import PIN,BASE,COMMIT
from .scenegraph import digest


def inventory(root):
    return {str(p.relative_to(root)):file_digest(p) for p in sorted(root.rglob("*")) if p.is_file()}


def measure(source):
    root=Path(source)
    for name,h in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=h:
            raise ValueError("source hash mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-migration-study-") as td:
        tmp=Path(td);old=DissectionJournal(tmp/"old")
        g,_=bind(root/"SciFiHelmet.gltf",root,old.blobs);base=old.create(g)
        r=old.revision(base);engine=old.objects.get(r["engine"])
        # Deliberately simulate an incompatible runtime marker. This is not
        # evidence of running a historical engine or reconstructing its behavior.
        engine["runtime"]["python"]=[0,0,0]
        legacy=old.objects.put(dict(r,engine=old.objects.put(engine)))
        rejected=False
        try:old.checkout(legacy)
        except ValueError as exc:rejected="pinned engine" in str(exc)
        before=inventory(old.root)
        t=time.perf_counter();receipt=migrate(old.root,legacy,tmp/"new");elapsed=time.perf_counter()-t
        t=time.perf_counter();checked=verify(old.root,tmp/"new");verify_seconds=time.perf_counter()-t
        unchanged=before==inventory(old.root)
        report={"protocol":"forge.journal-migration-study/1","source":BASE,"source_commit":COMMIT,
                "source_sha256":PIN,"simulated_old_runtime":True,"old_checkout_rejected":rejected,
                "source_unchanged":unchanged,"migration":receipt,"verified":checked["verified"],
                "local_wall_seconds":{"migrate":elapsed,"verify":verify_seconds},
                "physical_timed_instant":"FAIL","realism":"FAIL",
                "passed":rejected and unchanged and checked["verified"],
                "scope":"Real CC0 asset closure; incompatible runtime marker is simulated. "
                        "No historical execution or visual/physical equivalence is claimed."}
        report["evidence_hash"]=digest(report)
        return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=measure(a.source_root)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True);f.write("\n")
    raise SystemExit(0 if r["passed"] else 2)


if __name__=="__main__":main()
