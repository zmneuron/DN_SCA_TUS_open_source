"""Check interpolated-spike metrics with integer-scaled clocks and moment identities."""
import argparse
from collections import Counter
from decimal import Decimal, Inexact, ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_UP, localcontext
from itertools import product
import json
import math
from pathlib import Path

from dn_sca_tus.full_network.measurements import SpikePolicy, _spike_metrics
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, save
from scripts.research.network_spike_support import write_table

PLAN = RESEARCH/"cycle_13/acquisition_readback_protocol.md"
UNIT = 10**80
MODES = (ROUND_FLOOR,ROUND_HALF_EVEN,ROUND_UP)
NAMES = ("firing_rate_hz","isi_cv","cv2","long_pause_fraction","long_pause_time_fraction")


def cases(span):
    triples = (10,110,210) if span==1000 else (10,20,30)
    for shifts in product((-1,0,1),repeat=3):
        yield "perturb_"+"".join("LCR"[d+1] for d in shifts),[UNIT*t+d for t,d in zip(triples,shifts)]
    t, end = 10*UNIT,span*UNIT
    yield from [("none",[]),("first",[1]),("last",[end]),("left_edge",[0]),
                ("outside",[end+1]),("reverse",[end,t]),("same",[t,t]),("opposite",[t,t+1]),
                ("right_pair",[t+1,t+2]), ("left_pair",[t-1,t]),("sparse",[1,end]),
                ("near_end",[t,end-1,end]),("separated",[t-1,t+1,end]),
                ("very_close",[t,t+1,2*t,3*t+1]),("irregular",[1,2*UNIT,3*UNIT,8*UNIT,end])]


def reference(values,span,hz):
    # The first sample covers (0, 1 / hz]. No decimal or binary rounding in the decisions.
    if any(not 0 < t <= span*UNIT for t in values):
        return None
    slots=[(t*hz-1)//(1000*UNIT) for t in values]
    if any(j<=i for i,j in zip(slots,slots[1:])):
        return None
    diffs=[b-a for a,b in zip(values,values[1:])]
    n, total=len(diffs),sum(diffs)
    out=dict.fromkeys(NAMES)
    out["firing_rate_hz"]=len(values)*1000/span
    if n>=2:
        second=sum(g*g for g in diffs)
        out["isi_cv"]=math.sqrt(n*(n*second-total**2)/((n-1)*total**2))
        out["cv2"]=sum(2*abs(j-i)/(j+i) for i,j in zip(diffs,diffs[1:]))/(n-1)
    if n and span>100:
        long=[x for x in diffs if x>100*UNIT]
        out["long_pause_fraction"]=len(long)/n
        out["long_pause_time_fraction"]=sum(long)/total
    return out


def milliseconds_text(ticks):
    ms, decimal = divmod(ticks,UNIT)
    return f"{ms}.{decimal:080d}"


def run(out):
    rows,issues,coverage=[],[],Counter()
    maximum=0.
    for start,span,hz in product((0,UNIT//10),(100,1000),(2000,20000,44100)):
        p=SpikePolicy("synthetic","Lat","left","glutamatergic","cell_attached",33.,35.,
                      start/UNIT,(start+span*UNIT)/UNIT,"b"*64,hz)
        for case,values in cases(span):
            ref=reference(values,span,hz)
            sid=f"{start*10//UNIT}_{span}_{hz}_{case}"
            raw="["+",".join(milliseconds_text(start+t) for t in values)+"]"
            outputs=set()
            for precision,mode in product((6,28,56),MODES):
                obs=None
                reason=""
                with localcontext() as c:
                    c.prec,c.rounding,c.traps[Inexact]=precision,mode,True
                    p.validate()
                    try:
                        obs=_spike_metrics(json.loads(raw,parse_float=Decimal),p)
                    except ValueError as exc:
                        reason=str(exc)
                    except Exception as exc:
                        reason=type(exc).__name__+": "+str(exc)
                        issues.append((sid,precision,mode,reason))
                outputs.add((reason, None if obs is None else tuple(
                    v.hex() if v is not None else None for v in (obs[k] for k in NAMES))))
                deltas=[]
                match=(obs is None)==(ref is None)
                if match and ref is not None:
                    for k,x in ref.items():
                        y=obs[k]
                        if x is None:
                            match &= y is None
                            coverage[k+"_missing"]+=1
                        else:
                            coverage[k+"_defined"]+=1
                            if y is None or not math.isfinite(y):
                                match=False
                            else:
                                deltas.append(abs(x-y))
                delta=max(deltas,default=0.)
                maximum=max(maximum,delta)
                match &= delta<=1e-12
                if not match:
                    issues.append((sid,precision,mode,reason,ref,obs))
                coverage["accepted" if obs is not None else "rejected"]+=1
            if len(outputs)!=1:
                issues.append((sid,"unstable context"))
            rows.append(dict(id=sid,origin_ms=start/UNIT,duration_ms=span,hz=hz,case=case,
                             input_ms=raw,expected=json.dumps(ref,sort_keys=True),
                             observed=json.dumps(obs,sort_keys=True),reason=reason,
                             distinct_results=len(outputs),contexts=9))
    write_table(out/"interpolated.csv",rows)
    passed=not issues and len(rows)==504 and sum(coverage[k] for k in ("accepted","rejected"))==len(rows)*9
    result=dict(passed=passed,integer_units_per_ms=str(UNIT),distinct_inputs_with_protocol=len(rows),
                calls=9*len(rows),coverage=dict(coverage),max_abs_error=maximum,failures=issues,
                seed=None,source="synthetic precision checks",simulated_network_runs=0)
    save(out/"receipt.json",dict(context(__file__,PLAN),**result))
    index(out)
    print({k:v for k,v in result.items() if k!="failures"},"failures",len(issues),issues[:2])
    return int(not passed)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    raise SystemExit(run(fresh(parser.parse_args().output)))
