"""Probe dependence on sibling rows of an anonymous synthetic feature packet."""
from __future__ import annotations

import argparse
from hashlib import sha256
import inspect
import json
from pathlib import Path

from dn_sca_tus.full_network.cohort import unblind_holdout
from dn_sca_tus.full_network.conditional import freeze_inputs, issue_inputs, prediction_response, seal_predictions
from scripts.research import audit_network_conditional as setup, network_spike_support as utils
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, save
from scripts.research.network_spike_support import require, write_table

PLAN = RESEARCH/"cycle_13/role_protocol.md"
METHODS = ("per_row","pooled")
SPLITS = ("held_out","final_confirmatory")


def predict(rows,method,scale):
    values = {uid:row["passive.input_resistance"] for uid,row in rows.items()}
    if method=="per_row":
        return {k:{"firing_rate_hz":v/scale} for k,v in values.items()}
    if method=="pooled":
        pooled = sum(values.values())/len(values)
        return {k:{"firing_rate_hz":pooled/scale} for k in values}
    raise ValueError("unknown method")


def trial(folder,method,offset):
    def edit(owner,record,rows):
        if owner>=2 and record==4:
            require(len(rows)==1 and rows[0]["feature"]=="input_resistance","target row")
            rows[0]["value"] += offset
    r,opts,shared,files,prepared,outcomes = setup.fixture(folder,edit=edit)
    # Replace all example-predictor identifiers before freezing. Only this local function is used.
    inputs = dict(code_sha256=inspect.getsource(predict).encode(),model_sha256=method.encode(),
                  parameters_sha256=b'{"scale":20.0}',preprocessing_sha256=prepared["preprocessing_sha256"])
    locks = {k:sha256(v).hexdigest() for k,v in inputs.items()}
    active = fresh(folder/"selected_algorithm")
    for k,v in inputs.items():
        with (active/k.removesuffix("_sha256")).open("xb") as f:
            f.write(v)
    opts.update(locks)
    digest = freeze_inputs(r,**shared,**opts)
    packet = issue_inputs(r,**shared,plan_sha256=digest,files=files)
    require(packet["artifacts"]==locks and len(packet["rows"])==4,"algorithm identity")
    save(folder/"packet.json",packet)
    payload = predict(packet["rows"],inputs["model_sha256"].decode(),**json.loads(inputs["parameters_sha256"]))
    response = prediction_response(packet,payload,artifacts=inputs)
    save(folder/"submitted.json",response)
    keys = seal_predictions(r,**shared,plan_sha256=digest,response=response)
    rows = []
    for split in SPLITS:
        report = unblind_holdout(r,**shared,split=split,freeze_sha256=keys[split],outcomes=outcomes[split])
        require(report["prediction_type"]=="conditional_on_joint_anonymous_inputs" and
                report["feature_roster"]=="joint_across_registered_splits" and report["registered_holdout_overlap_checked"]
                and not any(report[k] for k in ("row_independence_verified","derived_input_lineage_verified",
                    "algorithm_execution_verified","animal_confirmatory","biological_validation","verified_origin")),
                "scope inflation")
        e = report["endpoints"]["firing_rate_hz"]
        require(e["n_estimable"]==2 and e["n_registered"]==2,"missing")
        for record in e["animals"]:
            sid = record["animal_id"]
            rows.append(dict(method=method,other_offset=offset,split=split,synthetic_id=sid,
                             prediction=record["prediction"],outcome=record["observed"],
                             split_mae=e["mae"],plan_sha256=digest))
    return rows


def run(out):
    results = []
    for name in METHODS:
        for offset in (0,20):
            folder = fresh(out/(name+"_"+str(offset)))
            rows = trial(folder,name,offset)
            write_table(folder/"scored.csv",rows)
            results.extend(rows)
    write_table(out/"results.csv",results)
    save(out/"receipt.json",dict(context(__file__,setup.__file__,utils.__file__,PLAN),
        scope="Synthetic cross-row arithmetic only, no network and no actual recordings.",
        simulated_identities_per_fixture=4,distinct_outcome_vectors=1,methods=list(METHODS),seed=20261219,
        allowed_offset_mohm=20,phase="post_hoc_design_with_prefixed_equations",
        joint_export=True,individual_prediction_verified=False,neural_runs=0))
    index(out)
    for name in METHODS:
        print(name,[(r["other_offset"],r["synthetic_id"],r["prediction"]) for r in results if r["method"]==name])


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    run(fresh(p.parse_args().output))
