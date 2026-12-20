"""Verify MP entry archives using rational gate intersections, raw spikes and stored graph."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import struct
from types import SimpleNamespace
import zipfile

import numpy as np

from dn_sca_tus.full_network.motor import causal_motor_handoff
from scripts.research import network_rescore as audit, network_spike_support as util
from scripts.research import reconstruct_network_ports as analytical
from scripts.research.network_artifacts import RESEARCH, SOURCE, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import compare_optional, require, write_table

OLD = RESEARCH / "cycle_02/smoke_v2"
MOTOR = RESEARCH / "cycle_06/motor_paths_03"
HERE = RESEARCH / "cycle_10"
INPUT = HERE / "entry_01"
PLANS = (HERE/"smoke_protocol.md", HERE/"smoke_protocol_with_motor.md")
DIGESTS = {
    OLD:"92ffc2687eada55c05d6b62b37d2e5106be20c88ed779e4fe468d2c20e824557",
    MOTOR:"2a54d4604b1f61c681f680a7d7c8f77b5f1a2c1532c1106613083789f124fc89",
    INPUT:"c66d6948d45825b029af458b7c9922368d7a189b71a7462c57c7d7df3aa2e9e4",
}
LAT = "Lat_E_L"


def verify_vector(actual, expected, identifier, exact=False):
    require(actual.shape==expected.shape and np.array_equal(np.isnan(actual),np.isnan(expected)), identifier)
    if exact:
        require(np.array_equal(actual,expected,equal_nan=True),identifier)
        return 0.
    mask=~np.isnan(expected)
    errors=np.abs(actual[mask]-expected[mask])/np.maximum(1.,np.abs(expected[mask]))
    high=float(np.max(errors,initial=0))
    require(high<=1e-10, f"{identifier} max scaled error {high}")
    return high


def backend(source=INPUT):
    graph_id,groups,links,edges,paths=audit.read_graph()
    manifest=json.loads((SOURCE/"manifest_v2.json").read_text())
    config=json.loads((SOURCE/"backend/neural_parameters.json").read_text())
    inv=json.loads((source/"backend_inventory.json").read_text())
    require(inv["contract"]["topology_sha256"]==graph_id and inv["pathways"]==paths and
            inv["manifest_sha256"]==hash_file(SOURCE/"manifest_v2.json") and
            inv["parameter_archive_sha256"]==hash_file(source/"backend.npz"),"inventory refs")
    require(inv["population_counts"]=={k:len(v) for k,v in groups.items() if k!="total"} and
            (inv["dynamic_backend_cells"],inv["dynamic_backend_edges"],inv["dynamic_backend_pathways"],
             inv["registered_core_edges"])==(2576,70876,50,46540),"inventory counts")
    with np.load(source/"backend.npz",allow_pickle=False) as net:
        require(np.array_equal(net["edges"],edges),"delay or edge drift")
        fp=net["fp"]
        native=net["paths"]
        candidate=net["candidate"]
        require(sha256(candidate).hexdigest()==manifest["projection_mask_sha256"], "projection identities")
        require(sha256(native.astype("<f8").tobytes()).hexdigest()==inv["contract"]["effective_synapses_sha256"]
                and sha256(fp.astype("<f8").tobytes()).hexdigest()==inv["contract"]["effective_cells_sha256"],
                "effective parameters")
        with zipfile.ZipFile(audit.ARCHIVE) as z, np.load(io.BytesIO(z.read("graph.npz")),allow_pickle=False) as ref:
            require(np.array_equal(net["ip"],ref["ip"]) and np.array_equal(fp,ref["params"]),"cell fields")
    rows=[]
    pairs=SOURCE/"backend/scaffold_edges.npz"
    require(hash_file(pairs)==manifest["pair_archive_sha256"] and
            hash_file(SOURCE/"backend/neural_parameters.json")==manifest["default_parameters_sha256"],
            "backend input files")
    with np.load(pairs,allow_pickle=False) as archive:
        for pid,(p,spec) in enumerate(zip(paths,manifest["pathways"],strict=True)):
            block=edges[edges[:,2]==pid]
            a,b=block[:,0],block[:,1]
            require(len(a)==p["n_edges"]==spec["edge_count"] and p["path_id"]==pid and
                    p["name"]==spec["backend_name"] and p["delay_ms"]==spec["delay_ms"] and
                    np.all(block[:,3]==round(10*p["delay_ms"])) and p["peak_nS"]==spec["peak_nS"] and
                    p["receptor"]==spec["port"] and np.all(block[:,4]==("EX","IN","SLOW","LATIN").index(p["receptor"])),
                    "incorrect pathway parameters")
            for key,column in (("source",a),("target",b)):
                require(spec[key]==p[key] and np.isin(column,groups[p[key]]).all(),"source/target mismatch")
            primary=bool(spec.get("pair_key"))
            release=config["scaffold_paths"][p["name"]][6:] if primary else [0,0,0,1]
            require(np.array_equal(native[pid],[p["peak_nS"], *release]) and
                    [p[k] for k in ("U","tau_rec_ms","tau_fac_ms","initial_x")]==release,
                    "release mismatch")
            if primary:
                data=archive[spec["pair_key"]]
                require(util.gid_digest(data)==spec["pair_sha256"],"registered pair digest")
                shifted=data+np.array([groups[p["source"]][0],groups[p["target"]][0]])
                require(sorted(map(tuple,shifted.tolist()))==sorted(map(tuple,block[:,:2].tolist())),
                        "registered pair multiset")
            rows.append(dict(pid=pid,name=p["name"],source=p["source"],target=p["target"],registered=primary,
                 edges=len(a),n_source=len(np.unique(a)),n_target=len(np.unique(b)),delay_ms=p["delay_ms"],
                 receptor=p["receptor"],peak_nS=p["peak_nS"],self_edges=int(np.count_nonzero(a==b))))
    require(sum(r["edges"] for r in rows if r["registered"])==46540 and
            sum(r["edges"] for r in rows if r["peak_nS"]==0)==inv["zero_weight_addresses"]==448 and
            sum(r["self_edges"] for r in rows)==inv["self_contacts"]==29,"address totals")
    return graph_id,groups,links,rows,SimpleNamespace(mode="MP",cells=range(2576),edges=edges,
                                                      pathways=paths,_fp=fp),inv


def gate_plan(fixture,h):
    step=Q(str(h))
    stop=Q(20)
    require(stop%step==0 and Q(1,2)%step==0,"clock")
    if fixture=="sham":
        start=width=period=0
        intervals=[]
    elif fixture=="legacy_drive":
        start,width,period=Q(0),Q(1,2),Q(1)
        intervals=[(Q(i),Q(i)+width) for i in range(20)]
    elif fixture=="partial_gate":
        start,width,period=Q(7,80),Q(37,32),Q(25,8)
        intervals=[(start+i*period,start+i*period+width) for i in range(7)]
        require(intervals[-1][1]==Q("19.99375"),"last edge")
    else:
        raise ValueError(fixture)
    pulses={}
    active=set()
    for a,b in intervals:
        for tick in range(int(a//step)+1,math.ceil(b/step)+1):
            overlap=min(tick*step,b)-max((tick-1)*step,a)
            require(overlap>0,"no overlap")
            pulses[tick]=pulses.get(tick,Q(0))+overlap
            active.add(int(2*step*(tick-1)))
    last=int(stop/step)
    on=sum(pulses.values(),Q(0))
    require(on==sum(b-a for a,b in intervals),"gate area")
    consumed=on-pulses.get(last,0)
    def centroid(data):
        amount=sum(data.values())
        return float(sum(t*step*y for t,y in data.items())/amount) if amount else None
    values={tick:.005*float(width)/.5 for tick,width in pulses.items()}
    expected=dict(cycle_starts=len(intervals),gate_onsets=len(intervals),on_ms=float(on),active_blocks=len(active),
        effective_blocks=float(on*2), active_time_fraction=float(on/stop),
        continuous_time_centroid_ms=float(sum(b*b-a*a for a,b in intervals)/(2*on)) if on else None,
        scheduled_peak_centroid_ms=centroid(pulses),integrated_peak_centroid_ms=centroid(
            {t:y for t,y in pulses.items() if t<last}),first_arrival_tick=min(pulses,default=None),
        last_arrival_tick=max(pulses,default=None),scheduled_events_per_cell=len(pulses),
        pending_events_per_cell=int(last in pulses),integrated_events_per_cell=len(pulses)-int(last in pulses),
        pending_peak_nS_per_cell=float((on-consumed)/100),scheduled_peak_sum_nS_per_cell=float(on/100),
        integrated_peak_sum_nS_per_cell=float(consumed/100),scheduled_target_count=225 if pulses else 0,
        native_injection_count=225*len(pulses))
    return expected,values


def check_gate(r,h,group):
    gate=r["exposure_delivery"]
    fixture="sham" if r["condition"].endswith("sham") else group
    expected,pulses=gate_plan(fixture,h)
    active=bool(pulses)
    route="direct_lcn" if active else "sham"
    require(gate["route"]==r["tus_route"]==route and gate["native_queue_verified"] and
            gate["complete_block_sequence"] and not gate["biological_validation"] and
            not gate["pressure_calibrated"] and not gate["carrier_resolved"],"gate evidence")
    target=np.arange(1582,1807,dtype="<i4") if active else np.empty(0,dtype="<i4")
    if active:
        phased=fixture=="partial_gate"
        spec=dict(route=route,pressure_pa=500.,carrier_frequency_khz=480.,
                  pulse_repetition_hz=320. if phased else 1000.,duty_cycle=.37 if phased else .5,
                  onset_ms=.0875 if phased else 0.,stop_ms=20. if phased else None,target_population=LAT)
        require(gate["exposure"]==spec and gate["gain_nS_per_pa"]==1e-5,"changed exposure")
    else:
        require(gate["exposure"] is None and gate["gain_nS_per_pa"]==0,"sham drive")
    errors=[]
    for key,value in expected.items():
        if isinstance(value,int) or value is None:
            require(gate[key]==value, f"{key} count/absence")
        else:
            errors.append(compare_optional(gate[key],value))
    digest=sha256(b"".join(struct.pack("<qd",tick,p) for tick,p in pulses.items()))
    spatial=sha256(struct.pack("<dq",h,len(target))+target.tobytes()+digest.digest()).hexdigest()
    require(gate["tick_peak_sha256"]==digest.hexdigest() and
            gate["scheduled_spatial_tick_peak_sha256"]==spatial and
            gate["scheduled_gids_sha256"]==sha256(target.tobytes()).hexdigest(),"scheduled pulse addresses")
    require(r["tus_active_time_fraction"]==r["tus_active_fraction"]==expected["active_time_fraction"]
            and r["tus_active_blocks"]==expected["active_blocks"] and
            r["tus_effective_blocks"]==expected["effective_blocks"],"incorrect headline gate")
    return expected, pulses, max(errors)


def motor_trace(events, motor, step_ticks, stop_block, shift=0):
    out=np.zeros((stop_block+shift,128),dtype="<i4")
    mask=(events[:,1]>=2400)&(events[:,1]<2528)
    for t,gid in events[mask].tolist():
        block=math.ceil(t/step_ticks)-1
        out[block+shift,gid-2400]+=1
    full=out.reshape(-1,4,4,8)
    if not shift:
        require(sha256(full).hexdigest()==motor["units_sha256"] and full.sum()==motor["spike_count"]
                and np.array_equal(full.sum(axis=(0,3)),motor["pools"]),"motor blocks")
    return full[:stop_block], full[stop_block:]


def test_handoff(units, events, motor, step_ticks, blocks, arrays=None):
    sums=[]
    for delay in (0,1):
        expected, tail=motor_trace(events,motor,step_ticks,blocks,delay+1)
        if arrays is not None:
            stream, pending=arrays[f"handoff{delay}"],arrays[f"pending{delay}"]
        else:
            stream,pending=causal_motor_handoff(units,block_ms=.5,additional_delay_ms=.5*delay)
        require(np.array_equal(expected,stream) and np.array_equal(tail,pending) and
                stream.sum()+pending.sum()==units.sum(),"motor handoff")
        sums.append(int(tail.sum()))
    return sums


def positive_control():
    rows=[]
    for path in sorted(MOTOR.glob("*_*.npz")):
        if path.name=="earliest_ticks_by_gid.npz":
            continue
        r=json.loads(path.with_suffix(".json").read_text())
        with np.load(path,allow_pickle=False) as archive:
            events=archive["events"]
        require((r["dt_ms"],r["duration_ms"],r["exchange_ms"])==(.1,500,.5),"old motor clock")
        util.validate_events(events,2576,5000,r["spike_sha256"])
        units,_=motor_trace(events,r["motor_output"],5,1000)
        pending=test_handoff(units,events,r["motor_output"],5,1000)
        rows.append(dict(case=path.stem,spikes=int(units.sum()),pending1=pending[0],pending2=pending[1]))
    require(len(rows)==18 and all(r["spikes"]>0 for r in rows),"missing positive motors")
    return rows


def port_comparison(net, events, arrays, h, start, stop, target, pulses):
    net.dt_ms=h
    expected=np.zeros((2,2576,4,2))
    observed=[]
    channel_id={p["name"]:("EX","IN","SLOW","LATIN").index(p["receptor"]) for p in net.pathways}
    bypath={}
    for name, _, ids, at, weights in analytical.native_arrivals(net,events,stop):
        mask=at>=start
        c=channel_id[name]
        np.add.at(expected[0,:,c,0],ids[mask],1)
        np.add.at(expected[0,:,c,1],ids[mask],weights[mask])
        bypath[name]=dict(full_contact_count=len(ids),window_contact_count=int(mask.sum()),
                          full_peak_nS=math.fsum(weights),window_peak_nS=math.fsum(weights[mask]))
    for p in net.pathways:
        observed.append(dict(path=p["name"], n_edges=p["n_edges"],active_weight=p["peak_nS"]>0,
                      **bypath.get(p["name"],dict(full_contact_count=0,window_contact_count=0,
                                                full_peak_nS=0.,window_peak_nS=0.))))
    actual=[w for t,w in pulses.items() if start<=t<stop]
    expected[1,target,0,0]=len(actual)
    expected[1,target,0,1]=math.fsum(actual)
    arrivals=arrays["arrivals"]
    verify_vector(arrivals[:,:,:,0],expected[:,:,:,0],"premerge integer contacts",True)
    errors=[verify_vector(arrivals[:,:,:,1],expected[:,:,:,1],"premerge peak")]
    extra=(target,pulses) if pulses else None
    graph,_=analytical.port_stats(net,events,stop,start=start)
    external,_=analytical.port_stats(net,np.empty((0,2),dtype=int),stop,start=start,extra=extra)
    merged=analytical.port_stats(net,events,stop,start=start,extra=extra)[0] if pulses else graph
    for name,values,computed in [("graph",arrays["delivered"][0],graph),
                                 ("injected",arrays["delivered"][1],external),
                                 ("merged",arrays["stats"],merged)]:
        verify_vector(values[:,:,[0,3,4,5]],computed[:,:,[0,3,4,5]],name+" bin/tick",True)
        errors.append(verify_vector(values,computed,name+" port"))
    # Evaluate the single-cell injected alpha contribution by direct sample summation as well.
    ages=net._fp[target,7]
    require(np.all(ages==1.2),"changed target tau")
    def tail(tick,w):
        return w*h*math.fsum(((t-tick)*h/1.2)*math.exp(1.-(t-tick)*h/1.2)
                             for t in range(max(start,tick)+1,stop+1))
    area=math.fsum(tail(t,w) for t,w in pulses.items())
    earlier=math.fsum(tail(t,w) for t,w in pulses.items() if t<start)
    errors.append(verify_vector(arrays["delivered"][1,target,0,2],np.full(len(target),area),"alpha history"))
    return dict(external_area_nS_ms_per_target=area,earlier_area_nS_ms_per_target=earlier,
                active_paths_full=len(bypath),active_paths_window=sum(v["window_contact_count"]>0 for v in observed),
                port_error=max(errors)), observed


def endpoints(events,arrays,grouped,h,actual):
    values=audit.complete_scores(events,h,10,20)
    errors=[]
    for metric in audit.SPIKES:
        errors.append(verify_vector(arrays[metric],values[metric],metric,metric in ("spike_count","active_fraction")))
        for pop,gids in grouped.items():
            x=values[metric][gids]
            v=x[np.isfinite(x)]
            n=len(v)
            target=None if not n else math.fsum(v)/(1 if metric=="spike_count" else n)
            require(actual[pop]["n_"+metric]==n and actual[pop]["n_cells"]==len(gids),"population counts")
            if metric=="spike_count":
                require(actual[pop][metric]==target,"population integer spikes")
            errors.append(compare_optional(actual[pop][metric],target))
    return max(errors)


def run(out,source=INPUT,digest=DIGESTS[INPUT]):
    source=source.resolve()
    require(source==INPUT or source not in DIGESTS,"unrelated archived input")
    locks = {OLD:DIGESTS[OLD],MOTOR:DIGESTS[MOTOR],source:digest}
    nfiles={k.name:audit.verify_inputs(k,v) for k,v in locks.items()}
    graph,groups,links,edge_rows,net,inv=backend(source)
    write_table(out/"pathways.csv",edge_rows)
    motor=positive_control()
    write_table(out/"motor.csv",motor)
    smoke=json.loads((source/"smoke_receipts.json").read_text())
    require(smoke["git_base"]==inv["git_base"] and smoke["source_sha256"]==inv["source_sha256"],
            "different entry and inventory revisions")
    require(smoke["all_computed"] and not smoke["failures"] and not smoke["animal_count"]
            and not smoke["biological_validation"], "input batch")
    require(smoke["source_sha256"][str(PLANS[0].relative_to(RESEARCH.parents[1]))]==hash_file(PLANS[0]),
            "pretest plan drift")
    receipts={r["case"]:r for r in smoke["receipts"]}
    require(len(receipts)==len(smoke["receipts"])==18, "unexpected traces")
    rows,paths,pairs=[],[],[]
    for h in (.1,.05,.025):
        reference={}
        with np.load(OLD/f"spikes_dt{h}.npz",allow_pickle=False) as archive:
            old={k:archive[k] for k in archive.files}
        for group,arms in (("legacy_drive",("sham","TUS")),("partial_gate",("TUS",))):
            for code in arms:
                neutral=None
                for status in ("H","D"):
                    condition=status+"_"+code
                    key=f"{group}_{round(h*10000)}_{condition}"
                    row=receipts[key]
                    require(row["case"]==key and row["condition"]==condition,"arm label")
                    require((row["disease_profile"],row["disease_status"])==
                            (("healthy","healthy_reference") if status=="H" else
                             ("SCA_unspecified","unparameterized_neutral")),"unexpected disease status")
                    require(not row["overrides"]["pathways"] and not row["overrides"]["intrinsic"]
                            and row["overrides"]["profile_name"] is None and row["waveform_drive"] is None,
                            "unexpected model changes")
                    for field in ("effective_synapses_sha256","effective_cells_sha256"):
                        require(row["graph"][field]==inv["contract"][field],"effective parameters changed")
                    payload=source/(key+".npz")
                    require(row["archive_sha256"]==hash_file(payload), "wrong array linkage")
                    with np.load(payload,allow_pickle=False) as data:
                        arrays={k:data[k] for k in data.files}
                    ev,arrivals=arrays["events"],arrays["arrivals"]
                    audit.verify_run(row,ev,groups,graph,h,10,20,"euler",20261219)
                    gate,pulses,gate_error=check_gate(row,h,group)
                    audit.check_ports(row,arrays["stats"],arrays["delivered"],arrivals,h,10,20,code=="sham")
                    if group=="legacy_drive":
                        require(np.array_equal(old[condition],ev),"legacy events changed: "+key)
                    if status=="H":
                        neutral=arrays
                        if code=="TUS":
                            reference[group]=arrays
                    else:
                        require(set(neutral)==set(arrays) and
                                all(np.array_equal(neutral[k],v,equal_nan=True) for k,v in arrays.items()),
                                "neutral H/D mismatch")
                        pairs.append(dict(step_ms=h,group=group,arm=code,arrays=len(arrays),equal=True))
                    units,_=motor_trace(ev,row["motor_output"],round(.5/h),40)
                    require(np.array_equal(units,arrays["motor_units"]) and
                            np.array_equal(units.sum(-1),arrays["motor_pools"]),"motor export")
                    pend=test_handoff(units,ev,row["motor_output"],round(.5/h),40,arrays)
                    ports,case_paths=port_comparison(net,ev,arrays,h,round(10/h),round(20/h),groups[LAT],pulses)
                    paths.extend(dict(case=key,**path) for path in case_paths)
                    err=endpoints(ev,arrays,groups,h,row["population_endpoints"])
                    projection=audit.verify_projection(row,ev,links,h,10,20,arrivals)
                    rows.append(dict(case=key,dt_ms=h,n_spikes=len(ev),n_lat=row["population_spike_counts"][LAT],
                          legacy_exact=True if group=="legacy_drive" else None,
                          endpoint_error=err,gate_error=gate_error,motor_spikes=int(units.sum()),
                          pending_motor_one=pend[0],pending_motor_two=pend[1],**gate,**ports,**projection))
        a,b=reference["legacy_drive"],reference["partial_gate"]
        ev1,ev2=a["events"],b["events"]
        differing=len(set(map(tuple,ev1.tolist()))^set(map(tuple,ev2.tolist())))
        print(h,"gate comparison",len(ev1),len(ev2),differing,flush=True)
        pairs.append(dict(step_ms=h,group="gate_events_only",arm="TUS",arrays=1,
                          equal=bool(np.array_equal(ev1,ev2))))
    write_table(out/"checked.csv",rows)
    write_table(out/"arrivals.csv",paths)
    write_table(out/"pairs.csv",pairs)
    summary=dict(context(__file__,analytical.__file__,audit.__file__,util.__file__,*PLANS,
                      *(s/"sha256.json" for s in locks)), input_files=nfiles, source_commit=smoke["git_base"],
            source_fingerprint=digest,
            archived_graph_digest=audit.ARCHIVE_DIGEST, simulations_executed=0,
            independent_of_native_solver=True, motor_handoff_exercised_against_independent_bins=True,
            legacy_event_matches=sum(r["legacy_exact"] is True for r in rows),
            neutral_all_array_matches=sum(r["group"]!="gate_events_only" and r["equal"] for r in pairs),
            trajectories=len(rows), motor_positive_controls=len(motor), max_scaled_error=max(
                r[k] for r in rows for k in ("max_scaled_error","port_error","gate_error","endpoint_error")),
            engineering_checks=True, behavioral_prediction=False, calibrated_acoustics=False)
    save(out/"receipt.json",summary)
    index(out)
    print("entry",len(rows),"legacy",summary["legacy_event_matches"],"neutral",summary["neutral_all_array_matches"],
          "max",summary["max_scaled_error"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--source",type=Path)
    p.add_argument("--sha256")
    args=p.parse_args()
    if (args.source is None)!=(args.sha256 is None):
        p.error("provide --source and --sha256 together")
    if args.source is None:
        run(fresh(args.output))
    else:
        run(fresh(args.output),args.source,args.sha256)
