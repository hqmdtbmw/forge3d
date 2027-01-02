"""Topology-bound, non-destructive forearm lift for the pinned observed scan.

This is an authored motion candidate, not a general anatomical rig. Geodesic
falloff prevents the phone and gripping hand from being separated by a spatial
mask and avoids directly moving nearby, disconnected torso surfaces.
"""
import heapq
import math


def geodesic_weights(vertices, edges, seeds, radius):
    n=len(vertices)
    if not n or not 0<radius<=1 or not seeds or any(type(i)!=int or not 0<=i<n for i in seeds):
        raise ValueError("invalid geodesic inputs")
    adj=[[] for _ in vertices]
    for a,b in edges:
        if not 0<=a<n or not 0<=b<n or a==b:raise ValueError("invalid edge")
        d=math.dist(vertices[a],vertices[b])
        if not math.isfinite(d) or d<=0:continue
        adj[a].append((b,d));adj[b].append((a,d))
    dist=[math.inf]*n;queue=[]
    for i in set(seeds):dist[i]=0.;heapq.heappush(queue,(0.,i))
    while queue:
        d,i=heapq.heappop(queue)
        if d!=dist[i] or d>=radius:continue
        for j,step in adj[i]:
            nd=d+step
            if nd<dist[j] and nd<radius:
                dist[j]=nd;heapq.heappush(queue,(nd,j))
    def weight(d):
        t=max(0.,min(1.,d/radius))
        return 1.-t*t*(3.-2.*t)
    return [weight(d) if math.isfinite(d) else 0. for d in dist]


def raised_forearm_seeds(vertices, edges):
    """Select only the connected front forearm/hand/phone core for HSR0015."""
    eligible={i for i,(x,y,z) in enumerate(vertices)
              if -.05<x<.30 and y>.075 and 1.02<z<1.39}
    if len(eligible)<1000:raise ValueError("pinned forearm region not found")
    anchor=(.045,.19,1.24)
    root=min(eligible,key=lambda i:math.dist(vertices[i],anchor))
    adj={i:[] for i in eligible}
    for a,b in edges:
        if a in eligible and b in eligible:adj[a].append(b);adj[b].append(a)
    selected={root};stack=[root]
    while stack:
        for j in adj[stack.pop()]:
            if j not in selected:selected.add(j);stack.append(j)
    if len(selected)<.9*len(eligible):
        raise ValueError("forearm core is unexpectedly fragmented")
    return sorted(selected)


def lift_delta(co, weight, angle=math.radians(6), pivot=(.205,.005,1.065)):
    if not 0<=weight<=1 or not math.isfinite(angle) or abs(angle)>math.radians(12):
        raise ValueError("invalid lift")
    _,y,z=co;_,py,pz=pivot
    c,s=math.cos(angle*weight),math.sin(angle*weight)
    dy,dz=y-py,z-pz
    return (0.,c*dy-s*dz-dy,s*dy+c*dz-dz)
