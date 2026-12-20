"""Read the two frozen observation histories without opening the dynamic backend."""
import argparse
from hashlib import sha256
import math
from pathlib import Path

import numpy as np

from network_artifacts import RESEARCH, context, fresh, index, save
from network_path_activity import coverage, parameters, port_outputs, prepare
from network_rescore import check_ports, read_graph, verify_inputs, verify_projection, verify_run
from network_spike_support import require, score_window, write_table
from check_network_route_history import (ARMS, BASE, CFA, GRID, IO, LAT, PIN, SOURCE_DATA,
                                         graph_check, inspect_ex, near, read, unpack)

DELAYED=BASE/"route_delay_01"
PRIOR=RESEARCH/"cycle_04/routes_01"
PINS={DELAYED:"c131f24d693408ef9cc49a75e303d8a47556857916f3ac51c05e1589ea547382",SOURCE_DATA:PIN,
      PRIOR:"b19db39808103fe1bbbac6e7ae507c1497965b94a1eaeb596d3b5b52d6911167"}
LATE=tuple(name for name in GRID[100] if name!="io_label")
START=20000
END=21800
OBS=21205


def shifted(graph,arm,raw,receipt,early):
    ident,groups,links,taus,masks=graph
    ex=receipt["exposure_delivery"]
    kind,target,mult,recipe=ARMS[arm]
    ids=groups[target] if target else np.empty(0,dtype=int)
    verify_run(receipt,raw["events"],groups,ident,.1,OBS/10,END/10,"euler",20261219)
    require(receipt["disease_profile"]=="SCA_unspecified" and
            receipt["disease_status"]=="unparameterized_neutral" and
            receipt["condition"]==("D_TUS" if target else "D_sham") and
            receipt["waveform_drive"] is None and ex["route"]==kind and
            ex["target_population"]==target and ex["pending_events_per_cell"]==0,"unexpected arm")
    check_ports(receipt,raw["stats"],raw["delivered"],raw["arrivals"],.1,OBS/10,END/10,sham=not target)
    projection=verify_projection(receipt,raw["events"],links,.1,OBS/10,END/10,raw["arrivals"])
    for k in ("call_gid","call_serial","call_port","call_peak"):
        require(raw[k].tobytes()==early[k].tobytes(),"changed injection "+k)
    require(np.array_equal(raw["call_tick"],early["call_tick"]+START),"gate not translated")
    require(len(raw["call_gid"])==ex["native_injection_count"],"native counts")
    if target:
        exposure=ex["exposure"]
        require(exposure["onset_ms"]==2020. and exposure["stop_ms"]==2160.
                and ex["continuous_time_centroid_ms"]==2090. and ex["on_ms"]==120.,"gate")
        tt=raw["call_tick"][::len(ids)]-START
        delivered=np.zeros(1800)
        delivered[tt]=raw["call_peak"][::len(ids)]
        # Only timing column 3 is an absolute time. The other six statistics
        # must be invariant when the identical input is moved as one unit.
        moved=raw["delivered"].copy()
        moved[1,ids,0,3]-=START
        require(np.array_equal(moved[1],early["delivered"][1]),"translated drive source")
        require(np.array_equal(raw["arrivals"][1],early["arrivals"][1]),"translated raw contacts")
        inspect_ex(100,arm,ids,delivered,taus[target],moved,raw["arrivals"])
    number=np.bincount(links[:,0],minlength=2576)
    ticks,gids=raw["events"].T
    pending=int(number[gids[ticks+30>=END]].sum())
    require(pending==receipt["terminal_projection"]["pending_contacts"],"incorrect pending contacts")
    return dict(arm=arm,**projection,pending=pending)


def route_inputs(prefix,us,arm,raw,receipt,groups,edges,paths):
    start=prefix*1000//us
    cut=(prefix*1000+120500)//us
    stop=(prefix*1000+180000)//us
    target=port_outputs()
    result=[]
    for hist in prepare(raw["events"],groups,edges,paths,receipt,parameters()):
        p,pre,post,degree,t,g,peaks,at,port,tau=hist
        relevant=(p["target"]==LAT or (p["source"]==IO and
                     p["target"] in ("PC_L","Lat_I_local_L","Lat_I_NO_L")))
        for window,a in (("full",start),("suffix",cut)):
            if window=="full" and not relevant:
                continue
            status=coverage(hist,us/1000,a,stop,target if window=="suffix" else None)
            if relevant:
                keep=(degree[g]>0)&(peaks>0)&(at>=a)&(at<stop)
                payload=np.column_stack((at[keep]-start,g[keep],peaks[keep])).astype("<f8")
                require(int(degree[g[keep]].sum())==status["contacts"],"active contacts")
                result.append(dict(prefix_ms=prefix,step_us=us,arm=arm,window=window,
                    positive_source_train_sha256=sha256(payload.tobytes()).hexdigest(),**status))
    hits,alpha=target
    actual=raw["arrivals"][0]
    require(np.array_equal(hits[:,:,0],actual[:,:,0]),"positive contact mismatch")
    require(np.array_equal(hits[:,:,1]>0,actual[:,:,1]>0),"zero versus positive peak")
    scale=np.maximum(1.,np.abs(hits[:,:,1]))
    err=float(np.max(np.abs(hits[:,:,1]-actual[:,:,1])/scale))
    require(err<=1.e-10,"independent raw port reconstruction")
    merged=raw["delivered"][0,:,:,1]
    require(np.array_equal(alpha[:,:,0]>0,merged>0),"delivered zero versus positive")
    merged_err=float(np.max(np.abs(merged-alpha[:,:,0])/np.maximum(1.,np.abs(alpha[:,:,0]))))
    require(merged_err<=1.e-10,"independent graph peak reconstruction")
    return result,dict(prefix_ms=prefix,step_us=us,arm=arm,contacts=int(hits[:,:,0].sum()),
        raw_peak_error=err,delivered_peak_error=merged_err)


def endpoint_summary(prefix,us,arms,groups):
    single=[]
    pairs=[]
    for window,offset in (("full",0),("suffix",120500)):
        start=(prefix*1000+offset)//us
        stop=(prefix*1000+180000)//us
        records={}
        ids_by={}
        for arm,e in arms.items():
            row=score_window(e,2576,start,stop,us/1000)
            part=e[(e[:,0]>start)&(e[:,0]<=stop)]
            ids_by[arm]=part[:,0].astype(np.int64)*2576+part[:,1]
            records[arm]=row
            for pop,gids in groups.items():
                counts=row["spike_count"][gids]
                relevant=part[np.isin(part[:,1],gids),0]
                single.append(dict(prefix_ms=prefix,step_us=us,arm=arm,window=window,population=pop,
                    cells=len(gids),active=int((counts>0).sum()),eligible=int((counts>=3).sum()),
                    spikes=int(counts.sum()),first_tick=int(relevant.min()) if len(relevant) else None,
                    last_tick=int(relevant.max()) if len(relevant) else None))
        contrasts=[("io","io_b")]
        if us==100:
            contrasts+=[("sham",k) for k in arms if k!="sham"]
            contrasts+=[("io","cfa_high"),("cfa","cfa_high"),("io","io_high"),
                        ("io","cfa"),("io_high","cfa_high")]
        for a,b in contrasts:
            ca,cb=records[a],records[b]
            join=np.setxor1d(ids_by[a],ids_by[b],assume_unique=True)
            diff=np.bincount(join%2576,minlength=2576)
            for pop,gids in groups.items():
                common=gids[(ca["spike_count"][gids]>=3)&(cb["spike_count"][gids]>=3)]
                def difference(metric):
                    return math.fsum(cb[metric][common]-ca[metric][common])/len(common) if len(common) else None
                deltas=cb["spike_count"][gids]-ca["spike_count"][gids]
                pairs.append(dict(prefix_ms=prefix,step_us=us,window=window,population=pop,left=a,right=b,
                    cells=len(gids),right_minus_left=int(deltas.sum()),higher=int((deltas>0).sum()),
                    lower=int((deltas<0).sum()),symmetric_difference=int(diff[gids].sum()),
                    changed_trains=int((diff[gids]>0).sum()),common_eligible=len(common),
                    common_sha256=sha256(common.astype("<i4").tobytes()).hexdigest(),
                    isi_cv_difference=difference("isi_cv"),cv2_difference=difference("cv2")))
    return single,pairs


def main(out):
    files={p.name:verify_inputs(p,pin) for p,pin in PINS.items()}
    graph=graph_check()
    identity,groups,_,edges,paths=read_graph()
    cache=unpack(PRIOR/"s20261219.npz")["sham"]
    old=cache[cache[:,0]<=END]
    raw_rows=[]
    errors=[]
    metrics=[]
    pairs=[]
    headers=[]
    matches=[]
    for prefix,folder,grid in [(0,SOURCE_DATA,GRID),(2000,DELAYED,{100:LATE})]:
        for us,names in grid.items():
            arms={}
            for name in names:
                tag=f"{us:03d}_{name}"
                raw=unpack(folder/tag/"raw.npz")
                receipt=read(folder/tag/"receipt.json")
                e=raw["events"]
                arms[name]=e
                if prefix:
                    prior=unpack(SOURCE_DATA/tag/"raw.npz")
                    headers.append(shifted(graph,name,raw,receipt,prior))
                    historical=e[e[:,0]<=START]
                    reference=arms["sham"]
                    same=historical.tobytes()==reference[reference[:,0]<=START].tobytes()
                    require(same,"pre-exposure sequences differ")
                    negatives=None
                    if name=="sham":
                        sham=receipt
                    else:
                        mask=graph[-1][ARMS[name][1]]
                        negatives=int((~mask).sum())
                        require(e[~mask[e[:,1]]].tobytes()==reference[~mask[reference[:,1]]].tobytes(),
                                "changed events at unreachable addresses")
                    if name in ("cfa","cfa_high"):
                        require(all(sham[k]==receipt[k] for k in
                            ("terminal_projection","terminal_dose","terminal_window")),"changed Lat projection")
                    matches.append(dict(arm=name,same_prefix=same,common_spikes=len(historical),
                        old_prefix_equal=historical.tobytes()==old[old[:,0]<=START].tobytes(),
                        old_sham_complete_equal=e.tobytes()==old.tobytes() if name=="sham" else None,
                        unaffected=negatives))
                rows,err=route_inputs(prefix,us,name,raw,receipt,groups,edges,paths)
                raw_rows.extend(rows)
                errors.append(err)
                print(prefix,tag,err["contacts"],err["raw_peak_error"],flush=True)
            single,changes=endpoint_summary(prefix,us,arms,groups)
            metrics.extend(single)
            pairs.extend(changes)
    for key,rows in (("paths",raw_rows),("graph_error",errors),("readout",metrics),("paired",pairs),
                     ("projection",headers),("prefix",matches)):
        write_table(out/(key+".csv"),rows)
    lat=[r for r in metrics if r["population"]==LAT and r["window"]=="suffix"]
    active={str(d):[r["active"] for r in lat if r["prefix_ms"]==d] for d in (0,2000)}
    require(len(errors)==23 and len(headers)==9 and len(matches)==9,"arm coverage")
    summary=dict(verification_passed=True,arms=len(errors),graph_contacts=sum(x["contacts"] for x in errors),
        max_scaled_peak_error=max(max(x["raw_peak_error"],x["delivered_peak_error"]) for x in errors),
        max_terminal_error=max(x["max_scaled_error"] for x in headers),lat_suffix_active=active,
        historical_prefix_equal=all(r["old_prefix_equal"] for r in matches),
        historical_sham_equal=next(r["old_sham_complete_equal"] for r in matches if r["arm"]=="sham"),
        source_rows=len(raw_rows),paired_rows=len(pairs),scope="Two pre-exposure histories, not independent animals",
        inter_sample_generalization_verified=False)
    save(out/"receipt.json",dict(context(__file__,BASE/"route_onset_protocol.md",
        *(Path(__file__).with_name(k+".py") for k in ("check_network_route_history","network_rescore",
                                                      "network_spike_support","network_path_activity"))),
        **summary,pins={str(p.relative_to(RESEARCH)):v for p,v in PINS.items()},files=files))
    index(out)
    print(summary)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    main(fresh(p.parse_args().output))
