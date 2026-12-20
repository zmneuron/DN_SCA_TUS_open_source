"""Synthetic missingness and outcome-access probes. Run only in a new directory."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

from dn_sca_tus.full_network.cohort import (
    Animal, Cohort, Custody, Prediction, Sample, freeze_holdout, unblind_holdout,
)
from dn_sca_tus.full_network.measurements import SealedSpikeFiles, SPIKE_HEADER, SpikePolicy
from scripts.research.audit_network_conditional import csvfile, digest
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save

FIRST, FINAL = "held_out", "final_confirmatory"
RATE, CV = "firing_rate_hz", "isi_cv"
CASES = (
    ("missing", None, None, 0., False),
    ("silent", [], None, 0., False),
    ("silent_rate", [], [RATE], 0., True),
    ("silent_cv", [], [CV], 0., False),
    ("two", [50,100], None, 0., False),
    ("three_exact", [10,100,190], None, 3., True),
    ("three_large_error", [10,100,190], None, 1000003., True),
)


class OpenLog:
    """Count Python audit open events only during the protected transaction."""
    def __init__(self):
        self.phase = None
        self.calls = []
        self.paths = {}

    def __call__(self, event, args):
        if event == "open" and self.phase and isinstance(args[0], (str,bytes)):
            key = os.path.abspath(os.fsdecode(args[0]))
            if key in self.paths:
                self.calls.append([self.phase,self.paths[key]])


def fixture(folder, times):
    policy = SpikePolicy("synthetic","Lat","left","glutamatergic","cell_attached",
                         33.,35.,0.,1000.,digest("synthetic"),20000.)
    files, animals, samples = {}, [], []
    for i,values in enumerate((times,None,[100,200,400])):
        split = FINAL if i==2 else FIRST
        sid, owner = f"sample-{i}", f"demo-{i}"
        identity = "uncertain" if i==1 else "confirmed"
        origin = digest("source-"+sid)
        path = folder/(sid+".csv")
        animal = Animal(owner, "litter-"+sid, split,"D_TUS","fixture")
        animals.append(animal)
        row = dict(sample_id=sid, animal_id=owner, unit_id="one", identity_status=identity,
                   evidence_label="synthetic", condition=animal.condition, split=split,
                   nucleus="Lat",laterality="left",cell_class="glutamatergic",temperature_C=34.,
                   recording_mode="cell_attached",preparation="synthetic",original_sha256=origin,
                   detector_sha256=policy.detector_sha256,valid_duration_ms=1000,
                   time_unit="ms",start_ms=0,stop_ms=1000,sampling_rate_hz=20000)
        if values is None:
            row.update(qc_status="qc_failed",spike_count="",spike_times_ms_json="")
        else:
            row.update(qc_status="valid",spike_count=len(values),spike_times_ms_json=json.dumps(values))
        csvfile(path,SPIKE_HEADER,[row])
        files[sid] = path
        samples.append(Sample(sid,owner,"spontaneous","synthetic",hash_file(path),identity,
                              unit_id="one",original_sha256=origin))
    reg = Cohort(tuple(animals)).register(tuple(samples))
    opts = dict(ledger=folder/"ledger",custody=Custody(folder/"private","synthetic"))
    return reg, policy, files, opts


def probe(folder, case, log):
    name,times,required,pred,expect = case
    reg,policy,files,opts = fixture(fresh(folder/name),times)
    log.paths = {str(path.absolute()):key for key,path in files.items()}
    log.calls = []
    log.phase = "freeze"
    endpoints = policy.endpoints((RATE,CV))
    keys = {}
    by_split = {}
    for split in (FIRST,FINAL):
        by_split[split] = SealedSpikeFiles({s.sample_id:files[s.sample_id] for s in reg.samples
                                            if reg.cohort.split_for(s.animal_id)==split})
        predictions = [Prediction(a.animal_id,e.name,pred if e.name==RATE else 0.)
                       for e in endpoints for a in reg.cohort.animals if a.split==split]
        keys[split] = freeze_holdout(reg,**opts,split=split,model_sha256=digest("constant-"+str(pred)),
            preprocessing_sha256=digest("declared spikes only"),measurement_policy=policy,
            endpoints=endpoints,required_endpoints=required, sealed_files=SealedSpikeFiles(files),
            predictions=predictions,uses=())
    log.phase = FIRST
    first = unblind_holdout(reg,**opts,split=FIRST,freeze_sha256=keys[FIRST],outcomes=by_split[FIRST])
    log.phase = FINAL
    error = None
    try:
        unblind_holdout(reg,**opts,split=FINAL,freeze_sha256=keys[FINAL],outcomes=by_split[FINAL])
    except ValueError as exc:
        error = str(exc)
    finally:
        log.phase = None
    rates = first["endpoints"][RATE]
    cv = first["endpoints"][CV]
    reads = [[FIRST,"sample-0"],[FIRST,"sample-1"]] + ([[FINAL,"sample-2"]] if expect else [])
    checks = dict(only_authorized_opens=log.calls==reads, expected_access=(error is None)==expect,
        sealed_final=all((root/f"{FINAL}.opened.json").exists()==expect
                         for root in (opts["ledger"],opts["custody"].location)),
        estimated_rate=rates["n_estimable"]==int(times is not None),
        estimated_cv=cv["n_estimable"]==int(len(times or ())>=3),
        observed_rate=rates["animals"][0]["observed"]==(len(times) if times is not None else None),
        first_missing_preserved=rates["animals"][1]["exclusion_combinations"]=={"identity_uncertain+qc_failed":1},
        completion=first["progression"]["scoring_completed"] and
                   first["progression"]["required_estimable"]==expect)
    result = dict(open_events=log.calls,expected=expect,checks=checks,error=error,rate_mae=rates["mae"],
                  cv_mae=cv["mae"],progression=first["progression"])
    save(folder/name/"checks.json",result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output",required=True,type=Path)
    args = parser.parse_args()
    folder = fresh(args.output.resolve())
    log = OpenLog()
    sys.addaudithook(log)
    results = {case[0]:probe(folder,case,log) for case in CASES}
    checks = [v for case in results.values() for v in case["checks"].values()]
    save(folder/"receipt.json",dict(context(__file__,RESEARCH/"cycle_08/custody_protocol.md",
        Path(__file__).with_name("audit_network_conditional.py")),cases=results,passed=sum(checks),
        count=len(checks),scope="Python open audit during synthetic freeze and both release attempts"))
    index(folder)
    print("checks",sum(checks),"/",len(checks),"permitted",
          [k for k,v in results.items() if not v["error"]])
    if not all(checks):
        raise SystemExit("progression checks failed")


if __name__=="__main__":
    main()
