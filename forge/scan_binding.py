"""Topology-aware skin binding for a partitioned, posed scan.

This is a candidate binder, not anatomical truth. It separates garment and
body influences before computing smooth surface-distance fields. Shared scan
vertices are not automatically welds: contact between a hand and trousers must
remain independently editable.
"""
import heapq
import numpy as np
from .human_rig import BONES

_NAMES=[b[0] for b in BONES]
_INDEX={n:i for i,n in enumerate(_NAMES)}
_ARM=("clavicle","upper_arm","forearm","hand")
_LEG=("thigh","shin","foot")
_CORE=("pelvis","spine","chest","neck","head")

def _adjacency(points,edges):
    adj=[[] for _ in points]
    for a,b in edges:
        a=int(a);b=int(b)
        d=float(np.linalg.norm(points[a]-points[b]))
        if d<=1e-10:continue
        adj[a].append((b,d));adj[b].append((a,d))
    return adj

def _distance(adj,seeds):
    """Multi-source surface geodesic, using edge length in metres."""
    d=np.full(len(adj),np.inf);heap=[]
    for i in np.flatnonzero(seeds):
        d[i]=0.;heap.append((0.,int(i)))
    heapq.heapify(heap)
    while heap:
        v,i=heapq.heappop(heap)
        if v!=d[i]:continue
        for j,w in adj[i]:
            q=v+w
            if q<d[j]:d[j]=q;heapq.heappush(heap,(q,j))
    return d

def _components(adj):
    labels=np.full(len(adj),-1,dtype=int);n=0
    for start in range(len(adj)):
        if labels[start]>=0:continue
        stack=[start];labels[start]=n
        while stack:
            for j,_ in adj[stack.pop()]:
                if labels[j]<0:labels[j]=n;stack.append(j)
        n+=1
    return labels,n

def _soft_dist(dist,temperature):
    d=np.asarray(dist,dtype=float)
    finite=np.isfinite(d)
    safe=np.where(finite,d,1e12)
    safe-=safe.min(axis=1,keepdims=True)
    w=np.where(finite,np.exp(-safe/temperature),0.)
    den=w.sum(axis=1,keepdims=True)
    return np.divide(w,den,out=np.zeros_like(w),where=den>0)

def _bone_dist2(points,names):
    out=[]
    for name in names:
        _,_,h,t,_=BONES[_INDEX[name]]
        h=np.asarray(h);v=np.asarray(t)-h
        u=np.clip(((points-h)@v)/(v@v),0.,1.)
        out.append(np.sum((points-h-u[:,None]*v)**2,axis=1))
    return np.column_stack(out)

def _bone_weights(points,names,sigma):
    d2=_bone_dist2(points,names)
    log=-d2/(2*sigma*sigma);log-=log.max(axis=1,keepdims=True)
    w=np.exp(log);return w/w.sum(axis=1,keepdims=True)

def _add(result,rows,names,weights):
    result[np.ix_(rows,[_INDEX[n] for n in names])]+=weights

def _side_names(prefixes,side):
    return [p+"."+side for p in prefixes]

def bind_part(part,points,edges):
    """Return (bone indices, normalized weights, diagnostic metadata).

    Input vertices are in original scan Z-up metres and edges are local.
    Assigning separate legal bone sets prevents a touching hand from dragging
    the trousers. Surface distances distinguish adjacent but unjoined limbs.
    """
    p=np.asarray(points,dtype=np.float64);e=np.asarray(edges,dtype=np.int64)
    if (p.ndim!=2 or p.shape[1]!=3 or not len(p) or not np.isfinite(p).all()
        or e.ndim!=2 or e.shape[1]!=2 or np.any(e<0) or np.any(e>=len(p))):
        raise ValueError("invalid binding surface")
    if part not in ("body","jacket","trousers","shoes","headwear","scan_artifact"):
        raise ValueError("unknown scan part")
    adj=_adjacency(p,e);x,y,z=p.T
    result=np.zeros((len(p),len(BONES)),dtype=np.float64)
    notes={"method":"semantic bone sets + surface geodesics","part":part}
    if part=="headwear":
        result[:,_INDEX["head"]]=1.
    elif part=="scan_artifact":
        result[:,_INDEX["pelvis"]]=1.
    elif part=="body":
        labels,n=_components(adj);notes["components"]=n
        for c in range(n):
            rows=np.flatnonzero(labels==c);q=p[rows];center=q.mean(axis=0)
            if center[2]>1.35:
                names=["head","neck","chest"];sigma=.065
            elif center[2]<.25:
                side="L" if center[0]<.06 else "R"
                names=_side_names(("foot","shin"),side);sigma=.055
            else:
                side="L" if center[0]<.06 else "R"
                names=_side_names(("hand","forearm","upper_arm"),side);sigma=.060
            _add(result,rows,names,_bone_weights(q,names,sigma))
    elif part=="shoes":
        labels,n=_components(adj);notes["components"]=n
        for c in range(n):
            rows=np.flatnonzero(labels==c);q=p[rows]
            side="L" if q[:,0].mean()<.06 else "R"
            foot,shin=(_INDEX["foot."+side],_INDEX["shin."+side])
            t=np.clip((q[:,2]-.12)/.07,0,1);t=t*t*(3-2*t)
            result[rows,foot]=1-t;result[rows,shin]=t
    elif part=="trousers":
        # Seed separate legs at their cuffs. Fall back to smooth spatial
        # assignment only for disconnected components without a cuff.
        seeds=[(z<.24)&(x<.06),(z<.24)&(x>=.06)]
        distances=np.column_stack([_distance(adj,s) for s in seeds])
        prob=_soft_dist(distances,.10)
        missing=prob.sum(axis=1)==0
        if np.any(missing):
            t=np.clip((x[missing]-(.06-.09))/.18,0,1);t=t*t*(3-2*t)
            prob[missing]=np.column_stack((1-t,t))
        names=["pelvis","spine"]+_side_names(_LEG,"L")+_side_names(_LEG,"R")
        d2=_bone_dist2(p,names);log=-d2/(2*.105**2)
        for k,name in enumerate(names):
            if name.endswith(".L"):log[:,k]+=np.log(np.maximum(prob[:,0],1e-10))
            if name.endswith(".R"):log[:,k]+=np.log(np.maximum(prob[:,1],1e-10))
        log-=log.max(axis=1,keepdims=True);w=np.exp(log);w/=w.sum(axis=1,keepdims=True)
        _add(result,np.arange(len(p)),names,w)
    else: # jacket
        # Cuffs/outboard sleeve and chest seed a surface Voronoi diagram.
        # This avoids Euclidean shortcuts from a sleeve to the nearby torso.
        seeds=[(x<-.19)&((z<1.16)|((x<-.23)&(z<1.52))),
               (x>.34)&((z<1.16)|((x>.40)&(z<1.52))),
               (x>-.025)&(x<.155)&(z>1.08)&(z<1.49)]
        dist=np.column_stack([_distance(adj,s) for s in seeds])
        prob=_soft_dist(dist,.055)
        missing=prob.sum(axis=1)==0
        if np.any(missing):
            names=[_side_names(_ARM[:3],"L"),_side_names(_ARM[:3],"R"),list(_CORE[:4])]
            d=np.column_stack([_bone_dist2(p[missing],n).min(axis=1) for n in names])
            prob[missing]=_soft_dist(np.sqrt(d),.055)
        groups=[_side_names(_ARM[:3],"L"),_side_names(_ARM[:3],"R"),list(_CORE[:4])]
        for k,names in enumerate(groups):
            w=_bone_weights(p,names,.105 if k<2 else .125)
            _add(result,np.arange(len(p)),names,w*prob[:,k,None])
    # Four-influence output, deterministic tie order.
    ids=np.argsort(-result,axis=1,kind="stable")[:,:4]
    w=np.take_along_axis(result,ids,axis=1)
    if np.any(w.sum(axis=1)<=1e-12):raise ValueError("unbound vertex")
    w/=w.sum(axis=1,keepdims=True)
    return ids,w,notes

def _extend_boundary(correction,a,b,strength,den,attenuation,fixed,iterations):
    """Screened graph diffusion, using C-level histogram reductions.

    Columns absent at the boundary remain zero under this linear operator.
    The indexed reduction avoids repeated Python-side scatter of N x bones.
    """
    n=len(correction);dst=np.r_[a,b];src=np.r_[b,a];weight=np.r_[strength,strength]
    active=np.flatnonzero(np.any(correction[fixed]!=0,axis=0))
    boundary=correction[fixed].copy()
    for _ in range(iterations):
        d=np.zeros_like(correction)
        for k in active:
            d[:,k]=np.bincount(dst,weights=correction[src,k]*weight,minlength=n)
        d=np.divide(d,den[:,None],out=np.zeros_like(d),where=den[:,None]>0)
        correction=d*attenuation[:,None];correction[fixed]=boundary
    return correction

def _extend_boundary_reference(correction,a,b,strength,den,attenuation,fixed,iterations):
    """Slow scatter reference used to verify the histogram implementation."""
    boundary=correction[fixed].copy()
    for _ in range(iterations):
        d=np.zeros_like(correction)
        np.add.at(d,a,correction[b]*strength[:,None])
        np.add.at(d,b,correction[a]*strength[:,None])
        d=np.divide(d,den[:,None],out=np.zeros_like(d),where=den[:,None]>0)
        correction=d*attenuation[:,None];correction[fixed]=boundary
    return correction

def cohere_bindings(parts,iterations=80,radius=.035,solver="histogram"):
    """Keep shared source vertices coincident without hard jumps at boundaries.

    Each part is (points, edges, source_ids). Solve a screened graph-harmonic
    extension of shared boundary weight corrections. The boundary weights are
    identical after four-influence pruning. This preserves scan seams, not
    independent hidden garment geometry, and is still subject to pose audits.
    """
    if not 1<=iterations<=500 or not 0<radius<=.5 or solver not in ("histogram","scatter_reference"):
        raise ValueError("invalid coherence parameters")
    dense={};notes={};members={}
    for name,(p,e,source) in parts.items():
        p=np.asarray(p,float);e=np.asarray(e,int);source=np.asarray(source,int)
        if source.shape!=(len(p),) or len(set(map(int,source)))!=len(p):
            raise ValueError("unique source IDs required in each part")
        ids,w,meta=bind_part(name,p,e)
        full=np.zeros((len(p),len(BONES)),float)
        np.put_along_axis(full,ids,w,axis=1)
        dense[name]=full;notes[name]=meta
        # The hidden scan-floor mask is an artifact, not a physical seam.
        # It must not pull the shoe toward the pelvis.
        if name!="scan_artifact":
            for i,sid in enumerate(source):members.setdefault(int(sid),[]).append((name,i))
    shared={sid:ix for sid,ix in members.items() if len(ix)>1}
    common={}
    for sid,ix in shared.items():
        q=sum((dense[name][i] for name,i in ix),np.zeros(len(BONES)))/len(ix)
        top=np.argsort(-q,kind="stable")[:4];v=np.zeros(len(BONES));v[top]=q[top];v/=v.sum()
        common[sid]=v
    result={}
    for name,(p,e,source) in parts.items():
        p=np.asarray(p,float);e=np.asarray(e,int);source=np.asarray(source,int)
        w=dense[name];fixed=np.array([name!="scan_artifact" and int(s) in common for s in source])
        if np.any(fixed):
            correction=np.zeros_like(w)
            for i in np.flatnonzero(fixed):correction[i]=common[int(source[i])]-w[i]
            a,b=e.T
            lengths=np.linalg.norm(p[a]-p[b],axis=1)
            good=lengths>1e-9;a=a[good];b=b[good];lengths=lengths[good]
            strength=1./np.maximum(lengths,.0005)
            den=np.zeros(len(p));np.add.at(den,a,strength);np.add.at(den,b,strength)
            # A screened diffusion dampens the correction away from the seam.
            attenuation=np.exp(-np.divide(
                np.bincount(np.r_[a,b],weights=np.r_[lengths*strength,lengths*strength],
                            minlength=len(p)),
                den,out=np.zeros_like(den),where=den>0)/radius)
            extend=_extend_boundary if solver=="histogram" else _extend_boundary_reference
            correction=extend(correction,a,b,strength,den,attenuation,fixed,iterations)
            w=np.maximum(0.,w+correction)
            w/=w.sum(axis=1,keepdims=True)
        if name=="shoes":
            # The sole must remain rigid even when scan-floor fragments or
            # neighbouring clothing share source vertices. Real shoe seams
            # begin above this protected region.
            t=np.clip((p[:,2]-.12)/.04,0.,1.);t=t*t*(3.-2.*t)
            t[fixed]=1.  # preserve every genuine shared source seam exactly
            w=dense[name]*(1.-t[:,None])+w*t[:,None]
            w/=w.sum(axis=1,keepdims=True)
        ids=np.argsort(-w,axis=1,kind="stable")[:,:4]
        top=np.take_along_axis(w,ids,axis=1);top/=top.sum(axis=1,keepdims=True)
        result[name]=(ids,top)
    return result,{"shared_source_vertices":len(shared),"iterations":iterations,
                   "screen_radius_m":radius,"solver":solver,"parts":notes}


def regularize_bindings(parts, bindings, *, iterations=40, diffusion=.5,
                        anchor_sole_z=.12):
    """Smooth weight gradients on the welded *source topology*, not proximity.

    Only identical source IDs are welded; touching hands and clothes are never
    connected by spatial proximity. Shared vertices get one four-influence
    result. The shoe sole and headwear are fixed. This is a candidate skin
    correction, not evidence of pose fidelity or collision clearance.
    """
    if (type(iterations) is not int or not 0 <= iterations <= 300 or
        not 0 < diffusion <= 1 or not np.isfinite(anchor_sole_z) or
        set(parts)!=set(bindings)):
        raise ValueError("invalid regularization inputs")
    ids={};members={};coords=[];initial=[];fixed=[];local={}
    for name,(points,edges,source) in parts.items():
        p=np.asarray(points,float);e=np.asarray(edges,int);sid=np.asarray(source,int)
        bi,bw=bindings[name];bi=np.asarray(bi,int);bw=np.asarray(bw,float)
        if (p.shape!=(len(sid),3) or len(set(map(int,sid)))!=len(sid) or
            e.ndim!=2 or e.shape[1]!=2 or np.any(e<0) or np.any(e>=len(p)) or
            bi.shape!=bw.shape or bi.ndim!=2 or len(bi)!=len(p) or
            np.any(bi<0) or np.any(bi>=len(BONES)) or not np.isfinite(p).all() or
            not np.isfinite(bw).all() or np.any(bw<0) or
            not np.allclose(bw.sum(axis=1),1.)):
            raise ValueError("invalid source topology or weights")
        dense=np.zeros((len(p),len(BONES)))
        np.add.at(dense,(np.arange(len(p))[:,None],bi),bw)
        if name=="scan_artifact":
            continue  # no physical connections to the scanned floor fragments
        ix=[]
        for j,source_id in enumerate(sid):
            key=int(source_id)
            if key not in ids:
                ids[key]=len(coords);coords.append(p[j]);initial.append(dense[j])
                fixed.append(False);members[key]=1
            else:
                k=ids[key];members[key]+=1
                if np.linalg.norm(coords[k]-p[j])>1e-6:
                    raise ValueError("shared source ID has inconsistent position")
                initial[k]=initial[k]+dense[j]
            k=ids[key];ix.append(k)
            if name=="headwear" or (name=="shoes" and p[j,2]<=anchor_sole_z):
                fixed[k]=True
        local[name]=np.asarray(ix,int)
    if not coords:raise ValueError("empty physical topology")
    counts=np.array([members[k] for k in ids])
    w=np.asarray(initial)/counts[:,None];original=w.copy();fixed=np.asarray(fixed,bool)
    edge_set=set()
    for name,(_,edges,_) in parts.items():
        if name not in local:continue
        ix=local[name]
        for a,b in np.asarray(edges,int):
            u,v=sorted((int(ix[a]),int(ix[b])))
            if u!=v:edge_set.add((u,v))
    if not edge_set:raise ValueError("empty physical edges")
    e=np.asarray(sorted(edge_set),int);a,b=e.T
    xyz=np.asarray(coords);length=np.linalg.norm(xyz[a]-xyz[b],axis=1)
    valid=length>1e-9;a=a[valid];b=b[valid];length=length[valid]
    strength=1/np.maximum(length,.0003)
    den=np.bincount(np.r_[a,b],weights=np.r_[strength,strength],minlength=len(w))
    for _ in range(iterations):
        neighbour=np.zeros_like(w)
        for column in range(w.shape[1]):
            neighbour[:,column]=(np.bincount(a,weights=strength*w[b,column],minlength=len(w))+
                                np.bincount(b,weights=strength*w[a,column],minlength=len(w)))
        avg=np.divide(neighbour,den[:,None],out=w.copy(),where=den[:,None]>0)
        w=(1-diffusion)*w+diffusion*avg
        w[fixed]=original[fixed]
    top=np.argsort(-w,axis=1,kind="stable")[:,:4]
    weights=np.take_along_axis(w,top,axis=1);weights/=weights.sum(axis=1,keepdims=True)
    out={}
    for name in parts:
        if name not in local:
            out[name]=tuple(np.asarray(x).copy() for x in bindings[name])
        else:
            ix=local[name];out[name]=(top[ix],weights[ix])
    return out,{"method":"source-topology screened anchors / inverse-length diffusion",
                "iterations":iterations,"diffusion":diffusion,"source_vertices":len(w),
                "edges":len(a),"fixed_vertices":int(fixed.sum()),
                "max_dense_weight_change":float(np.max(np.abs(w-original))),
                "status":"CANDIDATE_REQUIRES_POSE_AND_COLLISION_AUDITS"}
