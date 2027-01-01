"""Deterministic, continuously filtered procedural height detail.

Coordinates and metres use decimal strings so deep zoom does not first collapse
through a binary64 world coordinate. This is a field evaluator, not a renderer
or a claim of seamless mesh/texture presentation.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_FLOOR, localcontext
import hashlib
import math


def decimal_value(value, label):
    if not isinstance(value,(str,int,Decimal)) or isinstance(value,bool):
        raise ValueError(label+": use a decimal string, integer or Decimal")
    if len(str(value))>2048:
        raise ValueError(label+": coordinate encoding exceeds safety budget")
    try:
        d=Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(label+": invalid decimal") from exc
    if not d.is_finite() or abs(d.adjusted())>1024:
        raise ValueError(label+": decimal exponent outside supported numeric budget")
    return d


def validate_field_params(p,key):
    if not isinstance(p,dict) or set(p)!={"algorithm","seed","base_cell_m","amplitude_m","hurst"}:
        raise ValueError(key+": invalid field parameters")
    if p["algorithm"]!="value-noise-fbm/1" or type(p["seed"]) is not int or p["seed"].bit_length()>128:
        raise ValueError(key+": invalid field algorithm/seed")
    if not isinstance(p["base_cell_m"],str) or not isinstance(p["amplitude_m"],str):
        raise ValueError(key+": field distances must be decimal strings")
    if decimal_value(p["base_cell_m"],key)<=0 or decimal_value(p["amplitude_m"],key)<=0:
        raise ValueError(key+": cell and amplitude must be positive")
    h=p["hurst"]
    if type(h) not in (int,float) or not 0<h<=1 or not math.isfinite(h):
        raise ValueError(key+": Hurst exponent must be in (0,1]")


@dataclass(frozen=True)
class FieldSample:
    height_m: Decimal
    gradient: tuple[Decimal,Decimal]
    octaves: int
    last_weight: Decimal


def _fade(t):
    return t*t*t*(t*(t*6-15)+10)


def _fade_d(t):
    return 30*t*t*(t-1)*(t-1)


def _lattice(seed,octave,x,y):
    data=f"forge.field/1:{seed}:{octave}:{x}:{y}".encode("ascii")
    n=int.from_bytes(hashlib.blake2b(data,digest_size=8).digest(),"big")
    return Decimal(n)*2/Decimal(2**64-1)-1


def sample_field(graph, field_id, x_m, y_m, footprint_m, *, max_octaves=128):
    """Sample a canonical field, with smooth Nyquist filtering and derivatives.

    The footprint is a world-space pixel/sample footprint. A budget overflow
    fails explicitly; it never silently removes detail.
    """
    node=graph.nodes[field_id]
    if node.kind!="field":
        raise ValueError("expected a semantic field node")
    p=node.spec()["params"];validate_field_params(p,field_id)
    if type(max_octaves) is not int or not 1<=max_octaves<=512:
        raise ValueError("max_octaves must be in [1,512]")
    x,y,foot=(decimal_value(v,k) for v,k in
              ((x_m,"x"),(y_m,"y"),(footprint_m,"footprint")))
    if foot<=0:raise ValueError("footprint must be positive")
    base=decimal_value(p["base_cell_m"],"base cell")
    amp=decimal_value(p["amplitude_m"],"amplitude")
    # Determine the required bandwidth exactly before choosing arithmetic
    # precision. A larger caller budget must not change the same sample.
    with localcontext() as count_ctx:
        count_ctx.prec=max(80,len(base.as_tuple().digits)+max_octaves+8,
                           len(foot.as_tuple().digits)+8)
        required=0;cell=base
        while cell>2*foot:
            required+=1
            if required>max_octaves:
                raise ValueError("requested footprint exceeds octave budget; no silent LOD truncation")
            cell/=2
    precision=max(80,max(x.adjusted(),y.adjusted(),base.adjusted(),foot.adjusted(),0)-
                  min(x.as_tuple().exponent,y.as_tuple().exponent,base.as_tuple().exponent,
                      foot.as_tuple().exponent,base.adjusted()-required-16,-32)+32)
    if precision>4096:raise ValueError("field precision exceeds numeric budget")
    with localcontext() as ctx:
        ctx.prec=precision
        decay=Decimal(2)**(-Decimal(str(p["hurst"])))
        cell=base;value=Decimal(0);dx=Decimal(0);dy=Decimal(0)
        octave=0;weight=Decimal(0)
        while cell>2*foot:
            if octave>=max_octaves:
                raise ValueError("requested footprint exceeds octave budget; no silent LOD truncation")
            u=cell/foot
            t=min(Decimal(1),max(Decimal(0),(u-2)/2))
            weight=_fade(t)
            gx=x/cell;gy=y/cell
            ix=int(gx.to_integral_value(rounding=ROUND_FLOOR))
            iy=int(gy.to_integral_value(rounding=ROUND_FLOOR))
            fx=gx-ix;fy=gy-iy
            sx,sy=_fade(fx),_fade(fy)
            a,b,c,d=(_lattice(p["seed"],octave,i,j) for i,j in
                     ((ix,iy),(ix+1,iy),(ix,iy+1),(ix+1,iy+1)))
            lo=a+(b-a)*sx;hi=c+(d-c)*sx
            value+=amp*weight*(lo+(hi-lo)*sy)
            dx+=amp*weight*((b-a)*(1-sy)+(d-c)*sy)*_fade_d(fx)/cell
            dy+=amp*weight*(hi-lo)*_fade_d(fy)/cell
            octave+=1;cell/=2;amp*=decay
        return FieldSample(+value,(+dx,+dy),octave,+weight)
