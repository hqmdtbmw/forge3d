"""Evidence-typed orthographic image silhouettes -> editable CRR v2 mesh.

This is a deterministic visual-hull seed, not a learned reconstruction. Single
view depth is an explicit extrusion prior. Hidden surfaces and albedo are
inferred. No identity, anatomy, cloth or realism pass is implied.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import tempfile

import numpy as np

from .scenegraph import canonical, compile_graph
from .mesh_solid import MAX_VERTICES, MAX_TRIANGLES, validate

MAX_CELLS=1_000_000
MAX_SOURCE_BYTES=64*1024*1024
CORNERS=((0,0,0),(1,0,0),(1,1,0),(0,1,0),
         (0,0,1),(1,0,1),(1,1,1),(0,1,1))
TETS=((0,1,2,6),(0,2,3,6),(0,3,7,6),(0,7,4,6),(0,4,5,6),(0,5,1,6))
TET_EDGES=((0,1),(0,2),(0,3),(1,2),(1,3),(2,3))


def _hash(raw):return hashlib.sha256(raw).hexdigest()


def _read(path):
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("image ingestion requires .[blender] (Pillow)") from exc
    path=Path(path)
    if path.stat().st_size>MAX_SOURCE_BYTES:raise ValueError("image exceeds byte budget")
    raw=path.read_bytes()
    with Image.open(path) as im:
        if im.format!="PNG" or im.width*im.height>MAX_CELLS or min(im.size)<2:
            raise ValueError("expected bounded PNG")
        if im.info.get("icc_profile") or ("gamma" in im.info and abs(im.info["gamma"]-.45455)>.001):
            raise ValueError("convert image to sRGB explicitly")
        alpha=("A" in im.getbands() or "transparency" in im.info)
        rgba=np.asarray(im.convert("RGBA"),dtype=np.uint8)
    return rgba,alpha,{"sha256":_hash(raw),"bytes":len(raw),"width":rgba.shape[1],"height":rgba.shape[0]}


def _view(spec,mode,threshold):
    if not isinstance(spec,dict) or set(spec)-{"image","mask"} or "image" not in spec:
        raise ValueError("view requires image and optional mask")
    rgba,alpha,info=_read(spec["image"])
    if spec.get("mask") is not None:
        m,ma,mi=_read(spec["mask"])
        if m.shape[:2]!=rgba.shape[:2]:raise ValueError("mask dimensions differ from image")
        mask_info=mi
    else:
        m,ma,mask_info=rgba,alpha,None
    if mode=="alpha":
        if not ma:raise ValueError("alpha mask requested but PNG has no alpha")
        mask=m[...,3]>=threshold
    elif mode=="luma":
        luma=(m[...,:3].astype(float)@np.array([.2126,.7152,.0722]))
        mask=luma>=threshold
    else:raise ValueError("unsupported mask mode")
    if not np.any(mask):raise ValueError("empty silhouette")
    if mode=="alpha" and not np.any(~mask):
        raise ValueError("alpha silhouette has no background; supply an explicit mask")
    return rgba,mask,{"image":info,"mask":mask_info,"foreground_pixels":int(mask.sum())}


def _linear(rgb):
    x=np.asarray(rgb,dtype=float)/255.
    return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)


def _volume(front,side,top,depth):
    ny,nx=front.shape
    if side is not None and side.shape[0]!=ny:raise ValueError("side height must match front")
    if top is not None and top.shape[1]!=nx:raise ValueError("top width must match front")
    sizes=[v for v in (side.shape[1] if side is not None else None,
                       top.shape[0] if top is not None else None,depth) if v is not None]
    if not sizes or any(type(x) is not int or x<2 for x in sizes) or len(set(sizes))!=1:
        raise ValueError("provide consistent depth cells or calibrated side/top dimensions")
    nz=sizes[0]
    if nx*ny*nz>MAX_CELLS:raise ValueError("visual hull exceeds cell budget")
    volume=np.broadcast_to(front[::-1,:][None,:,:],(nz,ny,nx)).copy()
    if side is not None:volume &= side[::-1,::-1].T[:,:,None]
    if top is not None:volume &= top[:,None,:]
    if not volume.any():raise ValueError("silhouettes have empty intersection")
    return volume


def surface(volume,cell):
    """Watertight marching tetrahedra over padded voxel-centre samples."""
    nz,ny,nx=volume.shape
    a=np.pad(volume,1).astype(np.uint8)
    c=[a[z:z+nz+1,y:y+ny+1,x:x+nx+1] for x,y,z in CORNERS]
    mask=np.zeros(c[0].shape,dtype=np.uint8)
    for i,v in enumerate(c):mask |= v << i
    active=np.argwhere((mask!=0)&(mask!=255))
    vertices=[];vids=[];faces=[];fids=[];cache={}
    def world(x,y,z):
        return np.array([(x-.5-nx/2)*cell,(y-.5)*cell,(z-.5-nz/2)*cell])
    for zz,yy,xx in active:
        x,y,z=int(xx),int(yy),int(zz)
        pts=[(x+dx,y+dy,z+dz) for dx,dy,dz in CORNERS]
        vals=[bool(a[pz,py,px]) for px,py,pz in pts]
        def edge(i,j):
            p,q=pts[i],pts[j]
            pi=(p[2]*a.shape[1]+p[1])*a.shape[2]+p[0]
            qi=(q[2]*a.shape[1]+q[1])*a.shape[2]+q[0]
            key=(min(pi,qi),max(pi,qi))
            if key not in cache:
                pos=(world(*p)+world(*q))*.5
                cache[key]=len(vertices)
                vertices.append(pos.tolist());vids.append(f"v.{key[0]}.{key[1]}")
                if len(vertices)>MAX_VERTICES:raise ValueError("seed vertex budget exceeded")
            return cache[key]
        for tet in TETS:
            inside=[i for i in tet if vals[i]]
            outside=[i for i in tet if not vals[i]]
            if not inside or not outside:continue
            ids=[edge(tet[i],tet[j]) for i,j in TET_EDGES if vals[tet[i]]!=vals[tet[j]]]
            outward=(np.mean([world(*pts[i]) for i in outside],axis=0)-
                     np.mean([world(*pts[i]) for i in inside],axis=0))
            coords=np.asarray([vertices[i] for i in ids])
            center=coords.mean(axis=0)
            normal=outward/np.linalg.norm(outward)
            u=coords[0]-center;u/=np.linalg.norm(u)
            v=np.cross(normal,u);v/=np.linalg.norm(v)
            ids.sort(key=lambda i:math.atan2(np.dot(np.asarray(vertices[i])-center,v),
                                              np.dot(np.asarray(vertices[i])-center,u)))
            for k in range(1,len(ids)-1):
                tri=[ids[0],ids[k],ids[k+1]]
                p,q,r=(np.asarray(vertices[i]) for i in tri)
                if np.dot(np.cross(q-p,r-p),outward)<0:tri[1],tri[2]=tri[2],tri[1]
                faces.append(tri)
                token="|".join(sorted(vids[i] for i in tri))
                fids.append("f."+_hash(token.encode())[:32])
                if len(faces)>MAX_TRIANGLES:raise ValueError("seed face budget exceeded")
    result={"vertices":vertices,"triangles":faces,"vertex_ids":vids,"face_ids":fids}
    validate(result)
    return result


def project(params,view,nx,ny,nz,cell):
    """Rasterize actual mesh triangles at calibrated orthographic pixel centres."""
    v=np.asarray(params["vertices"],float)
    x=v[:,0]/cell+nx/2-.5
    y=v[:,1]/cell-.5
    z=v[:,2]/cell+nz/2-.5
    if view=="front":uv=np.stack((x,ny-1-y),axis=1);shape=(ny,nx)
    elif view=="side":uv=np.stack((nz-1-z,ny-1-y),axis=1);shape=(ny,nz)
    elif view=="top":uv=np.stack((x,z),axis=1);shape=(nz,nx)
    else:raise ValueError("unknown view")
    mask=np.zeros(shape,dtype=bool)
    for face in params["triangles"]:
        a,b,c=uv[face]
        xmin=max(0,int(math.ceil(min(a[0],b[0],c[0])-1e-9)))
        xmax=min(shape[1]-1,int(math.floor(max(a[0],b[0],c[0])+1e-9)))
        ymin=max(0,int(math.ceil(min(a[1],b[1],c[1])-1e-9)))
        ymax=min(shape[0]-1,int(math.floor(max(a[1],b[1],c[1])+1e-9)))
        if xmin>xmax or ymin>ymax:continue
        u=b-a;v2=c-a;den=u[0]*v2[1]-u[1]*v2[0]
        if abs(den)<1e-12:continue
        xx,yy=np.meshgrid(np.arange(xmin,xmax+1),np.arange(ymin,ymax+1))
        dx=xx-a[0];dy=yy-a[1]
        s=(dx*v2[1]-dy*v2[0])/den;t=(u[0]*dy-u[1]*dx)/den
        mask[ymin:ymax+1,xmin:xmax+1] |= (s>=-1e-9)&(t>=-1e-9)&(s+t<=1+1e-9)
    return mask


def ingest(views,*,depth_cells=None,cell_m=.01,mask_mode="alpha",threshold=128,min_iou=.9):
    if (not isinstance(views,dict) or "front" not in views or set(views)-{"front","side","top"}
            or type(threshold) is not int or not 0<=threshold<=255
            or type(cell_m) not in (int,float) or not math.isfinite(cell_m) or cell_m<=0
            or type(min_iou) not in (int,float) or not 0<=min_iou<=1):
        raise ValueError("invalid image seed configuration")
    loaded={k:_view(v,mask_mode,threshold) for k,v in views.items()}
    front=loaded["front"][1]
    side=loaded["side"][1] if "side" in loaded else None
    top=loaded["top"][1] if "top" in loaded else None
    vol=_volume(front,side,top,depth_cells)
    nz,ny,nx=vol.shape
    mesh=surface(vol,cell_m)
    rgb=loaded["front"][0][...,:3][front]
    albedo=np.median(_linear(rgb),axis=0).tolist()
    source_ids={k:v[2] for k,v in sorted(loaded.items())}
    bundle_hash=_hash(canonical({"views":source_ids,"mask_mode":mask_mode,"threshold":threshold,
                                "cell_m":cell_m,"depth_cells":depth_cells}))
    prefix="seed."+bundle_hash[:16]
    mesh["provenance"]={"protocol":"forge.image-seed-provenance/1","bundle_hash":bundle_hash}
    def node(id,kind,params,inputs=()):
        return {"id":id,"kind":kind,"params":params,"inputs":list(inputs)}
    nodes=[node(prefix+".mesh","mesh",mesh),node(prefix+".material","material",{"albedo":albedo}),
           node(prefix+".instance","instance",{"translation":[0,0,0]},[prefix+".mesh",prefix+".material"])]
    doc={"version":1,"nodes":nodes,"outputs":[prefix+".instance"]}
    graph=compile_graph(doc)
    ious={}
    for name,(_,mask,_) in loaded.items():
        predicted=project(mesh,name,nx,ny,nz,cell_m)
        union=np.count_nonzero(predicted|mask)
        ious[name]=float(np.count_nonzero(predicted&mask)/union) if union else 0.
    implementation={name:_hash(Path(__file__).with_name(name).read_text(encoding="utf-8").encode())
                    for name in ("image_seed.py","mesh_solid.py")}
    report={"protocol":"forge.image-seed/1","bundle_hash":bundle_hash,"source_hash":graph.source_hash,
        "implementation_sha256":implementation,
        "views":source_ids,"calibration":"registered orthographic axes; one pixel per cubic cell",
        "mask_mode":mask_mode,"threshold":threshold,"cell_m":cell_m,"depth_cells":depth_cells,
        "volume_shape_zyx":[nz,ny,nx],"occupied_cells":int(vol.sum()),
        "vertices":len(mesh["vertices"]),"triangles":len(mesh["triangles"]),
        "observed":sorted(loaded),"inferred":["all unobserved geometry","material albedo",
            "surface between samples"]+([] if side is not None or top is not None else ["depth extrusion"]),
        "silhouette_iou":ious,"min_iou":min_iou,"silhouette_pass":all(v>=min_iou for v in ious.values()),
        "physical_proof":False,"realism_pass":False,
        "note":"Visual hull seed only; hidden concavities, identity, texture, rig and motion are unverified."}
    return graph,report


def write_bundle(views,destination,**config):
    graph,report=ingest(views,**config)
    target=Path(destination).absolute()
    if target.exists():raise FileExistsError(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    from .scenegraph_edits import graph_document
    with tempfile.TemporaryDirectory(prefix=".forge-seed-",dir=target.parent) as td:
        root=Path(td)/"bundle";(root/"sources").mkdir(parents=True)
        for name,spec in views.items():
            for field,path in spec.items():
                if path is None:continue
                raw=Path(path).read_bytes();sha=_hash(raw)
                (root/"sources"/(sha+".png")).write_bytes(raw)
        (root/"scene.json").write_bytes(canonical(graph_document(graph)))
        (root/"evidence.json").write_bytes(canonical(report))
        verify_bundle(root)  # Detect source changes while copying before publication.
        if target.exists():raise FileExistsError(target)
        root.rename(target)
    return report


def verify_bundle(directory):
    root=Path(directory).resolve(strict=True)
    def local(name,limit):
        path=root/name
        if path.is_symlink() or not path.resolve(strict=True).is_relative_to(root) or path.stat().st_size>limit:
            raise ValueError("invalid seed bundle path")
        return path
    report=json.loads(local("evidence.json",2*1024*1024).read_bytes())
    if report.get("protocol")!="forge.image-seed/1":raise ValueError("invalid seed evidence")
    views={}
    for name,entry in report["views"].items():
        if name not in ("front","side","top"):raise ValueError("invalid seed view")
        views[name]={}
        for field in ("image","mask"):
            info=entry[field]
            if info is None:continue
            sha=info["sha256"]
            if not isinstance(sha,str) or len(sha)!=64 or any(c not in "0123456789abcdef" for c in sha):
                raise ValueError("invalid source hash")
            path=root/"sources"/(sha+".png")
            if (path.is_symlink() or not path.resolve().is_relative_to(root)
                    or path.stat().st_size>MAX_SOURCE_BYTES or _hash(path.read_bytes())!=sha):
                raise ValueError("seed source hash mismatch")
            views[name][field]=path
    graph,expected=ingest(views,depth_cells=report["depth_cells"],cell_m=report["cell_m"],
                         mask_mode=report["mask_mode"],threshold=report["threshold"],
                         min_iou=report["min_iou"])
    stored=compile_graph(local("scene.json",64*1024*1024).read_text(encoding="utf-8"))
    if expected!=report or stored.source_hash!=graph.source_hash:
        raise ValueError("seed replay differs from evidence or scene")
    return {"verified":True,"source_hash":graph.source_hash,"silhouette_pass":report["silhouette_pass"],
            "physical_proof":False,"realism_pass":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--front",type=Path,required=True);p.add_argument("--front-mask",type=Path)
    p.add_argument("--side",type=Path);p.add_argument("--side-mask",type=Path)
    p.add_argument("--top",type=Path);p.add_argument("--top-mask",type=Path)
    p.add_argument("--depth-cells",type=int);p.add_argument("--cell-m",type=float,default=.01)
    p.add_argument("--mask-mode",choices=("alpha","luma"),default="alpha")
    p.add_argument("--threshold",type=int,default=128);p.add_argument("--min-iou",type=float,default=.9)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    views={k:{"image":getattr(a,k),"mask":getattr(a,k+"_mask")}
           for k in ("front","side","top") if getattr(a,k) is not None}
    report=write_bundle(views,a.out,depth_cells=a.depth_cells,cell_m=a.cell_m,
                        mask_mode=a.mask_mode,threshold=a.threshold,min_iou=a.min_iou)
    print(json.dumps(report,indent=2,allow_nan=False))
    raise SystemExit(0 if report["silhouette_pass"] else 2)


if __name__=="__main__":main()
