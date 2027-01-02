"""Serial, process-warm Blender PBR rendering with independently checked outputs.

No images are reused. Every job builds a fresh Blender scene from a staged,
hash-bound plan. This is not a physical display or real-time certificate.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import uuid

from . import blender_pbr
from .scenegraph import canonical,digest
from .world_runtime import evaluate_world

SERVER=Path(__file__).with_name("_blender_pbr_server.py")
PROTOCOL="forge.blender-pbr-server/1"


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def clean_environment():
    return {k:v for k,v in os.environ.items() if k not in {
        "PYTHONPATH","PYTHONHOME","PYTHONUSERBASE","PYTHONSTARTUP","PYTHONINSPECT"}}


class PersistentRenderer:
    def __init__(self,*,blender="blender",startup_timeout=60,job_timeout=300,max_jobs=64):
        if startup_timeout<=0 or job_timeout<=0 or type(max_jobs)!=int or max_jobs<1:
            raise ValueError("positive timeouts and job budget required")
        self.blender=blender;self.startup_timeout=startup_timeout;self.job_timeout=job_timeout
        self.max_jobs=max_jobs
        self.temp=None;self.process=None;self.log=None;self.root=None;self.jobs=0;self.broken=False
        self.lock=threading.Lock()

    def _wait(self,path,timeout):
        end=time.monotonic()+timeout
        while not path.is_file():
            if self.process.poll() is not None:
                self.log.flush()
                tail=(self.root/"blender.log").read_text(errors="replace")[-3000:]
                raise RuntimeError("Blender server exited: "+tail)
            if time.monotonic()>=end:raise TimeoutError("Blender server timed out")
            time.sleep(.01)
        return json.loads(path.read_bytes())

    def __enter__(self):
        if self.process is not None:raise RuntimeError("renderer already started")
        self.temp=tempfile.TemporaryDirectory(prefix="forge-pbr-session-")
        self.root=Path(self.temp.name).resolve();(self.root/"jobs").mkdir()
        self.log=(self.root/"blender.log").open("wb")
        cmd=[str(self.blender),"-b","--factory-startup","--disable-autoexec","-t","2",
             "--python-exit-code","1","--python",str(SERVER),"--",str(self.root)]
        started=time.perf_counter()
        try:
            self.process=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=self.log,stderr=subprocess.STDOUT,
                                          env=clean_environment())
            ready=self._wait(self.root/"ready.json",self.startup_timeout)
            if (ready.get("protocol")!=PROTOCOL or ready.get("pid")!=self.process.pid or
                ready.get("server_sha256")!=sha(SERVER) or ready.get("worker_sha256")!=sha(blender_pbr.WORKER)):
                raise ValueError("Blender server identity mismatch")
            self.ready=ready;self.startup_seconds=time.perf_counter()-started
            self.jobs=0;self.broken=False
            return self
        except BaseException:
            self.close();raise

    def close(self):
        proc=self.process
        if proc is not None:
            if proc.poll() is None and not self.broken:
                try:
                    proc.stdin.write(b'{"op":"stop"}\n');proc.stdin.flush()
                    proc.wait(timeout=5)
                except (OSError,subprocess.TimeoutExpired):pass
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
            if proc.stdin:proc.stdin.close()
        self.process=None
        if self.log:self.log.close()
        self.log=None
        if self.temp:self.temp.cleanup()
        self.temp=None;self.root=None

    def __exit__(self,*exc):self.close()

    def render(self,graph,blobs,output,*,width=256,height=256,samples=16,view=None,camera_mode="auto"):
        if not self.lock.acquire(blocking=False):raise RuntimeError("Blender server is busy")
        try:return self._render(graph,blobs,output,width=width,height=height,samples=samples,
                                view=view,camera_mode=camera_mode)
        finally:self.lock.release()

    def _render(self,graph,blobs,output,*,width,height,samples,view,camera_mode):
        if self.process is None or self.broken or self.process.poll() is not None:
            raise RuntimeError("Blender server is not available")
        if self.jobs>=self.max_jobs:raise RuntimeError("Blender session job budget exhausted; restart it")
        dest=Path(output).absolute()
        if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
        dest.parent.mkdir(parents=True,exist_ok=True)
        started=time.perf_counter();source_hash=graph.source_hash
        projection=evaluate_world(graph,blobs=blobs).projection if graph.world_ids() else graph
        ident=uuid.uuid4().hex;job=self.root/"jobs"/ident
        try:
            plan=blender_pbr.stage(projection,blobs,job,width=width,height=height,samples=samples,
                                   view=view,camera_mode=camera_mode)
            staged=time.perf_counter()
            cmd=canonical({"op":"render","id":ident})+b"\n"
            self.process.stdin.write(cmd);self.process.stdin.flush()
            done=self._wait(job/"done.json",self.job_timeout)
            finished=time.perf_counter()
            if (done.get("protocol")!="forge.blender-pbr-job/1" or done.get("id")!=ident or
                done.get("pid")!=self.process.pid or done.get("status")!="complete"):
                raise RuntimeError("Blender job failed: "+str(done.get("error",done)))
            if sha(job/"worker.json")!=done.get("worker_receipt_sha256"):
                raise ValueError("Blender job receipt mismatch")
            worker,projection_check=blender_pbr.verify_worker_result(plan,job)
            self.jobs+=1
            world=graph.world_ids()
            camera_binding=({"camera_id":world["camera"],"camera_hash":graph.nodes[world["camera"]].content_hash}
                            if world else {})
            report={"protocol":"forge.blender-persistent-render/1","source_hash":source_hash,
                    "projection_hash":projection.source_hash,"plan_hash":plan["hash"],**camera_binding,
                    "worker":worker,"projection_check":projection_check,"job_index":self.jobs,
                    "process_id":self.process.pid,"session_start_seconds":self.startup_seconds,
                    "stage_seconds":staged-started,"roundtrip_seconds":finished-staged,
                    "stage_plus_roundtrip_seconds":finished-started,"process":"persistent",
                    "scene_cache":"none; factory reset each job","frame_cache":"none",
                    "physical_timed_instant":"FAIL","realism":"FAIL",
                    "frontier_comparator":"UNMEASURED"}
            with tempfile.TemporaryDirectory(prefix=".forge-pbr-result-",dir=dest.parent) as td:
                pub=Path(td)/"result";pub.mkdir()
                shutil.copyfile(job/"canonical.png",pub/"canonical.png")
                (pub/"render.json").write_bytes(canonical(report))
                if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
                pub.rename(dest)
            return report
        except BaseException:
            # A failed/partial job cannot contaminate subsequent jobs.
            self.broken=True
            if self.process and self.process.poll() is None:self.process.terminate()
            raise
        finally:
            if job.exists():shutil.rmtree(job,ignore_errors=True)
