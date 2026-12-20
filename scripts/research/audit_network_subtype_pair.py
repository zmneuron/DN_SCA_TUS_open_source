"""Exercise declaration and matched-inventory boundaries with invented records only."""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path

from dn_sca_tus.full_network import check_subtype_pair, subtype_inventory_bytes
from dn_sca_tus.full_network.file_access import SourceHandoff
from scripts.research import audit_network_dossier as cases
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, save

PROTOCOL = RESEARCH / "cycle_13/domain_protocol.md"
FAULTS = ("unit", "exchange_currents", "exchange_originals", "swap_owners", "claim_preparation",
          "locator", "other_top", "missing_measurement", "extra_measurement", "policy", "side",
          "class", "holdout_preparation", "cross_domain", "omit_animal", "no_measurement")


def encode(row):
    return json.dumps(row, ensure_ascii=False, allow_nan=False).encode()


def issue(row, registry, policy):
    blob = subtype_inventory_bytes(encode(dict(row, source_sha256=None)), registry=registry, policy=policy)
    return SourceHandoff(blob, sha256(blob).hexdigest())


def demo(folder):
    animals, samples = cases.register(folder)
    animals.append(dict(animals[0], animal_id="h", condition="H_sham", litter_id="group-h", aliases_json="[]"))
    samples.append(dict(samples[3], sample_id="control", animal_id="h", source_sha256=cases.token("control"),
                        original_sha256=cases.token("control:original")))
    for s in samples:
        s["preparation"] = "terminal_slice"
    reg = cases.files(folder, animals, samples)
    policy = replace(cases.policy(), preparation="terminal_slice")
    row = cases.dossier(reg)
    row.update(laterality="left", cell_class="glutamatergic", preparation="terminal_slice",
               source_locator="synthetic:inventory-for-program-test")
    handoff = issue(row, reg, policy)
    row["source_sha256"] = handoff.expected_sha256
    return reg, row, policy, handoff


def alter(registry, original, policy, fault):
    row = deepcopy(original)
    samples = {s.sample_id: s for s in registry.samples}
    def change(name, **fields):
        samples[name] = replace(samples[name], **fields)
    def exchange(x, y, keys):
        a, b = samples[x], samples[y]
        change(x, **{k:getattr(b,k) for k in keys})
        change(y, **{k:getattr(a,k) for k in keys})
    if fault == "unit":
        change("fi", unit_id="separate-cell")
    elif fault == "exchange_currents":
        exchange("exc", "inh", ("source_sha256", "original_sha256"))
    elif fault == "exchange_originals":
        exchange("exc", "inh", ("original_sha256",))
    elif fault == "swap_owners":
        exchange("exc", "control", ("animal_id",))
        row["input_measurements"][-2]["sample_id"] = "control"
    elif fault == "claim_preparation":
        row["preparation"] = "in_vivo"
    elif fault == "locator":
        row["source_locator"] = "synthetic:wrong-location"
    elif fault == "other_top":
        row["source_sha256"] = samples["control"].source_sha256
    elif fault == "missing_measurement":
        row["input_measurements"].pop(0)
    elif fault == "extra_measurement":
        row["input_measurements"].append(dict(row["input_measurements"][0]))
    elif fault == "policy":
        policy = replace(policy, stop_ms=2000)
    elif fault == "side":
        row["laterality"] = "bilateral"
    elif fault == "class":
        row["cell_class"] = "gabaergic"
    elif fault in ("holdout_preparation", "cross_domain"):
        change("held", preparation="in_vivo")
        if fault == "cross_domain":
            change("held-input", preparation="in_vivo")
            policy = replace(policy, preparation="in_vivo")
    elif fault == "omit_animal":
        row["holdout_animal_ids"] = []
    elif fault == "no_measurement":
        row["input_measurements"] = []
    else:
        raise ValueError("unrecognized fault")
    for feature in row["input_measurements"]:
        feature["source_sha256"] = samples[feature["sample_id"]].source_sha256
    reg = registry.cohort.register(samples.values())
    row["registry_sha256"] = reg.sha256
    return reg, row, policy


def run(folder):
    reg, row, policy, handoff = demo(folder)
    save(folder/"declaration.json", row)
    save(folder/"policy.json", asdict(policy))
    with (folder/"inventory.json").open("xb") as f:
        f.write(handoff.content)
    paired = check_subtype_pair(encode(row), registry=reg, policy=policy, handoff=handoff)
    failures = []
    records = {}
    for fault in FAULTS:
        changed, declaration, strategy = alter(reg, row, policy, fault)
        detail = dict(registry=asdict(changed), declaration=declaration, policy=asdict(strategy))
        save(folder/("fault_"+fault+".json"), detail)
        stages = {}
        for label, method in (
            ("declaration", lambda:cases.review(folder, changed, declaration, fault+"_declaration")),
            ("spike_policy", lambda:strategy.validate_roster(changed)),
            ("pair", lambda:check_subtype_pair(encode(declaration), registry=changed,
                                              policy=strategy, handoff=handoff))):
            try:
                result = method()
            except ValueError as exc:
                stages[label] = dict(accepted=False, reason=str(exc))
            else:
                stages[label] = dict(accepted=True, result=result)
        records[fault] = stages
        if stages["pair"]["accepted"]:
            failures.append(fault)
    wrong, proposal, strategy = alter(reg, row, policy, "unit")
    together = issue(proposal, wrong, strategy)
    proposal["source_sha256"] = together.expected_sha256
    falsely_labelled = check_subtype_pair(encode(proposal), registry=wrong, policy=strategy, handoff=together)
    save(folder/"jointly_relabelled.json", proposal)
    with (folder/"jointly_relabelled_inventory.json").open("xb") as f:
        f.write(together.content)
    for result, n in ((paired, 2), (falsely_labelled, 3)):
        if (result["training_units"] != n or result["holdout_animals_estimable"] is not None
                or not result["spike_policy_matched"] or not result["source_inventory_matched"]
                or any(result[k] for k in ("independent_origin_verified", "model_fit_verified",
                    "biological_validation", "selection_eligible", "original_payloads_verified"))):
            failures.append("scope")
    admissible = [k for k, checks in records.items() if checks["declaration"]["accepted"]
                  and checks["spike_policy"]["accepted"]]
    if not {"unit", "exchange_currents", "exchange_originals", "swap_owners", "cross_domain"} <= set(admissible):
        failures.append("incomplete counterexamples")
    receipt = dict(context(__file__, cases.__file__, cases.TEMPLATE, PROTOCOL, cases.TEMPLATES/"animals.csv",
                           cases.TEMPLATES/"samples.csv"), paired=paired, attempts=records,
                   always_synthetic=True, recordings_exist=False, separate_checks_pass=admissible,
                   self_declared_change_still_accepted=falsely_labelled, failures=failures)
    save(folder/"receipt.json", receipt)
    index(folder)
    print("unchecked by declarations alone", admissible)
    print("paired faults", len(records), "failures", failures, "consistent mislabelling", 2, "->", 3)
    return int(bool(failures))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(fresh(p.parse_args().output)))
