"""Deterministic synthetic counterexamples for the full-network animal registry.

Run from the repository root with PYTHONPATH=.:src. No animal inputs are read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from dataclasses import replace

from dn_sca_tus.full_network.cohort import (
    Animal, Cohort, DevelopmentUse, Endpoint, Outcome, Prediction, Sample,
    freeze_holdout, unblind_holdout,
)

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "research/full_network_rebuild_20261219/cohort"
SOURCE = ROOT / "src/dn_sca_tus/full_network"


def sha(data: str) -> str:
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def legacy_probe() -> dict:
    """Probe only the public behavior of the checked-out low-level APIs."""
    from dn_sca_tus.final_model.data import CellObservation, MouseRecord, summarize_dataset
    from dn_sca_tus.final_model.validation import evaluate_holdout
    from dn_sca_tus.full_network.behavior import summarize_behavior
    from dn_sca_tus.full_network.body import BodyTrace, BodyTraceRecord, split_body_trace
    from dn_sca_tus.full_network.synaptic import (
        SynapticEvent, SynapticEventTable, split_synaptic_events,
    )

    mouse = "SYN-01"
    syn = SynapticEvent(mouse, "SYN-C", 1., 10., 1., 4., "EPSC", evidence_label="synthetic")
    table = SynapticEventTable((syn, syn), "synthetic", "synthetic", "synthetic")
    trace = BodyTrace((BodyTraceRecord(mouse, 0., "LF", 0., 1., 1),), "synthetic", "synthetic")
    events = split_synaptic_events(table, {mouse: "train"})
    body = split_body_trace(trace, {mouse: "held_out"})
    behavior = summarize_behavior([
        {"animal_id": mouse, "time_s": 1., "event": "refused"},
        {"animal_id": "SYN-02", "time_s": 2., "event": "complete"},
    ])
    cell = CellObservation(mouse, "SYN-C", "D-US", "confirmed", "active", 1., "synthetic")
    summaries = summarize_dataset((
        MouseRecord(mouse, "held_out", (cell,), "synthetic"),
        MouseRecord("SYN-ALIAS-01", "train", (), "synthetic"),
        MouseRecord("SYN-02", "held_out", (), "synthetic"),
    ))
    score = evaluate_holdout(summaries, {mouse: 0.})
    paths = [SOURCE / name for name in ("body.py", "synaptic.py", "behavior.py")]
    paths.extend(SOURCE.parent / "final_model" / name for name in ("data.py", "validation.py"))
    return {
        "evidence_label": "synthetic", "animal_confirmatory": False, "real_animals": 0,
        "source_sha256": {str(p.relative_to(ROOT)): file_hash(p) for p in paths},
        "independent_maps_accept_same_animal_in_distinct_splits":
            set(events) == {"train"} and set(body) == {"held_out"},
        "duplicate_event_retained": len(events["train"].events) == 2,
        "mixed_behavior_combines_refusal_and_completion":
            behavior.refused and behavior.beam_time_s is not None,
        "alias_across_splits_accepted_without_crosswalk": len(summaries) == 3,
        "legacy_registered_in_holdout": sum(s.split == "held_out" for s in summaries),
        "legacy_reported_n_mice": score.n_mice,
        "legacy_reported_n_estimable": score.n_estimable,
    }


def controls(folder):
    """Prospective engineering fixture. Never invoke legacy_probe on the newer API."""
    import itertools
    import numpy as np
    from dn_sca_tus.full_network.cohort import Custody
    from scripts.research.network_artifacts import RESEARCH, context, fresh, index, save
    folder=fresh(folder)
    train=Animal("SYN-ref","family0","train","H_sham","batch1")
    group=(
        Animal("SYN-u","family1","held_out","D_TUS","batch1",("alias-u",)),
        Animal("SYN-d","family2","held_out","D_sham","batch2"),
        Animal("SYN-h","family3","held_out","H_sham","batch1"),
        Animal("SYN-hu","family4","held_out","H_TUS","batch2"),
        Animal("SYN-link","family5","held_out","H_sham","batch2"),
    )
    final=Animal("SYN-f","family6","final_confirmatory","D_TUS","batch3")
    cohort=Cohort((train,*group,final))

    def sample(name,animal,identity="confirmed"):
        return Sample(name,animal,"spontaneous","terminal_slice",sha("synthetic-"+name),
                      identity,"synthetic",unit_id="unit-"+name)

    registry=cohort.register((
        sample("ref",train.animal_id),sample("u1","alias-u"),sample("u2","SYN-u"),
        sample("u3","SYN-u"),sample("d","SYN-d"),sample("h","SYN-h"),
        sample("hu","SYN-hu","uncertain"),sample("f","SYN-f")))
    args=dict(ledger=folder/"ledger",endpoints=[Endpoint("rate","spontaneous","terminal_slice","Hz")],
              model_sha256=sha("synthetic-only-constant-zero"),preprocessing_sha256=sha("no-transform"),
              uses=[DevelopmentUse("fit",("ref",))],custody=Custody(folder/"custodian","demo"))
    def freeze(split,**extra):
        predictions=[Prediction(a.animal_id,"rate",0.) for a in cohort.animals if a.split==split]
        return freeze_holdout(registry,split=split,predictions=predictions,**{**args,**extra})

    readers=[]
    def release(split,token,rows):
        def open_data():
            readers.append(split)
            yield from rows
        return unblind_holdout(registry,ledger=args["ledger"],split=split,freeze_sha256=token,
                               outcomes=open_data(),custody=args["custody"])
    errors={}
    failed=[]

    def reject(name,op):
        try:
            op()
        except ValueError as exc:
            errors[name]=str(exc)
        else:
            failed.append(name)

    held=freeze("held_out")
    reject("premature",lambda:release("held_out",held,()))
    reject("model_change",lambda:freeze("final_confirmatory",model_sha256=sha("other")))
    reject("custodian_cannot_rebind",lambda:freeze("held_out",ledger=folder/"alternate_ledger"))
    second=freeze("final_confirmatory")
    reject("out_of_order",lambda:release("final_confirmatory",second,()))
    reject("wrong_digest",lambda:release("held_out",sha("different"),()))
    reject("technical_duplicate",lambda:cohort.register((*registry.samples,
        replace(registry.resolve("u1"),sample_id="u1_copy",unit_id="UNIT-U1",source_sha256=sha("edited")))))
    reject("label_switch",lambda:cohort.partition([dict(animal_id="alias-u",split="train")]))
    reject("outcome_in_training",lambda:registry.authorize("fit",["u1"]))
    reject("inconsistent_litter",lambda:Cohort((*cohort.animals,replace(train,animal_id="extra",litter_id="family1"))))
    observations=(Outcome("u1","rate",0.),Outcome("u2","rate",2.),Outcome("u3","rate",30.),
                  Outcome("d","rate",0.),Outcome("h","rate",status="silent"),Outcome("hu","rate",3.))
    first=release("held_out",held,observations)
    reject("already_spent",lambda:release("held_out",held,observations))
    later=release("final_confirmatory",second,[Outcome("f","rate",status="qc_failed")])
    result=first["endpoints"]["rate"]
    assertions=dict(mouse_count=result["n_registered"]==5,eligible=result["n_estimable"]==2,
                  equal_mouse_mae=result["mae"]==1.,correct_denominator=result["n_missing"]==3,
                  measured=[a["observed"] for a in result["animals"]]==[2.,0.,None,None,None],
                  all_missing=later["endpoints"]["rate"]["mae"] is None,
                  lazy=readers==["held_out","final_confirmatory"])
    # Exhaustively enumerate all distinct cell-presence patterns with four conditions and two batches.
    conditions=("H_sham","D_sham","H_TUS","D_TUS")
    universe=list(itertools.product(conditions,("one","two")))
    by_status={}
    mismatch=[]
    for mask in range(1<<len(universe)):
        included=[x for j,x in enumerate(universe) if mask & (1<<j)]
        roster=Cohort(tuple(Animal(str(i),str(i),"held_out",c,b) for i,(c,b) in enumerate(included)))
        result=roster.balance()["held_out"]
        by_status[result["status"]]=by_status.get(result["status"],0)+1
        batches=sorted({b for _,b in included})
        cols=len(conditions)+max(0,len(batches)-1)
        design=[[int(c==cond) for cond in conditions]+[int(b==batch) for batch in batches[1:]]
                for c,b in included]
        rank=int(np.linalg.matrix_rank(design)) if included else 0
        if (rank==cols)!=result["batch_adjusted_identifiable"]:
            mismatch.append(mask)
    assertions["all_batch_designs"]=not mismatch
    failed.extend(k for k,v in assertions.items() if not v)
    save(folder/"receipt.json",dict(context(__file__,RESEARCH/"cohort/protocol_zh.md",RESEARCH/"cycle_05/protocol.md"),
        fixture="synthetic IDs and numeric test data only",checks=assertions,failed=failed,
        development_denials=errors,lazy_readers=readers,pooled_sample_mae_wrong=8.,paired_by_mouse_mae=1.,
        all_batch_designs=by_status,rank_mismatches=mismatch,engineering_checks=not failed))
    index(folder)
    print("failed",failed,"reader_calls",readers,"designs",by_status,"rank_mismatches",mismatch)
    return int(bool(failed))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    raise SystemExit(controls(parser.parse_args().output))
