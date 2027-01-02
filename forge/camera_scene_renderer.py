"""A preloaded, verified Blender scene for camera-only renders.

The process retains geometry/material objects, not rendered frames. Every cut
renders anew; only the camera may change. All preparation costs are explicit.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import uuid

from . import blender_pbr
from .camera_plan_checkpoint import CameraPlanCheckpoint
from .persistent_pbr import PersistentRenderer,clean_environment,sha
from .scenegraph import canonical,digest

SERVER=Path(__file__).with_name("_blender_camera_server.py")


def static_hash(payload):
    return digest({k:v for k,v in payload.items() if k not in ("source_hash","camera")})


class CameraSceneRenderer(PersistentRenderer):
    def __init__(self,world,blobs,*,width,height,samples,blender="blender",
                 startup_timeout=60,job_timeout=300,max_jobs=64,persistent_data=False):
        if type(persistent_data)!=bool:raise ValueError("persistent_data must be boolean")
        super().__init__(blender=blender,startup_timeout=startup_timeout,
                         job_timeout=job_timeout,max_jobs=max_jobs)
        self.world=world;self.blobs=blobs;self.width=width;self.height=height;self.samples=samples
        self.persistent_data=persistent_data
        self.plan_index=None;self.static=None

    def command(self,op,ident):
        self.process.stdin.write(canonical({"op":op,"id":ident})+b"\n");self.process.stdin.flush()
        done=self._wait(self.root/"jobs"/ident/"done.json",self.job_timeout)
        if (done.get("protocol")!="forge.blender-camera-job/1" or done.get("id")!=ident or
            done.get("pid")!=self.process.pid or done.get("status")!="complete"):
            raise RuntimeError("camera worker failed: "+str(done.get("error",done)))
        return done

    def __enter__(self):
        if self.process is not None:raise RuntimeError("camera renderer already started")
        started=time.perf_counter()
        try:
            t=time.perf_counter()
            self.plan_index=CameraPlanCheckpoint(self.world,self.blobs,width=self.width,
                                                  height=self.height,samples=self.samples)
            self.plan_preparation_seconds=time.perf_counter()-t
            self.temp=tempfile.TemporaryDirectory(prefix="forge-camera-server-")
            self.root=Path(self.temp.name).resolve();(self.root/"jobs").mkdir()
            self.log=(self.root/"blender.log").open("wb")
            cmd=[str(self.blender),"-b","--factory-startup","--disable-autoexec","-t","2",
                 "--python-exit-code","1","--python",str(SERVER),"--",str(self.root),
                 "1" if self.persistent_data else "0"]
            t=time.perf_counter()
            self.process=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=self.log,stderr=subprocess.STDOUT,
                                          env=clean_environment())
            ready=self._wait(self.root/"ready.json",self.startup_timeout)
            if (ready.get("protocol")!="forge.blender-camera-server/1" or ready.get("pid")!=self.process.pid or
                ready.get("server_sha256")!=sha(SERVER) or ready.get("worker_sha256")!=sha(blender_pbr.WORKER) or
                ready.get("persistent_data") is not self.persistent_data):
                raise ValueError("camera server identity mismatch")
            self.startup_seconds=time.perf_counter()-t;self.ready=ready
            ident=uuid.uuid4().hex;job=self.root/"jobs"/ident
            def link_or_copy(src,dst):
                try:os.link(src,dst)
                except OSError:shutil.copyfile(src,dst)
                return dst
            shutil.copytree(self.plan_index.root/"base",job,copy_function=link_or_copy)
            t=time.perf_counter();done=self.command("load",ident)
            self.scene_load_seconds=time.perf_counter()-t
            self.static=static_hash(self.plan_index.base_plan["payload"])
            if done.get("static_hash")!=self.static or done.get("plan_hash")!=self.plan_index.base_plan["hash"]:
                raise ValueError("camera scene load binding mismatch")
            self.preparation_seconds=time.perf_counter()-started
            self.jobs=0;self.broken=False
            # Keep the loaded base job and its assets until the process exits.
            return self
        except BaseException:
            self.close();raise

    def render(self,*a,**kw):raise RuntimeError("use render_camera for a loaded scene")

    def render_camera(self,camera,output,*,expected_source_hash):
        if not self.lock.acquire(blocking=False):raise RuntimeError("camera renderer is busy")
        job=None;created=False
        try:
            if self.process is None or self.broken or self.process.poll() is not None or self.jobs>=self.max_jobs:
                raise RuntimeError("camera renderer unavailable or budget exhausted")
            dest=Path(output).absolute()
            if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
            dest.parent.mkdir(parents=True,exist_ok=True)
            started=time.perf_counter()
            cut=self.plan_index.make_plan(camera,expected_source_hash=expected_source_hash)
            if static_hash(cut.plan["payload"])!=self.static:raise ValueError("camera cut changed static plan")
            ident=uuid.uuid4().hex;job=self.root/"jobs"/ident
            job.mkdir();created=True;(job/"plan.json").write_bytes(canonical(cut.plan))
            staged=time.perf_counter();done=self.command("cut",ident);finished=time.perf_counter()
            if (done.get("static_hash")!=self.static or done.get("plan_hash")!=cut.plan["hash"] or
                sha(job/"worker.json")!=done.get("worker_receipt_sha256")):
                raise ValueError("camera scene receipt mismatch")
            worker,projection_check=blender_pbr.verify_worker_result(cut.plan,job)
            if (worker.get("execution")!="in-memory-camera-only" or
                worker.get("persistent_data") is not self.persistent_data):
                raise ValueError("camera worker execution mode mismatch")
            self.jobs+=1
            body={"protocol":"forge.blender-camera-scene-render/1",
                  "source_hash":cut.projected.transaction.graph.source_hash,
                  "projection_hash":cut.projected.projection.source_hash,"plan_hash":cut.plan["hash"],
                  "static_hash":self.static,"server_sha256":sha(SERVER),
                  "camera_transaction":cut.projected.transaction.receipt,
                  "worker":worker,"projection_check":projection_check,"process_id":self.process.pid,
                  "job_index":self.jobs,"plan_seconds":staged-started,"render_roundtrip_seconds":finished-staged,
                  "preparation_seconds":self.preparation_seconds,"scene_load_seconds":self.scene_load_seconds,
                  "scene_cache":"verified-in-memory","cycles_persistent_data":self.persistent_data,
                  "frame_cache":"none","physical_timed_instant":"FAIL","realism":"FAIL",
                  "frontier_comparator":"UNMEASURED"}
            with tempfile.TemporaryDirectory(prefix=".forge-camera-scene-result-",dir=dest.parent) as td:
                pub=Path(td)/"result";pub.mkdir();shutil.copyfile(job/"canonical.png",pub/"canonical.png")
                (pub/"render.json").write_bytes(canonical(body))
                if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
                pub.rename(dest)
            return body
        except BaseException:
            self.broken=True
            if self.process and self.process.poll() is None:self.process.terminate()
            raise
        finally:
            if created and job and job.exists():shutil.rmtree(job,ignore_errors=True)
            self.lock.release()

    def close(self):
        try:super().close()
        finally:
            if self.plan_index:self.plan_index.close();self.plan_index=None
