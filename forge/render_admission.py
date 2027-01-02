"""Fail-fast, host-local render admission for independent capture processes.

The OS releases the lock on process exit, including crashes. The owner record
is diagnostic only; the OS lock is authoritative. This is not a GPU scheduler
or a guarantee against unrelated applications using host resources.
"""
from contextlib import contextmanager
from datetime import datetime,timezone
import getpass,hashlib,json,os,socket,stat,tempfile
from pathlib import Path

class RenderBusy(RuntimeError):pass

def default_path():
    user=hashlib.sha256(getpass.getuser().encode()).hexdigest()[:16]
    return Path(os.environ.get("FORGE_RENDER_SLOT") or
                (Path(tempfile.gettempdir())/("forge-render-"+user+".lock")))

@contextmanager
def render_slot(label,path=None):
    path=Path(path) if path is not None else default_path()
    flags=os.O_RDWR|os.O_CREAT|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_BINARY",0)
    fd=os.open(path,flags,0o600);locked=False
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):raise ValueError("render slot is not a regular file")
        if os.name=="nt":
            import msvcrt
            if os.fstat(fd).st_size==0:os.write(fd,b"\0")
            os.lseek(fd,0,os.SEEK_SET)
            try:msvcrt.locking(fd,msvcrt.LK_NBLCK,1)
            except OSError as exc:raise RenderBusy("render slot busy: "+str(path)) from exc
        else:
            import fcntl
            try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as exc:raise RenderBusy("render slot busy: "+str(path)) from exc
        locked=True
        record=json.dumps({"pid":os.getpid(),"host":socket.gethostname(),"label":label,
                           "started_utc":datetime.now(timezone.utc).isoformat()}).encode()
        os.lseek(fd,0,os.SEEK_SET);os.write(fd,b"\0"+record);os.ftruncate(fd,1+len(record))
        yield {"lock":str(path),"owner_pid":os.getpid(),"label":label}
    finally:
        if locked:
            if os.name=="nt":
                import msvcrt
                os.lseek(fd,0,os.SEEK_SET);msvcrt.locking(fd,msvcrt.LK_UNLCK,1)
            else:
                import fcntl
                fcntl.flock(fd,fcntl.LOCK_UN)
        os.close(fd)

def run_exclusive(label,fn):
    try:
        with render_slot(label):return fn()
    except RenderBusy as exc:
        import sys
        print(json.dumps({"protocol":"forge.render-admission/1","status":"BUSY","label":label,
                          "error":str(exc),"physical_verified":False}),file=sys.stderr,flush=True)
        raise SystemExit(75) from exc
