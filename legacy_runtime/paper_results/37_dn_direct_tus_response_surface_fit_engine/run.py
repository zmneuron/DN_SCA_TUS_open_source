#!/usr/bin/env python3
"""DN cell-type TUS response-surface fit engine.

This branch is the executable fitter for the DN36 data contract. It does not
invent data. If no validated cell-type response table is provided, fitting is
blocked. If a DN36-compatible table is provided, it fits a transparent
polynomial least-squares response surface and evaluates held-out polarity.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np


MODULE_NAME = "37_dn_direct_tus_response_surface_fit_engine"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 370001
DEFAULT_INPUT = MODULE_DIR / "dn_cell_type_response_data.csv"
DN36_RUN = PROJECT_ROOT / "paper_results" / "36_dn_direct_tus_cell_type_response_contract" / "run.py"


@dataclass(frozen=True)
class FitSummaryRow:
    cell_type: str
    fit_status: str
    train_rows: int
    heldout_rows: int
    feature_count: int
    rmse_delta_rate_hz: float | str
    polarity_accuracy: float | str
    ca_rmse: float | str
    rejection_reasons: str


@dataclass(frozen=True)
class PredictionRow:
    cell_type: str
    split: str
    observed_delta_rate_hz: float
    predicted_delta_rate_hz: float
    observed_polarity: str
    predicted_polarity: str
    observed_ca_response: float
    predicted_ca_response: float


@dataclass(frozen=True)
class CoefficientRow:
    cell_type: str
    target: str
    feature: str
    coefficient: float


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
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _as_csv_value(row.get(key, "")) for key in fieldnames})
    return str(path)


def write_json(path: Path, payload: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(path)


def load_dn36_module():
    spec = importlib.util.spec_from_file_location("dn36_contract_for_dn37", DN36_RUN)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import DN36 from {DN36_RUN}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)  # type: ignore[attr-defined]
    return module


def read_response_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def ffloat(row: dict[str, Any], key: str) -> float:
    return float(row[key])


FEATURES = (
    "bias",
    "pressure",
    "prf",
    "duty",
    "duration",
    "baseline",
    "pressure_x_duty",
    "prf_x_duty",
    "pressure_sq",
)


def feature_vector(row: dict[str, Any]) -> list[float]:
    p = ffloat(row, "local_pressure_kpa") / 100.0
    prf = ffloat(row, "prf_hz") / 1000.0
    duty = ffloat(row, "duty_cycle")
    dur = ffloat(row, "sonication_duration_ms") / 1000.0
    baseline = ffloat(row, "baseline_rate_hz") / 50.0
    return [1.0, p, prf, duty, dur, baseline, p * duty, prf * duty, p * p]


def polarity(value: float) -> str:
    if value < -1e-9:
        return "suppressive"
    if value > 1e-9:
        return "facilitatory"
    return "neutral"


def fit_linear(train_rows: list[dict[str, Any]], target: str) -> np.ndarray:
    x = np.asarray([feature_vector(row) for row in train_rows], dtype=float)
    y = np.asarray([ffloat(row, target) for row in train_rows], dtype=float)
    coef, *_ = np.linalg.lstsq(x, y, rcond=None)
    return coef


def predict(coef: np.ndarray, rows: list[dict[str, Any]]) -> np.ndarray:
    if not rows:
        return np.asarray([], dtype=float)
    x = np.asarray([feature_vector(row) for row in rows], dtype=float)
    return x @ coef


def fit_response_surfaces(rows: list[dict[str, Any]]) -> tuple[list[FitSummaryRow], list[PredictionRow], list[CoefficientRow]]:
    dn36 = load_dn36_module()
    audits = dn36.audit_response_dataset(rows)
    summaries: list[FitSummaryRow] = []
    preds: list[PredictionRow] = []
    coeffs: list[CoefficientRow] = []
    for audit in audits:
        cell_rows = [row for row in rows if row.get("cell_type") == audit.cell_type]
        train = [row for row in cell_rows if str(row.get("split", "")).lower() == "train"]
        heldout = [row for row in cell_rows if str(row.get("split", "")).lower() == "heldout"]
        if not audit.fit_gate_pass:
            summaries.append(
                FitSummaryRow(
                    cell_type=audit.cell_type,
                    fit_status="blocked_contract_failed",
                    train_rows=len(train),
                    heldout_rows=len(heldout),
                    feature_count=len(FEATURES),
                    rmse_delta_rate_hz="",
                    polarity_accuracy="",
                    ca_rmse="",
                    rejection_reasons=audit.rejection_reasons,
                )
            )
            continue
        delta_coef = fit_linear(train, "delta_rate_hz")
        ca_coef = fit_linear(train, "ca_response")
        for target, coef in (("delta_rate_hz", delta_coef), ("ca_response", ca_coef)):
            for feature, value in zip(FEATURES, coef):
                coeffs.append(CoefficientRow(audit.cell_type, target, feature, float(value)))
        delta_pred = predict(delta_coef, heldout)
        ca_pred = predict(ca_coef, heldout)
        delta_obs = np.asarray([ffloat(row, "delta_rate_hz") for row in heldout], dtype=float)
        ca_obs = np.asarray([ffloat(row, "ca_response") for row in heldout], dtype=float)
        rmse = float(np.sqrt(np.mean((delta_pred - delta_obs) ** 2))) if heldout else float("nan")
        ca_rmse = float(np.sqrt(np.mean((ca_pred - ca_obs) ** 2))) if heldout else float("nan")
        acc = float(np.mean([polarity(p) == polarity(o) for p, o in zip(delta_pred, delta_obs)])) if heldout else float("nan")
        for row, dp, cp in zip(heldout, delta_pred, ca_pred):
            obs_delta = ffloat(row, "delta_rate_hz")
            obs_ca = ffloat(row, "ca_response")
            preds.append(
                PredictionRow(
                    cell_type=audit.cell_type,
                    split="heldout",
                    observed_delta_rate_hz=obs_delta,
                    predicted_delta_rate_hz=float(dp),
                    observed_polarity=polarity(obs_delta),
                    predicted_polarity=polarity(float(dp)),
                    observed_ca_response=obs_ca,
                    predicted_ca_response=float(cp),
                )
            )
        status = "pass_heldout_polarity" if acc >= 0.80 else "fail_heldout_polarity"
        summaries.append(
            FitSummaryRow(
                cell_type=audit.cell_type,
                fit_status=status,
                train_rows=len(train),
                heldout_rows=len(heldout),
                feature_count=len(FEATURES),
                rmse_delta_rate_hz=rmse,
                polarity_accuracy=acc,
                ca_rmse=ca_rmse,
                rejection_reasons="" if status.startswith("pass") else "heldout_polarity_accuracy_below_0p80",
            )
        )
    return summaries, preds, coeffs


def build_summary(fits: list[FitSummaryRow], rows: list[dict[str, Any]], *, seed: int, input_path: Path) -> dict[str, Any]:
    pass_all = bool(fits) and all(row.fit_status == "pass_heldout_polarity" for row in fits)
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "input_path": str(input_path),
        "input_rows": len(rows),
        "claim_boundary": "response-surface fit engine only; fitted result is valid only for DN36-compatible real data",
        "fit_pass_all_cell_types": pass_all,
        "fit_status_by_cell_type": {row.cell_type: row.fit_status for row in fits},
        "blocked_or_failed": [row.cell_type for row in fits if row.fit_status != "pass_heldout_polarity"],
        "next_required_data": "Provide DN36-compatible real calcium/ephys response table; do not use DN30 proxy data as real fit input.",
    }


def build_report_zh(summary: dict[str, Any]) -> str:
    return f"""# DN37 DN 细胞型 TUS 响应面拟合引擎

Generated UTC: `{summary['generated_at_utc']}`

## 结论

DN37 已实现 DN36 schema 的响应面拟合器。当前输入行数为 `{summary['input_rows']}`，fit_pass_all_cell_types = `{summary['fit_pass_all_cell_types']}`。

如果没有真实 DN_E / DN_I_local / DN_I_NO calcium/ephys 数据，拟合保持 blocked。若将来提供符合 DN36 schema 的数据，本分支会输出 held-out polarity accuracy、delta-rate RMSE、Ca response RMSE 和模型系数。

边界：不能用 DN30 proxy polarity 或最终 DN_E firing rate 反推真实 response surface。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED, input_path: Path = DEFAULT_INPUT) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = read_response_rows(Path(input_path))
    fits, preds, coeffs = fit_response_surfaces(rows)
    summary = build_summary(fits, rows, seed=seed, input_path=Path(input_path))
    outputs = {
        "fit_summary": write_csv(output_dir / "dn37_response_surface_fit_summary.csv", [asdict(row) for row in fits]),
        "heldout_predictions": write_csv(output_dir / "dn37_heldout_predictions.csv", [asdict(row) for row in preds]),
        "model_coefficients": write_csv(output_dir / "dn37_model_coefficients.csv", [asdict(row) for row in coeffs]),
        "fit_engine_summary": str(output_dir / "dn37_fit_engine_summary.json"),
        "report": str(output_dir / "dn37_response_surface_fit_engine_report_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["fit_engine_summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "input_path": str(input_path),
            "claim_boundary": summary["claim_boundary"],
        },
    )
    return {"output_dir": str(output_dir), "outputs": outputs, "summary": summary}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    payload = run_experiment(args.output_dir, seed=int(args.seed), input_path=args.input)
    print(json.dumps({"output_dir": payload["output_dir"], "summary": payload["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
