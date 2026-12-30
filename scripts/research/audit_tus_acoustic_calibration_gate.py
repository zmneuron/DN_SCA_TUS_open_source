#!/usr/bin/env python3
"""Audit the fail-closed acoustic provenance gate for non-synthetic transfer."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from dn_sca_tus.full_network import (
    AcousticCalibration,
    BidirectionalTUSRequest,
    CellTypeTransfer,
    evaluate_bidirectional_tus,
)
from scripts.research.network_artifacts import context, fresh, index, save


def calibration() -> AcousticCalibration:
    return AcousticCalibration(
        route="direct_lcn",
        pressure_min_pa=400.0,
        pressure_max_pa=600.0,
        carrier_frequency_min_khz=400.0,
        carrier_frequency_max_khz=600.0,
        prf_min_hz=100.0,
        prf_max_hz=1000.0,
        duty_min=0.1,
        duty_max=0.8,
        target_populations=("Lat_E_L",),
        pressure_evidence_sha256="b" * 64,
        field_evidence_sha256="c" * 64,
        temperature_evidence_sha256="d" * 64,
        calibration_protocol_sha256="e" * 64,
        temperature_evidence_method="measured_in_situ",
        temperature_rise_C=0.2,
    )


def request(*, pressure_pa: float = 500.0, synthetic_opt_in: bool = False) -> BidirectionalTUSRequest:
    return BidirectionalTUSRequest(
        route="direct_lcn",
        mode="inhibit",
        pressure_pa=pressure_pa,
        carrier_frequency_khz=480.0,
        pulse_repetition_hz=500.0,
        duty_cycle=0.5,
        duration_ms=100.0,
        targets=("Lat_E_L",),
        synthetic_opt_in=synthetic_opt_in,
    )


def run(folder: Path) -> int:
    folder = fresh(folder)
    synthetic_row = {"Lat_E_L": CellTypeTransfer("Lat_E_L", .01, 1, 100., 1000., .1, .8, "synthetic")}
    animal_row = {"Lat_E_L": CellTypeTransfer("Lat_E_L", .01, 1, 100., 1000., .1, .8, "animal", "a" * 64)}

    synthetic = evaluate_bidirectional_tus(request(synthetic_opt_in=True), synthetic_row)
    missing = evaluate_bidirectional_tus(request(), animal_row)
    calibrated = evaluate_bidirectional_tus(request(), animal_row, calibration())
    outside_rejected = False
    try:
        evaluate_bidirectional_tus(request(pressure_pa=700.0), animal_row, calibration())
    except ValueError as exc:
        outside_rejected = "outside acoustic calibration" in str(exc)

    payload = {
        "schema": "tus-acoustic-calibration-gate-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        "results": {
            "synthetic": synthetic.receipt(),
            "missing_acoustic_calibration": missing.receipt(),
            "calibrated_animal_transfer": calibrated.receipt(),
            "outside_range_rejected": outside_rejected,
        },
        "checks": {
            "synthetic_requires_explicit_opt_in_but_remains_usable": (
                synthetic.status == "parameterized_signed_transfer"
                and synthetic.evidence_label == "synthetic"
            ),
            "missing_acoustic_calibration_fails_closed": (
                missing.status == "unparameterized_missing_acoustic_calibration"
                and missing.signed_current_pa == {"Lat_E_L": 0.0}
                and missing.evidence_label == "pending"
            ),
            "calibrated_animal_transfer_is_parameterized": (
                calibrated.status == "parameterized_signed_transfer"
                and calibrated.evidence_label == "animal"
                and calibrated.signed_current_pa["Lat_E_L"] == -5.0
            ),
            "request_outside_calibration_is_rejected": outside_rejected,
        },
        "boundary": {
            "disease_profile": "SCA_unspecified",
            "real_samples": 0,
            "animal_count": 0,
            "biological_validation": False,
        },
        "claim_boundary": (
            "This audit validates only the software provenance gate. It supplies no real acoustic or cell-response data."
        ),
    }
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# TUS 声学标定凭证门审计\n\n"
        "本审计没有启动网络仿真。它验证合成 transfer 仍需显式 opt-in，非合成 transfer 在缺少声学标定凭证时返回零响应，"
        "只有同时具备压力、场、温升和协议哈希的标定记录才允许进入带符号 transfer，超出标定范围的请求被拒绝。"
        "结果只属于工程 provenance 门，不构成声学或生物学验证。\n",
        encoding="utf-8",
    )
    index(folder)
    print(json.dumps(payload["checks"], ensure_ascii=False, sort_keys=True))
    return 0 if all(payload["checks"].values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))
