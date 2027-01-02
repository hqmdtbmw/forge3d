"""Partition complete native proximity evidence without suppressing contacts.

Only the observed scan surfaces share source IDs. Inferred anatomy has no
source correspondence and must never receive this certificate.
"""
from __future__ import annotations
from collections import Counter
import math
import numpy as np
from .seam_certificate import certify

KINDS=("CONTACT_WITHIN_EPSILON","UNRESOLVED")


def partition(query, a_ids, b_ids, a0, a1, b0, b1, *, epsilon_m=1e-5,
              max_width_m=.002, join_tolerance_m=1e-6, witness_limit=3):
    """Partition all events, retaining original counts and rejecting truncation.

    Arrays are triangle-corner source IDs and positions at both interval ends.
    Localisation is not permission to delete a contact or certify physical fit.
    """
    ai=np.asarray(a_ids);bi=np.asarray(b_ids)
    a0,a1,b0,b1=(np.asarray(x,float) for x in (a0,a1,b0,b1))
    if (ai.ndim!=2 or bi.ndim!=2 or ai.shape[1:]!=(3,) or bi.shape[1:]!=(3,) or
        a0.shape!=(len(ai),3,3) or a1.shape!=a0.shape or
        b0.shape!=(len(bi),3,3) or b1.shape!=b0.shape or
        not np.issubdtype(ai.dtype,np.integer) or not np.issubdtype(bi.dtype,np.integer) or
        np.any(ai<0) or np.any(bi<0) or
        any(len(set(row))!=3 for ids in (ai,bi) for row in ids) or
        not all(np.isfinite(x).all() for x in (a0,a1,b0,b1)) or
        not all(math.isfinite(x) and x>0 for x in (epsilon_m,max_width_m,join_tolerance_m)) or
        max_width_m<=epsilon_m or type(witness_limit) is not int or not 0<=witness_limit<=1000):
        raise ValueError("invalid source triangle evidence")
    events=query["events"]
    if (any(type(query[k]) is not int or query[k]<0 for k in ("contacts","uncertain","candidates")) or
        query["contacts"]+query["uncertain"]>query["candidates"] or
        query["truncated"] or len(events)!=query["contacts"]+query["uncertain"]):
        raise ValueError("incomplete native event list cannot be partitioned")
    counts={k:{"localized":0,"unclassified":0} for k in KINDS}
    reasons=Counter();examples={k:[] for k in KINDS};seen=set();width=0.
    for event in events:
        i,j=event["a"],event["b"];kind=event["kind"]
        if (not math.isfinite(event["lo"]) or not math.isfinite(event["hi"]) or
            not 0<=event["lo"]<=event["hi"]<=1 or
            type(i) is not int or type(j) is not int or not 0<=i<len(ai) or
            not 0<=j<len(bi) or kind not in counts or (i,j) in seen):
            raise ValueError("invalid or duplicate native event")
        seen.add((i,j))
        if len(set(map(int,ai[i])) & set(map(int,bi[j])))!=2:
            cert={"eligible":False,"reason":"not_shared_edge"}
        else:
            cert=certify(ai[i],bi[j],a0[i],a1[i],b0[j],b1[j],epsilon_m=epsilon_m,
                         max_width_m=max_width_m,join_tolerance_m=join_tolerance_m)
        label="localized" if cert["eligible"] else "unclassified"
        counts[kind][label]+=1;reasons[cert["reason"]]+=1
        if cert["eligible"]:width=max(width,cert["max_distance_to_shared_edge_m"])
        if len(examples[kind])<witness_limit:
            examples[kind].append({"a":i,"b":j,"classification":label,
                "reason":cert["reason"],"lo":event["lo"],"hi":event["hi"]})
    if (sum(counts[KINDS[0]].values())!=query["contacts"] or
        sum(counts[KINDS[1]].values())!=query["uncertain"]):
        raise ValueError("native event kinds do not match counts")
    return {"raw_contacts":query["contacts"],"raw_uncertain":query["uncertain"],
            "candidates":query["candidates"],"counts":counts,"reasons":dict(reasons),
            "max_localized_width_m":width,"witnesses":examples,"suppressed_contacts":0,
            "nonlocal_or_unresolved":counts[KINDS[0]]["unclassified"]+query["uncertain"]}
