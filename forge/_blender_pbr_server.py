"""Blender-only serial worker. Only accepts host-created, confined job IDs."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys
import traceback

import bpy


def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_atomic(path,value):
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_bytes(canonical(value));tmp.replace(path)


def main():
    root=Path(sys.argv[sys.argv.index("--")+1]).resolve(strict=True)
    jobs=root/"jobs";jobs.mkdir(exist_ok=True)
    worker=Path(__file__).with_name("_blender_pbr_worker.py").resolve()
    run_job=runpy.run_path(str(worker))["run_job"]
    write_atomic(root/"ready.json",{"protocol":"forge.blender-pbr-server/1","pid":os.getpid(),
                 "blender_version":bpy.app.version_string,"server_sha256":sha(__file__),
                 "worker_sha256":sha(worker)})
    while True:
        line=sys.stdin.buffer.readline(4097)
        if not line:break
        if len(line)>4096 or not line.endswith(b"\n"):
            raise ValueError("oversized or incomplete command")
        command=json.loads(line)
        if command=={"op":"stop"}:break
        if (not isinstance(command,dict) or set(command)!={"op","id"} or command["op"]!="render" or
            not isinstance(command["id"],str) or not re.fullmatch(r"[0-9a-f]{32}",command["id"])):
            raise ValueError("invalid command")
        ident=command["id"];job=jobs/ident
        if job.is_symlink() or not job.is_dir() or job.resolve().parent!=jobs.resolve():
            raise ValueError("job outside session")
        if (job/"done.json").exists() or (job/"worker.json").exists():
            raise ValueError("job already executed")
        try:
            run_job(job)
            write_atomic(job/"done.json",{"protocol":"forge.blender-pbr-job/1","id":ident,
                "status":"complete","pid":os.getpid(),"worker_receipt_sha256":sha(job/"worker.json")})
        except Exception as exc:
            traceback.print_exc()
            write_atomic(job/"done.json",{"protocol":"forge.blender-pbr-job/1","id":ident,
                "status":"failed","pid":os.getpid(),"error":str(exc)[:2000]})


if __name__=="__main__":main()
