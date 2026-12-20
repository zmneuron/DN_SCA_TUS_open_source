"""Synthetic labels only. Check dossier, tabular metadata and spontaneous-roster agreement."""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

from dn_sca_tus.full_network.disease import load_subtype_intake
from dn_sca_tus.full_network.measurements import SpikePolicy, load_registry
from scripts.research.audit_subtype_intake import TEMPLATE
from scripts.research.network_artifacts import RESEARCH, ROOT, context, fresh, index, save

TEMPLATES = TEMPLATE.parent / "animal_data_templates"
PROTOCOL = RESEARCH / "cycle_13/dossier_protocol.md"
# Independently transcribed from the locked test protocol, not the production mapping.
CASES = {
    "capacitance": ("pass", "pF", "C_pF"),
    "input_resistance": ("pass", "MOhm", "effective_resistance"),
    "time_constant": ("pass", "ms", "effective_tau"),
    "threshold": ("thr", "mV", "Vth_mV"),
    "fi_curve": ("fi", "pA_Hz", "intrinsic_response"),
    "epsc": ("exc", "pA", "excitatory_waveform"),
    "ipsc": ("inh", "pA", "inhibitory_waveform"),
}


def token(text):
    return sha256(text.encode("ascii")).hexdigest()


def register(folder):
    """Opaque test identifiers have no associated recording files or biological values."""
    animals = []
    for owner, split, condition in (("a", "train", "D_sham"), ("b", "held_out", "D_sham"),
                                    ("c", "train", "D_TUS")):
        animals.append(dict(animal_id=owner, litter_id=f"group-{owner}", split=split, condition=condition,
                            batch_id="fiction", aliases_json=json.dumps(["alias-"+owner]), evidence_label="synthetic"))
    samples = []
    for name, owner, kind, unit, component in (
        ("pass", "a", "passive_intrinsic", "cell-alpha", ""),
        ("thr", "a", "spike_threshold", "Cell-ALPHA", ""),
        ("fi", "a", "fi_response", "cell-alpha", ""),
        ("exc", "a", "synaptic_current", "cell-beta", "EPSC"),
        ("inh", "a", "synaptic_current", "CELL-BETA", "IPSC"),
        ("held", "b", "spontaneous", "cell-alpha", ""),
        ("held-input", "b", "passive_intrinsic", "cell-theta", ""),
        ("response", "c", "passive_intrinsic", "cell-alpha", ""),
        ("outcome", "a", "spontaneous", "cell-gamma", ""),
    ):
        samples.append(dict(sample_id=name, animal_id=owner, modality=kind, preparation="synthetic",
                            source_sha256=token(name+":export"), identity_status="confirmed",
                            evidence_label="synthetic", unit_id=unit, component=component,
                            original_sha256=token(name+":original")))
    return animals, samples


def files(folder, animals, samples):
    for name, rows in (("animals.csv", animals), ("samples.csv", samples)):
        with (TEMPLATES/name).open(newline="") as f:
            header = next(csv.reader(f))
        with (folder/name).open("x", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=header, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return load_registry(folder/"animals.csv", folder/"samples.csv", evidence_label="synthetic")


def policy():
    return SpikePolicy("synthetic", "Lat", "left", "glutamatergic", "cell_attached", 30, 35,
                       0, 1000, token("synthetic-detector"), 10_000)


def dossier(registry, fields=CASES):
    row = json.loads(TEMPLATE.read_bytes())
    row.update(evidence_label="synthetic", nucleus="Lat", preparation="synthetic",
               registry_sha256=registry.sha256, source_locator="synthetic:labels-only",
               source_sha256=token("labels-only"), holdout_animal_ids=["alias-b"],
               training_subjects=[dict(animal_id="alias-a", age=None, age_unit=None, disease_stage=None)],
               input_measurements=[])
    for name in fields:
        sample, unit, constraint = CASES[name]
        row["input_measurements"].append(dict(animal_id="a", sample_id=sample, measurement=name, unit=unit,
                                             constraint=constraint, source_sha256=token(sample+":export")))
    return row


def review(folder, registry, row, name="metadata"):
    path = folder/(name+".json")
    save(path, row)
    return load_subtype_intake(path, registry=registry).receipt()


def main(output):
    folder = fresh(output)
    animals, samples = register(folder)
    sources = [__file__, ROOT/"scripts/research/audit_subtype_intake.py", PROTOCOL,
               TEMPLATE, TEMPLATES/"animals.csv", TEMPLATES/"samples.csv"]
    result = dict(context(*sources), data_kind="synthetic_metadata_only", recordings_exist=False,
                  original_payloads_verified=False, selection_eligible=False, failures=[])
    try:
        registry = files(folder, animals, samples)
        policy().validate_roster(registry)
        result["registry_sha256"] = registry.sha256
        result["review"] = summary = review(folder, registry, dossier(registry))
        expected = dict(training_samples=5, training_subjects=1, training_units=2, measurement_rows=7,
                        holdout_ids=1, status="synthetic_interface_only", automatic_activation=False,
                        disease_status="unparameterized_neutral", original_payloads_verified=False,
                        holdout_outcomes_read=False, biological_validation=False, runtime_profile="SCA_unspecified")
        result["failures"].extend(k for k, v in expected.items() if summary.get(k) != v)
    except ValueError as exc:
        result["failures"].append(str(exc))
    save(folder/"receipt.json", result)
    index(folder)
    print(result.get("review"), "failures", result["failures"])
    return int(bool(result["failures"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(main(**vars(parser.parse_args())))
