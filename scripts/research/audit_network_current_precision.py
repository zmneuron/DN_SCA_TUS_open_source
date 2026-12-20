"""Exact rational oracle and native snapshots for the synthetic current stress cases."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
import math
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from dn_sca_tus.full_network import (CurrentDrive, FullNetworkRunner, build_default_manifest,
                                      make_synthetic_waveform, replay_current, runner)
from dn_sca_tus.full_network.replay import verify_delivery
from network_artifacts import RESEARCH, context, fresh, hash_file, index, npz, save

BASE=RESEARCH/"cycle_13"
OLD=BASE/"replay_scope_peer/results"
TOL=Q(1,10**9)
SEED=20261220
RUN_SEED=20261219
TARGET="Lat_E_L"
GID=1582
GROUP=("applied","refractory_excluded")
FLAVOR=("inward","absolute")


def inputs():
    digest={}
    for line in (OLD.parent/"SHA256SUMS").read_text().splitlines():
        d,p=line.split("  ")
        digest[p.removeprefix("./")]=d
    blobs=[]
    for name in ["probe","binary"]:
        path=OLD/(name+".json")
        if hash_file(path)!=digest["results/"+path.name]:
            raise ValueError("prior source changed")
        blobs.append(json.loads(path.read_text()))
    a,b=blobs
    partitions={"p"+str(row["n_source"]):row for row in a["B_partition"]}
    partitions["tie849"]=b
    return a["A_rebin"],partitions


def cases():
    rng=np.random.default_rng(SEED)
    for step in [100,50,25,35]:
        for period in [3,9,20,30,61,125]:
            for offset in [0,2]:
                count=(700+offset+period-1)//period
                half=rng.uniform(0.,1.e5,size=(count+1)//2)
                half[::7]=0.
                half[1::7]=8191.5
                v=np.column_stack((half,-half)).ravel()[:count]
                yield f"grid_{step}_{period}_{offset}",v,period,offset,step,700,False
    for row in inputs()[0]:
        p=row["spacing_us"]
        v=np.tile(row["period_pA"],row["repeats"])
        yield f"cycle_{p}",v,p,0,100,len(v)*p,True
    yield "cancel_large",[1.e308,1.e308,-1.e308,-1.e308],25,0,100,100,True
    yield "unresolved_mean",[2.**36,0.,0.],10,0,30,30,False
    yield "unresolved_integral",[2.**35],100,0,100,100,False
    yield "accumulated",np.tile([2.**22,0.,0.],3000),10,0,30,90000,False
    yield "future_extreme",[1.5,0.,3.,-6.,1.e308],25,0,100,100,False
    yield "future_zero",[1.5,0.,3.,-6.,0.],25,0,100,100,False


def q(x):
    return Q.from_float(float(x))


def reference(values,period,start,step,span):
    if span%step or len(values)*period<start+span:
        raise ValueError("invalid oracle grid")
    samples=list(map(q,values))
    result=[]
    for t in range(start,start+span,step):
        charge=Q(0)
        for i in range(t//period,(t+step+period-1)//period):
            length=min(t+step,(i+1)*period)-max(t,i*period)
            charge+=length*samples[i]
        result.append(charge/step)
    # Window integral uses the clipped input, separately from the per-bin means.
    total=sum((max(0,min((i+1)*period,start+span)-max(i*period,start))*v
               for i,v in enumerate(samples)),Q(0))/1000
    if total!=sum(result,Q(0))*step/1000:
        raise ArithmeticError("inconsistent oracle")
    return result,total


def errors(means,step,reported,truth,total):
    if len(means)!=len(truth):
        raise ValueError("incorrect number of completed windows")
    integral=sum(map(q,means),Q(0))*step/1000
    return {"max_bin_pA":max(abs(q(v)-t) for v,t in zip(means,truth)),
            "array_pA_ms":abs(integral-total),"report_pA_ms":abs(q(reported)-total),
            "report_vs_array_pA_ms":abs(q(reported)-integral)}


def prepare(v,p,offset,step,span):
    wave=make_synthetic_waveform(v,sample_interval_ms=p/1000,receptor="IPSC",holding_mV=5.)
    return replay_current(wave,dt_ms=step/1000,start_ms=offset/1000,duration_ms=span/1000)


def grids(folder):
    rows={}
    for key,v,p,o,h,span,strict in cases():
        truth,total=reference(v,p,o,h,span)
        expected=[float(x) for x in truth]
        rounded=float(sum(map(q,expected),Q(0))*h/1000)
        optimum=errors(expected,h,rounded,truth,total)
        limit=0 if strict else TOL
        should=max(optimum.values())<=limit
        record=dict(source_us=p,step_us=h,start_us=o,duration_us=span,n_bins=len(truth),
                    exact_total=str(total),exact_required=strict,should_accept=should,
                    nearest_errors={k:float(x) for k,x in optimum.items()})
        arr=dict(source=np.array(v),nearest=np.array(expected))
        try:
            r=prepare(v,p,o,h,span)
            err=errors(r.mean_current_pA,h,r.charge_pA_ms,truth,total)
            record.update(accepted=True,passed=should and max(err.values())<=limit,
                         errors={k:float(x) for k,x in err.items()},receipt=r.receipt())
            arr.update(observed=r.mean_current_pA)
        except ArithmeticError as exc:
            record.update(accepted=False,passed=not should and type(exc) is ArithmeticError,
                          rejection=str(exc),error_type=type(exc).__name__)
        rows[key]=record
        npz(folder/(key+".npz"),**arr)
    for key in ("future_extreme","future_zero"):
        row=rows[key]
        with np.load(folder/(key+".npz"),allow_pickle=False) as z:
            causal=row["accepted"] and z["observed"].tobytes()==np.array([-.375],dtype="<f8").tobytes()
        row.update(causal=causal,passed=row["passed"] and causal)
    return rows


def grouped_exact(n,amp):
    # Inward command is +A then (n-1) times -A. Six of the negative steps are removed.
    one=q(amp)/10
    return {"applied_inward_pA_ms":(8-n)*one,"applied_absolute_pA_ms":(n-6)*one,
            "refractory_excluded_inward_pA_ms":-6*one,
            "refractory_excluded_absolute_pA_ms":6*one,
            "scheduled_inward_pA_ms":(2-n)*one,"scheduled_absolute_pA_ms":n*one}


def parts():
    rows={}
    for key,c in inputs()[1].items():
        n,amp=c["n_source"],c["amplitude_pA"]
        truth=grouped_exact(n,amp)
        v=np.full(n,amp)
        v[0]=-amp
        drive=CurrentDrive(prepare(v,100,0,100,n*100),TARGET,0)
        actual=np.r_[0.,-v]
        blocked=np.zeros(n+1,np.uint8)
        blocked[2:8]=1
        for choice in ["archived","nearest"]:
            observed={k:c["charges"][k] if choice=="archived" else float(truth[k]) for k in c["charges"]}
            delta={k:q(x)-truth[k] for k,x in observed.items()}
            for label in FLAVOR:
                suffix="_"+label+"_pA_ms"
                delta["combined"+suffix]=sum(delta[k+suffix] for k in GROUP)
            should=all(abs(x)<=TOL for x in delta.values())
            example=SimpleNamespace(dt_ms=.1,_tick=n+1,_fp={(GID,5):.6},population_gids=lambda p:[GID],
                                    waveform_samples=lambda:(actual.copy(),blocked.copy()),
                                    waveform_charge=lambda:dict(observed))
            gid,x,info=drive.plan(example,"D_sham",(n+1)/10)
            if gid!=GID or x.tobytes()!=actual.tobytes() or info["command_sha256"]!=c["command_sha256"]:
                raise ValueError("manual drive differs from fixed reference")
            row=dict(n_samples=n,amplitude=amp,mask=[2,8],group_values=observed,
                     exact={k:str(t) for k,t in truth.items()},should_accept=should,
                     reference_errors={k:float(t) for k,t in delta.items()})
            try:
                verify_delivery(drive,example,np.array([[2,GID]],dtype="<i4"),x,info)
                valid=all(abs(q(info[k])-ref)<=TOL for k,ref in truth.items())
                same=all(info[k]==v for k,v in observed.items())
                row.update(accepted=True,receipt=info,passed=should and valid and same,
                           native_values_preserved=same,stored_accurate=valid)
            except ArithmeticError as exc:
                row.update(accepted=False,passed=not should,error=str(exc))
            rows[key+"_"+choice]=row
    return rows


def native_cases(match_old=False):
    for key,v,p,o,h,span,_ in cases():
        if key.startswith("cycle_"):
            yield key,v,p,span,span//100+5
    for key,c in inputs()[1].items():
        n=c["n_source"]
        if n<1000:
            v=np.full(n,c["amplitude_pA"])
            v[0]*=-1
            yield key,v,100,n*100,n+1
    if match_old:
        from network_rescore import verify_inputs
        prior=BASE/"native_before_01"
        verify_inputs(prior,"a69b60650d1085294b403f88d0fcc068a0e6b9a9c412a1d2527727cb48e77965")
        for key in ["cycle_10","cycle_20","cycle_30"]:
            with np.load(prior/key/"capture.npz",allow_pickle=False) as z:
                cmd=z["received"]
            yield "same_"+key,-cmd[1:-4],100,(len(cmd)-5)*100,len(cmd)


def native(folder,match_old):
    rows={}
    harness=FullNetworkRunner(build_default_manifest(),seed=RUN_SEED,dt_ms=.1,exchange_ms=.5,
                              mode="MP",membrane_solver="euler")
    for key,v,p,span,n in native_cases(match_old):
        d=CurrentDrive(prepare(v,p,0,100,span),TARGET,0)
        row=dict(source_us=p,span_us=span,ticks=n)
        dest=fresh(folder/key)
        def observe(drive,backend,events,trace,info):
            received,mask=backend.waveform_samples()
            npz(dest/"capture.npz",source=v,planned=trace,received=received,excluded=mask,events=events)
            save(dest/"readback.json",dict(before=info,native=backend.waveform_charge()))
            return verify_delivery(drive,backend,events,trace,info)
        try:
            # Pass through to the unmodified verifier, including on failing runs.
            with patch.object(runner,"verify_delivery",observe):
                receipt,raw=harness.run_raw("D_sham",duration_ms=n/10,current_drive=d)
            save(dest/"receipt.json",raw["receipt"])
            row.update(accepted=True,spikes=receipt.n_spikes)
        except ArithmeticError as exc:
            row.update(accepted=False,error=str(exc))
        if not (dest/"capture.npz").is_file():
            raise RuntimeError("no native receipt to audit")
        rows[key]=row
        print(key,row,flush=True)
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--native",action="store_true")
    parser.add_argument("--match-old",action="store_true")
    args=parser.parse_args()
    folder=fresh(args.output)
    cfg=context(__file__,BASE/"charge_decision.md",BASE/"replay_precision_protocol.md",
                OLD/"probe.json",OLD/"binary.json",OLD.parent/"SHA256SUMS")
    if args.native:
        cfg.update(scope="synthetic native capture only, awaiting independent scoring",seed=RUN_SEED,
                   native=native(folder,args.match_old),condition="D_sham",target=TARGET,local_id=0)
        ok=all(row["accepted"] for row in cfg["native"].values())
        cfg.update(all_completed=ok)
    else:
        g=grids(folder)
        p=parts()
        failures=[name for name,row in {**g,**p}.items() if not row["passed"]]
        ok=not failures
        cfg.update(scope="exact grid and manual partition controls only, no neural simulation",
                   seed=SEED,windows=g,partitions=p,failed=failures,passed=ok)
        print("windows",len(g),"manual",len(p),"failed",failures)
    save(folder/"receipt.json",cfg)
    index(folder)
    return int(not ok)


if __name__=="__main__":
    raise SystemExit(main())
