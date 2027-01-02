"""Assemble untrusted optical candidates; never issue a physical attestation."""
import hashlib,json,math,uuid
from pathlib import Path

COHORTS=tuple(cache+"_"+op for op in ("build","edit","camera") for cache in ("cold","warm"))

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def safe(root,name):
    if not isinstance(name,str) or not name or Path(name).is_absolute():
        raise ValueError("relative evidence path required")
    parts=Path(name).parts
    if any(p in ("..",".","") for p in parts):raise ValueError("invalid evidence path")
    root=Path(root).resolve(strict=True);p=root
    for part in parts:
        p=p/part
        if p.is_symlink():raise ValueError("linked evidence rejected")
    p=p.resolve(strict=True)
    if not p.is_relative_to(root) or not p.is_file():raise ValueError("not a contained file")
    return p

def run_id(value):
    try:
        if str(uuid.UUID(value))!=value:raise ValueError()
    except (ValueError,TypeError,AttributeError):raise ValueError("invalid run ID") from None
    return value

def stats(values):
    if not values:return None
    if any(not math.isfinite(v) or v<0 for v in values):raise ValueError("invalid timing")
    a=sorted(values);n=len(a)
    return {"min":a[0],"median":a[n//2] if n%2 else (a[n//2-1]+a[n//2])/2,
            "p95":a[math.ceil(.95*n)-1],"p99":a[math.ceil(.99*n)-1],"max":a[-1]}

def pinned_sources():
    root=Path(__file__).resolve().parents[1]/"assets"
    scan=json.loads((root/"human-scan-pins.json").read_text())
    motion=json.loads((root/"cmu-walk-pins.json").read_text())
    body=root/"makehuman-core-pins.json"
    return {"source_obj_sha256":scan["files"]["HSR0042-Body-011_LOD1.obj"],
            "source_motion_sha256":motion["sha256"],"body_manifest_sha256":sha(body)}

def validate_sources(receipt, expected):
    for key,value in expected.items():
        if receipt.get(key)!=value:raise ValueError("station source differs from pinned "+key)

def collect(station,evidence):
    station=Path(station).resolve(strict=True);evidence=Path(evidence).resolve(strict=True)
    groups={c:[] for c in COHORTS};seen=set();media=set();profile=None;pins=pinned_sources()
    for d in sorted(evidence.iterdir()):
        if d.is_symlink() or not d.is_dir():continue
        rid=run_id(d.name)
        if rid in seen:raise ValueError("duplicate run")
        seen.add(rid)
        receipt=json.loads(safe(station,rid+"/receipt.json").read_text())
        if (receipt.get("protocol")!="forge.live-render-receipt/1" or receipt.get("id")!=rid or
            receipt.get("resolution")!=[1920,1080] or receipt.get("samples",0)<32 or
            receipt.get("bounces",0)<6 or receipt.get("denoise") is not True or
            receipt.get("body_profile")!="cc0-inferred" or
            not isinstance(receipt.get("body_manifest_sha256"),str) or len(receipt["body_manifest_sha256"])!=64):
            raise ValueError("invalid station receipt")
        validate_sources(receipt,pins)
        current=tuple(receipt.get(k) for k in ("reference_scene_sha256","source_obj_sha256","source_motion_sha256","body_manifest_sha256"))
        if any(not isinstance(h,str) or len(h)!=64 for h in current):
            raise ValueError("missing input identity")
        if profile is None:profile=current
        elif profile!=current:raise ValueError("cohorts must use the same source profile")
        cohort=receipt.get("cache","")+"_"+receipt.get("operation","")
        if cohort not in groups:raise ValueError("invalid cohort")
        image=safe(station,rid+"/render.png")
        if sha(image)!=receipt.get("output_sha256"):raise ValueError("render hash mismatch")
        events=[json.loads(line) for line in safe(station,rid+".events.jsonl").read_text().splitlines() if line]
        trigger_events=[e for e in events if e.get("event")=="trigger" and e.get("id")==rid]
        frames=[e for e in events if e.get("event")=="frame" and e.get("id")==rid]
        if (len(trigger_events)!=1 or len(frames)!=1 or frames[0].get("output_sha256")!=sha(image) or
            any(trigger_events[0].get(k)!=receipt.get(k) for k in ("operation","cache"))):
            raise ValueError("missing or ambiguous live event")
        links=json.loads(safe(d,"evidence.json").read_text())
        inputs={k:safe(d,links[k]) for k in ("video","timestamps","calibration","trigger")}
        analysis_path=safe(d,"analysis.json");analysis=json.loads(analysis_path.read_text())
        trigger=json.loads(inputs["trigger"].read_text())
        if (analysis.get("protocol")!="forge.optical-analysis-unattested/1" or
            analysis.get("physical_verified") is not False or analysis.get("run_id")!=rid or
            trigger.get("protocol")!="forge.optical-trigger/1" or trigger.get("run_id")!=rid or
            analysis.get("clock_id")!=trigger.get("clock_id")):
            raise ValueError("optical identity mismatch")
        hashes={k:sha(v) for k,v in inputs.items()};hashes["target"]=sha(image)
        if any(analysis.get("inputs",{}).get(k)!=v for k,v in hashes.items()):
            raise ValueError("raw optical evidence hash mismatch")
        if hashes["video"] in media or hashes["trigger"] in media:
            raise ValueError("reused raw video or trigger evidence")
        media.update((hashes["video"],hashes["trigger"]))
        ns=[analysis.get(k) for k in ("trigger_ns","first_ns","settled_ns","uncertainty_ns")]
        if any(type(v) is not int or v<0 for v in ns) or ns[3]<=0:raise ValueError("invalid optical times")
        t,f,s,u=ns
        if t!=trigger.get("trigger_ns") or not 0<t<=f<=s:raise ValueError("invalid trigger ordering")
        if receipt.get("physical_verified") is not False:raise ValueError("unexpected host attestation")
        groups[cohort].append({"run_id":rid,"first_ms":(f-t+u)/1e6,"settled_ms":(s-t+u)/1e6,
          "analysis_sha256":sha(analysis_path),"receipt_sha256":sha(safe(station,rid+"/receipt.json")),
          "raw_inputs":hashes,"clock_id":trigger["clock_id"]})
    result={}
    for c,rows in groups.items():
        first=stats([r["first_ms"] for r in rows]);settled=stats([r["settled_ms"] for r in rows])
        passes=bool(len(rows)>=20 and first["p95"]<=1000 and first["p99"]<=1000 and
                    settled["p95"]<=1000 and settled["p99"]<=1000)
        result[c]={"count":len(rows),"first_ms":first,"settled_ms":settled,
                   "timing_candidate_pass":passes,"runs":rows}
    return {"protocol":"forge.scan-optical-candidate-bundle/1","cohorts":result,
      "timing_candidate_pass":all(x["timing_candidate_pass"] for x in result.values()),
      "physical_verified":False,"proof_passed":False,
      "remaining":["independent raw-footage and clock/log review","physical calibration and signatures",
        "independent realism and separability","frontier/cost/export gates"],
      "note":"Hashes and analyzer output are not a physical attestation."}
