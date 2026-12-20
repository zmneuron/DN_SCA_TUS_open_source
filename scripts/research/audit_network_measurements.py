"""Exhaustive synthetic timing and single-disclosure measurement check. No animal inputs."""
from __future__ import annotations

import argparse
from csv import DictWriter
from hashlib import sha256
import json
from math import fsum, sqrt
from pathlib import Path
from fractions import Fraction

import numpy as np

from dn_sca_tus.full_network.cohort import Custody, Prediction, freeze_holdout, unblind_holdout
from dn_sca_tus.full_network.endpoints import cell_endpoints
from dn_sca_tus.full_network.measurements import (
    ANIMAL_HEADER, SAMPLE_HEADER, SPIKE_HEADER, SPIKE_UNITS, SealedSpikeFiles, SpikePolicy, load_registry,
)
from scripts.research.network_artifacts import RESEARCH, ROOT, context, fresh, hash_file, index, save

TICKS = (1, 2000, 2001, 2002, 4001, 8001, 18000, 20000)  # 20 samples/ms, 1..20,000 inclusive


def digest(text):
    return sha256(text.encode()).hexdigest()


def table(path, columns, rows):
    with path.open("x", encoding="utf-8", newline="") as out:
        writer=DictWriter(out,fieldnames=columns,lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def reference(t):
    """Integer ticks and exact sums. No imported endpoint arithmetic."""
    intervals=[b-a for a,b in zip(t,t[1:])]
    n=len(intervals)
    result={"firing_rate_hz":len(t), "isi_cv":None, "cv2":None,
            "long_pause_fraction":None,"long_pause_time_fraction":None}
    if n:
        long=[gap for gap in intervals if gap>2000]
        result["long_pause_fraction"]=len(long)/n
        result["long_pause_time_fraction"]=sum(long)/sum(intervals)
    if n>=2:
        # sample s.d. divided by mean via the first and second integer sums
        s=sum(intervals)
        result["isi_cv"]=sqrt(n*(n*sum(i*i for i in intervals)-s*s)/((n-1)*s*s))
        result["cv2"]=float(sum(Fraction(2*abs(a-b),a+b)
                                for a,b in zip(intervals,intervals[1:]))/(n-1))
    return result


def main(folder):
    folder=fresh(folder)
    fixture=fresh(folder/"synthetic")
    paths, samples, animals, expected, events = {}, [], [], {}, []
    detector=digest("time list only, no detector")
    for mask in range(1<<len(TICKS)):
        t=[tick for i,tick in enumerate(TICKS) if mask & (1<<i)]
        events.extend((tick,mask) for tick in t)
        animal=f"SIM-{mask:03d}"
        sample=f"test-{mask:03d}"
        condition=("H_sham","H_TUS","D_sham","D_TUS")[mask%4]
        common=dict(animal_id=animal,evidence_label="synthetic")
        design=dict(split="held_out",condition=condition)
        animals.append(dict(**common,**design,litter_id="fixture-"+str(mask),batch_id="synthetic",
                            aliases_json="[]"))
        meta=dict(**common,sample_id=sample,preparation="synthetic",identity_status="confirmed",
                  unit_id="sim-cell",original_sha256=digest(f"placeholder {mask}"))
        expected[animal]=reference(t)
        row=dict(**meta,**design,nucleus="Lat",laterality="left",cell_class="glutamatergic",
                 recording_mode="cell_attached",temperature_C=34,start_ms=0,stop_ms=1000,
                 time_unit="ms",sampling_rate_hz=20000,valid_duration_ms=1000,detector_sha256=detector,
                 qc_status="valid",spike_count=len(t),spike_times_ms_json=json.dumps([tick/20 for tick in t]))
        paths[sample]=fixture/(sample+".csv")
        table(paths[sample], SPIKE_HEADER, [row])
        samples.append(dict(**meta,modality="spontaneous",component="",source_sha256=hash_file(paths[sample])))
    table(fixture/"animals.csv",ANIMAL_HEADER,animals)
    table(fixture/"samples.csv",SAMPLE_HEADER,samples)
    registry=load_registry(fixture/"animals.csv",fixture/"samples.csv",evidence_label="synthetic")
    policy=SpikePolicy("synthetic","Lat","left","glutamatergic","cell_attached",33.,35.,0.,1000.,detector,sampling_rate_hz=20000.)
    args=dict(ledger=folder/"ledger", split="held_out",custody=Custody(folder/"protected","file-tests"))
    key=freeze_holdout(registry,**args,model_sha256=digest("constant zero synthetic comparator"),
               preprocessing_sha256=digest("none"),measurement_policy=policy,uses=(),endpoints=policy.endpoints(),
               sealed_files=SealedSpikeFiles(paths),
               predictions=[Prediction(a.animal_id,k,0.) for a in registry.cohort.animals for k in SPIKE_UNITS])
    scores=unblind_holdout(registry,**args,freeze_sha256=key,outcomes=SealedSpikeFiles(paths))["endpoints"]
    ordered=sorted(events)
    cells=cell_endpoints(dict(n_cells=len(animals),receipt={"dt_ms":.05},duration_ms=1000.,
                              spike_times=np.array([t/20 for t,_ in ordered]),
                              spike_ids=np.array([gid for _,gid in ordered])))
    failures=[]
    checks=[]
    for name,metric in scores.items():
        errors=[0.]
        values=[]
        for i,row in enumerate(metric["animals"]):
            key=row["animal_id"]
            a=expected[key][name]
            b=row["observed"]
            c=float(cells[name][i]) if np.isfinite(cells[name][i]) else None
            checks.append(dict(mask=i,metric=name,formula=a,file=b,network=c))
            if a is not None:
                values.append(a)
            if (b is None)!=(a is None) or (c is None)!=(a is None) or row["n_eligible"]!=int(a is not None):
                failures.append((i,name,"missing"))
            elif a is not None:
                errors.extend([abs(a-b),abs(a-c)])
        if max(errors)>1.e-10 or metric["n_estimable"]!=len(values) or abs(metric["mae"]-fsum(values)/len(values))>1.e-10:
            failures.append((None,name,"aggregate"))
        expected.setdefault("_results",{})[name]=dict(defined=len(values),missing=len(animals)-len(values),
                                              max_abs_error=max(errors),mae_against_zero=metric["mae"])
    table(folder/"checks.csv",("mask","metric","formula","file","network"),checks)
    save(folder/"receipt.json",dict(context(__file__,RESEARCH/"cycle_05/protocol.md",
                          *(ROOT/"models/full_network/animal_data_templates").glob("*.csv")),
        data_origin="synthetic timing subsets, no detected animal recordings",seed=None,
        simulated_roster_size=len(animals),tick_ms=.05,candidate_ticks=TICKS,
        metrics=expected["_results"],failures=failures,engineering_checks=not failures))
    index(folder)
    print(len(checks),"three-way scalar comparisons",expected["_results"],"failures",failures[:8])
    return int(bool(failures))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    raise SystemExit(main(p.parse_args().output))
