"""End-to-end blinded feature hand-off with invented measurements and a unit-test predictor.

There is no physiological mapping in this fixture. Do not use its arithmetic on animal data.
"""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from dn_sca_tus.full_network.cohort import Custody, unblind_holdout
from dn_sca_tus.full_network.clamp import summary_preprocessing_bytes
from dn_sca_tus.full_network.conditional import (
    FEATURE_HEADER, Channel, freeze_inputs, issue_inputs, prediction_response, seal_predictions,
)
from dn_sca_tus.full_network.measurements import (
    ANIMAL_HEADER, SAMPLE_HEADER, SPIKE_HEADER, SealedSpikeFiles, SpikePolicy, load_registry,
)
from scripts.research.network_artifacts import RESEARCH, ROOT, context, fresh, hash_file, index, save


def digest(text):
    return sha256(text.encode()).hexdigest()


def csvfile(path, fields, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


PREDICTOR = '''import json,sys
packet = json.load(sys.stdin)
assert packet["schema"] == "anonymous-conditional-inputs/3"
for token, row in packet["rows"].items():
    assert set(row) == {"passive.input_resistance", "EPSC.event_rate", "IPSC.event_rate",
                        "EPSC.mean_abs_peak", "IPSC.mean_abs_peak"}
print(json.dumps({token:{"firing_rate_hz":x["EPSC.event_rate"]+x["IPSC.event_rate"]}
                  for token,x in packet["rows"].items()}))
'''


def fixture(folder, *, edit=None):
    """No actual recordings. Both scoring and feature cells have distinct placeholder origins."""
    inputs=fresh(folder/"custodian_inputs")
    sealed=fresh(folder/"sealed")
    algorithms=fresh(folder/"algorithms")
    sources = {
        "code":PREDICTOR,
        "model":"synthetic arithmetic check only, no network prediction",
        "parameters":"no fit or coefficients",
        "preprocessing":summary_preprocessing_bytes().decode(),
    }
    artifacts = {name+"_sha256":text.encode() for name,text in sources.items()}
    for name,text in sources.items():
        with (algorithms/name).open("xb") as f:
            f.write(text.encode())
    pins = {name:sha256(data).hexdigest() for name,data in artifacts.items()}
    policy=SpikePolicy("synthetic","Lat","left","glutamatergic","cell_attached",33.,35.,0.,1000.,
                       digest("no detector synthetic"),sampling_rate_hz=20000.)
    channels=(Channel("EPSC",("event_rate","mean_abs_peak"),1000.,-60.,sampling_rate_hz=20000.),
              Channel("IPSC",("event_rate","mean_abs_peak"),1000.,0.,sampling_rate_hz=20000.),
              Channel("passive",("input_resistance",),1000.,sampling_rate_hz=20000.))
    animals=[]
    samples=[]
    files={}
    outcomes={"held_out":{}, "final_confirmatory":{}}
    # D_TUS and H_sham each appear once per split, no inference.
    for i in range(4):
        owner=f"BLIND-{i}"
        split=("held_out","final_confirmatory")[i//2]
        design=dict(split=split,condition=("D_TUS","H_sham")[i%2])
        common=dict(animal_id=owner,evidence_label="synthetic")
        animals.append(dict(**common,**design,litter_id="fixture-"+str(i),batch_id="synth",
                            aliases_json="[]"))
        for n,ch in enumerate((channels[0],channels[0],channels[0],channels[1],channels[2],None)):
            sample=f"source-{i}-{n}"
            unit=f"cell-{n}"
            original=digest("original "+sample)
            meta=dict(**common,sample_id=sample,preparation="synthetic",identity_status="confirmed",
                      unit_id=unit,original_sha256=original)
            recording=dict(**meta,**design,nucleus="Lat",laterality="left",
                           cell_class="glutamatergic",temperature_C=34)
            if ch is None:
                modality="spontaneous"
                component=""
                times=[[10,30,60,70],[],[25,45,100],[15]][i]
                path=sealed/(sample+".csv")
                csvfile(path,SPIKE_HEADER,[dict(**recording,recording_mode="cell_attached",
                    start_ms=0,stop_ms=1000,time_unit="ms",sampling_rate_hz=20000,valid_duration_ms=1000,
                    detector_sha256=policy.detector_sha256,qc_status="valid",spike_count=len(times),
                    spike_times_ms_json=json.dumps(times))])
                outcomes[split][sample]=path
            else:
                modality,component=ch.pair
                component=component or ""
                mode="voltage_clamp" if component else "current_clamp"
                values={"event_rate":[1,3,20,2,0][n]+i,"mean_abs_peak":10+n,"input_resistance":40+i}
                rows=[dict(**recording,recording_mode=mode,component=component,holding_mV=ch.holding_mV,
                           sampling_rate_hz=ch.sampling_rate_hz,event_count=values["event_rate"] if component else "",
                           iei_sd="sample" if component else "",duration_ms=ch.duration_ms,preprocessing_sha256=pins["preprocessing_sha256"],
                           feature=key,unit=ch.units[key],value=values[key]) for key in ch.features]
                if edit:
                    edit(i,n,rows)
                path=inputs/(sample+".csv")
                csvfile(path,FEATURE_HEADER,rows)
                files[sample]=path
            samples.append(dict(**meta,modality=modality,component=component,source_sha256=hash_file(path)))
    csvfile(folder/"animals.csv",ANIMAL_HEADER,animals)
    csvfile(folder/"samples.csv",SAMPLE_HEADER,samples)
    registry=load_registry(folder/"animals.csv",folder/"samples.csv",evidence_label="synthetic")
    options=dict(measurement_policy=policy,channels=channels,endpoint_names=("firing_rate_hz",),
                 feature_files=files,outcome_files={k:p for f in outcomes.values() for k,p in f.items()},
                 uses=(),seed=20261219,**pins)
    shared=dict(ledger=folder/"ledger",custody=Custody(folder/"private","synthetic"))
    return registry,options,shared,files,artifacts,{s:SealedSpikeFiles(o) for s,o in outcomes.items()}


def execute(packet, artifacts):
    # Only this fixed, local fixture is run. No supplied code or uploaded program is executed.
    if artifacts["code_sha256"]!=PREDICTOR.encode() or digest(PREDICTOR)!=packet["artifacts"]["code_sha256"]:
        raise ValueError("changed predictor")
    output=subprocess.run([sys.executable,"-I","-c",PREDICTOR],input=json.dumps(packet),
                          text=True,check=True,capture_output=True)
    return prediction_response(packet,json.loads(output.stdout),artifacts=artifacts)


def main(folder):
    folder=fresh(folder)
    r,opts,shared,files,artifacts,outcomes=fixture(folder)
    key=freeze_inputs(r,**shared,**opts)
    packet=issue_inputs(r,**shared,plan_sha256=key,files=files)
    save(folder/"outgoing_synthetic.json",packet)
    response=execute(packet,artifacts)
    save(folder/"incoming_synthetic.json",response)
    keys=seal_predictions(r,**shared,plan_sha256=key,response=response)
    reasons=[]
    scores={}
    for j,split in enumerate(("held_out","final_confirmatory")):
        result=unblind_holdout(r,**shared,split=split,freeze_sha256=keys[split],outcomes=outcomes[split])
        score=result["endpoints"]["firing_rate_hz"]
        observed=[row["observed"] for row in score["animals"]]
        predicted=[row["prediction"] for row in score["animals"]]
        if (observed != ([4.,0.],[3.,1.])[j] or predicted != ([5.,7.],[9.,11.])[j]
                or score["mae"] != [4.,8.][j] or result["animal_confirmatory"]
                or result["prediction_type"] != "conditional_on_joint_anonymous_inputs"
                or result["row_independence_verified"] or result["derived_input_lineage_verified"]):
            reasons.append(split)
        scores[split]=dict(observed=observed,predicted=predicted,mae=score["mae"])
    for text in ("D_TUS","H_sham","BLIND-","source-","held_out","final_confirmatory","spike_count"):
        if text in json.dumps(packet):
            reasons.append(text)
    save(folder/"receipt.json",dict(context(__file__,RESEARCH/"cycle_05/protocol.md",
                                     ROOT/"models/full_network/animal_data_templates/conditional.csv"),
           stage="synthetic feature routing and scoring only", raw_animal_files=0, seed=opts["seed"],
           algorithm="unit test sum of two synthetic event rates, no mechanistic mapping",
           model_validated=False, acoustic_prediction=False, external_custody_verified=False,
           independent_os_sandbox=False, plan_sha256=key, freezes=keys,
           scores=scores, failures=reasons, engineering_checks=not reasons))
    index(folder)
    print("synthetic-only",scores,"failures",reasons)
    return int(bool(reasons))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    raise SystemExit(main(parser.parse_args().output))
