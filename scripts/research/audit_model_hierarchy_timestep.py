"""Check timestep sensitivity of the M0/M1/M2 calibration-layer models.

The tolerances are predeclared numerical engineering gates.  They are not
physiological acceptance ranges and cannot select a biological model.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from dn_sca_tus.final_model import ConductanceInput, SimulationConfig, compare_model_hierarchy
from scripts.research.network_artifacts import context, fresh, index, save


TOLERANCES = {"rate_hz": 3.0, "isi_cv": 0.02, "cv2": 0.02, "long_pause_fraction": 0.02}
MODEL_HIERARCHY_SOURCE = Path("src/dn_sca_tus/final_model/model_hierarchy.py")


def inputs() -> dict[str, ConductanceInput]:
    return {
        "H-sham": ConductanceInput(
            excitatory_times_ms=tuple(float(x) for x in np.arange(5.0, 500.0, 30.0)),
            inhibitory_times_ms=tuple(float(x) for x in np.arange(10.0, 500.0, 70.0)),
            excitatory_peak_ns=0.80, inhibitory_peak_ns=0.30,
        ),
        "D-sham": ConductanceInput(
            excitatory_times_ms=tuple(float(x) for x in np.arange(5.0, 500.0, 24.0)),
            inhibitory_times_ms=tuple(float(x) for x in np.arange(10.0, 500.0, 90.0)),
            excitatory_peak_ns=0.86, inhibitory_peak_ns=0.25,
        ),
    }


def run(folder: Path) -> int:
    folder = fresh(folder)
    rows = {}
    for dt in (0.1, 0.05, 0.025):
        comparison = compare_model_hierarchy(
            inputs(),
            config=SimulationConfig(duration_ms=500.0, dt_ms=dt,
                                    holding_current_pa=330.0, seed=20261228),
            null_reference_metrics={"rate_hz": 0.0},
        )
        rows[str(dt)] = {
            model: {condition: dict(metrics) for condition, metrics in model_rows.items()}
            for model, model_rows in comparison.metrics.items()
        }
    differences = {}
    checks = {}
    for model in ("M1_LIF", "M2_AdEx"):
        for metric, tolerance in TOLERANCES.items():
            values = []
            for condition in inputs():
                values.extend((
                    abs(float(rows["0.1"][model][condition][metric])
                        - float(rows["0.05"][model][condition][metric])),
                    abs(float(rows["0.05"][model][condition][metric])
                        - float(rows["0.025"][model][condition][metric])),
                ))
            maximum = max(values)
            key = f"{model}_{metric}_max_abs_difference"
            differences[key] = maximum
            checks[key] = maximum <= tolerance
    checks["null_is_constant"] = all(
        rows[dt]["M0_null"][condition]["rate_hz"] == 0.0
        for dt in rows for condition in inputs()
    )
    checks["finite_outputs"] = all(
        np.isfinite(value)
        for dt in rows for model in rows[dt]
        for condition in rows[dt][model]
        for value in rows[dt][model][condition].values()
    )
    payload = {
        "schema": "model-hierarchy-timestep-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        # ``context`` hashes the full-network package by default.  The
        # hierarchy implementation lives in ``final_model`` and must be
        # explicitly bound to this receipt to avoid a false provenance pass.
        **context(Path(__file__), MODEL_HIERARCHY_SOURCE),
        "dt_ms": [0.1, 0.05, 0.025],
        "seed": 20261228,
        "duration_ms": 500.0,
        "tolerances": TOLERANCES,
        "differences": differences,
        "checks": checks,
        "metrics": rows,
        "claim_boundary": (
            "Timestep sensitivity of synthetic M0/M1/M2 outputs only. These are numerical stability gates, "
            "not biological validation or model-selection evidence."
        ),
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    if not all(checks.values()):
        raise RuntimeError(f"timestep gate failed: {checks}")
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# M0/M1/M2 时间步敏感性审计\n\n"
        "在同一合成事件轴、导纳、seed 和观察窗口下比较 0.1、0.05 和 0.025 ms。"
        "预声明的差异阈值只用于数值稳定性检查，不用于选择生物学模型。\n\n"
        f"全部检查通过，最大差异见 `receipt.json`。\n",
        encoding="utf-8",
    )
    index(folder)
    print(json.dumps({"folder": str(folder), "checks": checks, "passed": True}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))
