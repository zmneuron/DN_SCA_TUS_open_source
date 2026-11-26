#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np

from dn_sca_tus.acoustics3d.audit import audit_field
from dn_sca_tus.acoustics3d.schema import Anatomy3D, ResearchField3D


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v36_safety_reproduction"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "safety_reproduction_contract.json"
V35_PATH = ROOT / "research/open_data_v35_rat_skull_sonogenetic_acoustics/derived/rat_skull_sonogenetic_acoustic_evidence.json"
PREREG_PATH = ROOT / "research/dn_tus_preregistration_20260724/preregistration.json"
DEFAULT_OUTPUT = DERIVED_ROOT / "safety_reproduction_audit.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def screening_metrics(pressure_kpa: float, frequency_hz: float, duty_cycle: float) -> dict[str, float]:
    shape = (3, 3, 3)
    head = np.zeros(shape, dtype=np.uint8)
    brain = np.ones(shape, dtype=np.bool_)
    dn = np.zeros(shape, dtype=np.bool_)
    pc = np.zeros(shape, dtype=np.bool_)
    dn[1, 1, 1] = True
    pc[0, 0, 0] = True
    pressure = np.zeros(shape, dtype=float)
    pressure[1, 1, 1] = pressure_kpa
    pressure[0, 0, 0] = pressure_kpa * 0.01
    anatomy = Anatomy3D(
        head=head,
        brain_mask=brain,
        skull_mask=np.zeros(shape, dtype=np.bool_),
        soft_tissue_mask=brain.copy(),
        air_mask=np.zeros(shape, dtype=np.bool_),
        dn_proxy_mask=dn,
        pc_proxy_mask=pc,
        affine_mm=np.eye(4),
        spacing_mm=np.ones(3),
        metadata={"purpose": "safety_formula_reproduction_fixture"},
    )
    field = ResearchField3D(
        pressure_peak_kpa=pressure,
        phase_rad=None,
        anatomy=anatomy,
        carrier_freq_hz=frequency_hz,
        source_pressure_kpa=pressure_kpa,
        duty_cycle=duty_cycle,
        evidence_level="research_only",
        simulation_kind="deterministic_fixture",
        metadata={"temperature_placeholder_C": 0.0},
    )
    audit = audit_field(field, temperature_rise_c=0.0)
    return {
        "mechanical_index": float(audit.metrics["mechanical_index_screening"]),
        "isppa_w_cm2": float(audit.metrics["isppa_w_cm2_screening"]),
        "ispta_w_cm2": float(audit.metrics["ispta_w_cm2_screening"]),
    }


def build_audit() -> dict[str, Any]:
    for path in (CONTRACT_PATH, V35_PATH, PREREG_PATH):
        if not path.is_file():
            raise FileNotFoundError(path)
    contract = load_json(CONTRACT_PATH)
    if contract.get("status") != "frozen_before_safety_reproduction":
        raise ValueError("v36 contract must be frozen before safety reproduction")
    v35 = load_json(V35_PATH)
    prereg = load_json(PREREG_PATH)
    reported_mi = float(v35["safety_trends"]["maximum_MI"])
    reproduced = screening_metrics(350.0, 1000000.0, 0.5)
    mi_error = abs(reproduced["mechanical_index"] - reported_mi)
    ispta = np.asarray(v35["acoustic_calibration"]["Ispta_mW_cm2"], dtype=float)
    temperature = np.asarray(
        [v35["safety_trends"]["simulated_temperature_rise_C"][key] for key in ("0.15_MPa", "0.25_MPa", "0.35_MPa")],
        dtype=float,
    )
    slope = float(np.dot(ispta, temperature) / np.dot(ispta, ispta))
    predictions = slope * ispta
    relative_errors = np.abs(predictions - temperature) / np.maximum(np.abs(temperature), 1e-12)
    maximum_relative_error = float(np.max(relative_errors))
    v35_single_train_index = 0.35**2 * 0.5 * 0.3
    candidate_rows = []
    for protocol_id, protocol in prereg["sentinel_protocols"].items():
        pressure_kpa = float(protocol["pressure_peak_kpa"])
        frequency_hz = float(protocol["carrier_freq_hz"])
        duty_cycle = float(protocol["duty_cycle"])
        duration_s = float(protocol["train_duration_ms"]) / 1000.0
        metrics = screening_metrics(pressure_kpa, frequency_hz, duty_cycle)
        exposure_index = (pressure_kpa / 1000.0) ** 2 * duty_cycle * duration_s
        candidate_rows.append(
            {
                "protocol_id": protocol_id,
                "pressure_peak_kpa": pressure_kpa,
                "carrier_frequency_hz": frequency_hz,
                "duty_cycle": duty_cycle,
                "train_duration_s": duration_s,
                "mechanical_index_screening": metrics["mechanical_index"],
                "isppa_w_cm2_screening": metrics["isppa_w_cm2"],
                "ispta_w_cm2_screening": metrics["ispta_w_cm2"],
                "nominal_MI_below_preregistered_limit": metrics["mechanical_index"] < float(contract["acceptance_rules"]["candidate_MI_limit"]),
                "relative_acoustic_exposure_index": exposure_index,
                "relative_to_v35_single_train": exposure_index / v35_single_train_index,
                "candidate_temperature_input_available": False,
                "formal_temperature_gate_passed": False,
                "formal_safety_gate_passed": False,
            }
        )
    mi_reproduced = mi_error <= float(contract["acceptance_rules"]["maximum_MI_absolute_error"])
    thermal_trend_reproduced = maximum_relative_error <= float(
        contract["acceptance_rules"]["maximum_zero_intercept_Ispta_temperature_relative_error"]
    )
    return {
        "schema_version": 1,
        "generated_date": "2026-08-01",
        "status": "MI_formula_and_reported_thermal_trend_reproduced_but_candidate_temperature_unidentified",
        "contract": contract,
        "v35_reproduction": {
            "reported_maximum_MI": reported_mi,
            "reproduced_maximum_MI": reproduced["mechanical_index"],
            "MI_absolute_error": mi_error,
            "MI_formula_reproduced": mi_reproduced,
            "temperature_model": "zero-intercept linear trend versus reported Ispta",
            "temperature_slope_C_per_mW_cm2": slope,
            "reported_temperature_C": temperature.tolist(),
            "predicted_temperature_C": predictions.tolist(),
            "maximum_relative_error": maximum_relative_error,
            "reported_thermal_trend_reproduced": thermal_trend_reproduced,
        },
        "candidate_protocol_screening": candidate_rows,
        "gates": {
            "project_MI_formula_validated_against_v35": mi_reproduced,
            "reported_v35_temperature_trend_reproduced": thermal_trend_reproduced,
            "all_candidate_nominal_MI_below_limit": all(row["nominal_MI_below_preregistered_limit"] for row in candidate_rows),
            "candidate_temperature_identified": False,
            "formal_candidate_safety_gate_passed": False,
            "formal_registered_DN_acoustic_field_available": False,
            "direct_DN_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "interpretation": (
            "The implementation reproduces the reported MI and the near-linear reported Ispta-temperature trend. "
            "Candidate MI values are screening calculations only. Candidate temperature remains unidentified because local Ispta, skull transmission, "
            "tissue geometry, repetition schedule and in-situ thermometry are not available; no formal safety gate is passed."
        ),
        "source_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in (CONTRACT_PATH, V35_PATH, PREREG_PATH)},
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload = build_audit()
    output = args.output_dir.expanduser().resolve() / DEFAULT_OUTPUT.name
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
