"""Live local proof display. Host/UI timestamps are NOT optical evidence.

Run on the actual display to be filmed by an independent calibrated capture
system. No screen recording, timing attestation or physical pass is generated.
"""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import queue
import shutil
import math
import statistics
import sys
import threading
import time
import uuid

from . import blender_pbr
from .dissection import DissectionJournal
from .kernel_transactions import commit
from .scenegraph import canonical,compile_graph,digest
from .scenegraph_edits import graph_document
from .world_runtime import evaluate_world


def now():return datetime.now(timezone.utc).isoformat(timespec="milliseconds")
def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()


def validate_plan(p):
    keys={"revision","width","height","samples","edit_patches"}
    if not isinstance(p,dict) or set(p) not in (keys|{"view_a","view_b"},keys|{"camera_b"}):
        raise ValueError("invalid display plan fields")
    if (not isinstance(p["revision"],str) or len(p["revision"])!=64 or
        any(c not in "0123456789abcdef" for c in p["revision"]) or
        type(p["width"])!=int or type(p["height"])!=int or
        not 16<=p["width"]<=1024 or not 16<=p["height"]<=1024 or
        type(p["samples"])!=int or not 1<=p["samples"]<=64):
        raise ValueError("invalid display plan budget")
    import numpy as np
    if "camera_b" in p:
        from .camera_projection import frame
        frame(p["camera_b"],p["width"],p["height"])
    else:
        for view in (p["view_a"],p["view_b"]):
            a=np.asarray(view,dtype=float)
            if a.shape!=(3,) or not np.isfinite(a).all() or np.linalg.norm(a)<1e-9:
                raise ValueError("invalid display view")
        if np.allclose(p["view_a"],p["view_b"]):raise ValueError("views must differ")
    if not isinstance(p["edit_patches"],list) or not 1<=len(p["edit_patches"])<=128:
        raise ValueError("display requires bounded edit patches")
    return p


class Session:
    def __init__(self,journal,plan,output,*,blender="blender",command=None,process_mode="fresh",cycles_persistent_data=False):
        self.journal=journal;self.plan=validate_plan(plan);self.output=Path(output).resolve()
        self.output.mkdir(parents=True,exist_ok=True);self.blender=blender
        self.command=list(command if command is not None else sys.argv)
        if process_mode not in ("fresh","persistent","camera-scene"):raise ValueError("invalid renderer process mode")
        if type(cycles_persistent_data)!=bool or (cycles_persistent_data and process_mode!="camera-scene"):
            raise ValueError("Cycles persistent data requires camera-scene mode")
        self.cycles_persistent_data=cycles_persistent_data
        self.process_mode=process_mode;self.renderer=None
        self.cached=None;self.camera_index=None;self.projection_index=None;self.camera_preparation_seconds=None
        self.plan_index=None;self.plan_preparation_seconds=None
        self.count=0;self.lock=threading.Lock()

    def open_renderer(self):
        if self.process_mode=="camera-scene" and self.renderer is None:
            from .camera_scene_renderer import CameraSceneRenderer
            if "camera_b" not in self.plan:raise ValueError("camera-scene requires a canonical camera plan")
            started=time.perf_counter();base=self.journal.checkout(self.plan["revision"])
            self.renderer=CameraSceneRenderer(base,self.journal.blobs,blender=self.blender,
                width=self.plan["width"],height=self.plan["height"],samples=self.plan["samples"],
                max_jobs=256,persistent_data=self.cycles_persistent_data).__enter__()
            self.projection_index=self.renderer.plan_index.projection
            self.camera_index=self.projection_index.index;self.cached=self.camera_index.graph
            self.camera_preparation_seconds=self.plan_preparation_seconds=time.perf_counter()-started
        if self.process_mode=="persistent" and self.renderer is None:
            from .persistent_pbr import PersistentRenderer
            self.renderer=PersistentRenderer(blender=self.blender,max_jobs=256).__enter__()

    def prepare_camera(self):
        """Explicit pre-trigger checkpoint. This cost must be shown in the capture log."""
        from .camera_projection_checkpoint import CameraProjectionCheckpoint
        if self.process_mode=="camera-scene":raise ValueError("camera scene already prepares the checkpoint")
        if self.plan_index is not None:raise ValueError("render plan already prepared")
        if "camera_b" not in self.plan:raise ValueError("camera preparation requires a canonical camera plan")
        started=time.perf_counter()
        base=self.journal.checkout(self.plan["revision"])
        self.projection_index=CameraProjectionCheckpoint(base,self.journal.blobs)
        self.camera_index=self.projection_index.index;self.cached=self.camera_index.graph
        self.camera_preparation_seconds=time.perf_counter()-started
        return self.camera_preparation_seconds

    def prepare_render_plan(self):
        """Prestage canonical PBR assets; the preparation cost is logged separately."""
        from .camera_plan_checkpoint import CameraPlanCheckpoint
        if self.plan_index is not None:raise ValueError("render plan already prepared")
        if "camera_b" not in self.plan or self.process_mode!="persistent" or self.renderer is None:
            raise ValueError("render-plan preparation requires a canonical camera and running persistent renderer")
        started=time.perf_counter();base=self.journal.checkout(self.plan["revision"])
        self.plan_index=CameraPlanCheckpoint(base,self.journal.blobs,width=self.plan["width"],
                                              height=self.plan["height"],samples=self.plan["samples"])
        self.projection_index=self.plan_index.projection
        self.camera_index=self.projection_index.index;self.cached=self.camera_index.graph
        self.plan_preparation_seconds=time.perf_counter()-started
        self.camera_preparation_seconds=self.plan_preparation_seconds
        return self.plan_preparation_seconds

    def close(self):
        if self.plan_index:self.plan_index.close();self.plan_index=None
        if self.renderer:self.renderer.close();self.renderer=None

    def run(self,operation,cache_mode,trigger_ns,trigger_kind):
        if operation not in ("build","edit","view") or cache_mode not in ("fresh","reuse"):
            raise ValueError("invalid display operation")
        if self.process_mode=="camera-scene" and (operation!="view" or cache_mode!="reuse"):
            raise ValueError("camera-scene only supports reuse/view; use fresh or persistent for other cohorts")
        if type(trigger_ns)!=int or trigger_ns<=0 or trigger_kind not in ("keyboard","button","test"):
            raise ValueError("invalid trigger")
        if not self.lock.acquire(blocking=False):raise ValueError("display run already active")
        run_id=uuid.uuid4().hex;folder=self.output/run_id
        try:folder.mkdir()
        except BaseException:
            self.lock.release()
            raise
        self.count+=1;started=now()
        log={"protocol":"forge.display-host-run/1","run_id":run_id,"run_count":self.count,
             "operation":operation,"graph_cache":cache_mode,"renderer_mode":self.process_mode,
             "renderer_cache":({"fresh":"fresh-process","persistent":"persistent-process/fresh-scene",
                                "camera-scene":"verified-in-memory-scene/fresh-frame"}[self.process_mode]),
             "renderer_start_seconds":self.renderer.startup_seconds if self.renderer else None,
             "scene_load_seconds":getattr(self.renderer,"scene_load_seconds",None),
             "cycles_persistent_data":self.cycles_persistent_data,
             "camera_checkpoint_preparation_seconds":self.camera_preparation_seconds,
             "render_plan_preparation_seconds":self.plan_preparation_seconds,
             "os_cache":"uncontrolled","trigger_kind":trigger_kind,"trigger_host_ns":trigger_ns,
             "start_utc":started,"command":self.command,
             "entry_point":({"fresh":"forge.blender_pbr.render",
                             "persistent":"forge.persistent_pbr.PersistentRenderer.render",
                             "camera-scene":"forge.camera_scene_renderer.CameraSceneRenderer.render_camera"}[self.process_mode]),
             "revision":self.plan["revision"],"plan_hash":digest(self.plan),
             "physical_visible_ns":None,"physical_verified":False,
             "physical_timed_instant":"FAIL","realism":"FAIL"}
        try:
            if cache_mode=="fresh":
                base=self.journal.checkout(self.plan["revision"])
                # No graph cache is passed to the compiler. OS caches are not controlled.
                base=compile_graph(graph_document(base))
            else:
                if self.cached is None:raise ValueError("reuse requires a prior successful graph")
                # Compiled nodes store immutable canonical specs; recheck the journal
                # revision below and verify referenced blobs when staging the render.
                base=self.cached
            if base.source_hash!=self.journal.revision(self.plan["revision"])["source_hash"]:
                raise ValueError("cached source revision mismatch")
            graph=base;projection=None
            if operation=="edit":
                graph=commit(base,self.plan["edit_patches"],expected_source_hash=base.source_hash).graph
                if graph.source_hash==base.source_hash:raise ValueError("edit has no effect")
            if "camera_b" in self.plan:
                from .kernel_transactions import camera_cut
                if not base.world_ids():raise ValueError("canonical camera display requires a world")
                if operation=="view":
                    current=base.scene_settings()["camera"];target=self.plan["camera_b"]
                    if current["position"]==target["position"] and current["look_at"]==target["look_at"]:
                        raise ValueError("camera proof requires a changed viewpoint, not zoom alone")
                    if cache_mode=="reuse":
                        from .camera_projection_checkpoint import CameraProjectionCheckpoint
                        if self.projection_index is None or self.projection_index.base_hash!=base.source_hash:
                            started_checkpoint=time.perf_counter()
                            self.projection_index=CameraProjectionCheckpoint(base,self.journal.blobs)
                            self.camera_index=self.projection_index.index
                            self.camera_preparation_seconds=time.perf_counter()-started_checkpoint
                            log["camera_checkpoint_preparation_seconds"]=self.camera_preparation_seconds
                            log["camera_checkpoint_prepared_inside_trigger"]=True
                        else:log["camera_checkpoint_prepared_inside_trigger"]=False
                        projected=self.projection_index.cut(target,expected_source_hash=base.source_hash)
                        result=projected.transaction;graph=result.graph;projection=projected.projection
                        log["camera_compile"]="checkpoint-projection";log["camera_work"]=projected.work
                        log["camera_transaction"]=result.receipt
                    else:
                        result=camera_cut(base,target);graph=result.graph
                        log["camera_compile"]="full";log["camera_transaction"]=result.receipt
                    if graph.source_hash==base.source_hash:raise ValueError("camera cut has no effect")
                view=graph.scene_settings()["camera"];camera_mode="canonical";options={}
            else:
                view=self.plan["view_b"] if operation=="view" else self.plan["view_a"]
                camera_mode="fit";options={"view":view}
            if projection is None:
                projection=evaluate_world(graph,blobs=self.journal.blobs).projection if graph.world_ids() else graph
            if self.process_mode=="camera-scene":
                if self.renderer is None:raise ValueError("camera scene must be prepared before triggering")
                receipt=self.renderer.render_camera(self.plan["camera_b"],folder/"render",
                                                    expected_source_hash=base.source_hash)
                if receipt["source_hash"]!=graph.source_hash or receipt["projection_hash"]!=projection.source_hash:
                    raise ValueError("in-memory camera binding mismatch")
                log["asset_staging"]="verified-scene-reuse"
            elif self.process_mode=="persistent":
                if self.renderer is None:raise ValueError("persistent renderer must be started before triggering")
                if self.plan_index is not None and operation=="view" and cache_mode=="reuse":
                    receipt=self.plan_index.render_cut(self.renderer,self.plan["camera_b"],folder/"render",
                                                       expected_source_hash=base.source_hash)
                    if receipt["source_hash"]!=graph.source_hash or receipt["projection_hash"]!=projection.source_hash:
                        raise ValueError("camera render checkpoint binding mismatch")
                    log["asset_staging"]="checkpoint-hardlink-or-copy"
                    log["asset_work"]={k:receipt["work"][k] for k in ("asset_bytes_linked","asset_bytes_copied")}
                    log["entry_point"]="forge.camera_plan_checkpoint.CameraPlanCheckpoint.render_cut"
                else:
                    receipt=self.renderer.render(projection,self.journal.blobs,folder/"render",
                        width=self.plan["width"],height=self.plan["height"],samples=self.plan["samples"],
                        camera_mode=camera_mode,**options)
                    log["asset_staging"]="full"
            else:
                receipt=blender_pbr.render(projection,self.journal.blobs,folder/"render",blender=self.blender,
                    width=self.plan["width"],height=self.plan["height"],samples=self.plan["samples"],
                    camera_mode=camera_mode,**options)
            self.cached=base
            image=folder/"result.png";shutil.copyfile(folder/"render"/"canonical.png",image)
            log.update(source_hash=base.source_hash,result_hash=graph.source_hash,projection_hash=projection.source_hash,
                view=view,camera_mode=camera_mode,render_config={k:self.plan[k] for k in ("width","height","samples")},
                output_sha256=sha(image),output_bytes=image.stat().st_size,
                render_receipt_hash=digest(receipt),
                graph_rebuilt=len(base.rebuilt) if cache_mode=="fresh" else 0,
                graph_reused=len(base.reused) if cache_mode=="fresh" else len(base.nodes),
                host_render_done_ns=time.perf_counter_ns(),
                end_utc=now(),status="rendered")
        except BaseException as exc:
            log.update(end_utc=now(),status="failed",error=str(exc))
            (folder/"run.json").write_bytes(canonical(log))
            raise
        finally:
            self.lock.release()
        (folder/"run.json").write_bytes(canonical(log))
        return folder,log

    def mark_ui_submitted(self,folder,log,when_ns,*,log_visible):
        # This is a toolkit callback, not a display exposure or physical time.
        log=dict(log,ui_submitted_host_ns=when_ns,ui_log_fits=bool(log_visible))
        (Path(folder)/"run.json").write_bytes(canonical(log))
        return log


def summarize(root,plan):
    """Verify local output hashes and summarize HOST times; never optical."""
    plan=validate_plan(plan);pin=digest(plan);root=Path(root).resolve(strict=True)
    cohorts={op+"_"+mode:[] for op in ("build","edit","view") for mode in ("fresh","reuse")}
    failures=[];seen=set();renderer_modes=set();cycles_modes=set()
    for folder in sorted(root.iterdir()):
        if not folder.is_dir() or folder.is_symlink():continue
        path=folder/"run.json"
        if not path.is_file() or path.is_symlink():continue
        log=json.loads(path.read_bytes())
        if log.get("protocol")!="forge.display-host-run/1" or log.get("plan_hash")!=pin:
            raise ValueError("run plan mismatch")
        mode=log.get("renderer_mode","fresh")
        if mode not in ("fresh","persistent","camera-scene"):raise ValueError("invalid renderer mode")
        flag=log.get("cycles_persistent_data",False)
        if type(flag)!=bool:raise ValueError("invalid Cycles data mode")
        renderer_modes.add(mode);cycles_modes.add(flag)
        if len(renderer_modes)>1 or len(cycles_modes)>1:
            raise ValueError("mixed renderer modes must be summarized separately")
        ident=log.get("run_id")
        if ident!=folder.name or ident in seen:raise ValueError("duplicate or mismatched run ID")
        seen.add(ident)
        if log.get("status")!="rendered":
            failures.append(ident);continue
        image=folder/"result.png"
        if (image.is_symlink() or not image.is_file() or sha(image)!=log["output_sha256"] or
            image.stat().st_size!=log["output_bytes"]):raise ValueError("run image hash mismatch")
        key=log["operation"]+"_"+log["graph_cache"]
        if key not in cohorts:raise ValueError("invalid run cohort")
        t0=log["trigger_host_ns"];t1=log["host_render_done_ns"]
        t2=log.get("ui_submitted_host_ns")
        if (type(t0)!=int or type(t1)!=int or not 0<t0<=t1 or
            (t2 is not None and (type(t2)!=int or t2<t1))):
            raise ValueError("invalid host timestamp order")
        cohorts[key].append({"render_ms":(t1-t0)/1e6,
                             "ui_submit_ms":None if t2 is None else (t2-t0)/1e6,
                             "ui_log_fits":log.get("ui_log_fits")})
    def stats(xs):
        if not xs:return None
        a=sorted(xs);q=lambda p:a[math.ceil(p*len(a))-1]
        return {"min_ms":a[0],"median_ms":statistics.median(a),"p95_ms":q(.95),
                "p99_ms":q(.99),"max_ms":a[-1]}
    summary={}
    for key,rows in cohorts.items():
        ui=[r["ui_submit_ms"] for r in rows if r["ui_submit_ms"] is not None]
        summary[key]={"runs":len(rows),"host_render":stats([r["render_ms"] for r in rows]),
                      "ui_submit":stats(ui),"logs_fit":all(r["ui_log_fits"] is True for r in rows) if rows else False}
    return {"protocol":"forge.display-host-summary/1","plan_hash":pin,"cohorts":summary,
            "renderer_mode":next(iter(renderer_modes),None),"cycles_persistent_data":next(iter(cycles_modes),False),
            "failed_runs":failures,"physical_timed_instant":"FAIL","physical_verified":False,
            "scope":"Unsigned host/UI callbacks only; not optical timing or true cold hardware."}


def display(session):
    import tkinter as tk
    from tkinter import ttk,font as tkfont
    root=tk.Tk();root.title("iBOGin Labs FORGE | capture host")
    root.resizable(False,False)
    w,h=session.plan["width"],session.plan["height"]
    sw,sh=root.winfo_screenwidth(),root.winfo_screenheight()
    # Do not silently scale or crop the result to fit a display.
    if w+460>sw or h+170>sh:
        root.destroy();raise ValueError("display cannot fit the full native image and visible log")
    top=ttk.Frame(root,padding=8);top.grid(row=0,column=0,columnspan=2,sticky="ew")
    clock=tk.StringVar();state=tk.StringVar(value="Ready. No physical capture verified.")
    ttk.Label(top,textvariable=clock,font=("TkFixedFont",14)).pack(side="left")
    ttk.Label(top,textvariable=state).pack(side="right")
    canvas=tk.Canvas(root,width=w,height=h,background="black",highlightthickness=0)
    canvas.grid(row=1,column=0,sticky="n",padx=8,pady=8)
    side=ttk.Frame(root,padding=8);side.grid(row=1,column=1,sticky="ns")
    ttk.Label(side,text="RUN LOG · HOST TIMING ONLY",font=("TkFixedFont",11)).pack(anchor="w")
    text=tk.Text(side,width=49,height=24,wrap="word",font=("TkFixedFont",9),state="disabled")
    text.pack(anchor="n",fill="both",expand=True)
    bottom=ttk.Frame(root,padding=8);bottom.grid(row=2,column=0,columnspan=2,sticky="ew")
    mode=tk.StringVar(value="reuse" if session.process_mode=="camera-scene" else "fresh")
    events=queue.Queue();busy=[False];photo=[None]
    timer=[None,None]
    controls=[]
    def show(lines):
        text.configure(state="normal");text.delete("1.0","end");text.insert("end",lines)
        text.configure(state="disabled");text.yview_moveto(0)
        root.update_idletasks()
        line_px=max(1,tkfont.Font(font=text["font"]).metrics("linespace"))
        needed=text.count("1.0","end","displaylines")
        needed=needed[0] if needed else 1
        max_lines=max(1,(sh-180)//line_px)
        text.configure(height=min(max(24,needed+1),max_lines))
        root.update_idletasks();text.yview_moveto(0)
        return text.yview()[1]>=.999 and root.winfo_reqheight()<=sh
    def start(op,kind):
        if busy[0]:return
        if session.process_mode=="camera-scene" and (op!="view" or mode.get()!="reuse"):
            state.set("Camera scene supports reuse/view only");return
        busy[0]=True
        for b in controls:b.configure(state="disabled")
        trigger=time.perf_counter_ns();timer[:]=[trigger,None]
        canvas.delete("all");photo[0]=None;state.set("Running real renderer")
        show("TRIGGER "+kind+"\nOP "+op+"\nGRAPH CACHE "+mode.get()+
             "\nRENDERER "+session.process_mode+" process\nPHYSICAL unverified\n")
        def work():
            try:events.put(("ok",session.run(op,mode_value,trigger,kind)))
            except BaseException as exc:events.put(("error",str(exc)))
        mode_value=mode.get()
        threading.Thread(target=work,daemon=True).start()
    for label,op in (("Build","build"),("Edit","edit"),("View","view")):
        b=ttk.Button(bottom,text=label,command=lambda op=op:start(op,"button"));b.pack(side="left",padx=3)
        if session.process_mode=="camera-scene" and op!="view":b.configure(state="disabled")
        else:controls.append(b)
    for label,value in (("Fresh graph","fresh"),("Reuse graph","reuse")):
        b=ttk.Radiobutton(bottom,text=label,value=value,variable=mode);b.pack(side="left",padx=3)
        if session.process_mode=="camera-scene" and value!="reuse":b.configure(state="disabled")
        else:controls.append(b)
    for key,op in (("space","build"),("e","edit"),("v","view")):
        root.bind("<"+key+">",lambda e,op=op:start(op,"keyboard"))
    def poll():
        try:
            while True:
                kind,value=events.get_nowait()
                if kind=="ok":
                    folder,log=value
                    photo[0]=tk.PhotoImage(file=str(folder/"result.png"))
                    if (photo[0].width(),photo[0].height())!=(w,h):raise ValueError("native image size mismatch")
                    canvas.delete("all");canvas.create_image(0,0,anchor="nw",image=photo[0])
                    root.update_idletasks()
                    submitted=time.perf_counter_ns();timer[1]=submitted
                    elapsed=(submitted-log["trigger_host_ns"])/1e6
                    fits=show("\n".join(["RUN "+log["run_id"],"COUNT "+str(log["run_count"]),
                        "START "+log["start_utc"],"END "+log["end_utc"],
                        "TRIGGER HOST NS "+str(log["trigger_host_ns"]),
                        "RENDER DONE NS "+str(log["host_render_done_ns"]),
                        "SIZE "+str(log["render_config"]),"VIEW "+str(log["view"]),
                        "ENTRY "+log["entry_point"],"COMMAND "+" ".join(log["command"]),
                        "REV "+log["revision"],"INPUT "+log["source_hash"],
                        "RESULT "+log["result_hash"],"PNG "+log["output_sha256"],
                        "CACHE graph="+log["graph_cache"],"RENDER "+log["renderer_cache"],
                        "CAMERA "+log.get("camera_compile","not a cut"),
                        "CAMERA RECEIPT "+log.get("camera_transaction",{}).get("receipt_hash","none"),
                        "ASSET STAGING "+log.get("asset_staging","unverified"),
                        "ASSET BYTES "+str(log.get("asset_work",{})),
                        "SCENE LOAD S "+str(log.get("scene_load_seconds")),
                        "CYCLES PERSISTENT DATA "+str(log.get("cycles_persistent_data")),
                        "PLAN PREP S "+str(log.get("render_plan_preparation_seconds")),
                        "CHECKPOINT PREP S "+str(log.get("camera_checkpoint_preparation_seconds")),
                        f"UI SUBMITTED {elapsed:.1f} ms","PHYSICAL TIME UNMEASURED",
                        "HOST ONLY / REALISM UNVERIFIED","RENDER complete; physical FAIL"]))
                    log=session.mark_ui_submitted(folder,log,submitted,log_visible=fits)
                    state.set("Rendered; optical timing unverified" if fits else "LOG CLIPPED: do not capture")
                else:
                    timer[1]=time.perf_counter_ns()
                    show("RUN FAILED\n"+value+"\nPHYSICAL UNVERIFIED");state.set("Failed")
                busy[0]=False
                for b in controls:b.configure(state="normal")
        except queue.Empty:pass
        except Exception as exc:
            show("DISPLAY FAILED\n"+str(exc));state.set("Failed");busy[0]=False
            for b in controls:b.configure(state="normal")
        utc=now()
        elapsed=0. if timer[0] is None else ((timer[1] or time.perf_counter_ns())-timer[0])/1e9
        clock.set(f"{utc}  run {elapsed:.2f}s")
        root.after(33,poll)
    show("READY\nSpace: build · E: edit · V: view\nFresh/reuse affects graph compilation only.\n"
         "Renderer mode: "+session.process_mode+".\nNo optical timing is claimed.")
    poll();root.mainloop()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--journal",type=Path);p.add_argument("--plan",type=Path,required=True)
    p.add_argument("--out",type=Path);p.add_argument("--blender",default="blender")
    prep=p.add_mutually_exclusive_group()
    prep.add_argument("--prepare-camera",action="store_true",
                      help="audit a camera checkpoint before triggers; preparation time is logged separately")
    prep.add_argument("--prepare-render-plan",action="store_true",
                      help="prestage PBR assets for camera cuts; requires persistent process")
    p.add_argument("--cycles-persistent-data",action="store_true",
                   help="retain Cycles render data in camera-scene mode; frames are still rendered")
    p.add_argument("--process",choices=("fresh","persistent","camera-scene"),default="fresh",
                   help="persistent starts before the trigger; measure startup separately")
    p.add_argument("--summarize",type=Path,help="summarize local runs without opening a display")
    a=p.parse_args();plan=json.loads(a.plan.read_bytes())
    if a.summarize:
        print(json.dumps(summarize(a.summarize,plan),indent=2,sort_keys=True));return
    if a.cycles_persistent_data and a.process!="camera-scene":
        p.error("--cycles-persistent-data requires camera-scene")
    if a.process=="camera-scene" and (a.prepare_camera or a.prepare_render_plan):
        p.error("camera-scene prepares its own checkpoint")
    if not a.journal or not a.out:p.error("--journal and --out are required for display")
    if not (a.journal/"objects").is_dir() or not (a.journal/"blobs").is_dir():
        raise ValueError("existing journal required")
    session=Session(DissectionJournal(a.journal),plan,a.out,blender=a.blender,process_mode=a.process,
                    cycles_persistent_data=a.cycles_persistent_data,
                    command=[sys.executable,"-m","forge.proof_display",*sys.argv[1:]])
    try:
        session.open_renderer()
        if a.prepare_camera:session.prepare_camera()
        if a.prepare_render_plan:session.prepare_render_plan()
        display(session)
    finally:session.close()


if __name__=="__main__":main()
