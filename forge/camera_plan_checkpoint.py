"""Prepare static PBR assets once; generate exact camera-only Blender plans.

The checkpoint stages and hashes the complete scene once. Every new plan is
identical to a clean PBR lowering of the corresponding projected world.
The worker still verifies every staged asset and renders every frame.
"""
from dataclasses import dataclass
import copy
import os
from pathlib import Path
import shutil
import tempfile
import time

import numpy as np
from . import blender_pbr,camera_projection
from .camera_projection_checkpoint import CameraProjectionCheckpoint
from .scenegraph import canonical,digest


def hashlib_sha(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@dataclass(frozen=True)
class CameraPlan:
    projected: object
    plan: dict
    work: dict


class CameraPlanCheckpoint:
    def __init__(self,world,blobs,*,width,height,samples):
        self.temp=tempfile.TemporaryDirectory(prefix="forge-camera-plan-")
        self.root=Path(self.temp.name);self.closed=False
        try:
            self.projection=CameraProjectionCheckpoint(world,blobs)
            base=self.projection.base_projection
            self.base_plan=blender_pbr.stage(base,blobs,self.root/"base",width=width,height=height,samples=samples)
            if self.base_plan["payload"]["camera"]["mode"]!="perspective" or self.base_plan["payload"]["lighting"]["mode"]!="uniform-radiance":
                raise ValueError("camera plan checkpoint requires canonical perspective and uniform environment")
            self.width=width;self.height=height;self.samples=samples
            seen=set();parts=[]
            def visit(k):
                if k in seen:return
                seen.add(k);node=base.nodes[k]
                if node.kind=="group":
                    for child in node.inputs:visit(child)
                elif node.kind=="instance":
                    geom=base.nodes[node.inputs[0]].spec()["params"]
                    parts.append(np.asarray(geom["vertices"],dtype=float)+node.spec()["params"]["translation"])
                else:raise ValueError("unsupported projection stage")
            for key in base.outputs:visit(key)
            self.points=np.concatenate(parts)
        except BaseException:
            self.close();raise

    def close(self):
        if not self.closed:self.temp.cleanup();self.closed=True

    def __enter__(self):return self
    def __exit__(self,*exc):self.close()

    def make_plan(self,camera,*,expected_source_hash):
        if self.closed:raise RuntimeError("camera plan checkpoint closed")
        if digest(self.base_plan["payload"])!=self.base_plan["hash"]:
            raise ValueError("camera plan checkpoint was modified")
        if hashlib_sha(blender_pbr.WORKER)!=self.base_plan["payload"]["worker_sha256"]:
            raise ValueError("camera plan worker revision changed")
        projected=self.projection.cut(camera,expected_source_hash=expected_source_hash)
        base=self.projection.base_projection;current=projected.projection
        if (current.nodes is not base.nodes or current.outputs!=base.outputs or
            current.settings().get("environment")!=base.settings().get("environment")):
            raise ValueError("camera checkpoint changed non-camera scene state")
        payload=copy.deepcopy(self.base_plan["payload"])
        payload["source_hash"]=current.source_hash
        spec=current.settings()["camera"]
        payload["camera"]={"mode":"perspective","spec":spec,
            "probe":camera_projection.probes(spec,self.width,self.height,self.points),
            "clip":camera_projection.clip_range(spec,self.width,self.height,self.points)}
        plan={"payload":payload,"hash":digest(payload)}
        return CameraPlan(projected,plan,projected.work)

    def stage_cut(self,camera,output,*,expected_source_hash):
        dest=Path(output).absolute()
        if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
        cut=self.make_plan(camera,expected_source_hash=expected_source_hash)
        dest.parent.mkdir(parents=True,exist_ok=True)
        copied=linked=0;created=False
        try:
            dest.mkdir();created=True;(dest/"assets").mkdir()
            for path in (self.root/"base"/"assets").iterdir():
                if path.is_symlink() or not path.is_file():raise ValueError("invalid checkpoint asset")
                target=dest/"assets"/path.name
                try:os.link(path,target);linked+=path.stat().st_size
                except OSError:
                    shutil.copyfile(path,target);copied+=path.stat().st_size
            (dest/"plan.json").write_bytes(canonical(cut.plan))
        except BaseException:
            if created:shutil.rmtree(dest,ignore_errors=True)
            raise
        return CameraPlan(cut.projected,cut.plan,dict(cut.work,asset_bytes_linked=linked,
                                                     asset_bytes_copied=copied))

    def render_cut(self,renderer,camera,output,*,expected_source_hash):
        """Render a freshly lowered camera cut on an already running Blender worker."""
        import uuid
        from .persistent_pbr import sha
        if not renderer.lock.acquire(blocking=False):raise RuntimeError("Blender server is busy")
        job=None;job_created=False
        try:
            if (renderer.process is None or renderer.broken or renderer.process.poll() is not None or
                renderer.jobs>=renderer.max_jobs):
                raise RuntimeError("Blender server is not available or budget exhausted")
            dest=Path(output).absolute()
            if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
            dest.parent.mkdir(parents=True,exist_ok=True)
            started=time.perf_counter();ident=uuid.uuid4().hex;job=renderer.root/"jobs"/ident
            cut=self.stage_cut(camera,job,expected_source_hash=expected_source_hash);job_created=True
            staged=time.perf_counter()
            renderer.process.stdin.write(canonical({"op":"render","id":ident})+b"\n")
            renderer.process.stdin.flush()
            done=renderer._wait(job/"done.json",renderer.job_timeout)
            if (done.get("protocol")!="forge.blender-pbr-job/1" or done.get("id")!=ident or
                done.get("pid")!=renderer.process.pid or done.get("status")!="complete" or
                sha(job/"worker.json")!=done.get("worker_receipt_sha256")):
                raise RuntimeError("camera render worker failed: "+str(done.get("error",done)))
            worker,projection_check=blender_pbr.verify_worker_result(cut.plan,job)
            finished=time.perf_counter();renderer.jobs+=1
            body={"protocol":"forge.blender-camera-plan-render/1",
                  "source_hash":cut.projected.transaction.graph.source_hash,
                  "projection_hash":cut.projected.projection.source_hash,
                  "plan_hash":cut.plan["hash"],"worker":worker,"projection_check":projection_check,
                  "camera_transaction":cut.projected.transaction.receipt,"work":cut.work,
                  "stage_seconds":staged-started,"roundtrip_seconds":finished-staged,
                  "process_id":renderer.process.pid,"frame_cache":"none","scene_cache":"none",
                  "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparator":"UNMEASURED"}
            with tempfile.TemporaryDirectory(prefix=".forge-camera-result-",dir=dest.parent) as td:
                pub=Path(td)/"result";pub.mkdir()
                shutil.copyfile(job/"canonical.png",pub/"canonical.png")
                (pub/"render.json").write_bytes(canonical(body))
                if dest.exists() or dest.is_symlink():raise FileExistsError(dest)
                pub.rename(dest)
            return body
        except BaseException:
            renderer.broken=True
            if renderer.process and renderer.process.poll() is None:renderer.process.terminate()
            raise
        finally:
            if job_created and job is not None and job.exists():shutil.rmtree(job,ignore_errors=True)
            renderer.lock.release()
