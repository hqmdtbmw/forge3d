"""CPU field diagnostics; never a physical-display or realism proof."""
import argparse
from decimal import Decimal, localcontext
import hashlib
import json
import math
from pathlib import Path
import platform
import statistics
import time
from .scenegraph import compile_graph
from .multiscale import sample_field


def measure(source,runs=100):
    if runs<20:raise ValueError("at least 20 samples required")
    raw=Path(source).read_bytes();g=compile_graph(raw.decode())
    result={}
    for footprint in ("0.5","0.001","0.000000001"):
        samples=[];levels=[];values=[]
        with localcontext() as ctx:
            ctx.prec=100
            for i in range(runs):
                x=Decimal("100000000000000000000")+Decimal(i)/100
                y=Decimal("-12.345")+Decimal(i)/1000
                start=time.perf_counter_ns()
                r=sample_field(g,"field",x,y,footprint)
                samples.append((time.perf_counter_ns()-start)/1e6)
                levels.append(r.octaves);values.append(str(r.height_m))
        s=sorted(samples);p=lambda q:s[math.ceil(q*len(s))-1]
        result[footprint]={"min_ms":s[0],"median_ms":statistics.median(s),
            "p95_ms":p(.95),"p99_ms":p(.99),"max_ms":s[-1],"samples_ms":samples,
            "octave_range":[min(levels),max(levels)],
            "value_digest":hashlib.sha256(json.dumps(values).encode()).hexdigest()}
    return {"protocol":"forge.multiscale-cpu/1","source_sha256":hashlib.sha256(raw).hexdigest(),
            "graph_hash":g.source_hash,"runs":runs,"platform":platform.platform(),
            "footprints_m":result,"physical_device":False,"visible_frame_ms":None,
            "rendered_geometry":False,"frontier_comparison":None,"energy_joules":None,
            "model_calls":0,"tokens":0,"api_cost_usd":0}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",default="examples/semantic-multiscale.json")
    p.add_argument("--runs",type=int,default=100)
    p.add_argument("--json",type=Path,required=True)
    a=p.parse_args();r=measure(a.source,a.runs)
    a.json.write_text(json.dumps(r,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:{f:v for f,v in row.items() if f!="samples_ms"}
                      for k,row in r["footprints_m"].items()},indent=2))
    return 0

if __name__=="__main__":raise SystemExit(main())
