"""Find bank-side camera candidates from measured terrain and hydrography.

This is a geometric *proposal*, not a realism or image-match verdict. The
coarse ray/heightfield test cannot see individual tree silhouettes, true
cliffs, or shading. Candidates must be rendered and independently reviewed.
"""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
import numpy as np
from .world_backend import WorldView


class TerrainEvidence:
    def __init__(self, view):
        self.h = np.asarray(view.array("world/terrain","height"))
        self.cover = np.asarray(view.array("world/cover","forest"))
        self.wet = np.asarray(view.array("world/water","water")).astype(bool)
        t = view.attributes("world/terrain")
        self.width, self.height = t["width_m"], t["height_m"]
        self.nr, self.nc = self.h.shape
        gy,gx = np.gradient(self.h, self.height/(self.nr-1), self.width/(self.nc-1))
        self.slope = np.hypot(gx,gy)
        water = np.asarray(view.array("world/water","water_vertices"))
        ix = np.argsort(water[:,0], kind="stable")
        self.wx, self.wz = water[ix,0], water[ix,2]
        if not len(self.wx): raise ValueError("no water surface")

    def indices(self, x, y):
        col = np.rint((x/self.width+.5)*(self.nc-1)).astype(int)
        row = np.rint((.5-y/self.height)*(self.nr-1)).astype(int)
        valid = (col>=0)&(col<self.nc)&(row>=0)&(row<self.nr)
        return np.clip(row,0,self.nr-1), np.clip(col,0,self.nc-1), valid

    def candidates(self, count=40, seed=19):
        rng=np.random.default_rng(seed)
        rr,cc=np.nonzero(self.wet)
        if not len(rr): raise ValueError("no mapped water")
        out=[]
        for i in rng.permutation(len(rr))[:count*80]:
            x=(cc[i]/(self.nc-1)-.5)*self.width
            y=(.5-rr[i]/(self.nr-1))*self.height
            angle=rng.uniform(0,math.tau); d=rng.uniform(8,45)
            x+=math.sin(angle)*d; y+=math.cos(angle)*d
            r,c,v=self.indices(np.array([x]),np.array([y]))
            if not v[0] or self.wet[r[0],c[0]] or self.slope[r[0],c[0]]>.32:continue
            if self.cover[r[0],c[0]]>.65:continue
            z=float(self.h[r[0],c[0]])+1.8
            if abs(z-1.8-float(np.interp(x,self.wx,self.wz)))>5:continue
            out.append((float(x),float(y),z))
            if len(out)>=count:break
        return out

    def project(self, pos, yaw, pitch, w=48, h=27, lens=22):
        # A coarse visibility query, not a renderer. Unknown terrain outside the
        # tile is reported rather than silently counted as verified sky.
        yaw,pitch=math.radians(yaw),math.radians(pitch)
        f=np.array([math.sin(yaw)*math.cos(pitch),math.cos(yaw)*math.cos(pitch),math.sin(pitch)])
        right=np.array([math.cos(yaw),-math.sin(yaw),0.])
        up=np.cross(right,f)
        u=((np.arange(w)+.5)/w*2-1)*(18/lens)
        v=(1-(np.arange(h)+.5)/h*2)*(18/lens)*(h/w)
        U,V=np.meshgrid(u,v)
        ray=f+U[...,None]*right+V[...,None]*up
        cls=np.full((h,w),-1,np.int8)
        # 0 unknown outside tile, 1 water, 2 forest, 3 exposed rock, 4 open land.
        for d in np.geomspace(1.5,12000,110):
            todo=cls<0
            if not todo.any():break
            x=pos[0]+d*ray[...,0];y=pos[1]+d*ray[...,1];z=pos[2]+d*ray[...,2]
            r,c,valid=self.indices(x,y)
            cls[todo&~valid]=0
            wet=self.wet[r,c]
            ground=self.h[r,c]
            water_z=np.interp(x,self.wx,self.wz)
            water_hit=todo&valid&wet&(z<=water_z)&(water_z>=ground)
            cls[water_hit]=1
            land_hit=todo&valid&~water_hit&(z<=ground)
            kinds=np.where(self.cover[r,c]>.28,2,np.where(self.slope[r,c]>.65,3,4))
            cls[land_hit]=kinds[land_hit]
        cls[cls<0]=0
        return cls

    @staticmethod
    def score(c):
        frac=lambda mask:float(np.mean(mask))
        m={"water":frac(c==1),"forest":frac(c==2),"rock":frac(c==3),
           "open":frac(c==4),"outside_or_sky":frac(c==0),
           "water_lower_half":frac(c[c.shape[0]//2:]==1),
           "water_upper_half":frac(c[:c.shape[0]//2]==1)}
        # Priors for a river-bank view inspired by the NPS reference; no
        # claim of calibrated photographic similarity.
        target={"water":.15,"forest":.30,"rock":.25,"open":.07,"outside_or_sky":.23}
        cost=sum(abs(m[k]-v) for k,v in target.items())
        cost+=2*m["water_upper_half"]
        cost+=max(0,.15-m["water_lower_half"])*2
        return -cost,m

def propose(graph, count=40, top=8, seed=19):
    view=WorldView(graph); evidence=TerrainEvidence(view)
    positions=evidence.candidates(count,seed)
    candidates=[]
    for pos in positions:
        for yaw in range(0,360,30):
            for pitch in (-4,0,4):
                c=evidence.project(pos,yaw,pitch)
                score,metrics=evidence.score(c)
                candidates.append((score,pos,yaw,pitch,metrics))
    candidates.sort(key=lambda x:x[0],reverse=True)
    shortlist=[]
    for candidate in candidates:
        _,pos,_,_,_=candidate
        if any(np.linalg.norm(np.asarray(pos[:2])-np.asarray(x[1][:2]))<50 for x in shortlist):
            continue
        shortlist.append(candidate)
        if len(shortlist)>=max(top*2,top):break
    result=[]
    for score,pos,yaw,pitch,metrics in shortlist:
        c=evidence.project(pos,yaw,pitch,120,68)
        score,metrics=evidence.score(c)
        a,b=math.radians(yaw),math.radians(pitch)
        look=[pos[0]+1000*math.sin(a)*math.cos(b),
              pos[1]+1000*math.cos(a)*math.cos(b),pos[2]+1000*math.sin(b)]
        result.append({"score":score,"coarse_visibility":metrics,
                       "camera":{"position":list(pos),"look_at":look,"lens_mm":22}})
    selected=[]
    for candidate in sorted(result,key=lambda x:x["score"],reverse=True):
        pos=np.asarray(candidate["camera"]["position"][:2])
        if any(np.linalg.norm(pos-np.asarray(x["camera"]["position"][:2]))<75 for x in selected):
            continue
        selected.append(candidate)
        if len(selected)>=top:break
    return selected

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--graph",required=True)
    p.add_argument("--out",required=True)
    p.add_argument("--count",type=int,default=40)
    p.add_argument("--seed",type=int,default=19)
    a=p.parse_args()
    candidates=propose(a.graph,a.count,8,a.seed)
    Path(a.out).write_text(json.dumps({"protocol":"forge.camera-proposals/1",
        "status":"geometric proposal only; independent visual review required",
        "candidates":candidates},indent=2)+"\n")
    print(json.dumps(candidates[0] if candidates else {"error":"no candidates"}))

if __name__=="__main__":main()
