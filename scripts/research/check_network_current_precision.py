"""Independent rational audit of native files. Never import a model or call a solver."""
import argparse
from fractions import Fraction as Q
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np
from network_artifacts import RESEARCH, SOURCE, context, fresh, index, save
from network_rescore import verify_inputs
from network_spike_support import require, validate_events, write_table

BASE=RESEARCH/"cycle_13"
TOL=Q(1,10**9)
PINS={"native_before_01":"a69b60650d1085294b403f88d0fcc068a0e6b9a9c412a1d2527727cb48e77965",
      "native_01":"5734801daf1e1e6e7a46d98dbdfd285dd361fd65c88f4c33cab6f3ad59bded7b",
      "precision_before_01":"719b8aa5962b7d9a40d1c68a87b5f0fa350fa1d91431c72fea7024a4b3def364",
      "precision_01":"16a9ba6128c6c426e595565118f120191062ba24daefeb1d5a168e2727c3365e"}


def read(path):
    return json.loads(path.read_text())


def data(path):
    with np.load(path,allow_pickle=False) as x:
        return dict(x)


def digest(arr):
    return sha256(arr.tobytes()).hexdigest()


def target():
    m=read(SOURCE/"manifest_v2.json")
    params=read(SOURCE/"backend/neural_parameters.json")
    roster=[p["name"] for p in m["populations"] for _ in range(p["count"])]
    ttl=Q(str(params["populations"]["Lat_E_L"][params["membrane_columns"].index("refractory_ms")]))
    require(len(roster)==2576 and roster.index("Lat_E_L")==1582 and ttl==Q(3,5),"target")
    return roster.index("Lat_E_L"),int(ttl*10),m["default_graph_sha256"]


def integral(values,spacing,offset,h,count):
    # Primitive of a left-held series sampled at integer microseconds. No
    # per-bin segment loop or integer powers-of-two machinery from the model.
    cumulative=[Q(0)]
    for v in values:
        cumulative.append(cumulative[-1]+Q(float(v))*spacing)
    def primitive(t):
        i,rem=divmod(t,spacing)
        return cumulative[i]+(Q(float(values[i]))*rem if rem else 0)
    edges=[primitive(offset+k*h) for k in range(count+1)]
    return [(b-a)/h for a,b in zip(edges,edges[1:])],(edges[-1]-edges[0])/1000


def windows(folder):
    records=read((BASE/folder)/"receipt.json")
    rows=[]
    for key,r in records["windows"].items():
        arrays=data(BASE/folder/(key+".npz"))
        h=r["step_us"]
        means,total=integral(arrays["source"],r["source_us"],r["start_us"],h,r["n_bins"])
        expected=[float(m) for m in means]
        estimated=sum(map(Q,expected),Q(0))*h/1000
        must_reject=(max(abs(Q(v)-m) for v,m in zip(expected,means))>TOL
                     or abs(estimated-total)>TOL or abs(Q(float(estimated))-estimated)>TOL
                     or abs(Q(float(estimated))-total)>TOL)
        require(must_reject==(key in {"accumulated","unresolved_mean","unresolved_integral"}),"boundary")
        valid=must_reject and r["accepted"] is False and "observed" not in arrays
        maxerr=err_array=err_read=None
        if r["accepted"]:
            obs=arrays["observed"]
            require(len(obs)==len(means) and digest(obs)==r["receipt"]["replay_sha256"],"mean identity")
            maxerr=max(abs(Q(v)-m) for v,m in zip(obs,means))
            err_array=abs(sum(map(Q,obs),Q(0))*h/1000-total)
            err_read=abs(Q(r["receipt"]["charge_pA_ms"])-total)
            tol=0 if key.startswith("cycle_") else TOL
            valid=not must_reject and max(maxerr,err_array,err_read)<=tol
            if key.startswith("future_"):
                valid &= obs.tolist()==[-.375]
        rows.append(dict(archive=folder,case=key,reject_required=must_reject,accepted=r["accepted"],
                         max_pA=None if maxerr is None else float(maxerr),
                         array_error_pA_ms=None if err_array is None else float(err_array),
                         report_error_pA_ms=None if err_read is None else float(err_read),
                         oracle_passed=valid,original_program_flag=r["passed"]))
    require(len(rows)==58,"window count")
    return rows


def check_readback(folder,key,clock):
    gid,ref,graph=target()
    path=BASE/folder/key
    data0=read(path/"readback.json")
    info=data0["before"]
    native=data0["native"]
    obs=data(path/"capture.npz")
    x,e,mask=obs["received"],obs["events"],obs["excluded"]
    validate_events(e,2576,len(x))
    check=clock["accepted"]
    require((path/"receipt.json").is_file()==check,"receipt status")
    require(info["local_id"]==0 and info["gid"]==gid and info["population"]=="Lat_E_L","address")
    require(info["delay_ticks"]==1 and info["pending_ticks"]==0 and len(x)==clock["ticks"],"clock")
    require(digest(obs["source"])==info["recording"]["waveform_sha256"] and
            digest(obs["planned"])==digest(x)==info["command_sha256"],"command")
    target_t=[int(t) for t in e[e[:,1]==gid,0]]
    expected=np.zeros(len(x),np.uint8)
    for tick in target_t:
        require(expected[tick-1]==0,"early spike")
        expected[tick:tick+ref]=1
    require(np.array_equal(expected,mask),"refractory")
    n=clock["span_us"]//100
    truth,total=integral(obs["source"],clock["source_us"],0,100,n)
    begin=x[1:n+1]
    bin_max=max(abs(Q(v)+mu) for v,mu in zip(begin,truth))
    require(len(begin)==n and x[0]==0. and np.all(x[n+1:]==0.) and info["scheduled_ticks"]==n,"support")
    require(digest(-begin)==info["recording"]["replay_sha256"],"sign")
    if not key.startswith(("same_","cycle_")):
        require(target_t==[2],"stress raster changed")
    errors={"signed_rebin":sum(map(Q,x),Q(0))/10+total,
            "signed_record":Q(info["recording"]["charge_pA_ms"])-total,
            "signed_plan":Q(info["scheduled_inward_pA_ms"])+total}
    exact={}
    for k,values in [("inward",x),("absolute",abs(x))]:
        for status,code in (("scheduled",None),("applied",0),("refractory_excluded",1)):
            name=status+"_"+k+"_pA_ms"
            exact[name]=sum(map(Q,values if code is None else values[mask==code]),Q(0))/10
            if code is not None:
                errors[name]=Q(native[name])-exact[name]
        errors["combined_"+k]=sum(errors[g+"_"+k+"_pA_ms"] for g in ("applied","refractory_excluded"))
    old_fails=0
    if check:
        run=read(path/"receipt.json")
        w=run["waveform_drive"]
        validate_events(e,2576,len(x),run["spike_sha256"])
        require((run["mode"],run["dt_ms"],run["exchange_ms"],run["condition"],run["seed"],
                 run["numerics"]["membrane_solver"])==("MP",.1,.5,"D_sham",20261219,"euler"),"run settings")
        require(run["graph"]["topology_sha256"]==graph and run["disease_profile"]=="SCA_unspecified"
                and run["disease_status"]=="unparameterized_neutral" and run["animal_count"]==0
                and run["behavior"]["incomplete"] and run["behavior"]["valid_steps"]==0
                and not run["biological_validation"],"graph or interpretation")
        require(all(w[k]==v for k,v in {**info,**native}.items()) and
                w["refractory_mask_sha256"]==digest(mask) and w["native_waveform_sha256"]==digest(x),"native changed")
        for name,ref_mass in exact.items():
            errors[name]=Q(w[name])-ref_mass
        if folder=="native_01":
            for kind,key0,values in (("inward","charge_balance_residual_pA_ms",x),
                                     ("absolute","absolute_charge_residual_pA_ms",abs(x))):
                suffix="_"+kind+"_pA_ms"
                raw=[native[g+suffix] for g in ["applied","refractory_excluded"]]
                require(w[key0]==float(-errors["combined_"+kind]),"exact residual")
                legacy=math.fsum(values)*.1-math.fsum(raw)
                gap=w["scheduled"+suffix]-math.fsum(raw)
                d=w["charge_audit"]["rounded_comparisons"][kind]
                require(d["legacy_residual_pA_ms"]==legacy and d["legacy_passed"]==(abs(legacy)<=1.e-9)
                        and d["rounded_export_gap_pA_ms"]==gap and d["rounded_export_passed"]==(abs(gap)<=1.e-9),
                        "lost diagnostic")
                old_fails+=int(not d["legacy_passed"])
            require(w["charge_audit"]["step_ps"]==100000000,"step")
    exceeded=[k for k,val in errors.items() if abs(val)>TOL]
    return dict(case=key,archive=folder,n_spikes=len(e),target_ticks=target_t,receipt_issued=check,
                signed_rebin_pA_ms=float(errors["signed_rebin"]),max_bin_pA=float(bin_max),
                max_abs_charge_error_pA_ms=float(max(map(abs,errors.values()))),
                errors_pA_ms={k:float(v) for k,v in errors.items()},exceeded=exceeded,
                known_arithmetic_in_bounds=not exceeded and bin_max<=TOL,
                old_comparison_failures_in_new_receipt=old_fails if folder=="native_01" else None)


def run(out):
    counts={k:verify_inputs(BASE/k,v) for k,v in PINS.items()}
    window_table=windows("precision_before_01")+windows("precision_01")
    write_table(out/"windows.csv",window_table)
    old,new="native_before_01","native_01"
    rows={}
    for folder in [old,new]:
        rows[folder]={key:check_readback(folder,key,c)
                      for key,c in read(BASE/folder/"receipt.json")["native"].items()}
    require(len(rows[old])==8 and len(rows[new])==11,"case count")
    save(out/"native.json",rows)
    matched=[]
    for k in rows[old]:
        before=data(BASE/old/k/"capture.npz")
        after=data(BASE/new/k/"capture.npz")
        same="same_"+k if "same_"+k in rows[new] else k
        paired=data(BASE/new/same/"capture.npz")
        record=dict(case=k,same_command_run=same,
                    identical_sources=digest(before["source"])==digest(after["source"]),
                    original_command_change=digest(before["received"])!=digest(after["received"]),
                    original_event_difference=digest(before["events"])!=digest(after["events"]),
                    matched_command_equal=digest(before["received"])==digest(paired["received"]),
                    matched_mask_equal=digest(before["excluded"])==digest(paired["excluded"]),
                    matched_events_equal=digest(before["events"])==digest(paired["events"]),
                    n_events=len(before["events"]))
        matched.append(record)
    write_table(out/"matched.csv",matched)
    passed=(all(row["oracle_passed"] for row in window_table if row["archive"]=="precision_01")
            and all(row["known_arithmetic_in_bounds"] and row["receipt_issued"] for row in rows[new].values())
            and all(row["identical_sources"] and row["matched_command_equal"] and row["matched_mask_equal"]
                    and row["matched_events_equal"] for row in matched))
    brief=dict(passed=passed,window_failures={k:[r["case"] for r in window_table if r["archive"]==k
                and not r["oracle_passed"]] for k in ["precision_before_01","precision_01"]},
               confirmed_old_arithmetic_errors=[k for k,v in rows[old].items() if not v["known_arithmetic_in_bounds"]],
               old_rejections=[k for k,v in rows[old].items() if not v["receipt_issued"]],
               matched_events=sum(r["n_events"] for r in matched),matched_pairs=len(matched),
               changed_commands=sum(r["original_command_change"] for r in matched),
               changed_events=sum(r["original_event_difference"] for r in matched),
               max_new_charge_error=max(r["max_abs_charge_error_pA_ms"] for r in rows[new].values()),
               retained_old_failures=sum(r["old_comparison_failures_in_new_receipt"] for r in rows[new].values()))
    save(out/"receipt.json",{**context(__file__,BASE/"charge_decision.md",
           Path(__file__).with_name("network_spike_support.py"),Path(__file__).with_name("network_rescore.py")),
         "pins":PINS,"files":counts,"scope":"offline synthetic files only, no solver. Old missing fields not scored.",
         **brief})
    index(out)
    print(brief)
    return int(not passed)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    raise SystemExit(run(fresh(parser.parse_args().output)))
