"""Entirely invented trial schedules for detector and aggregation regression checks."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from fractions import Fraction as Q
import json
from pathlib import Path

from dn_sca_tus.full_network.beam import (
    SCHEDULE_HEADER, BeamPolicy, TrialSlot, evaluate_beam, freeze_beam_plan, read_schedule,
)
from dn_sca_tus.full_network.cohort import Animal,Cohort,Sample
from dn_sca_tus.full_network.file_access import handoff_bytes,SourceHandoff
from dn_sca_tus.full_network.measurements import ANIMAL_HEADER, SAMPLE_HEADER, load_registry
from scripts.research.audit_network_conditional import csvfile,digest
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save

G=RESEARCH/"cycle_09"
# C = secure contact, S = slip after support, M = miss, X = occluded.
TABLE=(
    ("A","H_sham",("completed:S","completed:CCCCCCCCC","fall:CM","other_failure:C")),
    ("B","H_sham",("fall:M","refused:","technical_failure:","not_collected:")),
    ("C","H_TUS",("timeout:SCX","incomplete:","completed:X","refused:")),
    ("D","D_sham",("refused:","not_collected:","completed:C","incomplete:C")),
    ("E","D_TUS",("completed:S","technical_failure:","completed:S","timeout:C")),
    ("F","D_sham",("completed:CC","timeout:MS","fall:SCX","completed:S")),
)


def policy():
    return BeamPolicy(2,2,110.,1.,20.,5.,105.,5.,10.,10.,.31,.01,
                      digest("synthetic coordinates"),hash_file(G/"agreement_protocol.md"))


def step(n,label,time,leg):
    support=label in ("C","S")
    return dict(step_id=n,limb=leg,attempt_s=float(time),contact_s=float(time+Q(1,100)) if support else None,
        off_s=float(time+Q(1,5)) if support else None,
        outcome=dict(C="secure",S="slip",M="miss",X="unjudgeable")[label],
        slip_times_s=[float(time+Q(1,10)),float(time+Q(3,20))] if label=="S" else [],
        missing_reason="occlusion" if label=="X" else None)


def document(spec,slot,animal,plan_hash,shift,front):
    term,labels=spec.split(":")
    row=dict(schema="beam-trial/2",plan_sha256=plan_hash,**asdict(slot),condition=animal.condition,
        split=animal.split,original_sha256=digest("synthetic v2 video or absence record "+slot.sample_id),
        evidence_label="synthetic",identity_status="confirmed",preparation="synthetic",
        calibration_sha256=policy().calibration_sha256,annotation_manual_sha256=policy().annotation_manual_sha256,
        terminal=term,status_reason=term if term in ("not_collected","technical_failure","other_failure","incomplete") else None,
        steps=[],intervals=[],frames=[])
    if term in ("not_collected","technical_failure"):
        return dict(row,**dict.fromkeys(("clock_id","intervention_start_s","intervention_stop_s","sync_error_s",
                                        "observer_id","blinded","release_s","start_s","end_s","progress_cm")))
    start=10+shift+100*(slot.phase=="post")+20*(slot.ordinal-1)
    refused=term=="refused"
    row.update(clock_id="camera-"+animal.animal_id,intervention_start_s=shift+60,intervention_stop_s=shift+80,
               sync_error_s=.005,observer_id="blinded_fixture",blinded=True,release_s=start-1,
               start_s=None if refused else start,end_s=start+(10 if term=="timeout" else 4),
               progress_cm=None if refused else 100 if term=="completed" else 15)
    if not refused:
        row["steps"]=[step(n+1,label,start+Q(n,4),("LH","RH")[n%2]) for n,label in enumerate(labels)]
        if front:
            row["steps"].append(step(len(labels)+1,"S",start+Q(3),"LF"))
        row["intervals"]=[
            dict(kind="pause",limb=None,start_s=start+1,stop_s=start+1.5),
            dict(kind="drag",limb="LH",start_s=start+.5,stop_s=start+1.5),
            dict(kind="drag",limb="RH",start_s=start+1,stop_s=start+2)]
    for i,dt in enumerate([0,.1,.4]):
        missing=(animal.animal_id=="C" and i==1)
        # Motion before the timing line is independent of the scored landing sequence.
        row["frames"].append(dict(**asdict(slot),frame=i,limb="LH",time_s=float(start-1+Q(str(dt))),
            position_cm=None if missing else i,velocity_cm_s=None if missing else (2,-2,7)[i],
            contact=None if missing else (1,0,1)[i],missing_reason="occlusion" if missing else None))
    return row


def fixture(folder,*,shift=0,front=True,edit=None,table=TABLE):
    cohort=Cohort(tuple(Animal(a,"family-"+a,"pilot",c,"batch-1") for a,c,_ in table))
    csvfile(folder/"animals.csv",ANIMAL_HEADER,[{**{k:v for k,v in asdict(a).items() if k!="aliases"},
            "evidence_label":"synthetic","aliases_json":"[]"} for a in cohort.animals])
    slots=[]
    for a in cohort.animals:
        for p in ("pre","post"):
            for n in (1,2):
                slots.append(TrialSlot(a.animal_id,f"{a.animal_id}-{p}-{n}",f"{p}-{n}",p,n))
    csvfile(folder/"schedule.csv",SCHEDULE_HEADER,[asdict(s) for s in slots])
    planned=read_schedule(folder/"schedule.csv")
    key=freeze_beam_plan(folder/"plan.json",cohort,policy(),planned,split="pilot",action="synthetic_audit")
    plan=json.loads((folder/"plan.json").read_bytes())
    sample_rows=[]
    files={}
    annotations=fresh(folder/"annotations")
    for i,slot in enumerate(planned):
        owner=cohort.resolve(slot.animal_id)
        row=document(table[i//4][2][i%4],slot,owner,key,shift,front)
        if edit:
            edit(i,row)
        path=annotations/(slot.sample_id+".json")
        save(path,row)
        files[slot.sample_id]=path
        sample=Sample(slot.sample_id,slot.animal_id,"beam_trial","synthetic",hash_file(path),
                      "confirmed",unit_id=slot.unit_id,original_sha256=digest(
                          "synthetic v2 video or absence record "+slot.sample_id))
        sample_rows.append(asdict(sample))
    csvfile(folder/"samples.csv",SAMPLE_HEADER,sample_rows)
    reg=load_registry(folder/"animals.csv",folder/"samples.csv",evidence_label="synthetic")
    inventory=handoff_bytes(reg,beam_files=files)
    with (folder/"inventory.json").open("xb") as stream:
        stream.write(inventory)
    return reg,dict(plan=plan,plan_sha256=key,files=files,
                    handoff=SourceHandoff(inventory,hash_file(folder/"inventory.json")))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--case",choices=["baseline","shift","no_fore"],action="append")
    args=parser.parse_args()
    folder=fresh(args.output)
    cases=args.case or ["baseline","shift","no_fore"]
    for name in cases:
        case=fresh(folder/name)
        reg,opts=fixture(case,shift=1000 if name=="shift" else 0,front=name!="no_fore")
        result=evaluate_beam(reg,**opts)
        save(case/"summary.json",result)
        print(name,len(result["trials"]),result["n_registered"],
              result["by_condition"]["H_sham"]["metrics"]["affected_fraction"]["pre"],flush=True)
    save(folder/"receipt.json",dict(context(__file__,G/"protocol.md",G/"agreement_protocol.md",RESEARCH/"cycle_06/behavior_protocol.md",
            Path(__file__).with_name("audit_network_conditional.py")),
            cases=cases,origin="synthetic",generated_gait=False,measured_videos=0))
    index(folder)


if __name__=="__main__":
    main()
