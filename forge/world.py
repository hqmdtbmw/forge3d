"""Compile a real-elevation, hydrography and land-cover world into editable data.

No rendered photo is used as a backdrop.  Terrain, water and plant instances
are separate outputs.  This is a CPU reference world compiler, not a claimed
subsecond native renderer.
"""
from __future__ import annotations
import argparse, hashlib, json, math, time
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFilter
from .world_assets import ROOT,MANIFEST,check,file_hash

EXTENT=ROOT/"worlds/realvalley/extent.json"

def sha(b):return hashlib.sha256(b).hexdigest()
def ring_area(r):
    a=np.asarray(r,dtype=float)[:,:2];b=np.roll(a,-1,axis=0)
    return float(np.sum(a[:,0]*b[:,1]-b[:,0]*a[:,1])/2)

def water_geometry(features,extent):
    from shapely.geometry import Polygon,box
    from shapely import make_valid
    xmin,ymin,xmax,ymax=(extent[k] for k in ("xmin","ymin","xmax","ymax"))
    polys=[]
    for f in features:
        if f["attributes"].get("FTYPE")!=460:continue
        rings=f["geometry"]["rings"]
        outer=[r for r in rings if ring_area(r)<0];holes=[r for r in rings if ring_area(r)>0]
        for r in outer:
            # The selected source has one large outer river polygon and holes.
            p=make_valid(Polygon([v[:2] for v in r],[[v[:2] for v in h] for h in holes]))
            p=p.intersection(box(xmin,ymin,xmax,ymax))
            for q in getattr(p,"geoms",[p]):
                if q.geom_type=="Polygon" and q.area>1:polys.append(q)
    if not polys:raise ValueError("no water polygons in source extent")
    return polys

def water_mesh(polys,extent,levels):
    from shapely import constrained_delaunay_triangles
    from shapely.geometry import box
    xmin,ymin,xmax,ymax=(extent[k] for k in ("xmin","ymin","xmax","ymax"))
    verts=[];faces=[];lookup={}
    def vid(x,y):
        k=(round(x-xmin,4),round(y-ymin,4))
        if k not in lookup:
            lookup[k]=len(verts)
            z=float(np.interp((x-xmin)/(xmax-xmin),np.linspace(0,1,len(levels)),levels))
            verts.append([x-(xmin+xmax)/2,y-(ymin+ymax)/2,z])
        return lookup[k]
    for p in polys:
        bx0,by0,bx1,by1=p.bounds
        for x in np.arange(bx0,bx1,40):
            part=p.intersection(box(x,ymin-1,min(x+40,bx1),ymax+1))
            for sub in getattr(part,"geoms",[part]):
                if sub.geom_type!="Polygon" or sub.area<.01:continue
                for tri in constrained_delaunay_triangles(sub).geoms:
                    co=list(tri.exterior.coords)[:3]
                    if ring_area(co)<0:co.reverse()
                    faces.append([vid(*v[:2]) for v in co])
    return np.asarray(verts,np.float32),np.asarray(faces,np.int32)

def compile_world(assets,out,seed=20270101,verify=True):
    t=time.perf_counter();assets=Path(assets);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    if verify:check(assets)
    e=json.loads(EXTENT.read_text())["extent"];xmin,ymin,xmax,ymax=(e[k] for k in ("xmin","ymin","xmax","ymax"))
    h=np.asarray(Image.open(assets/"usgs/yosemite_dem.tif"),dtype=np.float32).copy()
    ortho=np.asarray(Image.open(assets/"usgs/ortho.jpg").convert("RGB"),dtype=np.float32)
    if h.shape!=(1024,1024) or ortho.shape!=(1024,1024,3) or not np.isfinite(h).all():
        raise ValueError("invalid source raster")
    n=1024;dx=(xmax-xmin)/(n-1);dy=(ymax-ymin)/(n-1)
    polys=water_geometry(json.loads((assets/"usgs/nhd9-all.json").read_text())["features"],e)
    mask=Image.new("L",(n,n));d=ImageDraw.Draw(mask)
    def xy(coords):return [((x-xmin)/dx,(ymax-y)/dy) for x,y,*_ in coords]
    for p in polys:
        d.polygon(xy(p.exterior.coords),fill=255)
        for ring in p.interiors:d.polygon(xy(ring.coords),fill=0)
    wet=np.asarray(mask)>0
    if wet.sum()<10:raise ValueError("empty water mask")
    # Flatten the river across its width; its elevation varies smoothly upstream.
    col=np.array([np.median(h[:,i][wet[:,i]]) if wet[:,i].any() else np.nan for i in range(n)])
    good=np.flatnonzero(np.isfinite(col))
    if len(good)<2:raise ValueError("insufficient water elevations")
    levels=np.interp(np.arange(n),good,col[good])
    ker=np.exp(-np.arange(-18,19,dtype=float)**2/(2*6**2));ker/=ker.sum()
    levels=np.convolve(np.pad(levels,18,mode="edge"),ker,mode="valid")
    levels=np.maximum.accumulate(levels) # upstream is east in this valley
    wv,wf=water_mesh(polys,e,levels-1200)
    original=h.copy()
    h[wet]=np.minimum(h[wet],np.broadcast_to(levels,h.shape)[wet]-.65)
    gy,gx=np.gradient(h,dy,dx);slope=np.sqrt(gx*gx+gy*gy)
    # NAIP's fourth band is near infrared, not alpha. Keep bands separate.
    naip=np.asarray(Image.open(assets/"usgs/naip4.tif"),dtype=np.float32)
    if naip.shape!=(n,n,4):raise ValueError("invalid four-band NAIP raster")
    bands=np.stack([np.asarray(Image.fromarray(naip[:,:,i].astype("uint8")).filter(
        ImageFilter.GaussianBlur(1.2)),dtype=np.float32) for i in range(4)])
    r,g,b,nir=bands;lum=(r+g+b)/3;ndvi=(nir-r)/(nir+r+1)
    forest=np.clip((ndvi-.14)/.23,0,1)*np.clip((128-lum)/60,0,1)
    forest*=np.clip((1.05-slope)/.55,0,1)*np.clip((2450-h)/350,0,1)
    forest[wet]=0
    rng=np.random.default_rng(seed)
    cx,cy=413,522
    camx=(cx/(n-1)-.5)*(xmax-xmin);camy=(.5-cy/(n-1))*(ymax-ymin)
    def sample(a,x,y):
        col=np.clip((x/(xmax-xmin)+.5)*(n-1),0,n-1)
        row=np.clip((.5-y/(ymax-ymin))*(n-1),0,n-1)
        i,j=col.astype(int),row.astype(int);i1=np.minimum(i+1,n-1);j1=np.minimum(j+1,n-1)
        fx=col-i;fy=row-j
        return (1-fy)*((1-fx)*a[j,i]+fx*a[j,i1])+fy*((1-fx)*a[j1,i]+fx*a[j1,i1])
    def points(radius,count,kind):
        theta=rng.uniform(0,math.tau,count);rr=radius*np.sqrt(rng.random(count))
        x=camx+rr*np.cos(theta);y=camy+rr*np.sin(theta)
        col=np.clip(np.rint((x/(xmax-xmin)+.5)*(n-1)).astype(int),0,n-1)
        row=np.clip(np.rint((.5-y/(ymax-ymin))*(n-1)).astype(int),0,n-1)
        good=(x>-(xmax-xmin)/2+2)&(x<(xmax-xmin)/2-2)&(y>-(ymax-ymin)/2+2)&(y<(ymax-ymin)/2-2)
        if kind=="tree":
            prob=forest[row,col]*.8
            good&=(rr>12)&(~wet[row,col])&(rng.random(count)<prob)&(slope[row,col]<.9)
            scale=rng.uniform(.66,1.45,count);variant=rng.integers(0,3,count)
        elif kind=="grass":
            good&=(rr>1)&(~wet[row,col])&(slope[row,col]<.7)&(rng.random(count)<(1-forest[row,col])*.65)
            scale=rng.uniform(.65,1.5,count);variant=np.zeros(count,dtype=int)
        else:
            good&=(~wet[row,col])&(slope[row,col]<1.6)&(rng.random(count)<.42)
            scale=rng.uniform(.25,1.35,count);variant=np.zeros(count,dtype=int)
        z=sample(h,x,y)-1200
        rot=rng.uniform(0,math.tau,count)
        return np.stack([x,y,z,rot,scale,variant,rr],axis=1)[good].astype(np.float32)
    near=points(420,12500,"tree");far=points(1700,45000,"tree")
    trees=np.concatenate([near,far])
    # Keep a reproducible minimum spacing so trunks do not intersect.
    used=set();keep=[]
    for i,p in enumerate(trees):
        cell=(int(math.floor(p[0]/4)),int(math.floor(p[1]/4)))
        if cell not in used:used.add(cell);keep.append(i)
    trees=trees[keep]
    grass=points(100,180000,"grass");rocks=points(380,6500,"rock")
    ferns=points(75,35000,"grass")
    ferns[:,4]*=.7
    young=points(330,18000,"tree")
    young[:,4]*=rng.uniform(.12,.38,len(young))
    broad=points(650,5500,"tree")
    # Broadleaf clusters are restricted to the mapped riparian corridor.
    bank=np.asarray(mask.filter(ImageFilter.MaxFilter(17)))>0
    bc=np.clip(((broad[:,0]/(xmax-xmin)+.5)*(n-1)).astype(int),0,n-1)
    br=np.clip(((.5-broad[:,1]/(ymax-ymin))*(n-1)).astype(int),0,n-1)
    broad=broad[bank[br,bc]];broad[:,4]*=rng.uniform(1.5,2.6,len(broad))
    np.savez_compressed(out/"world.npz",height=h-1200,original_height=original-1200,
        forest=forest.astype(np.float32),water=wet.astype(np.uint8),water_vertices=wv,water_faces=wf,
        trees=trees,grass=grass,rocks=rocks,ferns=ferns,young=young,broadleaf=broad)
    # Mask is used for material placement, never a photographic backdrop.
    Image.fromarray(np.uint8(np.clip(forest,0,1)*255)).save(out/"forest-mask.png")
    Image.fromarray(np.uint8(wet)*255).save(out/"water-mask.png")
    ref_height=float(sample(h,np.array([camx]),np.array([camy]))[0])
    desc={"protocol":"forge.world-recipe/1","name":"Real Valley","seed":seed,"extent":e,
        "height_origin_m":1200,"width_m":xmax-xmin,"height_m":ymax-ymin,
        "camera":{"position":[camx,camy,ref_height-1200+1.8],
                  "look_at":[camx-40,camy+1000,ref_height-1200+1.8+175],"lens_mm":22},
        "counts":{"terrain_vertices":int(h.size),"water_vertices":len(wv),"water_triangles":len(wf),
                  "trees":len(trees),"grass":len(grass),"rocks":len(rocks),"ferns":len(ferns),"young_trees":len(young),"broadleaf":len(broad)},
        "source_manifest_sha256":file_hash(MANIFEST)[0],
        "world_npz_sha256":file_hash(out/"world.npz")[0],
        "notes":["real DEM and archived NHD water; vegetation species and placement inferred",
                 "river level approximated; no validated fluid simulation",
                 "orthophoto is a land-cover mask, not rendered as a backdrop"],
        "compile_seconds":time.perf_counter()-t}
    (out/"scene.json").write_text(json.dumps(desc,indent=2)+"\n")
    return desc

def main():
    p=argparse.ArgumentParser();p.add_argument("--assets",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--seed",type=int,default=20270101);a=p.parse_args()
    print(json.dumps(compile_world(a.assets,a.out,a.seed),indent=2))
if __name__=="__main__":main()
