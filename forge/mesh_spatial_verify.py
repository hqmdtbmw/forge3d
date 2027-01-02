"""Independent plane/barycentric brute-force check for compiler BVH rays."""
import math
import numpy as np

from . import mesh_pages
from .mesh_spatial import Index


def brute(vertices,faces,origin,direction,max_distance=math.inf):
    """Vectorized plane intersection and dot-product barycentrics."""
    o=np.asarray(origin,float);d=np.asarray(direction,float)
    d=d/np.max(np.abs(d));d=d/np.linalg.norm(d)
    tri=vertices[faces];a,b,c=tri[:,0],tri[:,1],tri[:,2]
    e,f=b-a,c-a
    n=np.cross(e,f)
    den=n@d
    valid=np.abs(den)>1e-14*np.linalg.norm(n,axis=1)
    t=np.divide(np.einsum("ij,ij->i",n,a-o),den,out=np.zeros(len(a)),where=valid)
    point=o+t[:,None]*d
    v=point-a
    ee=np.einsum("ij,ij->i",e,e);ef=np.einsum("ij,ij->i",e,f)
    ff=np.einsum("ij,ij->i",f,f);ve=np.einsum("ij,ij->i",v,e);vf=np.einsum("ij,ij->i",v,f)
    det=ee*ff-ef*ef
    u=np.divide(ff*ve-ef*vf,det,out=np.zeros(len(a)),where=det>0)
    w=np.divide(ee*vf-ef*ve,det,out=np.zeros(len(a)),where=det>0)
    hits=np.flatnonzero(valid & (det>0) & (t>=0) & (t<=max_distance+1e-10)
                        & (u>=-1e-10) & (w>=-1e-10) & (u+w<=1+1e-10))
    if not len(hits):return None
    nearest=float(t[hits].min())
    i=int(min(j for j in hits if abs(float(t[j])-nearest)<=1e-10))
    return {"face_index":i,"distance_m":float(t[i]),"barycentric":[1-u[i]-w[i],u[i],w[i]]}


def compare(index,desc,blobs,rays,*,tolerance_m=1e-7):
    if not isinstance(rays,list) or not 1<=len(rays)<=10000:
        raise ValueError("bounded ray list required")
    if type(tolerance_m) not in (int,float) or not math.isfinite(tolerance_m) or tolerance_m<=0:
        raise ValueError("invalid ray tolerance")
    p=mesh_pages.audit(desc,blobs)
    vertices=np.asarray(p["vertices"],float);faces=np.asarray(p["triangles"],int)
    tree=Index(index,desc,blobs);failures=[];max_error=0.;max_bary=0.
    counts={"nodes_visited":0,"faces_tested":0}
    for k,ray in enumerate(rays):
        if not isinstance(ray,dict) or set(ray)!={"origin","direction"}:raise ValueError("invalid ray")
        stats={}
        got=tree.ray(ray["origin"],ray["direction"],stats=stats)
        want=brute(vertices,faces,ray["origin"],ray["direction"])
        for name in counts:counts[name]+=stats[name]
        if got is None or want is None:
            if got is not None or want is not None:failures.append(k)
        else:
            err=abs(got["distance_m"]-want["distance_m"]);max_error=max(max_error,err)
            bary=float(np.linalg.norm(np.asarray(got["barycentric"])-want["barycentric"]))
            max_bary=max(max_bary,bary)
            if got["face_index"]!=want["face_index"] or err>tolerance_m or bary>1e-7:failures.append(k)
    return {"protocol":"forge.mesh-ray-parity/1","rays":len(rays),"triangles":len(faces),
            "brute_face_tests":len(rays)*len(faces),**counts,"max_distance_error_m":max_error,
            "max_barycentric_error":max_bary,
            "tolerance_m":tolerance_m,"failed_ray_indices":failures,"passed":not failures,
            "scope":"CPU triangle query parity only; not rendering, physical timing or realism"}
