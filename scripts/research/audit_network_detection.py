"""Characterize the engineering detector without using its output to tune thresholds."""
from dataclasses import replace
import argparse
import csv
from fractions import Fraction as Q
import hashlib
import itertools
import math
from pathlib import Path

import numpy as np
from scipy.integrate import quad

from dn_sca_tus.full_network.clamp import detect
from scripts.research.audit_network_clamp import make_rule
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, npz, save

D=RESEARCH/"cycle_07"
RULE=make_rule("IPSC")


def read(trace, rate=10000, rule=RULE):
    return detect([0.]*rule.baseline_samples+trace.tolist(),rule,rate)


def controls(cache):
    def rectangle(onsets,peak,repeats):
        traces=np.zeros((len(onsets)*repeats,10000))
        for i,position in enumerate(onsets):
            traces[i*repeats:(i+1)*repeats,position:position+10]=peak
        return traces.sum(axis=0)
    counter={}
    for world,peak,repeats in [("one_source_each",20.,1),("synchronized",5.,4)]:
        reference=rectangle([100,500],peak,repeats)
        alternative=rectangle([100,500,900,1300],20.,1)
        sides={"reference":reference,"alternative":alternative}
        for side,trace in sides.items():
            cache[world+"_"+side]=trace
        counter[world]=dict(latent_source_counts=[2*repeats,4],delta_sources=4-2*repeats,
            sha256={side:hashlib.sha256(trace).hexdigest() for side,trace in sides.items()},
            observed={side:read(trace) for side,trace in sides.items()},
            reference_peak_if_separated_pA=peak,
            observed_source_events_if_separated_at_10pA=2 if repeats==1 else 0)
    a,b=counter.values()
    checks=dict(opposite=a["delta_sources"]>0>b["delta_sources"],
                indistinguishable_raw=a["sha256"]==b["sha256"],
                indistinguishable_summary=a["observed"]==b["observed"])
    controls={}
    for name,values,expected in [("at", [10,10,0],1),("below",[9.999,9.999,0],0),
                                 ("brief",[30,0],0),("fused",[20,35,0],1),
                                 ("fused_simultaneous",[20+35,20+35,0],1),("single",[55,55,0],1),
                                 ("near",[20,20,0,35,35,0],None)]:
        try:
            x=read(np.array(values,float))
            controls[name]=x
            checks[name]=x["event_count"]==expected
        except ValueError as exc:
            controls[name]={"rejected":str(exc)}
            checks[name]=expected is None and "adjacent" in str(exc)
    checks["brief_recorded"]=len(controls["brief"]["discarded_short"])==1
    checks["identical_peak"]=controls["single"]==controls["fused_simultaneous"]
    cache["smooth_drift"]=12*np.sin(np.pi*np.arange(10000)/10000.)**2
    drift=read(cache["smooth_drift"])
    return dict(controls=controls,counterexample=counter,reference_no_events=drift,
                specificity_passed=drift["event_count"]==0,checks=checks)


def independent(trace,threshold,hz):
    good=np.flatnonzero(trace>=threshold)
    subsets=np.split(good, np.flatnonzero(np.diff(good)>1)+1)
    out=[]
    for points in subsets:
        if len(points)<2:
            continue
        vals=[Q(str(trace[i])) for i in points]
        out.append(dict(start_index=int(points[0]),stop_index=int(points[-1]+1),
            peak_pA=float(max(vals)),absolute_pC=float(sum(vals)/hz)))
    return out


def assay(hz,phase,threshold,cache):
    step=1000./hz
    time=np.arange(hz//10)*step
    starts=[10+phase*step,50+phase*step]
    peaks=[20.,35.]
    tau=.5
    trace=np.zeros_like(time)
    analytic,numeric=0.,0.
    for pos,amp in zip(starts,peaks):
        z=np.maximum((time-pos)/tau,0.)
        trace+=amp*z*np.exp(1.-z)
        limit=(100.-pos)/tau
        analytic+=amp*math.e*tau*(1.-(1.+limit)*math.exp(-limit))/1000.
        numeric+=quad(lambda t:amp*((t-pos)/tau)*math.exp(1-(t-pos)/tau),pos,100.,
                      epsabs=1e-12,epsrel=1e-12)[0]/1000.
    code=f"hz{hz}_phase{int(phase*4)}"
    cache[code]=trace
    result=read(trace,hz,replace(RULE,threshold_pA=float(threshold)))
    other=independent(trace,threshold,hz)
    ok=(result["event_count"]==len(other) and abs(analytic-numeric)<=1e-10
        and all(a["start_index"]==b["start_index"] and a["stop_index"]==b["stop_index"]
                and abs(a["absolute_pC"]-b["absolute_pC"])<=1e-10
                and abs(a["peak_pA"]-b["peak_pA"])<=1e-10
                for a,b in zip(result["events"],other)))
    sampled=math.fsum(trace)/hz
    visible=math.fsum(e["absolute_pC"] for e in result["events"])
    return dict(trace=code,sampling_hz=hz,phase=phase,threshold_pA=threshold,source_count=2,
                count=result["event_count"],mean_peak_pA=result["features"]["mean_abs_peak"],
                continuous_pC=analytic,quadrature_pC=numeric,sampled_pC=sampled,visible_pC=visible,
                visible_fraction_of_sampled=visible/sampled,visible_fraction_of_continuous=visible/analytic,
                check=ok)


def run(folder):
    folder=fresh(folder)
    cache={}
    cases=controls(cache)
    rows=[assay(h,p,t,cache) for h,p,t in itertools.product(
        (10000,20000,40000),(0.,.25,.5,.75),(5,10,15,25,30))]
    with (folder/"grid.csv").open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    npz(folder/"traces.npz",**cache)
    ok=all(cases["checks"].values()) and len(rows)==60 and all(r["check"] for r in rows)
    summary={}
    for t in (5,10,15,25,30):
        subset=[r for r in rows if r["threshold_pA"]==t]
        summary[str(t)]={key:[min(r[key] for r in subset),max(r[key] for r in subset)]
                         for key in ("count","visible_fraction_of_continuous","visible_fraction_of_sampled")}
    report=dict(context(__file__,D/"detection_protocol.md",Path(__file__).with_name("audit_network_clamp.py")),
        grid_n=len(rows),by_threshold=summary,engineering_consistency=ok,**cases,
        interpretation="Synthetic source many-to-one map and specificity control. No biological detection claim.")
    save(folder/"receipt.json",report)
    index(folder)
    print("checks",ok,"grids",len(rows),"no event false positives",cases["reference_no_events"]["event_count"])
    for t,result in summary.items():
        print(t,result["count"],result["visible_fraction_of_continuous"])
    return int(not ok)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    raise SystemExit(run(p.parse_args().output))
