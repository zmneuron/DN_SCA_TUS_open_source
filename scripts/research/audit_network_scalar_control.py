"""Fixed arithmetic for invented identities. No outcome files are read to generate predictions."""
import argparse
import builtins
from contextlib import ExitStack
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
from unittest.mock import patch

from dn_sca_tus.full_network import conditional as protocol, scalar_control as control
from dn_sca_tus.full_network.cohort import unblind_holdout
from dn_sca_tus.full_network.measurements import SealedSpikeFiles, load_registry
from scripts.research import audit_network_conditional as setup
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import require, write_table

BASE = RESEARCH/"cycle_13"
PLAN = BASE/"scalar_protocol.md"
SEED = 20261219
CASES = {"reference":(), "final_only":(2,3), **{"owner_"+str(i):(i,) for i in range(4)},
         "seed":(), "renamed":(), "labels":(), "median":()}
SPLITS = ("held_out","final_confirmatory")


def read(path):
    with path.open(newline="",encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fixture(folder, name):
    """Only the staged synthetic fixture builder has access to template recordings."""
    changed = CASES[name]
    def edit(i, j, rows):
        if i in changed and j==4:
            rows[0]["value"] += 20
    template = fresh(folder/"templates")
    _, opt, _, paths, _, outcomes = setup.fixture(template,edit=edit)
    people, samples, features, targets = [], [], {}, {k:{} for k in SPLITS}
    source = fresh(folder/"staged")
    owner_names = {}
    for i, person in enumerate(read(template/"animals.csv")):
        old = person["animal_id"]
        current = ["s4","s3","s2","s1"][i] if name == "renamed" else old
        if name == "labels":
            person["condition"] = "H_sham" if person["condition"]=="D_TUS" else "D_TUS"
        person["animal_id"] = current
        people.append(person)
        owner_names[current] = i
        for r in read(template/"samples.csv"):
            if r["animal_id"] != old or not r["sample_id"].endswith(("-4","-5")):
                continue
            key = r["sample_id"]
            obs = key.endswith("-5")
            original = outcomes[person["split"]].files[key] if obs else paths[key]
            values, = read(original)
            values.update(animal_id=current, condition=person["condition"])
            r.update(animal_id=current)
            shifts = (0, -10, 25) if not obs and name=="median" else (0,)
            for j, shift in enumerate(shifts):
                info, v = r.copy(), values.copy()
                sid = key
                if j:
                    sid = key+"-extra-"+str(j)
                    ident = dict(sample_id=sid,unit_id="passive-"+str(j),
                                 original_sha256=sha256(("synthetic-"+sid).encode()).hexdigest())
                    info.update(ident)
                    v.update(ident,value=str(int(values["value"])+shift))
                dst = source/(sid+".csv")
                setup.csvfile(dst,setup.SPIKE_HEADER if obs else setup.FEATURE_HEADER,[v])
                info["source_sha256"] = hash_file(dst)
                if obs:
                    targets[person["split"]][sid]=dst
                else:
                    features[sid]=dst
                samples.append(info)
    setup.csvfile(source/"animals.csv",setup.ANIMAL_HEADER,people[::-1] if name=="renamed" else people)
    setup.csvfile(source/"samples.csv",setup.SAMPLE_HEADER,samples)
    reg = load_registry(source/"animals.csv",source/"samples.csv",evidence_label="synthetic")
    args = dict(measurement_policy=opt["measurement_policy"], channel=opt["channels"][-1],
                seed=SEED+int(name=="seed"), outcome_files={k:v for g in targets.values() for k,v in g.items()},
                feature_files=features)
    save(folder/"roster.json",dict(identities=owner_names, offsets=changed, seed=args["seed"]))
    return reg, args, owner_names, {k:SealedSpikeFiles(v) for k,v in targets.items()}


def execute(path, name):
    registry, spec, roster, outcomes = fixture(path,name)
    shared = {"ledger":path/"study","custody":setup.Custody(path/"protected","row_control")}
    protected = shared["custody"].location
    monitor = {p.resolve():k for k,v in outcomes.items() for p in v.files.values()}
    reads, scalar_inputs = [], []
    phase = "pre_outcome"
    def watcher(fn):
        def call(p,*args,**kwargs):
            if not isinstance(p,int) and not isinstance(p,bytes):
                stage = monitor.get(Path(p).resolve())
                if stage is not None:
                    reads.append(dict(phase=phase,split=stage,source=Path(p).name))
                    require(stage==phase,"unexpected outcome access")
            return fn(p,*args,**kwargs)
        return call
    fn=control.predict
    def spy(x):
        require(type(x) is float and phase=="pre_outcome","only a single numeric value before sealing")
        scalar_inputs.append(x)
        return fn(x)
    forecasts=[]
    with ExitStack() as stack:
        for owner, method in ((os,"open"),(Path,"open"),(builtins,"open")):
            stack.enter_context(patch.object(owner,method,watcher(getattr(owner,method))))
        stack.enter_context(patch.object(control,"predict",spy))
        stack.enter_context(patch.object(protocol,"_anonymous_packet",side_effect=AssertionError("joint release")))
        digest=protocol.freeze_scalar_control(registry,**shared,**spec)
        keys=protocol.run_scalar_control(registry,**shared,plan_sha256=digest,files=spec["feature_files"])
        require(len(scalar_inputs)==4 and set(keys)==set(SPLITS) and not reads, "control submission")
        require((shared["ledger"]/"joint.json").exists() and not (shared["ledger"]/control.AUDIT).exists()
                and (protected/control.AUDIT).exists(), "private trace and complete public roster")
        for split in SPLITS:
            phase=split
            report=unblind_holdout(registry,**shared,split=split,freeze_sha256=keys[split],outcomes=outcomes[split])
            require(report["prediction_type"]=="synthetic_arithmetic_control" and
                    report["scalar_control"]["scalar_relation_recomputed"] and
                    not any(report[k] for k in ("animal_confirmatory","biological_validation",
                        "algorithm_execution_verified","row_independence_verified","derived_input_lineage_verified")),
                    "scope inflation")
            for row in report["endpoints"]["firing_rate_hz"]["animals"]:
                forecasts.append(dict(case=name, ordinal=roster[row["animal_id"]], split=split,
                    prediction=row["prediction"], observed=row["observed"],
                    mae=report["endpoints"]["firing_rate_hz"]["mae"]))
    require({r["source"] for r in reads}=={p.name for p in monitor}, "incomplete file observer")
    save(path/"receipt.json",dict(plan_sha256=digest,split_digests=keys,inputs=scalar_inputs,observed_opens=reads,
         arithmetic_only=True,scope="Python-level observer of staged synthetic outcome opens, after fixture setup"))
    return forecasts


def main(out):
    rows=[]
    for name in CASES:
        stage=fresh(out/name)
        try:
            rows.extend(execute(stage,name))
        except Exception as e:
            save(out/"failure.json",dict(case=name,detail=str(e)))
            raise
        print(name,len(rows),flush=True)
    write_table(out/"results.csv",rows)
    save(out/"receipt.json",dict(context(__file__,PLAN,setup.__file__),seed=SEED,cases=CASES,
         arithmetic_only=True,synthetic_identities=4,predictions=len(rows),simulations=0,
         external_algorithm_execution=False,scientific_claim=False))
    index(out)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True,type=Path)
    main(fresh(p.parse_args().output))
