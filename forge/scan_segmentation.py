"""Seeded surface-geodesic segmentation of the pinned posed human scan.

The seeds are source-specific priors. They do not infer occluded anatomy or
claim general segmentation. Distances travel across triangle edges rather than
through a nearby hand, sleeve or trouser leg.
"""
import heapq
import math
from collections import defaultdict
from .human_scan import PARTS, classify_face, floor_artifact_faces

def segment(mesh):
    n=len(mesh.faces)
    centers=[tuple(sum(mesh.vertices[v][k] for v,t in f)/len(f) for k in range(3))
             for f in mesh.faces]
    artifacts=floor_artifact_faces(mesh)
    edge_faces=defaultdict(list)
    for i,f in enumerate(mesh.faces):
        ids=[v for v,t in f]
        for a,b in zip(ids,ids[1:]+ids[:1]):edge_faces[tuple(sorted((a,b)))].append(i)
    adj=[[] for _ in range(n)]
    for fs in edge_faces.values():
        if len(fs)!=2:continue # do not cross nonmanifold bridges
        a,b=fs;d=math.dist(centers[a],centers[b])
        if d>1e-9:adj[a].append((b,d));adj[b].append((a,d))
    seeds={p:[] for p in PARTS if p!="scan_artifact"}
    for i,(x,y,z) in enumerate(centers):
        if i in artifacts:continue
        label=None
        if z<.105:label="shoes"
        elif z>1.755:label="headwear"
        elif 1.55<z<1.69 and abs(x-.06)<.13:label="body"
        elif .665<z<.85 and ((x<-.105 and y>.135) or (x>.34 and y<-.10)):label="body"
        elif .23<z<.62 or (.62<=z<.88 and -.025<x<.15):label="trousers"
        elif 1.15<z<1.50 or (1.00<z<=1.15 and (x<-.15 or x>.33)) or (1.48<z<1.61 and abs(x-.06)>.10):
            label="jacket"
        if label:seeds[label].append(i)
    def dist(start):
        d=[float("inf")]*n;heap=[]
        for i in start:d[i]=0.;heap.append((0.,i))
        heapq.heapify(heap)
        while heap:
            v,i=heapq.heappop(heap)
            if v!=d[i]:continue
            for j,w in adj[i]:
                t=v+w
                if t<d[j]:d[j]=t;heapq.heappush(heap,(t,j))
        return d
    distances={p:dist(s) for p,s in seeds.items()}
    def allowed(part,x,y,z):
        if part=="body":return z>1.48 or (.58<z<1.13 and ((x<-.035 and y>.035) or (x>.27 and y<.01))) or .10<z<.24
        if part=="jacket":return .78<z<1.68
        if part=="trousers":return .13<z<1.15
        if part=="shoes":return z<.25
        if part=="headwear":return z>1.65
        return False
    groups={p:[] for p in PARTS};confidence=[];fallback=0
    for i,(x,y,z) in enumerate(centers):
        if i in artifacts:groups["scan_artifact"].append(i);confidence.append(1.);continue
        ranks=sorted((d[i],p) for p,d in distances.items() if allowed(p,x,y,z) and math.isfinite(d[i]))
        if not ranks:
            part,conf=classify_face(mesh,mesh.faces[i]);fallback+=1
        else:
            best,part=ranks[0]
            conf=1. if len(ranks)==1 else min(1.,max(0.,(ranks[1][0]-best)/.08))
        groups[part].append(i);confidence.append(conf)
    return groups,tuple(confidence),{"method":"source-specific surface-geodesic seeded partition",
        "seed_counts":{p:len(v) for p,v in seeds.items()},"fallback_faces":fallback,
        "uncertain_faces":sum(c<.5 for c in confidence)}
