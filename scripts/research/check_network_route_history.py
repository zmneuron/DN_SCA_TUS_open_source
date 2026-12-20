"""Offline graph closure, native queue and isolated alpha validation. No simulator."""
import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import struct

import numpy as np
from network_artifacts import RESEARCH, SOURCE, context, fresh, hash_file, index, save
from network_spike_support import require, write_table, gid_digest
from network_rescore import read_graph, verify_inputs, verify_run, check_ports, verify_projection

BASE=RESEARCH/"cycle_13"
SOURCE_DATA=BASE/"route_native_01"
PEER=BASE/"route_scope_peer"
PIN="b1d883f7cdfa6f583277694f8052cd9eca94d29e6a6aec1d0f8a82c1173c7278"
TOL=1.e-10
OBS=120.5
END=180.
LAT="Lat_E_L"
CFA="CFA_L23E_R"
IO="IO_L"
ARMS={
 "sham":("sham",None,0,None),
 "io":("off_focus",IO,1,"A"),"io_high":("off_focus",IO,7/4,"A"),
 "io_b":("off_focus",IO,1,"B"),"io_label":("sensory_auditory",IO,1,"A"),
 "cfa":("off_focus",CFA,1,"A"),"cfa_high":("off_focus",CFA,7/4,"A"),
 "direct":("direct_lcn",LAT,1,"A"),"mf":("sensory_auditory","MF_L",1,"A"),
 "pc":("off_focus","PC_L",1,"A")}
GRID={100:tuple(ARMS),50:("io","io_b"),25:("io","io_b")}
INTERVALS={"A":[(20,80),(100,160)],"B":[(20,60),(70,110),(120,160)],None:[]}


def read(p):
    return json.loads(p.read_text())


def unpack(p):
    with np.load(p,allow_pickle=False) as raw:
        return dict(raw)


def near(x,y,name,relative=False):
    delta=float(np.max(np.abs(np.asarray(x)-y),initial=0.))
    tol=TOL*max(1.,float(np.max(np.abs(y)))) if relative else TOL
    require(math.isfinite(delta) and delta<=tol,name)
    return delta


def reachable(links,origin):
    mask=np.zeros(2576,dtype=bool)
    mask[origin]=True
    while True:
        size=mask.sum()
        mask[links[mask[links[:,0]],1]]=True
        if size==mask.sum():
            return np.flatnonzero(mask)


def graph_check():
    identity,groups,projection,edges,paths=read_graph()
    archived=unpack(SOURCE_DATA/"reachability.npz")
    meta=read(SOURCE_DATA/"graph.json")
    require(np.array_equal(edges,archived["edges"]),"graph addresses")
    peaks=np.array([p["peak_nS"] for p in paths])
    require(np.array_equal(peaks,archived["peak_nS"]),"path strengths")
    active=edges[peaks[edges[:,2]]>0,:2]
    require(len(active)==meta["positive_rows"] and len(peaks)==50,"contacts")
    reverse=reachable(active[:,::-1],groups[LAT])
    require(np.array_equal(reverse,archived["lat_ancestors"]),"reverse reachability")
    masks={}
    for target,record in meta["targets"].items():
        current=reachable(active,groups[target])
        require(np.array_equal(current,archived["from_"+target]) and
                gid_digest(current)==record["gid_digest"],"forward reachability")
        masks[target]=np.isin(groups["total"],current)
    require(not masks[CFA][reverse].any() and masks[CFA][groups["VL_R"]].any()
            and masks[IO][groups[LAT]].any(),"noninfluence conditions")
    changed=np.vstack([active,[groups[CFA][0],groups[LAT][0]]])
    require(np.isin(reachable(changed,groups[CFA]),groups[LAT]).any(),"fictitious edge")
    pars=read(SOURCE/"backend/neural_parameters.json")
    j=pars["membrane_columns"].index("tau_ex_ms")
    taus={g:pars["populations"][g][j] for g in groups if g not in ("Ia","Skin","total")}
    for g in masks:
        require(np.all(archived["tau_ex_ms"][groups[g]]==taus[g]),"tau mismatch")
    return identity,groups,projection,taus,masks


def ticks(us,recipe):
    return np.array([j for a,b in INTERVALS[recipe] for j in range(a*1000//us+1,b*1000//us+1)],dtype="<i4")


def trajectory(series,h,tau):
    # The response at the first right edge after an arrival is kernel[0].
    k=np.arange(1,len(series)+1)*(h/tau)
    return np.convolve(series,k*np.exp(1.-k),mode="full")[:len(series)]


def inspect_calls(us,name,arm,events,gate,groups):
    route,target,mult,recipe=ARMS[name]
    h=us/1000
    ids=groups[target].astype("<i4") if target else np.empty(0,dtype="<i4")
    expected=ticks(us,recipe)
    n=len(ids)
    count=n*len(expected)
    require((gate["route"],gate["target_population"],gate["native_injection_count"],
             gate["scheduled_target_count"])==(route,target,count,n),"target declaration")
    require(gate["native_queue_verified"] and not gate["carrier_resolved"] and
            not gate["pressure_calibrated"] and not gate["pending_events_per_cell"],"drive interpretation")
    require(len(events)==count and np.array_equal(events,np.arange(1,count+1)),"serial order")
    require(np.array_equal(arm["call_gid"],np.tile(ids,len(expected))) and
            not arm["call_port"].any(),"wrong address or port")
    require(np.array_equal(arm["call_tick"],np.repeat(expected,n)),"wrong delivery clock")
    level=.005*mult*h/.5
    require(len(arm["call_peak"])==count and np.all(arm["call_peak"]>0),"peak count")
    near(arm["call_peak"],level,"amplitude")
    if target:
        rate,duty=(12.5,.75) if recipe=="A" else (20.,.8)
        s=gate["exposure"]
        require((s["target_population"],s["route"],s["onset_ms"],s["stop_ms"],s["pulse_repetition_hz"],
                s["duty_cycle"],s["carrier_frequency_khz"])==(target,route,20.,160.,rate,duty,480.),"label")
        require((gate["on_ms"],gate["continuous_time_centroid_ms"],gate["gate_onsets"])==
                (120.,90.,len(INTERVALS[recipe])),"gate geometry")
        near(gate["scheduled_peak_centroid_ms"],90.+h/2,"delay centroid")
        near(gate["scheduled_peak_sum_nS_per_cell"],1.2*mult,"peak sum")
    else:
        require(gate["exposure"] is None and gate["on_ms"]==0,"sham")
    per_cell=arm["call_peak"][::n] if n else np.empty(0)
    require(np.array_equal(np.repeat(per_cell,n),arm["call_peak"]),"within-target uniformity")
    digest=sha256(b"".join(struct.pack("<qd",int(t),p) for t,p in zip(expected,per_cell)))
    spatial=sha256(struct.pack("<dq",h,n)+ids.tobytes()+digest.digest())
    require(digest.hexdigest()==gate["tick_peak_sha256"] and
            spatial.hexdigest()==gate["scheduled_spatial_tick_peak_sha256"],"native schedule digest")
    v=np.zeros(180000//us)
    v[expected]=per_cell
    return ids,v


def inspect_ex(us,name,ids,v,tau,delivered,arrivals):
    h=us/1000
    n=len(ids)
    k=120500//us
    within=np.flatnonzero(v[k:])+k
    point=np.zeros_like(delivered[1])
    contact=np.zeros_like(arrivals[1])
    trace=trajectory(v,h,tau)
    earlier=v.copy()
    earlier[k:]=0.
    prior=trajectory(earlier,h,tau)
    denom=math.fsum(v)
    area=math.fsum(trace[k:])*h
    if n:
        gaps=np.diff(within)
        weight=math.fsum(v[within])
        point[ids,0]=[len(within),weight,area,within[-1],sum(gaps),sum(gaps*gaps),max(v[within])]
        contact[ids,0]=[len(within),weight]
    for a,b in [(delivered[1],point),(arrivals[1],contact)]:
        require(not a[b==0].any(),"delivery outside declared scope")
        require(np.array_equal(a[...,0],b[...,0]),"positive call count")
        for j in range(1,a.shape[-1]):
            if j in (3,4,5):
                require(np.array_equal(a[...,j],b[...,j]),"arrival timing")
            else:
                near(a[...,j],b[...,j],"conductance or peak",relative=True)
    recorded=math.fsum(delivered[1,ids,0,2])/n if n else 0.
    norm=recorded/denom if n else None
    if n:
        near(norm,area/denom,"normalized area")
    return dict(tau_ms=tau if n else None,recipient_count=n,window_bins=len(within),
                window_group_calls=n*len(within),all_calls=int(n*np.count_nonzero(v)),
                peak_per_cell_nS=denom,peak_group_nS=n*denom,window_per_cell_nS_ms=recorded,
                window_native_normalized_ms=norm,
                normalized_early_contribution_ms=math.fsum(prior[k:])*h/denom if n else None,
                normalized_within_contribution_ms=math.fsum((trace-prior)[k:])*h/denom if n else None,
                full_area_group_nS_ms=n*h*math.fsum(trace),window_area_group_nS_ms=n*recorded,
                late_area_group_nS_ms=n*h*math.fsum(trace[160500//us:]))


def load_run(us,name,graph):
    ident,groups,links,taus,masks=graph
    route,pop,_,_=ARMS[name]
    h=us/1000
    folder=SOURCE_DATA/f"{us:03d}_{name}"
    r=read(folder/"receipt.json")
    a=unpack(folder/"raw.npz")
    e=a["events"]
    require((r["disease_profile"],r["disease_status"],r["condition"],r["tus_route"])==
          ("SCA_unspecified","unparameterized_neutral","D_TUS" if pop else "D_sham",route)
          and r["waveform_drive"] is None,"condition or drive")
    verify_run(r,e,groups,ident,h,OBS,END,"euler",20261219)
    check_ports(r,a["stats"],a["delivered"],a["arrivals"],h,OBS,END,sham=pop is None)
    q=verify_projection(r,e,links,h,OBS,END,a["arrivals"])
    degree=np.bincount(links[:,0],minlength=2576)
    after=e[:,0]+3000//us-180000//us
    for field,sel in (("pending_contacts",after>=0),("pending_at_stop",after==0)):
        require(int(degree[e[sel,1]].sum())==r["terminal_projection"][field],"pending projection")
    ids,v=inspect_calls(us,name,a,a["call_serial"],r["exposure_delivery"],groups)
    m=inspect_ex(us,name,ids,v,taus.get(pop,1.),a["delivered"],a["arrivals"])
    return dict(receipt=r,events=e,drive=v,projection=q,metrics=m,raw_digest={k:sha256(x.tobytes()).hexdigest()
                for k,x in a.items()},raw_summary=dict(step_us=us,arm=name,target=pop or "none",n_spikes=len(e),
                **m,**q,pending=r["terminal_projection"]["pending_contacts"]))


def numerical_matches(arms,taus):
    errors=[]
    matches=[]
    hist=[]
    for us,group in arms.items():
        h=us/1000
        a=group["io"]
        b=group["io_b"]
        k=120500//us
        x,y=a["drive"],b["drive"]
        require(np.array_equal(x[k:],y[k:]) and not np.array_equal(x[:k],y[:k]),"suffix")
        near(math.fsum(x[:k]),math.fsum(y[:k]),"previous peaks")
        near(math.fsum(x),math.fsum(y),"full peaks")
        u,w=a["metrics"],b["metrics"]
        diff=w["window_native_normalized_ms"]-u["window_native_normalized_ms"]
        expected=w["normalized_early_contribution_ms"]-u["normalized_early_contribution_ms"]
        near(diff,expected,"history component")
        near(u["normalized_within_contribution_ms"],w["normalized_within_contribution_ms"],"new component")
        rows=csv.DictReader((PEER/"history.csv").read_text().splitlines())
        peer,=(r for r in rows if float(r["grid_ms"])==h and float(r["tau_ms"])==1.)
        for x0,label in ((diff,"B_minus_A"),(expected,"history_difference"),
                         (u["window_native_normalized_ms"],"total_A"),(w["window_native_normalized_ms"],"total_B")):
            near(x0,float(peer[label]),"history peer")
        hist.append(dict(step_us=us,shared_positive=int(np.count_nonzero(x[k:])),window_new_peak_nS=math.fsum(x[k:]),
               early_peak_nS=math.fsum(x[:k]),native_A_ms=u["window_native_normalized_ms"],
               native_B_ms=w["window_native_normalized_ms"],B_minus_A_ms=diff,
               history_only_difference_ms=expected,within_only_ms=u["normalized_within_contribution_ms"],
               error_ms=diff-expected))
        measures={}
        for tau in sorted({taus[p] for p in ["MF_L","PC_L",LAT,"Lat_I_NO_L",IO]}):
            for input_name,drive in (("A",x),("B",y)):
                g=trajectory(drive,h,tau)
                for label,start in [("full",0),("tail",160500//us)]:
                    measures[tau,input_name,label]=math.fsum(g[start:])*h/math.fsum(drive)
            for label in ("full","tail"):
                A,B=(measures[tau,recipe,label] for recipe in ("A","B"))
                matched=abs(B-A)<=TOL
                rows=csv.DictReader((PEER/"run_01/comparisons.csv").read_text().splitlines())
                old,=(r for r in rows if float(r["grid_ms"])==h and float(r["tau_ex_ms"])==tau
                      and r["window"]==label)
                require(matched==(old["match_le_1e_minus10"]=="True"),"match classification")
                near(A,float(old["A_norm_ms"]),"alpha A")
                near(B,float(old["B_norm_ms"]),"alpha B")
                matches.append(dict(us=us,tau_ms=tau,scope=label,A_ms=A,B_ms=B,difference_ms=B-A,matched=matched))
        for row in csv.DictReader((PEER/"normalization.csv").read_text().splitlines()):
            if float(row["grid_ms"])!=h:
                continue
            target=row["target"]
            ratios=[measures[taus[target],"A",w]/measures[taus[LAT],"A",w] for w in ("full","tail")]
            optimum=2./sum(ratios)
            residual=max(abs(optimum*r-1) for r in ratios)
            near(residual,float(row["residual_lower_bound_relative"]),"minimax normalization")
            errors.append(dict(us=us,target=target,full_matched_tail_relative=ratios[1]/ratios[0]-1.,
                               minimax_relative=residual))
    return hist,matches,errors


def counts(record,start):
    selected=record["events"]
    selected=selected[selected[:,0]>start]
    return np.bincount(selected[:,1],minlength=2576),selected[:,0].astype(np.int64)*2576+selected[:,1]


def decisions(arms,graph):
    _,groups,_,taus,masks=graph
    fixed=arms[100]
    for group in arms.values():
        for run in group.values():
            for k in ("topology_sha256","effective_cells_sha256","effective_synapses_sha256"):
                require(run["receipt"]["graph"][k]==fixed["sham"]["receipt"]["graph"][k],"different network")
    require(fixed["io"]["raw_digest"]==fixed["io_label"]["raw_digest"],"label changed trajectory")
    def compare_terminal(a,b):
        for name in ("terminal_window","terminal_dose","terminal_projection"):
            require(a["receipt"][name]==b["receipt"][name],"terminal readout changes")
    compare_terminal(fixed["io"],fixed["io_label"])
    for name in ["cfa","cfa_high"]:
        compare_terminal(fixed[name],fixed["sham"])
    negative=[]
    for name,run in fixed.items():
        if name=="sham":
            continue
        target=ARMS[name][1]
        reachable_mask=masks[target]
        def outside(record):
            e=record["events"]
            return e[~reachable_mask[e[:,1]]]
        a,b=outside(fixed["sham"]),outside(run)
        require(a.tobytes()==b.tobytes(),"event change outside structural closure")
        negative.append(dict(arm=name,untouched_addresses=int((~reachable_mask).sum()),
                      events=len(a),outside_digest=gid_digest(a)))
    p=fixed["io"]["drive"]*len(groups[IO])
    q=fixed["cfa_high"]["drive"]*len(groups[CFA])
    g1,g2=trajectory(p,.1,taus[IO]),trajectory(q,.1,taus[CFA])
    peak_delta=near(p,q,"matched group peak")
    trace_delta=near(g1,g2,"matched waveform")
    for k in ("window_area_group_nS_ms","full_area_group_nS_ms","late_area_group_nS_ms"):
        near(fixed["io"]["metrics"][k],fixed["cfa_high"]["metrics"][k],"area")
    contrasts=[]
    interaction=[]
    for us,group in arms.items():
        pairs=[("io","io_b")]
        if us==100:
            pairs+=[("sham",name) for name in fixed if name!="sham"]
            pairs+=[("io","io_label"),("io","cfa_high"),("io","io_high"),("cfa","cfa_high"),
                    ("io","cfa"),("io_high","cfa_high")]
        for window,cut in (("full",0),("suffix",120500//us)):
            complete={k:counts(record,cut) for k,record in group.items()}
            for a,b in pairs:
                ca,ea=complete[a]
                cb,eb=complete[b]
                diff=np.setxor1d(ea,eb,assume_unique=True)
                nc=np.bincount(diff%2576,minlength=2576)
                for pop,ids in groups.items():
                    delta=cb[ids]-ca[ids]
                    contrasts.append(dict(step_us=us,window=window,left=a,right=b,population=pop,
                        n_cells=len(ids),left_events=int(ca[ids].sum()),right_events=int(cb[ids].sum()),
                        right_minus_left=int(delta.sum()),higher=int((delta>0).sum()),lower=int((delta<0).sum()),
                        same_count=int((delta==0).sum()),silent_both=int(((ca[ids]==0)&(cb[ids]==0)).sum()),
                        symmetric_difference=int(nc[ids].sum()),changed_trains=int((nc[ids]>0).sum()),
                        same_count_different_train=int(((delta==0)&(nc[ids]>0)).sum())))
            if us==100:
                def change(name):
                    return complete[name+"_high"][0]-complete[name][0]
                di,dc=change("io"),change("cfa")
                for pop,ids in groups.items():
                    interaction.append(dict(window=window,population=pop,io_change=int(di[ids].sum()),
                        cfa_change=int(dc[ids].sum()),cfa_minus_io=int((dc[ids]-di[ids]).sum()),
                        n_cells=len(ids)))
    return negative,contrasts,interaction,peak_delta,trace_delta


def perturb(graph):
    # Exercise arithmetic guards directly, without relying on file hashes.
    _,groups,_,taus,_=graph
    folder=SOURCE_DATA/"100_io"
    gate=read(folder/"receipt.json")["exposure_delivery"]
    raw=unpack(folder/"raw.npz")
    def calls(a):
        return inspect_calls(100,"io",a,a["call_serial"],gate,groups)
    ids,v=calls(raw)
    trials={}
    for fault in ["address","time","peak","missing","port","event","history"]:
        a={k:x.copy() for k,x in raw.items()}
        try:
            if fault=="history":
                clipped=v.copy()
                clipped[:1205]=0.
                a["delivered"][1,ids,0,2]=math.fsum(trajectory(clipped,.1,taus[IO])[1205:])*.1
                inspect_ex(100,"io",ids,v,taus[IO],a["delivered"],a["arrivals"])
            elif fault=="event":
                a["events"][0,1]+=1
                verify_run(read(folder/"receipt.json"),a["events"],groups,graph[0],.1,OBS,END,"euler",20261219)
            else:
                if fault=="missing":
                    for k in a:
                        if k.startswith("call_"):
                            a[k]=a[k][1:]
                else:
                    key={"address":"gid","time":"tick","peak":"peak","port":"port"}[fault]
                    a["call_"+key][0]+=1
                calls(a)
        except ValueError as exc:
            trials[fault]=dict(rejected=True,reason=str(exc))
        else:
            trials[fault]=dict(rejected=False)
    return trials


def main(out):
    files=verify_inputs(SOURCE_DATA,PIN)
    graph=graph_check()
    arms={}
    for us,cases in GRID.items():
        arms[us]={name:load_run(us,name,graph) for name in cases}
    all_runs=[item["raw_summary"] for group in arms.values() for item in group.values()]
    write_table(out/"runs.csv",all_runs)
    hist,matches,bounds=numerical_matches(arms,graph[3])
    write_table(out/"history.csv",hist)
    write_table(out/"time_matches.csv",matches)
    write_table(out/"scalar_bounds.csv",bounds)
    neg,pairs,inter,peak_delta,trace_delta=decisions(arms,graph)
    write_table(out/"outside.csv",neg)
    write_table(out/"paired.csv",pairs)
    write_table(out/"interactions.csv",inter)
    trials=perturb(graph)
    save(out/"faults.json",trials)
    failed=sum(not row["matched"] for row in matches)
    passed=all(r["rejected"] for r in trials.values()) and len(matches)==30 and failed==9 and len(bounds)==18
    summary=dict(passed=passed,source_files=files,source_sha256=PIN,n_runs=len(all_runs),
        all_calls=sum(r["all_calls"] for r in all_runs),events=sum(r["n_spikes"] for r in all_runs),
        n_paired_rows=len(pairs),n_checked_negative=len(neg),n_faults=len(trials),failed_matches=failed,
        io_cfa_max_peak_delta_nS=peak_delta,io_cfa_max_conductance_delta_nS=trace_delta,
        max_scaled_terminal_error=max(r["max_scaled_error"] for r in all_runs),
        max_abs_history_delta_ms=max(abs(r["error_ms"]) for r in hist),
        interpretation="Audit correctness only. Failed area matches retained. No inference about biological routes.")
    save(out/"receipt.json",dict(context(__file__,BASE/"route_native_protocol.md",
        PEER/"run_01/comparisons.csv",PEER/"normalization.csv",PEER/"history.csv",
        Path(__file__).with_name("network_rescore.py"),Path(__file__).with_name("network_spike_support.py")),
        **summary))
    index(out)
    print(summary)
    return int(not passed)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    raise SystemExit(main(fresh(p.parse_args().output)))
