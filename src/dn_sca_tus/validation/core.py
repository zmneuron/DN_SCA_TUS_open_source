from __future__ import annotations

import csv
import json
from pathlib import Path

import h5py

from ..analysis.core import simulation_h5_files
from ..registry import get_model
from .dn_tus import dn_tus_run_checks
from .physiology import physiology_checks


V2_COUNTS = {
    "dn_excitatory_glutamatergic": 225,
    "dn_inhibitory_nucleo_olivary": 112,
    "dn_inhibitory_local": 37,
}
V2_GUARDRAILS = {
    "dn_excitatory_glutamatergic": (30.0, 80.0),
    "dn_inhibitory_nucleo_olivary": (5.0, 30.0),
    "dn_inhibitory_local": (5.0, 25.0),
    "purkinje_cell": (40.0, 80.0),
    "io": (0.1, 3.0),
}


def _placement_count(group) -> int:
    value = group.attrs.get("len")
    return int(value) if value is not None else 0


def _uses_normal_v2_contract(model_id: str | None) -> bool:
    if not model_id:
        return False
    try:
        entry = get_model(model_id)
    except KeyError:
        return False
    return "three_class_dn" in entry.capabilities


def validate_run(run_dir: Path, *, strict: bool = False, metrics_dir: Path | None = None, report_path: Path | None = None) -> dict:
    run_dir = run_dir.expanduser().resolve()
    metrics_dir = Path(metrics_dir).resolve() if metrics_dir is not None else run_dir / "metrics"
    checks: list[dict] = []
    for name in ("resolved_config.yaml", "software_versions.json", "provenance.json"):
        checks.append({"check": name, "passed": (run_dir / name).is_file()})
    h5_files = simulation_h5_files(run_dir)
    checks.append({"check": "simulation_h5_present", "passed": bool(h5_files)})
    provenance_path = run_dir / "provenance.json"
    model_id = None
    if provenance_path.is_file():
        model_id = json.loads(provenance_path.read_text(encoding="utf-8")).get("model_id")
    for path in h5_files:
        try:
            with h5py.File(path, "r") as handle:
                valid = len(handle.keys()) > 0
        except Exception:
            valid = False
        checks.append({"check": f"h5_readable:{path.name}", "passed": valid})
    if strict:
        checks.append({"check": "analysis_summary_present", "passed": (metrics_dir / "analysis_summary.json").is_file()})
        if _uses_normal_v2_contract(model_id):
            worker_config_path = run_dir / "worker_config.json"
            requested_runs = 1
            if worker_config_path.is_file():
                requested_runs = int(json.loads(worker_config_path.read_text(encoding="utf-8")).get("n_runs", 1))
            completed_runs = len(h5_files)
            required_pass_runs = max(1, int(requested_runs * 0.9 + 0.999999))
            checks.append({
                "check": "v2_completed_runs",
                "passed": completed_runs == requested_runs,
                "completed_runs": completed_runs,
                "requested_runs": requested_runs,
            })
            scaffold = run_dir / "data" / "input_scaffold.hdf5"
            exact_counts = False
            if scaffold.is_file():
                with h5py.File(scaffold, "r") as handle:
                    exact_counts = all(
                        name in handle.get("placement", {}) and _placement_count(handle["placement"][name]) == expected
                        for name, expected in V2_COUNTS.items()
                    )
            checks.append({"check": "v2_population_counts_225_112_37", "passed": exact_counts})
            manifest = metrics_dir / "normal_benchmark_manifest.json"
            checks.append({"check": "v2_benchmark_manifest_present", "passed": manifest.is_file()})
            for filename in (
                "normal_population_metrics.csv",
                "normal_intrinsic_metrics.csv",
                "normal_rebound_metrics.csv",
                "normal_pc_pause_transfer.csv",
                "normal_synaptic_dynamics.csv",
                "normal_cross_seed_summary.csv",
            ):
                checks.append({"check": f"v2_metric:{filename}", "passed": (metrics_dir / filename).is_file()})
            checks.extend(physiology_checks(metrics_dir))
            population_path = metrics_dir / "normal_population_metrics.csv"
            observed = {}
            if population_path.is_file():
                with population_path.open(encoding="utf-8", newline="") as handle:
                    for row in csv.DictReader(handle):
                        population = row.get("population")
                        if population in V2_GUARDRAILS:
                            observed.setdefault(population, {})[row["file"]] = {
                                "rate": float(row["population_mean_rate_hz"]),
                                "silent_fraction": float(row["silent_fraction"]),
                            }
            for population, (lower, upper) in V2_GUARDRAILS.items():
                per_run = observed.get(population, {})
                values = [row["rate"] for row in per_run.values()]
                value = sum(values) / len(values) if values else None
                pass_runs = sum(lower <= rate <= upper for rate in values)
                checks.append({
                    "check": f"v2_guardrail:{population}",
                    "passed": len(values) == requested_runs and pass_runs >= required_pass_runs,
                    "observed_rate_hz": value,
                    "target_hz": [lower, upper],
                    "pass_runs": pass_runs,
                    "required_pass_runs": required_pass_runs,
                    "completed_runs": len(values),
                })
            dn_e_rows = observed.get("dn_excitatory_glutamatergic", {})
            dn_e_silent = [row["silent_fraction"] for row in dn_e_rows.values()]
            checks.append({
                "check": "v2_dn_e_silent_fraction",
                "passed": len(dn_e_silent) == requested_runs and max(dn_e_silent, default=1.0) <= 0.2,
                "maximum_silent_fraction": max(dn_e_silent, default=None),
                "upper_limit": 0.2,
            })
            cross_seed_path = metrics_dir / "normal_cross_seed_summary.csv"
            cross_seed = {}
            if cross_seed_path.is_file():
                with cross_seed_path.open(encoding="utf-8", newline="") as handle:
                    cross_seed = {row["population"]: row for row in csv.DictReader(handle) if row.get("population") in V2_GUARDRAILS}
            for population, (lower, upper) in V2_GUARDRAILS.items():
                row = cross_seed.get(population)
                run_count = int(row["run_count"]) if row else 0
                median = float(row["median_rate_hz"]) if row else None
                p05 = float(row["p05_rate_hz"]) if row else None
                p95 = float(row["p95_rate_hz"]) if row else None
                checks.append({
                    "check": f"v2_cross_seed_distribution:{population}",
                    "passed": (
                        run_count == requested_runs
                        and median is not None
                        and lower <= median <= upper
                        and lower <= p05 <= p95 <= upper
                    ),
                    "run_count": run_count,
                    "median_rate_hz": median,
                    "p05_rate_hz": p05,
                    "p95_rate_hz": p95,
                    "hard_safety_boundary_hz": [lower, upper],
                })
        worker_config_path = run_dir / "worker_config.json"
        worker_config = (
            json.loads(worker_config_path.read_text(encoding="utf-8"))
            if worker_config_path.is_file()
            else {}
        )
        if worker_config.get("dn_tus_protocol_id"):
            requested_runs = int(worker_config.get("n_runs", 1))
            checks.extend(dn_tus_run_checks(run_dir, requested_runs=requested_runs, metrics_dir=metrics_dir))
    scientific_checks = [
        row for row in checks
        if row["check"].startswith(("v2_guardrail:", "v2_cross_seed_distribution:"))
        or row["check"] in {"v2_completed_runs", "v2_dn_e_silent_fraction"}
        or row["check"].startswith(("dn_tus_", "physiology:"))
    ]
    physiological = [row for row in checks if row["check"].startswith("physiology:")]
    rates = [row for row in checks if row["check"].startswith(("v2_guardrail:", "v2_cross_seed_distribution:")) or row["check"] == "v2_dn_e_silent_fraction"]
    structural = [row for row in checks if row not in scientific_checks]
    def status(rows):
        return "not_evaluated" if not rows else ("passed" if all(row["passed"] for row in rows) else "incomplete_or_failed")
    payload = {
        "validation_layers": {
            "software_integrity": status(structural), "rate_guardrails": status(rates),
            "physiology_validation": status(physiological),
            "disease_validation": "not_evaluated", "direct_dn_attribution": "not_evaluated",
            "functional_validation": "not_evaluated",
        },
        "strict": strict,
        "passed": all(row["passed"] for row in checks),
        "checks": checks,
        "scientific_gate_pass": all(row["passed"] for row in scientific_checks) if scientific_checks else None,
        "scientific_gate_scope": "required normal physiology and configured numerical checks only; disease, causal attribution and function have separate statuses",
        "claim_boundary": "Packaging validation does not upgrade scientific evidence level.",
    }
    (report_path or run_dir / "validation_report.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return payload
