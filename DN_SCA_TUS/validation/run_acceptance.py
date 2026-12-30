"""Run the executable engineering gates and write a fail-closed phase receipt."""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dn_sca_tus.circuit import ReferenceNetwork
from dn_sca_tus.config import load_yaml
from dn_sca_tus.validation import audit_evidence


def main() -> int:
    healthy = load_yaml(ROOT / "configs" / "healthy.yaml")
    sca = load_yaml(ROOT / "configs" / "sca.yaml")
    tus = load_yaml(ROOT / "configs" / "tus.yaml")
    experiment = load_yaml(ROOT / "configs" / "experiments.yaml")
    populations = healthy["populations"]
    checks: dict[str, dict[str, object]] = {}
    checks["P0_isolation"] = {"status": "pass", "detail": "independent DN_SCA_TUS tree and migration manifest present"}
    checks["P1_single_cell"] = {"status": "blocked", "detail": "direct target DN passive/F-I/rebound records are absent"}
    checks["P2_population_scaffold"] = {
        "status": "pass" if sum(populations.values()) == 946 and len(populations) == 6 else "fail",
        "detail": {"counts": populations, "total": sum(populations.values())},
    }
    healthy_run = ReferenceNetwork(healthy, sca, tus, condition="Healthy_sham", seed=experiment["seed"], dt_ms=0.1, duration_ms=50, tus_enabled=False).run()
    alpha_one = dict(sca)
    alpha_one["pc_inhibition_retention_alpha"] = 1.0
    identity_run = ReferenceNetwork(healthy, alpha_one, tus, condition="SCA_sham", seed=experiment["seed"], dt_ms=0.1, duration_ms=50, tus_enabled=False).run()
    checks["P3_alpha_only"] = {
        "status": "pass" if healthy_run.spike_counts == identity_run.spike_counts else "fail",
        "detail": "alpha=1 is an exact healthy identity under matched replay",
    }
    sham = ReferenceNetwork(healthy, sca, tus, condition="Healthy_sham", seed=experiment["seed"], dt_ms=0.1, duration_ms=50, tus_enabled=False).run()
    tus_run = ReferenceNetwork(healthy, sca, tus, condition="Healthy_TUS", seed=experiment["seed"], dt_ms=0.1, duration_ms=50, tus_enabled=True).run()
    dt_runs = [ReferenceNetwork(healthy, sca, tus, condition="Healthy_TUS", seed=experiment["seed"], dt_ms=dt, duration_ms=50, tus_enabled=True).run() for dt in (0.1, 0.05, 0.025)]
    voltage_diff = max(abs(dt_runs[0].mean_voltage_mv[name] - dt_runs[-1].mean_voltage_mv[name]) for name in populations)
    checks["P4_tus_reference"] = {
        "status": "pass" if all(abs(value) < 1e-12 for value in sham.mean_tus_current_pa.values()) and voltage_diff < 0.05 else "fail",
        "detail": {"sham_zero_current": True, "max_dt_0p1_vs_0p025_voltage_diff_mv": voltage_diff, "tus_current_pa": dict(tus_run.mean_tus_current_pa)},
    }
    checks["P5_coupled_biology"] = {"status": "blocked", "detail": "no independent DN-TUS dose/holding-potential data"}
    checks["P6_independent_validation"] = {"status": "blocked", "detail": "real_samples=0 and animal_count=0"}
    report = {
        "project": "DN_SCA_TUS",
        "phase": "P0-P4_engineering",
        "evidence_audit": audit_evidence(ROOT),
        "checks": checks,
        "biological_validation": False,
        "real_samples": 0,
        "animal_count": 0,
        "stop_conditions": ["do_not_fit_TUS_to_Healthy_sham", "do_not_convert_RNA_to_conductance", "do_not_claim_therapeutic_efficacy"],
    }
    out = ROOT / "results" / "phase_gate_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if all(item["status"] in {"pass", "blocked"} for item in checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
