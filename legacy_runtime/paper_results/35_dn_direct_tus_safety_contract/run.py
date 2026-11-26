#!/usr/bin/env python3
"""DN-direct TUS safety contract.

This branch adds a safety layer downstream of DN34 demo acoustic dose. It can
estimate ideal-water intensity from pressure, but it does not pass the safety
gate without calibrated tissue path, skull absorption, temperature rise, MI/TI,
and cavitation metrics.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
import csv


MODULE_NAME = "35_dn_direct_tus_safety_contract"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 350001

DN34_SUMMARY = PROJECT_ROOT / "paper_results" / "34_dn_direct_tus_demo_acoustic_adapter" / "dn34_demo_acoustic_adapter_summary.json"


@dataclass(frozen=True)
class SafetyMetric:
    metric: str
    value: float | str
    unit: str
    status: str
    equation_or_source: str
    required_for_gate: bool
    rejection_reason: str


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _as_csv_value(value: Any) -> Any:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:.8g}"
    return value


def write_csv(path: Path, rows: Iterable[dict[str, Any]]) -> str:
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return str(path)
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _as_csv_value(row.get(key, "")) for key in fieldnames})
    return str(path)


def write_json(path: Path, payload: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(path)


def load_dn34_summary() -> dict[str, Any]:
    if not DN34_SUMMARY.exists():
        return {"available": False}
    return json.loads(DN34_SUMMARY.read_text(encoding="utf-8"))


def pressure_kpa_to_ideal_intensity_w_cm2(pressure_kpa: float, *, rho_kg_m3: float = 1000.0, c_m_s: float = 1500.0) -> float:
    pressure_pa = float(pressure_kpa) * 1000.0
    intensity_w_m2 = pressure_pa**2 / (2.0 * rho_kg_m3 * c_m_s)
    return intensity_w_m2 / 1.0e4


def build_safety_metrics(dn34: dict[str, Any]) -> list[SafetyMetric]:
    pressure = float(dn34.get("dn_p95_pressure_kpa", 0.0) or 0.0)
    ideal_i = pressure_kpa_to_ideal_intensity_w_cm2(pressure)
    return [
        SafetyMetric(
            metric="dn_p95_pressure",
            value=pressure,
            unit="kPa",
            status="demo_available",
            equation_or_source="DN34 synthetic pressure-volume p95 over synthetic DN mask",
            required_for_gate=True,
            rejection_reason="synthetic_not_skull_aware",
        ),
        SafetyMetric(
            metric="ideal_water_intensity_from_pressure",
            value=ideal_i,
            unit="W/cm2",
            status="preliminary_estimate_only",
            equation_or_source="I = p^2/(2*rho*c), rho=1000 kg/m3, c=1500 m/s; no skull/tissue absorption",
            required_for_gate=False,
            rejection_reason="not_derated_not_tissue_specific",
        ),
        SafetyMetric(
            metric="temperature_rise",
            value="missing",
            unit="degC",
            status="blocked_missing",
            equation_or_source="requires absorption, perfusion/thermal model, exposure duration",
            required_for_gate=True,
            rejection_reason="temperature_rise_missing",
        ),
        SafetyMetric(
            metric="mechanical_index",
            value="missing",
            unit="MI",
            status="blocked_missing",
            equation_or_source="requires rarefactional pressure and carrier frequency in MHz",
            required_for_gate=True,
            rejection_reason="mechanical_index_missing",
        ),
        SafetyMetric(
            metric="thermal_index",
            value="missing",
            unit="TI",
            status="blocked_missing",
            equation_or_source="requires power, tissue model, and application-specific standard",
            required_for_gate=True,
            rejection_reason="thermal_index_missing",
        ),
        SafetyMetric(
            metric="cavitation_risk",
            value="missing",
            unit="categorical/probability",
            status="blocked_missing",
            equation_or_source="requires MI, contrast/nuclei assumptions, medium and pulse conditions",
            required_for_gate=True,
            rejection_reason="cavitation_risk_missing",
        ),
    ]


def build_summary(metrics: list[SafetyMetric], *, seed: int) -> dict[str, Any]:
    blocking = [m.rejection_reason for m in metrics if m.required_for_gate and m.status != "pass"]
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "safety contract only; no safety pass without thermal and cavitation modeling",
        "safety_gate_pass": len(blocking) == 0,
        "blocking_reasons": blocking,
        "metric_count": len(metrics),
        "preliminary_intensity_available": any(m.metric == "ideal_water_intensity_from_pressure" for m in metrics),
        "next_required_data": [
            "carrier frequency and rarefactional pressure for MI",
            "tissue/skull absorption and thermal model for temperature rise",
            "derated intensity and exposure duration",
            "formal safety thresholds matched to species/system",
        ],
    }


def build_report_zh(summary: dict[str, Any]) -> str:
    return f"""# DN35 TUS 安全指标合同

Generated UTC: `{summary['generated_at_utc']}`

## 结论

DN35 接入 DN34 的 demo pressure dose，并给出理想水介质强度估算接口。但当前：

- safety_gate_pass = `{summary['safety_gate_pass']}`
- blocking_reasons = `{';'.join(summary['blocking_reasons'])}`

因此，任何 DN direct TUS candidate 都不能因为 DN30/DN34 的 pressure 结果而被写成安全通过。下一步必须补 MI/TI、温升、组织吸收、颅骨传播和空化风险。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    dn34 = load_dn34_summary()
    metrics = build_safety_metrics(dn34)
    summary = build_summary(metrics, seed=seed)
    outputs = {
        "safety_metrics": write_csv(output_dir / "dn35_safety_metrics.csv", [asdict(row) for row in metrics]),
        "safety_summary": str(output_dir / "dn35_safety_summary.json"),
        "report": str(output_dir / "dn35_safety_contract_report_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["safety_summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_dn34_summary": str(DN34_SUMMARY),
            "claim_boundary": summary["claim_boundary"],
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "summary": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(args.output_dir, seed=int(args.seed))
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
