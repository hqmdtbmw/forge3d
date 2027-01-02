"""Compare a posed PBR character GLB import with the canonical world projection.

This is a fitted-camera, fixed-studio-light render comparison, not a physical
capture or a claim about anatomical/continuous realism.
"""
from __future__ import annotations
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from . import blender_pbr,character_pbr,character_pbr_verify
from .kernel_transactions import commit
from .measure_blender_pbr import _foreground
from .reference_verifier import compare
from .scenegraph import canonical,digest
from .world_runtime import evaluate_world

WORKER=Path(__file__).with_name("_blender_character_worker.py")


def sha(raw):return hashlib.sha256(raw).hexdigest()


def compare_pose(graph,blobs,character,motion,seconds,output,*,blender="blender",
                 width=128,height=128,samples=32,view=(1.4,-2.,1.1),timeout=300):
    if type(seconds) not in (int,float) or not math.isfinite(seconds) or seconds<0:
        raise ValueError("invalid pose time")
    world=graph.world_ids()
    if not world:raise ValueError("expected a canonical world")
    bindings=world["bindings"]
    if character not in bindings or motion not in graph.nodes[character].inputs:
        raise ValueError("character/motion is not active in world")
    chars=[k for k in bindings if graph.nodes[k].kind=="character"]
    motions=[k for k in graph.reachable() if graph.nodes[k].kind=="motion"]
    if chars!=[character] or set(motions)!={motion}:raise ValueError("comparison requires one active character and motion")
    duration=graph.nodes[motion].spec()["params"]["duration"]
    if seconds>duration:raise ValueError("pose time exceeds motion duration")
    negative=duration if seconds==0 else 0.
    dest=Path(output).absolute()
    if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
    dest.parent.mkdir(parents=True,exist_ok=True);started=time.perf_counter()
    # Only the selected time changes; all geometry remains in the source graph.
    time_graph=commit(graph,[{"op":"set","node":graph.outputs[0],"path":["params","time_seconds"],
                              "value":seconds}],expected_source_hash=graph.source_hash).graph
    frame=evaluate_world(time_graph,blobs=blobs)
    stage_ids=set();todo=[world["stage"]]
    while todo:
        k=todo.pop()
        if k not in stage_ids:stage_ids.add(k);todo.extend(graph.nodes[k].inputs)
    actual={k for k in stage_ids if graph.nodes[k].kind=="instance"}
    parts=[graph.nodes[k] for k in graph.nodes[character].inputs if graph.nodes[k].kind in ("body","garment","hair","accessory")]
    if actual!={p.inputs[0] for p in parts}:raise ValueError("world contains non-character instances")
    raw=character_pbr.encode(graph,blobs,character,motion)
    binary=character_pbr_verify.verify(graph,blobs,character,motion,raw)
    with tempfile.TemporaryDirectory(prefix=".forge-character-render-",dir=dest.parent) as td:
        root=Path(td);work=root/"work"
        plan=blender_pbr.stage(frame.projection,blobs,work,width=width,height=height,samples=samples,view=view,camera_mode="fit")
        (work/"reference.glb").write_bytes(raw)
        request={"protocol":"forge.character-render-plan/1","source_hash":graph.source_hash,
                 "time_graph_hash":time_graph.source_hash,"projection_hash":frame.projection.source_hash,
                 "character":character,"motion":motion,"time_seconds":seconds,"negative_time_seconds":negative,
                 "glb_sha256":sha(raw),"plan_hash":plan["hash"],"worker_sha256":sha(WORKER.read_bytes()),
                 "pbr_worker_sha256":sha(blender_pbr.WORKER.read_bytes())}
        (work/"request.json").write_bytes(canonical({"payload":request,"hash":digest(request)}))
        canonical_render=blender_pbr.render(frame.projection,blobs,root/"canonical",blender=blender,
                         width=width,height=height,samples=samples,view=view,camera_mode="fit",timeout=timeout)
        if canonical_render["plan_hash"]!=plan["hash"]:raise ValueError("canonical render plan mismatch")
        env={k:v for k,v in os.environ.items() if k not in {
            "PYTHONPATH","PYTHONHOME","PYTHONUSERBASE","PYTHONSTARTUP","PYTHONINSPECT"}}
        cmd=[str(blender),"--background","--factory-startup","--disable-autoexec","--threads","2",
             "--python-exit-code","1","--python",str(WORKER),"--",str(work)]
        run=subprocess.run(cmd,capture_output=True,text=True,timeout=timeout,env=env)
        if run.returncode or not (work/"worker.json").is_file():
            raise RuntimeError("character render worker failed: "+(run.stdout+run.stderr)[-4000:])
        worker=json.loads((work/"worker.json").read_text())
        if worker.get("request_hash")!=digest(request) or set(worker.get("images",{}))!={"reference.png","wrong-time.png"}:
            raise ValueError("character render receipt mismatch")
        for name,h in worker["images"].items():
            if sha((work/name).read_bytes())!=h:raise ValueError("character render image hash mismatch")
        score=compare(root/"canonical"/"canonical.png",work/"reference.png")
        negative_score=compare(root/"canonical"/"canonical.png",work/"wrong-time.png")
        fg=_foreground(work/"reference.png")
        nonblank=.1<=fg["fraction"]<=.9 and fg["rgb_std"]>=5
        passed=score["passed"] and not negative_score["passed"] and nonblank and binary["passed"]
        report={"protocol":"forge.character-render-verify/1","request":request,"worker":worker,
                "binary_verification_hash":binary["evidence_hash"],"score":score,
                "wrong_time_control":negative_score,"foreground":fg,"nonblank":nonblank,
                "passed":passed,"wall_seconds":time.perf_counter()-started,
                "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparator":"UNMEASURED",
                "scope":"Aligned fitted studio view at one sampled time; no physical capture, "
                        "continuous motion or anatomical certification."}
        report["evidence_hash"]=digest(report)
        pub=root/"published";pub.mkdir()
        shutil.copyfile(root/"canonical"/"canonical.png",pub/"canonical.png")
        for name in ("reference.png","wrong-time.png"):shutil.copyfile(work/name,pub/name)
        (pub/"character.glb").write_bytes(raw);(pub/"receipt.json").write_bytes(canonical(report))
        if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
        pub.rename(dest)
    return report
