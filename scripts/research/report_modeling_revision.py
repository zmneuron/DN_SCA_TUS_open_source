"""Assemble execution evidence without rerunning networks or changing plan gates."""
from __future__ import annotations

import csv
import difflib
import json
from pathlib import Path
import tarfile
import xml.etree.ElementTree as ET

from dn_sca_tus.assets import sha256_file
from dn_sca_tus.benchmark.metrics import population_metrics


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "research/modeling_revision_execution_v1"
NORMAL = ROOT / "research/normal_physiology_v1"


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def read(path):
    return json.loads(path.read_text())


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main():
    before = read(OUT / "source_snapshot.json")["files"]
    extra = [
        "src/dn_sca_tus/analysis/recording.py", "src/dn_sca_tus/benchmark/physiology.py",
        "src/dn_sca_tus/validation/physiology.py", "src/dn_sca_tus/stimulation/exposure.py",
        "src/dn_sca_tus/simulation/contracts.py", "src/dn_sca_tus/simulation/identity.py",
        "tests/unit/test_modeling_revision.py", "tests/unit/test_physiology_revision.py",
        "tests/unit/test_execution_identity.py", "scripts/research/reanalyze_modeling_revision.py",
        "scripts/research/verify_modeling_revision_nest.py", "scripts/research/run_zero_ultrasound_diagnostics.py",
        "scripts/research/report_modeling_revision.py",
    ]
    after = {p: sha256_file(ROOT / p) for p in sorted(set(before) | set(extra))}
    changed = [{"path": p, "before": before.get(p), "after": h} for p, h in after.items() if before.get(p) != h]
    protected = [p for p in before if p.startswith(("models/", "assets/", ".local/", "legacy_runtime/cerebellar_models/"))]
    protection = {"passed": all(before[p] == after[p] for p in protected), "file_count": len(protected),
                  "files": {p: {"before": before[p], "after": after[p]} for p in protected}}
    save(OUT / "protected_assets_verification.json", protection)
    save(OUT / "source_after.json", {"files": after, "changes": changed, "source_before_archive_sha256": sha256_file(OUT / "source_before.tar.gz")})
    patch = []
    with tarfile.open(OUT / "source_before.tar.gz") as archive:
        archived = set(archive.getnames())
        for item in changed:
            path = item["path"]
            old = archive.extractfile(path).read().decode() if path in archived else ""
            new = (ROOT / path).read_text()
            patch.extend(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                         fromfile="a/" + path if path in archived else "/dev/null", tofile="b/" + path))
    (OUT / "changes.patch").write_text("".join(patch))

    junit = ET.parse(OUT / "pytest_final.xml").getroot()
    suites = list(junit.iter("testsuite"))
    tests = {name: sum(int(s.get(name, 0)) for s in suites) for name in ("tests", "failures", "errors", "skipped")}
    tests["passed"] = tests["tests"] - tests["failures"] - tests["errors"] - tests["skipped"]
    tests["scope"] = "14 selected affected unit/integration test files, not the complete repository suite"
    tests["log"] = "pytest_final.log"
    cases = [c.attrib["classname"] + "::" + c.attrib["name"] for c in junit.iter("testcase") if not len(c)]
    native = read(OUT / "nest_integration.json")
    smoke = read(OUT / "full_network_smoke.json")
    history = read(OUT / "reanalysis_summary.json")
    save(OUT / "ablation_matrix.json", {
        "evidence_type": "passed_regression_case_index_with_native_current_checks",
        "tests": [c for c in cases if any(token in c for token in ("ablation", "total_route", "local_response", "sensory_only", "direct_plus_sensory"))],
        "native_cell_checks": native["cell_checks"], "native_raw_report": "nest_integration.json",
        "semantics": "Fast effector blockade preserves upstream phenomenological AHP state; total direct blockade stops its input.",
        "boundary": "No claim that every combination has been simulated in the full network."})
    save(OUT / "reversal_readback_report.json", {
        "passed": native["passed"], "cell_checks": native["cell_checks"],
        "one_ns_current_law_max_error_pA": native["one_ns_current_law_max_error_pA"],
        "raw_trace_report": "nest_integration.json"})
    save(OUT / "exposure_contract_report.json", {
        "status": "interface_verified_physical_exposure_unvalidated", "scaling_policy": "exact_reference_only",
        "tests": [c for c in cases if any(t in c for t in ("dose", "source_pressure", "acoustics3d_runtime_export", "same_spatial"))],
        "legacy_field_assets_modified": False, "legacy_spatial_reruns_require_new_qualified_reference": True,
        "thermal_validation": "not_evaluated", "sensory_transfer_validation": "not_evaluated"})
    save(OUT / "candidate_capability_contract.json", {
        "status": "software_contract_verified", "explicit_capabilities": True,
        "tests": [c for c in cases if any(t in c for t in ("capabilities", "candidate_stale", "execution_identity"))],
        "normal_candidate_frozen": False, "disease_candidate_created": False})
    save(OUT / "validation_contract_report.json", {
        "full_network_smoke": smoke, "negative_evidence_tests": [c for c in cases if "physiology" in c or "calibration_rejects" in c],
        "empty_csv_is_biological_evidence": False})
    summary, _ = population_metrics([0., 200., 1000.], [11, 11, 11], neuron_ids=list(range(11, 347, 3)), start_ms=0., stop_ms=1000.)
    save(OUT / "analysis_regression_cases.json", {
        "counterexample_kind": "constructed_software_fixture_not_biological_data", "IO_112_cells": summary,
        "tests": [c for c in cases if any(t in c for t in ("silent", "boundaries", "scope", "coverage", "unrecorded"))]})

    diagnostic = read(NORMAL / "paired_diagnostics/diagnostic_status.json")
    raw_checks = []
    for path in sorted((NORMAL / "paired_diagnostics").rglob("response.json")):
        item = read(path)
        raw_checks.append({"response": str(path.relative_to(ROOT)), "raw": item["raw_response"],
                           "passed": sha256_file(Path(item["raw_response"])) == item["raw_sha256"]})
    g2 = {
        "gate": "G2", "status": "incomplete", "passed": False,
        "diagnostics": diagnostic, "raw_response_integrity": raw_checks,
        "source_prior_count": len(rows(NORMAL / "physiology_targets.csv")),
        "qualified_heldout_target_count": 0, "calibration_executed": False, "frozen_candidate_created": False,
        "remaining_work": [
            "Select reference domains and resolve DN_I_local and projection-qualified NO identity.",
            "Extract condition-matched raw observations, units and uncertainty; freeze training/held-out roles.",
            "Add MF, NO and local synaptic waveform/train/recovery diagnostics and source-linked comparisons.",
            "Validate PC-DN-IO timing against scrambled/common-input/source-cut controls and independent observations.",
            "Fit actual output with fixed evaluation budgets only after qualified training targets exist.",
            "Validate held-out physiology and numerical convergence before freezing the normal candidate.",
        ],
        "unsupported_claims": ["validated normal physiology", "identified CaT/SK mechanism", "SCA rescue", "functional efficacy"],
    }
    save(NORMAL / "G2_normal_report.json", g2)
    g1_pass = tests["failures"] == tests["errors"] == tests["skipped"] == 0 and native["passed"] and protection["passed"] and smoke["layers"]["software_integrity"] == "passed"
    g1 = {"gate": "G1", "status": "engineering_verified" if g1_pass else "incomplete", "passed": g1_pass,
          "allowed_scope": "Begin real-output zero-ultrasound physiology work; no biological or therapeutic promotion.",
          "tests": tests, "native_NEST_passed": native["passed"], "full_network_smoke": smoke,
          "protected_assets": {"file_count": protection["file_count"], "passed": protection["passed"]},
          "historical_reanalysis": history, "changed_existing_source_files": sum(c["before"] is not None for c in changed),
          "new_source_test_scripts": sum(c["before"] is None for c in changed),
          "uncompleted_old_tests": "The audit's 21 WHS tests were not rerun; no full-suite claim.",
          "historical_selective_reruns_executed": False,
          "historical_rerun_prerequisite": "First qualify source pressure/exposure and frozen model state; retain raw historical evidence.",
          "remaining_mechanism_limitations": ["expected_direction still selects part of stimulation", "PRF dependence at fixed duty is not identified", "AHP is envelope driven; planned S4-02"]}
    save(OUT / "G1_engineering_report.json", g1)
    plan = read(ROOT / "research/modeling_revision_plan_20261011/stage_gates.json")
    stages = {"document_type": "observed_execution_status", "disease_target": plan["disease_target"], "stages": [
        {"stage": 1, "status": g1["status"], "gate_pass": g1_pass, "report": str(OUT / "G1_engineering_report.json")},
        {"stage": 2, "status": "diagnostics_completed_validation_incomplete", "gate_pass": False, "report": str(NORMAL / "G2_normal_report.json")},
        *[{"stage": i, "status": "not_started_waiting_for_previous_scientific_gate", "gate_pass": None} for i in (3, 4, 5)],
    ]}
    save(OUT / "execution_stage_status.json", stages)
    package_rows = []
    details = {
        "S2-01": "11 source priors separated by reference domain; raw targets and held-out split unavailable",
        "S2-02": "15 intrinsic and 4 rebound real NEST diagnostics; biological validation pending",
        "S2-03": "9 actual PC synapse diagnostics; MF/NO/local and train/recovery validation pending",
        "S2-04": "4 paired PC-DN probes with connection-off controls; full network specificity pending",
        "S2-05": "Parameter-only objective disabled; bounded observed-response evaluator implemented; no fitting performed",
        "S2-06": "No independently validated normal candidate or convergence report",
    }
    for item in rows(ROOT / "research/modeling_revision_plan_20261011/work_packages.csv"):
        stage = int(item["stage"])
        package_rows.append({"task_id": item["task_id"], "stage": stage, "title": item["title"],
                             "execution_status": "implemented_verified" if stage == 1 else "partially_implemented" if stage == 2 and item["task_id"] != "S2-06" else "not_completed" if stage == 2 else "not_started",
                             "evidence_or_gap": details.get(item["task_id"], "G1_engineering_report.json" if stage == 1 else "Previous scientific gate and source-qualified data required")})
    with (OUT / "work_package_status.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=package_rows[0]); writer.writeheader(); writer.writerows(package_rows)
    evidence = [p for p in OUT.glob("*") if p.is_file() and p.name not in {"execution_evidence_manifest.json", "source_before.tar.gz"}]
    evidence += [p for p in NORMAL.glob("*") if p.is_file()]
    save(OUT / "execution_evidence_manifest.json", {"files": {str(p.relative_to(ROOT)): sha256_file(p) for p in sorted(evidence)}})
    assert protection["passed"] and all(c["passed"] for c in raw_checks)
    print(json.dumps({"G1": g1["status"], "tests": tests["passed"], "protected_assets": len(protected),
                      "diagnostic_raw_files_verified": len(raw_checks), "G2": g2["status"], "changed_sources": len(changed)}))


if __name__ == "__main__":
    main()
