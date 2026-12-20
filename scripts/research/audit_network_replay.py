"""Quantify signed voltage-clamp replay with rational overlaps and isolated membrane checks."""
from __future__ import annotations

import argparse
import csv
from dataclasses import replace
from fractions import Fraction as Q
from hashlib import sha256
import math
from pathlib import Path

import numpy as np
from dn_sca_tus.full_network import (CurrentDrive,FullNetworkRunner,NetworkState,SynapticEvent,
    SynapticEventTable,build_default_manifest,four_network_exchange_raw,load_current_waveform,
    make_synthetic_waveform,replay_current,synthesize_events)
from dn_sca_tus.full_network.replay import WAVEFORM_COLUMNS
from scripts.research.network_artifacts import RESEARCH,context,fresh,hash_file,index,npz,save

REG=RESEARCH/"replay/preregistration.md"
NATIVE=RESEARCH/"cycle_03/protocol.md"
SEED=20261219
DT=(.1,.05,.025,.035)
MAP={"SYN-01":"train"}


def interval_means(values,sample,offset,duration,dt):
    """Independent piecewise constant overlap arithmetic, with no model helper."""
    sample,offset,duration,dt=(Q(str(v)) for v in (sample,offset,duration,dt))
    result=[]
    for j in range(int(duration/dt)):
        a=offset+dt*j
        b=a+dt
        integral=Q(0)
        for k in range(int(a//sample),math.ceil(b/sample)):
            span=min(b,(k+1)*sample)-max(a,k*sample)
            integral+=Q(str(float(values[k])))*span
        result.append(float(integral/dt))
    return np.array(result)


def fixture(data,sample,receptor="EPSC"):
    return make_synthetic_waveform(data,sample_interval_ms=sample,animal_id="SYN-01",cell_id="SYN-c",
                                  recording_id="SYN-r",receptor=receptor,holding_mV=-60.)


def write_wave(path,values):
    record=dict(animal_id="SYN-01",cell_id="SYN-c",recording_id="SYN-r",receptor="EPSC",
                condition="D_sham",split="train",evidence_label="synthetic",preparation="synthetic",
                identity_status="confirmed",clamp_mode="voltage_clamp",holding_mV=-60.,
                sign_convention="outward_positive",record_start_ms=0.,record_stop_ms=.9,sample_interval_ms=.03)
    with path.open("x",newline="") as handle:
        writer=csv.DictWriter(handle,fieldnames=WAVEFORM_COLUMNS,lineterminator="\n")
        writer.writeheader()
        for i,value in enumerate(values):
            writer.writerow(dict(record,time_ms=i*.03,current_pA=float(value)))


def samples(folder,store):
    rnd=np.random.default_rng(SEED)
    current=rnd.normal(0,20.,30)
    path=folder/"synthetic_trace.csv"
    write_wave(path,current)
    example=load_current_waveform(path,animal_splits=MAP)
    if example.source_sha256!=hash_file(path):
        raise ValueError("raw digest")
    grid={"constant":fixture(np.full(25,12.),.03), "zero":fixture(np.zeros(90),.01),
          "biphasic":fixture([10.,20.,-30.,0.]*10,.02,"IPSC"),
          "narrow":fixture([0.]*108+[1000.]+[0.]*891,.001),
          "offset":example,"fast":fixture(rnd.uniform(-5,5,200),.004)}
    rows=[]
    for key,w in grid.items():
        offset=.013 if key=="offset" else 0.
        store[key+"_samples"]=w.current_pA
        for dt in DT:
            replay=replay_current(w,dt_ms=dt,duration_ms=.7,start_ms=offset)
            direct=interval_means(w.current_pA,w.sample_interval_ms,offset,.7,dt)
            repeat=replay_current(w,dt_ms=dt,duration_ms=.7,start_ms=offset)
            err=float(np.max(np.abs(direct-replay.mean_current_pA)))
            charge=abs(replay.charge_pA_ms-math.fsum(direct)*dt)
            valid=(err<=1e-9 and charge<=1e-9 and replay.replay_sha256==repeat.replay_sha256 and
                   np.array_equal(replay.mean_current_pA,repeat.mean_current_pA))
            store[f"{key}_{dt}"]=replay.mean_current_pA
            rows.append(dict(case=key,**replay.receipt(),max_error_pA=err,charge_error_pA_ms=charge,passed=valid))
    return rows


def make_events(times,peaks):
    return SynapticEventTable(tuple(SynapticEvent("SYN-01","SYN-c",t,p,1/(2*math.log(2)),1/math.log(2),
           "EPSC","synthetic","synthetic","SYN-r","train","D_sham",0.,20.) for t,p in zip(times,peaks)),
           "synthetic","synthetic","synthetic")


def synth(events):
    return synthesize_events(events,animal_splits=MAP,sample_interval_ms=.01,duration_ms=20.,
                             holding_mV=-60.,polarity=-1)


def event_controls(store):
    times=np.array([.1,.3,.7,4.2,8.5,14.3,19.])
    peaks=np.array([50.,28.,24.,43.,26.,29.,32.])
    source=make_events(times,peaks)
    shuffled=np.r_[times[0],times[0]+np.cumsum(np.random.default_rng(SEED).permutation(np.diff(times)))]
    shuffled=np.round(shuffled,8)
    changed=make_events(shuffled,peaks)
    reference=synth(source)
    permuted=synth(changed)
    factor=reference.charge_pA_ms/permuted.charge_pA_ms
    equalized=make_events(shuffled,peaks*factor)
    matched=synth(equalized)
    single=synth(make_events([.1],[50.]))
    summed=sum((synth(replace(source,events=(e,))).current_pA for e in source.events))
    error=abs(single.current_pA[110]+50.)
    superposition=float(np.max(np.abs(reference.current_pA-summed)))
    valid=bool(error<=1e-9 and superposition<=1e-9 and np.all(single.current_pA[:11]==0.)
               and reference.event_count==matched.event_count
               and abs(reference.charge_pA_ms-matched.charge_pA_ms)<=1e-9
               and not np.array_equal(matched.current_pA,reference.current_pA))
    controls={}
    for name,w in (("source",reference),("permuted",permuted),("equal_charge",matched)):
        store[name]=w.current_pA
        controls[name]=dict(charge_pA_ms=w.charge_pA_ms,n=w.event_count,sha256=w.waveform_sha256,
                            digest=w.source_sha256)
    return dict(passed=valid,source_times=times.tolist(),shuffled_times=shuffled.tolist(),
                peak_error_pA=float(error),linear_error_pA=superposition,
                equal_charge_amplitude_multiplier=factor,fixtures=controls,
                assumption="synthetic exponential time constants; zero prehistory; finite left-sample charge"),reference,matched


def membrane(w,dt,store):
    m=build_default_manifest()
    runner=FullNetworkRunner(m,seed=SEED,dt_ms=dt,exchange_ms=dt)
    net=runner._backend({p.backend_name:0. for p in m.pathways},
                         {"Lat_E_L":{"init_mV":-65.,"bias_pA":0.}})
    try:
        rep=replay_current(w,dt_ms=dt,duration_ms=20.)
        drive=CurrentDrive(rep,"Lat_E_L",0)
        gid,trace,info=drive.plan(net,"D_sham",20.+dt)
        values=interval_means(w.current_pA,w.sample_interval_ms,0.,20.,dt)
        command=np.r_[0.,-values]
        v=-65.
        expected=[]; observed=[]
        for value,sent in zip(command,trace):
            net.advance(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4),step_current_pA=(gid,[sent]))
            v=(v+65.)*(1-dt*7.1/142.)-65.+value*dt/142.
            expected.append(v)
            observed.append(net.state(gid)["V_mV"])
        max_abs=float(np.max(np.abs(np.subtract(observed,expected))))
        off_target=net.state(gid+1)["V_mV"]
        charge=net.waveform_charge()
        store[f"V_{dt}"]=np.asarray(observed)
        delivery_error=abs(charge["applied_inward_pA_ms"]+rep.charge_pA_ms)
        return dict(dt_ms=dt,max_abs_mV=max_abs,charge_error_pA_ms=delivery_error,off_target_mV=off_target,
                    pending_ticks=info["pending_ticks"],observed_charge=charge,
                    passed=bool(max_abs<=1e-10 and off_target==-65. and observed[0]==-65.
                           and delivery_error<=1e-9 and info["pending_ticks"]==0 and
                           charge["refractory_excluded_absolute_pA_ms"]==0.))
    finally:
        net.close()


def faults(w):
    event=make_events([.5],[10.]).events[0]
    tbl=make_events([.5],[10.])
    tests=dict(
        out_of_bounds=lambda:replay_current(w,dt_ms=.1,start_ms=.1,duration_ms=20.),
        partial_bin=lambda:replay_current(w,dt_ms=.1,duration_ms=.12),
        tamper=lambda:replace(w,waveform_sha256="0"*64).validate(),
        sign=lambda:replace(w,sign_convention="inward_positive").validate(),
        held_out=lambda:replace(w,split="held_out").validate(),
        dose_group=lambda:replace(w,condition="D_TUS").validate(),
        unknown_identity=lambda:replace(w,identity_status="unconfirmed").validate(),
        duplicate=lambda:synth(replace(tbl,events=(event,event))),
        mixed=lambda:synth(replace(tbl,events=(event,replace(event,recording_id="other",event_time_ms=1.)))),
        bad_kinetics=lambda:synth(replace(tbl,events=(replace(event,decay_ms=.1),))),
        false_evidence=lambda:replace(w,evidence_label="animal").validate(),
        nonfinite=lambda:fixture([1.,np.nan],.1))
    rows=[]
    for name,test in tests.items():
        try:
            test()
        except ValueError as e:
            rows.append(dict(fault=name,passed=True,error=str(e)))
        else:
            rows.append(dict(fault=name,passed=False))
    return rows


def run(folder):
    folder=fresh(folder)
    config=context(__file__,REG,NATIVE)
    store={}
    sampled=samples(folder,store)
    controls,w,matched=event_controls(store)
    membrane_tests=[membrane(w,dt,store) for dt in DT[:3]]
    rejected=faults(w)
    drives=[CurrentDrive(replay_current(x,dt_ms=.1,duration_ms=20.),"Lat_E_L",0) for x in (w,matched)]
    result,raws=four_network_exchange_raw(build_default_manifest(),seed=SEED,duration_ms=20.5,
        disease_input=NetworkState("D",{},{},current_drive=drives[0]),
        tus_input=NetworkState("U",{},{},current_drive=drives[1]),
        disease_intrinsic={},tus_intrinsic={"Lat_E_L":{"bias_pA":190.}},record_inputs=True)
    commands={key:raw["receipt"]["waveform_drive"] for key,raw in raws.items()}
    axis=(commands["DD"]["command_sha256"]==commands["DU"]["command_sha256"] and
          commands["UD"]["command_sha256"]==commands["UU"]["command_sha256"] and
          commands["DD"]["command_sha256"]!=commands["UD"]["command_sha256"])
    save(folder/"exchange.json",result.to_dict())
    npz(folder/"traces.npz",**store)
    valid=axis and all(row["passed"] for row in [*sampled,controls,*membrane_tests,*rejected])
    report=dict(config,seed=SEED,passed=valid,samples=sampled,synthetic_events=controls,
                membrane=membrane_tests,faults=rejected,commands=commands,exchange_axis=axis,
                validation_scope="Synthetic polarity, charge, time and address checks only. No anatomical assignment.")
    save(folder/"receipt.json",report)
    index(folder)
    print("samples",len(sampled),"max pA error",max(r["max_error_pA"] for r in sampled),
          "V error",max(r["max_abs_mV"] for r in membrane_tests),"faults",len(rejected),"pass",valid)
    return int(not valid)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    raise SystemExit(run(p.parse_args().output))
