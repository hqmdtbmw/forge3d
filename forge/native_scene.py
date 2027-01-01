"""Semantic scene adapter for the explicitly built native CSG query ABI.

The scene, material and instance identities remain those of GraphScene. Native
code only accelerates finite geometry; planes retain the same analytic contract.
There is no implicit compilation, download, fallback, or cache.
"""
from __future__ import annotations

import numpy as np
from .graph_render import GraphScene
from .scenegraph import PlaneSurface


class NativeSemanticScene(GraphScene):
    def __init__(self, graph, library, *, camera=None, environment=None):
        super().__init__(graph, camera=camera, environment=environment)
        from .native_query import NativeQuery
        self.query = NativeQuery(graph, library)

    def intersect(self, o, d):
        o,d=self._rays(o,d)
        ts=np.full(len(o),np.inf)
        ids=np.full(len(o),-1,dtype=np.int64)
        parallel=d==0
        for i,(inst,bounds) in enumerate(zip(self.instances,self.bounds)):
            if bounds is None:
                if not isinstance(inst.solid,PlaneSurface):
                    raise ValueError("unsupported unbounded geometry")
                n=np.asarray(inst.solid.normal,dtype=float)
                point=np.asarray(inst.solid.point)+np.asarray(inst.translation)
                denom=d@n
                valid=np.abs(denom)>1e-12*np.linalg.norm(d,axis=1)
                t=np.full(len(o),np.inf)
                np.divide((point-o)@n,denom,out=t,where=valid)
                better=valid & (t>1e-6) & (t<ts)
                ts[better],ids[better]=t[better],i
                continue
            lo,hi=bounds
            outside=np.any(parallel & ((o<lo)|(o>hi)),axis=1)
            with np.errstate(divide="ignore",invalid="ignore",over="ignore"):
                a=np.divide(lo-o,d,out=np.full_like(o,-np.inf),where=~parallel)
                b=np.divide(hi-o,d,out=np.full_like(o,np.inf),where=~parallel)
            near=np.minimum(a,b).max(axis=1)
            far=np.maximum(a,b).min(axis=1)
            rows=np.flatnonzero(~outside & (far>=1e-6) & (near<=ts) & (far>=near))
            if not len(rows):continue
            t,_=self.query.query(inst.geometry_id,o[rows]-np.asarray(inst.translation),d[rows])
            better=t<ts[rows]  # stable traversal order wins exact ties
            ts[rows[better]],ids[rows[better]]=t[better],i
        return ts,ids

    def normal(self,x,idx,d):
        x,d=self._rays(x,d)
        idx=np.asarray(idx)
        if (idx.shape!=(len(x),) or not np.issubdtype(idx.dtype,np.integer)
                or np.any(idx<0) or np.any(idx>=len(self.instances))):
            raise ValueError("normal requires valid hit indices")
        out=np.empty_like(x)
        for i in np.unique(idx):
            mask=idx==i
            inst=self.instances[int(i)]
            if isinstance(inst.solid,PlaneSurface):
                out[mask]=super().normal(x[mask],idx[mask],d[mask])
                continue
            t,n=self.query.query(inst.geometry_id,x[mask]-np.asarray(inst.translation),
                                 d[mask],nearest=True)
            scale=np.maximum(1.,np.abs(x[mask]).max(axis=1))
            if not np.isfinite(t).all() or np.any(np.abs(t)>1e-5*scale):
                raise ValueError("native normal point is not on the supplied instance")
            flip=np.einsum("ij,ij->i",n,d[mask])>0
            n[flip]*=-1
            out[mask]=n
        return out
