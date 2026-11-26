"""Frozen, bounded zero-ultrasound kernel and causal-input diagnostics."""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
import sys
import time

import numpy as np

from dn_sca_tus.assets import sha256_file
from dn_sca_tus.benchmark.physiology import PhysiologyAssets, save_response
from dn_sca_tus.benchmark.physiology_controls import (
    KERNEL_STATES, SYNAPTIC_PATHWAYS, pc_control_response, synaptic_probe,
)
from dn_sca_tus.paths import package_root


SEEDS = (26101101, 26101102, 26101103)


def read(path):
    return json.loads(path.read_text())


def write(path, payload):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    temporary.replace(path)


def export_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader(); writer.writerows(rows)


def cases():
    rows = []
    for name in SYNAPTIC_PATHWAYS:
        for pattern in ("single", "paired_50ms", "train_recovery"):
            rows.append({"case_id": f"synapses/{name}/{pattern}", "kind": "synapse", "kwargs": {
                "connection_name": name, "pattern": pattern, "dt_ms": .1, "seed": SEEDS[0]}})
    for name in ("purkinje_to_dn_excitatory_glutamatergic", "mossy_fibers_to_dn_excitatory_glutamatergic", "mossy_fibers_to_dn_excitatory_glutamatergic_slow"):
        rows.append({"case_id": f"synapses/{name}/startup_single", "kind": "synapse", "kwargs": {
            "connection_name": name, "pattern": "startup_single", "dt_ms": .1, "seed": SEEDS[0]}})
    for seed in SEEDS:
        for mf in (False, True):
            for condition, off in (("no_pause", False), ("shared_pause", False), ("time_shuffled", False), ("shared_pause", True)):
                rows.append({"case_id": f"timing/{seed}/mf{int(mf)}/{condition}_off{int(off)}", "kind": "timing",
                             "kwargs": {"seed": seed, "condition": condition, "connection_off": off, "common_mf": mf}})
    for name in ("purkinje_to_dn_excitatory_glutamatergic", "purkinje_to_dn_inhibitory_nucleo_olivary", "purkinje_to_dn_inhibitory_local", "mossy_fibers_to_dn_excitatory_glutamatergic_slow"):
        rows.append({"case_id": f"numerical/{name}/single_dt005", "kind": "synapse", "kwargs": {
            "connection_name": name, "pattern": "single", "dt_ms": .05, "seed": SEEDS[0]}})
    assert len(rows) == 64
    return rows


def simulation_sources(root):
    paths = [
        root / "src/dn_sca_tus/benchmark/physiology.py", root / "src/dn_sca_tus/benchmark/physiology_controls.py",
        root / "src/dn_sca_tus/benchmark/metrics.py", root / "src/dn_sca_tus/benchmark/protocols.py",
        Path(__file__).resolve(), Path(os.environ["DNSCA_CEREBMODULE_PATH"]),
    ]
    header = Path(sys.prefix) / "include/nest/tsodyks2_synapse.h"
    if header.is_file(): paths.append(header)
    return {str(p.resolve()): sha256_file(p) for p in paths}


def validate_response(summary):
    raw = Path(summary["raw_response"])
    if not raw.is_file() or sha256_file(raw) != summary["raw_sha256"]:
        raise ValueError("Missing or changed raw diagnostic response")
    if summary["response_origin"] != "simulated_postsynaptic_or_intrinsic_response":
        raise ValueError("Actual response provenance required")


def summarize(out, completed, ledger):
    synapses, timing, algebra = [], [], []
    for case, summary in completed:
        validate_response(summary)
        with np.load(summary["raw_response"]) as raw:
            params = summary["runtime"]["cell_synaptic_parameters"]
            reconstructed = sum(raw[state] * (params[f"E_rev{i}"] - raw["V_m"]) for i, state in KERNEL_STATES.items())
            current_error = float(np.max(np.abs(reconstructed - raw["I_syn"])))
        algebra.append({"case_id": case["case_id"], "current_law_max_error_pA": current_error})
        if case["kind"] == "synapse":
            for receptor, metrics in summary["receptor_metrics"].items():
                row = {"case_id": case["case_id"], "connection": summary["connection_name"],
                       "pattern": summary["protocol"]["pattern"], "dt_ms": summary["runtime"]["dt_ms"],
                       "receptor": receptor, **{k: v for k, v in metrics.items() if not isinstance(v, list)}}
                row.update({"initial_x": summary["runtime"]["synapse_initial_readback"]["x"][0],
                            "initial_u": summary["runtime"]["synapse_initial_readback"]["u"][0],
                            "U": summary["runtime"]["synapse_initial_readback"]["U"][0],
                            "raw_response": summary["raw_response"]})
                synapses.append(row)
        else:
            timing.append({"case_id": case["case_id"], "seed": summary["runtime"]["seed"], "common_mf": summary["common_mf"],
                           "condition": summary["condition"], "connection_off": summary["connection_off"],
                           **summary["metrics"], "raw_response": summary["raw_response"]})
    contrasts = []
    for seed in SEEDS:
        for mf in (False, True):
            group = {(r["condition"], r["connection_off"]): r for r in timing if r["seed"] == seed and r["common_mf"] == mf}
            pause, no_pause, shuffled, cut = (group[k]["during_minus_baseline_hz"] for k in (("shared_pause", False), ("no_pause", False), ("time_shuffled", False), ("shared_pause", True)))
            contrasts.append({"seed": seed, "common_mf": mf, "pause_minus_no_pause_hz": pause - no_pause,
                              "pause_minus_time_shuffled_hz": pause - shuffled, "pause_minus_source_cut_hz": pause - cut,
                              "source_cut_window_change_hz": cut,
                              "replicate_unit": "computational_seed_not_within_seed_event_or_animal"})
    numerical = []
    for finer in (r for r in synapses if r["dt_ms"] == .05):
        coarse = next(r for r in synapses if r["connection"] == finer["connection"] and r["pattern"] == "single" and r["dt_ms"] == .1)
        numerical.append({"connection": finer["connection"], "dt_coarse_ms": .1, "dt_fine_ms": .05,
                          "fitted_amplitude_difference_nS": finer["first_event_amplitude_nS"] - coarse["first_event_amplitude_nS"],
                          "sampled_peak_difference_nS": finer["maximum_kernel_nS"] - coarse["maximum_kernel_nS"],
                          "boundary": "Kernel discretization check; not whole-neuron/network convergence"})
    export_csv(out / "synapse_summary.csv", synapses)
    export_csv(out / "timing_summary.csv", timing)
    export_csv(out / "paired_timing_contrasts.csv", contrasts)
    export_csv(out / "numerical_kernel_checks.csv", numerical)
    law_error = max(r["nest_event_law_max_error_nS"] for r in synapses)
    kernel_error = max(r["kernel_relative_residual"] or 0. for r in synapses)
    current_error = max(r["current_law_max_error_pA"] for r in algebra)
    implementation_pass = law_error < 1e-8 and kernel_error < 1e-8 and current_error < 1e-8 and all(abs(r["fitted_amplitude_difference_nS"]) < 1e-8 for r in numerical)
    report = {"status": "diagnostics_completed_not_biologically_validated", "G2_passed": False,
              "completed_case_count": len(completed), "synaptic_case_count": sum(c["kind"] == "synapse" and not c["case_id"].startswith("numerical") for c, _ in completed),
              "timing_case_count": len(timing), "kernel_numerical_case_count": len(numerical),
              "execution_status_counts": {status: sum(v["status"] == status for v in ledger.values()) for status in sorted({v["status"] for v in ledger.values()})},
              "engineering_checks": {"passed": implementation_pass, "event_law_max_error_nS": law_error,
                                     "kernel_max_relative_residual": kernel_error, "current_law_max_error_pA": current_error},
              "normal_parameters_modified": False, "ultrasound_enabled": False,
              "calibration_executed": False, "qualified_heldout_target_count": 0,
              "remaining_gaps": ["condition-matched independent physiology", "local inhibitory and NO identity",
                                 "full PC-DN-IO circuit specificity", "final-candidate neuron/network numerical convergence"],
              "statistical_boundary": "Three fixed computational seeds; six events per seed are repeated observations, not independent animals.",
              "current_reconstruction_checks": algebra}
    write(out / "diagnostic_report.json", report)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=package_root() / "research/normal_physiology_v2")
    args = parser.parse_args(); out = args.output.resolve(); out.mkdir(parents=True, exist_ok=True)
    root = package_root(); assets = PhysiologyAssets.normal_v2(); planned = cases()
    contract = {"schema_version": 1, "case_limit": 64, "automatic_seed_escalation": False,
                "automatic_retry": False, "normal_assets": assets.provenance(), "simulation_sources": simulation_sources(root),
                "cases": planned, "engineering_tolerance": {"event_law_nS": 1e-8, "kernel_relative_residual": 1e-8, "current_law_pA": 1e-8},
                "scientific_acceptance_thresholds": None}
    contract_path = out / "execution_contract.json"
    if contract_path.is_file() and read(contract_path) != contract:
        raise RuntimeError("Execution contract changed; preserve completed evidence and diagnose before planning a revision")
    if not contract_path.is_file(): write(contract_path, contract)
    ledger_path = out / "execution_ledger.json"; ledger = read(ledger_path) if ledger_path.is_file() else {}
    adoption_path = out / "pilot_adoption.json"; adoption = read(adoption_path) if adoption_path.is_file() else {}
    completed = []; new_count = reused = 0
    for case in planned:
        case_id = case["case_id"]
        prior = ledger.get(case_id)
        if prior:
            if prior["status"] not in {"completed", "adopted_pilot"}:
                raise RuntimeError(f"Recorded failure/incomplete execution requires diagnosis: {case_id}")
            summary = read(Path(prior["summary_path"])); validate_response(summary); reused += 1
        elif case_id in adoption:
            adopted = adoption[case_id]
            for path, expected in adopted["source_hashes"].items():
                if sha256_file(Path(path)) != expected: raise RuntimeError("Pilot simulation code changed")
            path = Path(adopted["summary_path"])
            if sha256_file(path) != adopted["summary_sha256"]: raise RuntimeError("Pilot metadata changed")
            summary = read(path); validate_response(summary)
            if adopted["kwargs"] != case["kwargs"] or summary["source_assets"] != assets.provenance():
                raise RuntimeError("Pilot inputs do not match the frozen case")
            ledger[case_id] = {"status": "adopted_pilot", "summary_path": str(path), "raw_sha256": summary["raw_sha256"], "elapsed_seconds": None}
            write(ledger_path, ledger); reused += 1
        else:
            if len(ledger) >= contract["case_limit"]: raise RuntimeError("Frozen diagnostic budget exhausted")
            ledger[case_id] = {"status": "running", "kwargs": case["kwargs"]}; write(ledger_path, ledger)
            started = time.monotonic()
            try:
                fn = synaptic_probe if case["kind"] == "synapse" else pc_control_response
                response = fn(**case["kwargs"], assets=assets)
                destination = out / "responses" / case_id
                summary = save_response(response, destination); validate_response(summary)
                ledger[case_id].update({"status": "completed", "summary_path": str(destination / "response.json"), "raw_sha256": summary["raw_sha256"]})
                new_count += 1
            except Exception as exc:
                ledger[case_id].update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"})
                raise
            finally:
                ledger[case_id]["elapsed_seconds"] = time.monotonic() - started
                write(ledger_path, ledger)
        completed.append((case, summary))
        print(f"{len(completed)}/{len(planned)} {case_id}", flush=True)
    report = summarize(out, completed, ledger)
    write(out / "last_invocation.json", {"new_simulations": new_count, "reused_responses": reused, "case_limit": 64})
    print(json.dumps({"completed": len(completed), "new_simulations": new_count, "reused_responses": reused,
                      "engineering_checks": report["engineering_checks"], "G2_passed": False}), flush=True)


if __name__ == "__main__":
    main()
