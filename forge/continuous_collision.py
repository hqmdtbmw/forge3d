"""Explicit native continuous proximity for linearly moving triangles.

Unknown intervals and truncated event lists are reported. This cannot certify
nonlinear motion between samples or physical capture.
"""
from __future__ import annotations
import ctypes as c
from pathlib import Path
import subprocess
import numpy as np


class _Event(c.Structure):
    _fields_=[("a",c.c_size_t),("b",c.c_size_t),("lo",c.c_double),
              ("hi",c.c_double),("kind",c.c_int)]


class _Stats(c.Structure):
    _fields_=[(n,c.c_size_t) for n in ("candidates","contacts","uncertain","written")]


def build_native(output,compiler="c++"):
    """Compile explicitly; never download or silently build on import."""
    output=Path(output)
    if output.exists() or output.is_symlink():raise FileExistsError(output)
    src=Path(__file__).resolve().parent/"native"/"continuous_contact.cpp"
    subprocess.run([compiler,"-std=c++17","-O3","-shared","-fPIC",str(src),"-o",str(output)],
                   check=True)
    return output


class ContinuousContact:
    def __init__(self,library):
        self.lib=c.CDLL(str(Path(library).resolve(strict=True)))
        f=self.lib.forge_continuous_contact;ptr=c.POINTER(c.c_double)
        f.argtypes=[ptr,ptr,c.c_size_t,ptr,ptr,c.c_size_t,c.c_double,c.c_int,
                    c.POINTER(_Event),c.c_size_t,c.POINTER(_Stats)]
        f.restype=c.c_int;self.fn=f

    def query(self,a0,a1,b0,b1,*,epsilon_m=1e-5,depth=8,max_events=1000):
        arrays=[np.ascontiguousarray(x,dtype=np.float64) for x in (a0,a1,b0,b1)]
        a0,a1,b0,b1=arrays
        if (any(x.ndim!=3 or x.shape[1:]!=(3,3) or not np.isfinite(x).all() for x in arrays)
            or any(len(x)==0 for x in arrays)
            or a0.shape!=a1.shape or b0.shape!=b1.shape or not np.isfinite(epsilon_m)
            or epsilon_m<=0 or type(depth) is not int or not 0<=depth<=16 or
            type(max_events) is not int or not 0<=max_events<=1_000_000):
            raise ValueError("invalid swept triangle query")
        scale=max(1.,*(float(np.abs(x).max()) for x in arrays))
        if epsilon_m<1e-12*scale:
            raise ValueError("rebase coordinates or increase epsilon for numeric precision")
        events=(_Event*max_events)();stats=_Stats();ptr=c.POINTER(c.c_double)
        code=self.fn(a0.ctypes.data_as(ptr),a1.ctypes.data_as(ptr),len(a0),
                     b0.ctypes.data_as(ptr),b1.ctypes.data_as(ptr),len(b0),
                     epsilon_m,depth,events,max_events,c.byref(stats))
        if code:raise ValueError("native continuous query failed: "+str(code))
        return {"candidates":stats.candidates,"contacts":stats.contacts,"uncertain":stats.uncertain,
                "truncated":stats.contacts+stats.uncertain>stats.written,
                "events":[{"a":e.a,"b":e.b,"lo":e.lo,"hi":e.hi,
                           "kind":"CONTACT_WITHIN_EPSILON" if e.kind==1 else "UNRESOLVED"}
                          for e in events[:stats.written]],
                "separated":stats.contacts==0 and stats.uncertain==0,
                "scope":"linear vertex motion with epsilon; not arbitrary motion"}
