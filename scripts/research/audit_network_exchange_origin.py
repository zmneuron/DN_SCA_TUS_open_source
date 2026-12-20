"""Retain the independent reviewer's double-sham offset control under the new origin contract."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import (CurrentDrive, NetworkState, build_default_manifest, four_network_exchange_raw,
                                     load_current_waveform, replay_current)
from dn_sca_tus.full_network.cohort import Animal, Cohort, Sample
from dn_sca_tus.full_network.replay import WAVEFORM_COLUMNS
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, npz, save

D = RESEARCH/"cycle_07"
OLD = D/"synaptic_peer"/"exchange.json"


def fixture(folder):
    animals, paths, samples = [], [], []
    for j, stage in enumerate(("train","calibration")):
        name=f"engineering-{j}"
        animals.append(Animal(name,f"litter-{j}",stage,"D_sham","batch"))
        path=folder/(name+".csv")
        paths.append(path)
        with path.open("x",newline="") as h:
            out=csv.writer(h)
            out.writerow(WAVEFORM_COLUMNS)
            for k in range(200):
                out.writerow([name,"Ｃ１","rec","EPSC","D_sham",stage,"engineering","ex_vivo","confirmed",
                              "voltage_clamp",-60.,"outward_positive",0.,20.,.1,k/10.,-300*j-35*int(50<=k<70)])
        samples.append(Sample(f"s{j}",name,"synaptic_current","ex_vivo",hash_file(path),
                              "confirmed","engineering","c1","EPSC"))
    registry=Cohort(tuple(animals),"engineering").register(samples)
    result=[]
    for path,s in zip(paths,samples):
        source=load_current_waveform(path,registry=registry,sample_id=s.sample_id)
        drive=CurrentDrive(replay_current(source,dt_ms=.1,duration_ms=20.), "Lat_E_L",0,
                           registry=registry,sample_id=s.sample_id)
        result.append(NetworkState(s.sample_id,{},{},current_drive=drive))
    return result


def run(folder):
    folder=fresh(folder)
    reference=json.loads(OLD.read_text())["exchange"]
    d,u=fixture(folder)
    def exchange(other, mode):
        return four_network_exchange_raw(build_default_manifest(),duration_ms=20.5,disease_input=d,tus_input=other,
            disease_intrinsic={},tus_intrinsic={},record_inputs=False,comparison_mode=mode)
    checks={}
    failures={}
    for mode in ("same_replay","isolated_synthetic_exposure","paired_treatment"):
        try:
            exchange(u,mode)
            checks[mode]=False
        except ValueError as exc:
            checks[mode]=True
            failures[mode]=str(exc)
    outputs={}
    for mode, other in (("engineering",u),("same_replay",d)):
        out,raws=exchange(other, mode)
        audit=out.input_comparison
        checks[mode+"_bounds"]=not (audit["isolated_synthetic_exposure"] or audit["treatment_inference"]
                                  or audit["paired_animals"]) and audit["both_sham"]
        checks[mode+"_different"]=(not audit["identical_replay"]) == (mode=="engineering")
        if mode=="engineering":
            checks["identity_split"]={"animal_id","split","command_sha256"} <= set(audit["replay_differences"])
        expected=reference["readouts"] if mode=="engineering" else {k:reference["readouts"]["DD"] for k in raws}
        checks[mode+"_counts"]=out.readouts==expected
        target={}
        arrays={}
        for key,raw in raws.items():
            drive=raw["receipt"]["waveform_drive"]
            r=drive["recording"]
            target[key]=int(np.sum(raw["spike_ids"]==drive["gid"]))
            expected_target=reference["states"][key if mode=="engineering" else "DD"]["target_spikes"]
            checks[mode+"_"+key]=(target[key]==expected_target and r["cell_id"]=="c1"
                                 and r["reported_cell_id"]=="Ｃ１" and drive["native_drive_verified"])
            for field in ("spike_ids","spike_times","native_waveform_pA","waveform_refractory_mask"):
                arrays[key+"_"+field]=raw[field]
        outputs[mode]=dict(input_comparison=audit,readouts=out.readouts,target=target,
            delta_input=out.delta_input,delta_intrinsic=out.delta_intrinsic,interaction=out.interaction,
            delta_total=out.delta_total,states=out.state_receipts)
        npz(folder/(mode+".npz"),**arrays)
    report=dict(context(__file__,OLD,D/"exchange_protocol.md"),source="synthetic cross-partition adversarial fixture",
                seed=20261219,dt_ms=.1,exchange_ms=.5,checks=checks,refusals=failures,
                results=outputs,passed=all(checks.values()))
    save(folder/"receipt.json",report)
    index(folder)
    print("checks",len(checks),report["passed"],*(x["readouts"] for x in outputs.values()))
    return int(not report["passed"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    raise SystemExit(run(p.parse_args().output))
