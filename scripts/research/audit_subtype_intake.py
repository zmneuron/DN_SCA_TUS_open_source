"""Run synthetic intake checks without reading animal outcomes or generating parameters."""
from __future__ import annotations

import argparse
import copy
from hashlib import sha256
import json
from pathlib import Path

from dn_sca_tus.full_network import load_subtype_intake
from dn_sca_tus.full_network.cohort import Animal, Cohort, Sample
from scripts.research.network_artifacts import ROOT, RESEARCH, context, fresh, index, save

TEMPLATE = ROOT / "models/full_network/subtype_intake.template.json"


def fixture():
    cohort = Cohort(tuple(Animal(f"sim-{name}", f"family-{name}", split, condition,
                                 "demo", (f"alias-{name}",))
                          for name, split, condition in (
                              ("input","train","D_sham"), ("alternate","train","D_sham"),
                              ("response","train","D_TUS"), ("control","train","H_sham"),
                              ("reserve","held_out","D_sham"))))
    samples = tuple(Sample(f"sample-{a.animal_id}", a.animal_id, "synaptic_current", "synthetic",
                           sha256(a.animal_id.encode()).hexdigest(), "confirmed", component="EPSC")
                    for a in cohort.animals if a.split == "train")
    registry = cohort.register(samples)
    record = json.loads(TEMPLATE.read_text())
    record.update(evidence_label="synthetic",registry_sha256=registry.sha256,
                  source_locator="synthetic:metadata-test-only",
                  source_sha256=sha256(b"metadata-test-only").hexdigest(),
                  preparation="synthetic", nucleus="Lat",
                  training_subjects=[dict(animal_id="sim-input",age=None,age_unit=None,disease_stage=None)],
                  input_measurements=[dict(animal_id="alias-input",sample_id=samples[0].sample_id,
                                           measurement="epsc",unit="pA",constraint="excitatory_waveform",
                                           source_sha256=samples[0].source_sha256)],
                  holdout_animal_ids=["sim-reserve"])
    return registry, record


def corruptions(example):
    def mutate(section=None, **values):
        row = copy.deepcopy(example)
        dest = row if section is None else row[section][0]
        dest.update(values)
        return row
    inputs = "input_measurements"
    ids = "training_subjects"
    return dict(unverified_subtype=mutate(subtype="SCA3"), upgrade=mutate(evidence_label="animal"),
                activation=mutate(activate=True), expected_direction=mutate(response_direction="recovery"),
                leak=mutate(inputs, measurement="isi_cv"), rna=mutate(inputs,measurement="expression_ratio"),
                unproven_path=mutate(inputs,constraint="MF_DN_fast"),
                wrong_units=mutate(inputs,unit="nS"), numeric_value=mutate(inputs,value=12.),
                duplicate_sample=mutate(input_measurements=example[inputs]*2),
                invalid_subject=mutate(ids,animal_id="sim-control"),
                other_owner=mutate(inputs,animal_id="sim-alternate"),
                prospective_group=mutate(inputs,sample_id="sample-sim-response"),
                concealed=mutate(ids,animal_id="alias-reserve"),
                misrouted=mutate(holdout_animal_ids=["alias-input"]),
                duplicate_alias=mutate(holdout_animal_ids=["sim-reserve","ALIAS-RESERVE"]),
                wrong_registry=mutate(registry_sha256="0"*64), edited_origin=mutate(inputs,source_sha256="0"*64),
                missing_origin=mutate(source_locator=None,source_sha256=None),
                invalid_age=mutate(ids,age=True,age_unit="months"), missing_unit=mutate(ids,age=1),
                wrong_site=mutate(nucleus="IPN"), mixed_preparation=mutate(preparation="terminal_slice"))


def main(output):
    folder = fresh(output)
    registry, row = fixture()
    save(folder/"synthetic_metadata.json",row)
    empty = load_subtype_intake(TEMPLATE).receipt()
    trial = load_subtype_intake(folder/"synthetic_metadata.json",registry=registry).receipt()
    failures = []
    rejected = {}
    fault_dir = fresh(folder/"faults")
    for case, bad in corruptions(row).items():
        path = fault_dir/f"{case}.json"
        save(path,bad)
        try:
            load_subtype_intake(path,registry=registry)
        except ValueError as exc:
            rejected[case]=str(exc)
        else:
            failures.append(case)
    if empty["status"]!="pending_metadata" or trial["status"]!="synthetic_interface_only":
        failures.append("invalid_status")
    if any(r["automatic_activation"] or r["biological_validation"] or r["holdout_outcomes_read"] or
           r["disease_status"]!="unparameterized_neutral" for r in (empty,trial)):
        failures.append("unsafe_upgrade")
    save(folder/"receipt.json",dict(context(__file__,TEMPLATE,RESEARCH/"cycle_04/protocol.md"),
                                   template=empty,synthetic=trial,failures=failures,rejected=rejected,
                                   engineering_checks=not failures))
    index(folder)
    print(len(rejected),"faults rejected, failures",failures)
    return int(bool(failures))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    raise SystemExit(main(**vars(parser.parse_args())))
