"""Independent pinhole projection in FORGE's Y-up coordinates.

NDC is normalized to image edges, with origin at top left. The host never uses
Blender's projection helpers; the worker independently reports its own results.
"""
import math
import numpy as np


def frame(camera, width, height):
    if not isinstance(camera, dict) or set(camera)!={"position","look_at","up","fov_deg","width","height"}:
        raise ValueError("PBR requires a Y-up vertical-FOV camera; Z-up lens cameras need an explicit adapter")
    if (type(width)!=int or type(height)!=int or width<1 or height<1 or
        any(type(camera[k])!=int or camera[k]<1 for k in ("width","height")) or
        width*camera["height"]!=height*camera["width"]):
        raise ValueError("render aspect must match the authored camera")
    if (type(camera["fov_deg"]) not in (int,float) or
        not 0<camera["fov_deg"]<179):
        raise ValueError("invalid camera field of view")
    def vec(name):
        a=np.asarray(camera[name],dtype=np.float64)
        if a.shape!=(3,) or not np.isfinite(a).all():raise ValueError("invalid camera vector")
        return a
    eye=vec("position");f=vec("look_at")-eye;up=vec("up")
    def unit(a):
        n=float(np.linalg.norm(a))
        if not math.isfinite(n) or n<1e-12:raise ValueError("degenerate camera frame")
        return a/n
    forward=unit(f);right=unit(np.cross(forward,up));vertical=unit(np.cross(right,forward))
    return eye,forward,right,vertical,math.tan(math.radians(camera["fov_deg"])/2),width/height


def project(points,camera,width,height):
    eye,f,r,u,t,aspect=frame(camera,width,height)
    p=np.asarray(points,dtype=np.float64)
    if p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all():
        raise ValueError("invalid projection points")
    d=p-eye;z=d@f
    if np.any(z<=1e-8):raise ValueError("projection points must be in front of camera")
    out=np.column_stack(((d@r/(z*t*aspect)+1)*.5,(1-d@u/(z*t))*.5,z))
    if not np.isfinite(out).all():raise ValueError("nonfinite camera projection")
    return out


def clip_range(camera,width,height,vertices):
    """Choose an explicit far plane from source depth, never silently crop distant geometry."""
    eye,f,_,_,_,_=frame(camera,width,height)
    v=np.asarray(vertices,dtype=np.float64)
    if v.ndim!=2 or v.shape[1]!=3 or not np.isfinite(v).all():
        raise ValueError("invalid scene vertices")
    depths=(v-eye)@f
    far=max(1e3,float(depths.max())*2 if len(depths) else 1e3)
    if not math.isfinite(far) or far>1e12:raise ValueError("scene exceeds supported Blender clip range")
    return {"near_m":1e-6,"far_m":far,
            "near_clipped_vertex_samples":int(np.sum((depths>0)&(depths<1e-6)))}


def probes(camera,width,height,vertices):
    eye,f,r,u,t,aspect=frame(camera,width,height)
    # Fixed off-axis probes exercise aspect, handedness, roll and perspective.
    points=[eye+f*depth+r*(x*depth*t*aspect)+u*(y*depth*t)
            for depth,x,y in ((1.,0.,0.),(2.,.7,.4),(3.,-.8,-.6),(5.,.25,-.9))]
    v=np.asarray(vertices,dtype=np.float64)
    if v.ndim!=2 or v.shape[1]!=3 or not np.isfinite(v).all():raise ValueError("invalid scene vertices")
    # Deterministic actual geometry samples, in addition to synthetic camera basis probes.
    indices=np.linspace(0,len(v)-1,min(12,len(v)),dtype=int) if len(v) else []
    points.extend(v[i] for i in indices if float((v[i]-eye)@f)>1e-8)
    points=np.asarray(points,dtype=float);expected=project(points,camera,width,height)
    in_frame=int(np.sum(np.all((expected[4:,:2]>=0)&(expected[4:,:2]<=1),axis=1)))
    return {"points":points.tolist(),"expected":expected.tolist(),"basis_count":4,
            "scene_count":len(points)-4,"in_frame_scene_samples":in_frame}


def verify(probe,actual):
    a=np.asarray(actual,dtype=float);e=np.asarray(probe["expected"],dtype=float)
    if a.shape!=e.shape or not np.isfinite(a).all():
        raise ValueError("Blender camera projection shape or finiteness mismatch")
    error=np.abs(a-e)
    tolerance=np.column_stack((np.full(len(e),2e-5),np.full(len(e),2e-5),
                               np.maximum(1e-5,np.abs(e[:,2])*2e-5)))
    if np.any(error>tolerance):raise ValueError("Blender camera projection differs from canonical camera")
    return {"samples":len(e),"scene_samples":probe["scene_count"],
            "in_frame_scene_samples":probe["in_frame_scene_samples"],
            "max_normalized_xy_error":float(error[:,:2].max()),
            "max_depth_error_m":float(error[:,2].max())}
