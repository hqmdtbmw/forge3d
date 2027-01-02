"""Calibrated multi-view RGB-D fusion into an editable FORGE surface.

Optical camera coordinates are +x right, +y down, +z forward. The manifest
supplies proper camera-to-FORGE-world transforms. A bounded projective TSDF
is sampled on a lattice; unknown cells never become invented surfaces.
"""
from __future__ import annotations
import hashlib
import io
import math

import numpy as np
from . import rgbd_assets,mesh_streams
from .image_seed import CORNERS,TETS,TET_EDGES
from .scenegraph import compile_graph
from .mesh_solid import validate as validate_mesh,MAX_VERTICES,MAX_TRIANGLES


def _decode(ref,blobs,depth,scale=5000.):
    try:from PIL import Image
    except ImportError as exc:raise RuntimeError("RGB-D fusion requires Pillow") from exc
    path=blobs.verify(ref["object"],ref["bytes"])
    with Image.open(path) as im:
        if im.format!="PNG" or im.width*im.height>1_000_000 or min(im.size)<2:
            raise ValueError("invalid RGB-D PNG dimensions")
        if depth:
            a=np.asarray(im)
            if a.ndim!=2 or a.dtype.kind not in "ui" or np.any(a<0) or np.any(a>65535) or im.mode not in ("I","I;16","I;16L","I;16B"):
                raise ValueError("depth must be a 16-bit grayscale PNG")
            return a.astype(np.float64)/scale
        if im.mode not in ("RGB","RGBA"):raise ValueError("color must be an RGB PNG")
        return np.asarray(im.convert("RGB"),dtype=np.float64)/255.


def _frames(manifest,blobs):
    rows=[]
    for f in manifest["frames"]:
        depth=_decode(f["depth"],blobs,True,manifest.get("config",{}).get("depth_units_per_m",5000.));rgb=_decode(f["rgb"],blobs,False)
        if depth.shape!=rgb.shape[:2]:raise ValueError("RGB and depth dimensions differ")
        pose=rgbd_assets.rigid(f["camera_to_world"])
        rows.append((depth,rgb,np.asarray(f["intrinsics"],float),np.linalg.inv(pose)))
    return rows


def _project(points,row):
    depth,rgb,k,world_to_camera=row
    cam=points@world_to_camera[:3,:3].T+world_to_camera[:3,3]
    z=cam[:,2];safe=np.where(z>1e-9,z,1.)
    h,w=depth.shape
    with np.errstate(over="ignore",invalid="ignore"):
        uf=np.rint(k[0]*cam[:,0]/safe+k[2]);vf=np.rint(k[1]*cam[:,1]/safe+k[3])
    valid=(z>1e-9)&np.isfinite(uf)&np.isfinite(vf)&(uf>=0)&(uf<w)&(vf>=0)&(vf<h)
    # Invalid projections are clipped before integer conversion.
    u=np.where(valid,uf,0).astype(np.int64);v=np.where(valid,vf,0).astype(np.int64)
    return z,u,v,valid


def _linear(rgb):
    return np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)


def _volume(rows,c):
    lo,hi=np.asarray(c["bounds"],float);step=c["voxel_m"];trunc=c["truncation_m"]
    nx,ny,nz=(np.floor((hi-lo)/step).astype(int)+1).tolist()
    count=nx*ny*nz;total=np.zeros(count,dtype=np.float64);weight=np.zeros(count,dtype=np.uint8)
    dmin,dmax=c["depth_range_m"]
    for row in rows:
        depth=row[0]
        for start in range(0,count,65536):
            ix=np.arange(start,min(start+65536,count),dtype=np.int64)
            xyz=np.column_stack((ix%nx,(ix//nx)%ny,ix//(nx*ny)))*step+lo
            z,u,v,valid=_project(xyz,row);d=depth[v,u];sdf=d-z
            valid&=(d>=dmin)&(d<=dmax)&(np.abs(sdf)<=trunc)
            selected=ix[valid]
            total[selected]+=np.clip(sdf[valid]/trunc,-1,1)
            weight[selected]+=1
    field=np.zeros(count,dtype=np.float64)
    np.divide(total,weight,out=field,where=weight>0)
    shape=(nz,ny,nx)
    return field.reshape(shape),weight.reshape(shape),lo



def _split_fans(mesh):
    """Separate disconnected face fans at shared vertices; preserve positions."""
    faces=mesh["triangles"];original=[list(f) for f in faces]
    incident=[[] for _ in mesh["vertices"]];edges={}
    for fi,f in enumerate(original):
        for v in f:incident[v].append(fi)
        for a,b in zip(f,f[1:]+f[:1]):edges.setdefault(tuple(sorted((a,b))),[]).append(fi)
    if any(len(x)>2 for x in edges.values()):raise ValueError("RGB-D non-manifold edge")
    split=0
    for v,around in enumerate(incident):
        unseen=set(around);components=[]
        while unseen:
            first=min(unseen);unseen.remove(first);todo=[first];comp=[]
            while todo:
                fi=todo.pop();comp.append(fi)
                for other in original[fi]:
                    if other==v:continue
                    for nxt in edges[tuple(sorted((v,other)))]:
                        if nxt in unseen:unseen.remove(nxt);todo.append(nxt)
            components.append(sorted(comp))
        for comp in components[1:]:
            idx=len(mesh["vertices"]);mesh["vertices"].append(list(mesh["vertices"][v]))
            tag=hashlib.sha256(str(comp[0]).encode()).hexdigest()[:12]
            mesh["vertex_ids"].append(mesh["vertex_ids"][v]+".fan."+tag)
            for fi in comp:faces[fi]=[idx if x==v else x for x in faces[fi]]
            split+=1
    if len(mesh["vertices"])>MAX_VERTICES:raise ValueError("RGB-D split vertex budget exceeded")
    return split

def _surface(field,weight,lo,step,min_weight):
    nz,ny,nx=field.shape
    corners=[field[z:z+nz-1,y:y+ny-1,x:x+nx-1] for x,y,z in CORNERS]
    valid=np.ones(corners[0].shape,dtype=bool)
    for (x,y,z),a in zip(CORNERS,corners):
        valid&=weight[z:z+nz-1,y:y+ny-1,x:x+nx-1]>=min_weight
    # A cell is active only if all corners are observed and signs differ.
    any_pos=np.logical_or.reduce([a>=0 for a in corners])
    any_neg=np.logical_or.reduce([a<0 for a in corners])
    cells=np.argwhere(valid&any_pos&any_neg)
    vertices=[];vids=[];faces=[];fids=[];cache={};snap_count=0;max_snap=0.
    def linear(p):return (p[2]*ny+p[1])*nx+p[0]
    for zz,yy,xx in cells:
        x,y,z=int(xx),int(yy),int(zz)
        pts=[(x+dx,y+dy,z+dz) for dx,dy,dz in CORNERS]
        vals=[float(field[pz,py,px]) for px,py,pz in pts]
        vals=[1e-12 if v==0 else v for v in vals]
        def edge(i,j):
            nonlocal snap_count,max_snap
            a,b=pts[i],pts[j];key=tuple(sorted((linear(a),linear(b))))
            if key not in cache:
                exact=vals[i]/(vals[i]-vals[j])
                # Avoid vanishing triangles at lattice corners. This bounded
                # displacement is recorded, not hidden as an export success.
                t=min(.999,max(.001,exact))
                if t!=exact:
                    snap_count+=1;max_snap=max(max_snap,abs(t-exact)*math.dist(a,b)*step)
                p=(np.asarray(a,float)*(1-t)+np.asarray(b,float)*t)*step+lo
                cache[key]=len(vertices);vertices.append(p.tolist());vids.append(f"v.{key[0]}.{key[1]}")
                if len(vertices)>MAX_VERTICES:raise ValueError("RGB-D vertex budget exceeded")
            return cache[key]
        for tet in TETS:
            pos=[i for i in tet if vals[i]>0];neg=[i for i in tet if vals[i]<0]
            if not pos or not neg:continue
            ids=[edge(tet[i],tet[j]) for i,j in TET_EDGES if (vals[tet[i]]>0)!=(vals[tet[j]]>0)]
            outward=np.mean([pts[i] for i in pos],axis=0)-np.mean([pts[i] for i in neg],axis=0)
            normal=outward/np.linalg.norm(outward)
            coords=np.asarray([vertices[i] for i in ids]);center=coords.mean(axis=0)
            u=coords[0]-center;u/=np.linalg.norm(u)
            v=np.cross(normal,u);v/=np.linalg.norm(v)
            ids.sort(key=lambda i:math.atan2(np.dot(np.asarray(vertices[i])-center,v),
                                              np.dot(np.asarray(vertices[i])-center,u)))
            for k in range(1,len(ids)-1):
                tri=[ids[0],ids[k],ids[k+1]]
                a,b,c=(np.asarray(vertices[i]) for i in tri)
                if np.dot(np.cross(b-a,c-a),outward)<0:tri[1],tri[2]=tri[2],tri[1]
                faces.append(tri)
                fid="|".join(sorted(vids[i] for i in tri)).encode()
                fids.append("f."+hashlib.sha256(fid).hexdigest()[:32])
                if len(faces)>MAX_TRIANGLES:raise ValueError("RGB-D triangle budget exceeded")
    if not faces:raise ValueError("no observed zero-crossing surface")
    exact=np.asarray(vertices,dtype=np.float64)
    portable=exact.astype("<f4").astype(np.float64)
    rounding=float(np.linalg.norm(portable-exact,axis=1).max())
    if rounding>5e-6 or max_snap>step*math.sqrt(3)*.001+1e-12:
        raise ValueError("RGB-D portable position precision gate exceeded")
    mesh={"vertices":portable.tolist(),"triangles":faces,"vertex_ids":vids,"face_ids":fids}
    split=_split_fans(mesh)
    validate_mesh(mesh,closed=False)
    return mesh,len(cells),split,{"snapped_edges":snap_count,"max_snap_m":max_snap,
                                   "float32_rounding_max_m":rounding}


def _attributes(mesh,rows,c):
    v=np.asarray(mesh["vertices"],float);f=np.asarray(mesh["triangles"],int)
    a,b,d=(v[f[:,i]] for i in range(3));fn=np.cross(b-a,d-a)
    n=np.zeros_like(v)
    for i in range(3):np.add.at(n,f[:,i],fn)
    length=np.linalg.norm(n,axis=1)
    if np.any(length<=1e-14):raise ValueError("degenerate RGB-D normal")
    n/=length[:,None]
    colors=np.zeros_like(v);weights=np.zeros(len(v))
    for row in rows:
        depth,rgb,_,_=row;z,u,y,valid=_project(v,row)
        measured=depth[y,u]
        valid&=(measured>=c["depth_range_m"][0])&(measured<=c["depth_range_m"][1])
        valid&=np.abs(measured-z)<=c["color_tolerance_m"]
        colors[valid]+=_linear(rgb[y[valid],u[valid]])
        weights[valid]+=1
    known=weights>0
    colors[known]/=weights[known,None];colors[~known]=.18
    return n,colors,{"observed_vertices":int(known.sum()),"inferred_neutral_vertices":int((~known).sum())}


def reconstruct(provenance,blobs):
    m=rgbd_assets.read_manifest(provenance,blobs);c=m["config"];rows=_frames(m,blobs)
    field,weight,lo=_volume(rows,c)
    mesh,cells,split,precision=_surface(field,weight,lo,c["voxel_m"],c["min_weight"])
    normals,colors,color_evidence=_attributes(mesh,rows,c)
    mesh["streams"]={"NORMAL":mesh_streams.store("NORMAL",normals.astype("<f4"),False,blobs),
                     "COLOR_0":mesh_streams.store("COLOR_0",colors.astype("<f4"),False,blobs)}
    mesh["provenance"]=provenance
    prefix="rgbd."+provenance["bundle_hash"][:16]
    def n(id,kind,params,inputs=()):
        return {"id":id,"kind":kind,"params":params,"inputs":list(inputs)}
    nodes=[n(prefix+".surface","surface",mesh),
           n(prefix+".material","pbr_material",{"base_color":[1,1,1,1],"metallic":0,"roughness":.8,
              "normal_scale":1,"occlusion_strength":1,"emissive":[0,0,0],"alpha_mode":"OPAQUE",
              "alpha_cutoff":.5,"double_sided":True,"slots":[]}),
           n(prefix+".instance","instance",{"translation":[0,0,0]},[prefix+".surface",prefix+".material"])]
    graph=compile_graph({"version":1,"nodes":nodes,"outputs":[prefix+".instance"]})
    from pathlib import Path
    from PIL import __version__ as pillow_version
    package=Path(__file__).parent
    implementation={name:hashlib.sha256((package/name).read_bytes()).hexdigest()
                    for name in ("rgbd_fusion.py","rgbd_assets.py","mesh_solid.py","image_seed.py")}
    report={"protocol":"forge.rgbd-fusion/1","bundle_hash":provenance["bundle_hash"],
            "source_hash":graph.source_hash,"implementation_sha256":implementation,
            "numpy_version":np.__version__,"pillow_version":pillow_version,"frames":len(rows),"active_cells":cells,"split_fan_vertices":split,"position_precision":precision,
            "observed_voxels":int(np.count_nonzero(weight>=c["min_weight"])),
            "vertices":len(mesh["vertices"]),"triangles":len(mesh["triangles"]),"color":color_evidence,
            "inferred":["unobserved geometry omitted","surface normals","roughness 0.8","unobserved colors neutral"],
            "physical_timed_instant":"FAIL","realism":"FAIL",
            "scope":"Calibrated depth fusion; not single-image completion, object segmentation or physical proof."}
    return graph,report


def heldout_depth(vertices,frame,blobs,depth_range,depth_units_per_m=5000.):
    """Compare a projected nearest-vertex z-buffer to an unseen depth frame."""
    row=_frames({"frames":[frame],"config":{"depth_units_per_m":depth_units_per_m}},blobs)[0]
    points=np.asarray(vertices,float);z,u,v,valid=_project(points,row)
    depth=row[0];h,w=depth.shape
    valid&=(z>=depth_range[0])&(z<=depth_range[1])
    flat=v[valid]*w+u[valid];buf=np.full(h*w,np.inf)
    np.minimum.at(buf,flat,z[valid]);buf=buf.reshape(h,w)
    mask=np.isfinite(buf)&(depth>=depth_range[0])&(depth<=depth_range[1])
    if not mask.any():raise ValueError("no held-out depth correspondences")
    error=np.abs(buf[mask]-depth[mask])
    return {"pixels":int(mask.sum()),"median_m":float(np.median(error)),
            "p95_m":float(np.percentile(error,95)),"max_m":float(error.max()),
            "scope":"nearest projected vertices, not triangle rasterization"}
