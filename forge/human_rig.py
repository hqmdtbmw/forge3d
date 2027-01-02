"""Scan-specific editable skeleton and constrained skinning.

The source scan is already posed. These landmarks and masks are approximate,
not an anatomical or motion-quality certification.
"""
import numpy as np

# Joint coordinates are specific to HSR0042-Body-011, not general anatomical
# truth. Rest pose is the scan pose; no T-pose is silently substituted.
BONES = (
    ("pelvis", None, (.06,-.01,.89), (.06,-.01,1.07), .105),
    ("spine", "pelvis", (.06,-.01,1.07), (.06,-.01,1.28), .11),
    ("chest", "spine", (.06,-.01,1.28), (.06,-.01,1.49), .12),
    ("neck", "chest", (.06,-.01,1.49), (.06,.005,1.60), .065),
    ("head", "neck", (.06,.005,1.60), (.06,.04,1.83), .09),
    ("clavicle.L", "chest", (.06,-.01,1.47), (-.14,.0,1.49), .08),
    ("upper_arm.L", "clavicle.L", (-.14,.0,1.49), (-.24,-.02,1.18), .075),
    ("forearm.L", "upper_arm.L", (-.24,-.02,1.18), (-.15,.13,.94), .065),
    ("hand.L", "forearm.L", (-.15,.13,.94), (-.14,.18,.76), .05),
    ("clavicle.R", "chest", (.06,-.01,1.47), (.28,-.04,1.49), .08),
    ("upper_arm.R", "clavicle.R", (.28,-.04,1.49), (.43,-.12,1.18), .075),
    ("forearm.R", "upper_arm.R", (.43,-.12,1.18), (.40,-.12,.95), .065),
    ("hand.R", "forearm.R", (.40,-.12,.95), (.38,-.12,.78), .05),
    ("thigh.L", "pelvis", (-.025,.01,.91), (-.06,.0,.50), .085),
    ("shin.L", "thigh.L", (-.06,.0,.50), (-.08,.05,.12), .065),
    ("foot.L", "shin.L", (-.08,.05,.12), (-.08,.20,.035), .055),
    ("thigh.R", "pelvis", (.15,-.06,.91), (.15,-.13,.50), .085),
    ("shin.R", "thigh.R", (.15,-.13,.50), (.19,-.16,.12), .065),
    ("foot.R", "shin.R", (.19,-.16,.12), (.21,-.26,.035), .055),
)


def skin_weights(points, colours):
    """Return four weights per source vertex, identical across split boundaries.

    Semantic masks prevent a nearby hand from dragging trousers or the other
    leg. Distance alone incorrectly bound the scan's left forearm to its hip.
    """
    p=np.asarray(points,dtype=np.float64); rgb=np.asarray(colours,dtype=np.float64)
    if p.ndim!=2 or p.shape[1]!=3 or rgb.shape!=p.shape or not np.isfinite(p).all() or not np.isfinite(rgb).all():
        raise ValueError("finite XYZ and RGB arrays required")
    x,y,z=p.T; r,g,b=rgb.T
    green=(g>r*1.08)&(g>b*1.02)&(g>.06)
    skin=(r>g*1.14)&(r>b*1.23)&(r>.19)
    def smooth(t):
        t=np.clip(t,0.,1.);return t*t*(3.-2.*t)
    # The side is based on source-space location, not separate surface labels:
    # a source vertex split into two parts therefore always gets identical weights.
    hand=(z>.70)&(z<.945)&(((x<-.055)&(y>.075))|((x>.31)&(y<-.025)))
    cuff=(z>.875)&(z<1.065)&(((x<-.065)&(y>.035))|((x>.32)&(y<.015)))
    head=(z>1.58)&~green
    sleeve=green|cuff
    leg=(z<1.04)&~sleeve&~hand
    torso=~(hand|head|leg)
    scores=[]
    for name,parent,h,t,radius in BONES:
        a=np.asarray(h);d=np.asarray(t)-a
        u=np.clip(np.sum((p-a)*d,axis=1)/(d@d),0.,1.)
        d2=np.sum((p-(a+u[:,None]*d))**2,axis=1)
        side=name[-1] if name.endswith((".L",".R")) else None
        if name in ("pelvis","spine","chest","neck","head"):
            if name=="pelvis": mask=leg.astype(float)+torso.astype(float)*smooth((1.25-z)/.18)
            elif name=="spine": mask=torso.astype(float)+leg.astype(float)*smooth((z-.93)/.11)
            elif name=="chest": mask=torso.astype(float)+head.astype(float)*smooth((1.67-z)/.09)
            elif name=="neck": mask=torso.astype(float)*smooth((z-1.45)/.10)+head.astype(float)
            else: mask=head.astype(float)
        elif name.startswith(("thigh","shin","foot")):
            same=(x<.06) if side=="L" else (x>=.06)
            # Near the pelvis both legs share a smooth centre-line blend.
            side_w=np.where(same,1.,smooth((z-.72)/.15)*smooth((.09-np.abs(x-.06))/.09))
            mask=leg.astype(float)*side_w
        else:
            same=(x<.06) if side=="L" else (x>=.06)
            lateral=np.abs(x-.06)
            arm_w=smooth((lateral-.10)/.10)
            if name.startswith("clavicle"):
                mask=torso.astype(float)*same*smooth((z-1.32)/.14)*(.25+.75*arm_w)
            elif name.startswith("upper_arm"):
                mask=torso.astype(float)*same*arm_w*smooth((z-.99)/.16)*(sleeve|(z>1.35)) + hand.astype(float)*same*.15
            elif name.startswith("forearm"):
                mask=torso.astype(float)*same*arm_w*smooth((1.43-z)/.12)*sleeve + hand.astype(float)*same
            else:  # hand must not pull the adjacent trousers or coat body
                mask=hand.astype(float)*same + torso.astype(float)*same*arm_w*smooth((1.06-z)/.12)
        with np.errstate(divide="ignore"):
            score=-d2/(2*radius**2)+np.where(mask>0,np.log(mask),-np.inf)
        scores.append(score)
    scores=np.stack(scores,axis=1)
    ids=np.argsort(scores,axis=1)[:,-4:]
    selected=np.take_along_axis(scores,ids,axis=1)
    if not np.isfinite(selected[:,-1]).all():
        raise ValueError("unbound source vertex")
    w=np.exp(selected-selected.max(axis=1,keepdims=True));w/=w.sum(axis=1,keepdims=True)
    # The sole is rigid with the foot. A distance kernel alone blended roughly
    # half of the shin into the shoe bottom, defeating planted-contact IK.
    for side,condition in (("L",x<.06),("R",x>=.06)):
        mask=condition&(z<.19)
        if not np.any(mask):continue
        f=next(i for i,b in enumerate(BONES) if b[0]=="foot."+side)
        sh=next(i for i,b in enumerate(BONES) if b[0]=="shin."+side)
        blend=smooth((z[mask]-.12)/.07)
        ids[mask,:]=f;ids[mask,1]=sh
        w[mask,:]=0.;w[mask,0]=1.-blend;w[mask,1]=blend
    return ids,w
