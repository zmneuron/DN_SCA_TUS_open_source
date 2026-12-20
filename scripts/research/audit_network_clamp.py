"""Synthetic custodian-side waveform fixtures, isolated predictor and independent checks."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from dn_sca_tus.full_network.clamp import ClampRule, preprocessing_bytes
from dn_sca_tus.full_network.cohort import unblind_holdout
from dn_sca_tus.full_network.conditional import (
    Channel, FEATURE_HEADER, freeze_inputs, issue_inputs, prediction_response, seal_predictions,
)
from dn_sca_tus.full_network.custody import Custody
from dn_sca_tus.full_network.measurements import (
    ANIMAL_HEADER, SAMPLE_HEADER, SPIKE_HEADER, SealedSpikeFiles, SpikePolicy, load_registry,
)
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save
from scripts.research.audit_network_conditional import csvfile, digest

D=RESEARCH/"cycle_07"
FEATURES=("event_rate","mean_abs_peak","mean_abs_charge")
# The example is deliberately a unit check. No disease or treatment model is exercised.
PREDICTOR="""import json,sys
packet=json.load(sys.stdin)
assert packet["verified_origin"] is None and not packet["biological_validation"]
print(json.dumps({token:{"firing_rate_hz":row["EPSC.event_rate"]}
                  for token,row in packet["rows"].items()}))
"""


def make_rule(name):
    return ClampRule(component=name, polarity=-1 if name=="EPSC" else 1,
                     reversal_mV=0. if name=="EPSC" else -75., threshold_pA=10.,
                     baseline_samples=20, min_width_samples=2, min_gap_samples=2,
                     max_series_MOhm=15., max_series_change_fraction=.2,
                     max_uncompensated_error_mV=1., acquisition_filter_sha256=digest("fixture filter only"))


def fixture(folder, *, edit=None, features=FEATURES, duration_ms=100., events=True, epsc_holding_mV=-60.):
    """One invented animal per condition and split. Origins are synthetic in every file."""
    raw_dir=fresh(folder/"originals")
    inputs=fresh(folder/"summaries")
    sealed=fresh(folder/"sealed")
    algorithms=fresh(folder/"algorithms")
    channels=tuple(Channel(c,features,duration_ms,h,sampling_rate_hz=10000.)
                   for c,h in (("EPSC",epsc_holding_mV),("IPSC",0.)))
    rules=tuple(make_rule(c.name) for c in channels)
    policy=SpikePolicy("synthetic","Lat","left","glutamatergic","cell_attached",33.,35.,0.,1000.,
                       digest("outcome fixture"),sampling_rate_hz=20000.)
    artifacts={}
    for key,data in dict(code=PREDICTOR.encode(), parameters=b"no fit", model=b"arithmetic only",
                         preprocessing=preprocessing_bytes(channels,rules)).items():
        artifacts[key+"_sha256"]=data
        with (algorithms/key).open("xb") as f:
            f.write(data)
    pins={k:sha256(data).hexdigest() for k,data in artifacts.items()}
    people=[]; samples=[]; files={}; originals={}; outcomes={"held_out":{},"final_confirmatory":{}}
    for i in range(4):
        owner=f"CLAMP-MOUSE-{i}"
        split=("held_out","final_confirmatory")[i//2]
        design=dict(split=split,condition=("H_sham","D_TUS")[i%2])
        common=dict(animal_id=owner,evidence_label="synthetic")
        people.append(dict(**common,**design,litter_id=f"CLAMP-LITTER-{i}",batch_id="test",aliases_json="[]"))
        for j,ch in enumerate((*channels,None)):
            sid=f"fixture-{i}-{j}"
            meta=dict(**common,sample_id=sid,preparation="synthetic",identity_status="confirmed",unit_id=f"c{j}")
            record=dict(**meta,**design,nucleus="Lat",laterality="left",cell_class="glutamatergic",temperature_C=34.)
            if ch is None:
                component=""; modality="spontaneous"
                path=sealed/(sid+".csv")
                original=digest("hypothetical outcome "+sid)
                times=[10.,20.,35.]
                csvfile(path,SPIKE_HEADER,[dict(**record,recording_mode="cell_attached",valid_duration_ms=1000.,
                    start_ms=0.,stop_ms=1000.,time_unit="ms",sampling_rate_hz=20000.,
                    detector_sha256=policy.detector_sha256,original_sha256=original,qc_status="valid",
                    spike_count=len(times),spike_times_ms_json=json.dumps(times))])
                outcomes[split][sid]=path
            else:
                modality,component=ch.pair
                rule=rules[j]
                n=int(duration_ms*10)
                offset=rule.baseline_samples
                polarity=rule.polarity
                # Distinct blank captures remain eventless without duplicating an entire file.
                base=1.5+i+(0.25*j if not events else 0.)
                values=[base]*(offset+n)
                if events:
                    for a,amp in [(100,20.),(500,35.)]:
                        values[offset+a:offset+a+10]=[base+polarity*amp]*10
                raw=dict(**record,schema="clamp-sample-export/1",component=ch.name,
                    recording_mode="voltage_clamp",current_unit="pA",time_unit="ms",
                    sign_convention="outward_positive",command_mV=ch.holding_mV+3.,junction_mV=3.,
                    reversal_mV=rule.reversal_mV,series_before_MOhm=10.,series_after_MOhm=10.5,
                    compensated=False,space_clamp_review="qualified",offline_filter="none",
                    acquisition_filter_sha256=rule.acquisition_filter_sha256,sampling_rate_hz=ch.sampling_rate_hz,
                    duration_ms=duration_ms,sample_index=list(range(-offset,n)),current_pA=values)
                vals=dict(event_rate=(2000./duration_ms if events else 0.),mean_abs_peak=27.5,
                          mean_abs_charge=.0275,iei_cv=0.)
                rows=[dict(**record,recording_mode="voltage_clamp",component=ch.name,holding_mV=ch.holding_mV,
                    sampling_rate_hz=ch.sampling_rate_hz,event_count=(2 if events else 0),iei_sd="sample",
                    duration_ms=ch.duration_ms,preprocessing_sha256=pins["preprocessing_sha256"],
                    feature=k,unit=ch.units[k],value=vals[k]) for k in features]
                if edit:
                    edit(i,j,raw,rows)
                originals[sid]=raw_dir/(sid+".json")
                with originals[sid].open("x") as f:
                    json.dump(raw,f,separators=(",",":"),allow_nan=False)
                original=hash_file(originals[sid])
                path=inputs/(sid+".csv")
                csvfile(path,FEATURE_HEADER,[dict(row,original_sha256=original) for row in rows])
                files[sid]=path
            samples.append(dict(**meta,modality=modality,component=component,source_sha256=hash_file(path),
                                original_sha256=original))
    csvfile(folder/"animals.csv",ANIMAL_HEADER,people)
    csvfile(folder/"samples.csv",SAMPLE_HEADER,samples)
    reg=load_registry(folder/"animals.csv",folder/"samples.csv",evidence_label="synthetic")
    options=dict(measurement_policy=policy,channels=channels,endpoint_names=("firing_rate_hz",),
                 feature_files=files,outcome_files={k:p for f in outcomes.values() for k,p in f.items()},
                 clamp_files=originals,clamp_rules=rules,uses=(),seed=20261219,**pins)
    shared=dict(ledger=folder/"ledger",custody=Custody(folder/"private","synthetic"))
    return reg,options,shared,artifacts,{s:SealedSpikeFiles(o) for s,o in outcomes.items()}


def execute(packet,artifacts):
    # The invocation below runs only this file's fixed local arithmetic fixture.
    code=artifacts["code_sha256"]
    if code!=PREDICTOR.encode() or digest(PREDICTOR)!=packet["artifacts"]["code_sha256"]:
        raise ValueError("fixture code changed")
    result=subprocess.run([sys.executable,"-I","-c",PREDICTOR],input=json.dumps(packet),text=True,
                          capture_output=True,check=True)
    return prediction_response(packet,json.loads(result.stdout),artifacts=artifacts)


def case(folder,kind):
    folder=fresh(folder/kind)
    def edit(i,j,raw,rows):
        if i%2==0:
            return
        if kind=="threshold" and j==0:
            for row in rows:
                row["event_count"]=1
                row["value"]={"event_rate":1.,"mean_abs_peak":35.,"mean_abs_charge":.035}[row["feature"]]
        elif kind=="unit" and j==1:
            rows[2]["value"]=27.5
        elif kind=="valid":
            rows[0]["value"]+=5e-9
            rows[2]["value"]+=1e-11
    reg,opts,shared,artifacts,outcomes=fixture(folder,edit=edit,duration_ms=1000.)
    plan=freeze_inputs(reg,**opts,**shared)
    root=shared["custody"].location
    try:
        packet=issue_inputs(reg,**shared,plan_sha256=plan,files=opts["feature_files"],
                            clamp_files=opts["clamp_files"])
    except ValueError as exc:
        if kind=="valid":
            raise
        closed=(root/"inputs.failed.json").exists() and not (root/"inputs.issued.json").exists()
        return dict(plan_sha256=plan,private=root.relative_to(folder).as_posix(),error=str(exc),
                    failed_closed=closed,passed=closed and ("count" if kind=="threshold" else "feature") in str(exc))
    save(folder/"outgoing.json",packet)
    if kind!="valid":
        return dict(passed=False,error="unexpected release")
    response=execute(packet,artifacts)
    save(folder/"response.json",response)
    keys=seal_predictions(reg,**shared,plan_sha256=plan,response=response)
    scores={}
    for split in ("held_out","final_confirmatory"):
        report=unblind_holdout(reg,**shared,split=split,freeze_sha256=keys[split],outcomes=outcomes[split])
        save(folder/(split+".json"),report)
        scores[split]=report["endpoints"]["firing_rate_hz"]["mae"]
    redacted=all(text not in json.dumps(packet) for text in (
        "CLAMP-MOUSE","H_sham","D_TUS","held_out","final_confirmatory","original_sha256","sample_index"))
    return dict(plan_sha256=plan,private=root.relative_to(folder).as_posix(),keys=keys,mae=scores,
                passed=redacted and all(x==1. for x in scores.values()) and len(packet["rows"])==4)


def run(folder, *, controls_only=False):
    folder=fresh(folder).resolve()
    results={}
    for name in (("threshold","unit") if controls_only else ("valid","threshold","unit")):
        results[name]=case(folder,name)
        save(folder/name/"case.json",results[name])
        print(name,results[name].get("error",""),results[name]["passed"],flush=True)
    ok=all(r["passed"] for r in results.values())
    save(folder/"receipt.json",dict(context(__file__,D/"clamp_protocol.md",
        Path(__file__).with_name("audit_network_conditional.py")),cases=results,seed=20261219,
        scope="synthetic threshold and unit examples, no network prediction",passed=ok,
        controls_only=controls_only,external_separation_verified=False,acquisition_verified=False))
    index(folder)
    return int(not ok)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--controls-only",action="store_true")
    args=p.parse_args()
    raise SystemExit(run(args.output,controls_only=args.controls_only))
