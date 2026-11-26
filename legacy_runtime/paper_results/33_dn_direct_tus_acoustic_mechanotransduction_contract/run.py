#!/usr/bin/env python3
"""DN-direct TUS acoustic and mechanotransduction contract.

DN33 implements the first executable pieces from DN32:

1. A strict acoustic-dose contract for future k-Wave/OpenLIFU/BabelBrain maps.
2. A no-current-by-default mechanosensitive-channel contract for TRPC6/Piezo1.

The important behavior is negative: incomplete channel or acoustic evidence
must not create DN direct current. Once future data fill the required fields,
the same interface can compute a signed current with explicit units.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MODULE_NAME = "33_dn_direct_tus_acoustic_mechanotransduction_contract"
MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parent.parent
DEFAULT_OUTPUT_DIR = MODULE_DIR
DEFAULT_SEED = 330001

DN32_MANIFEST = PROJECT_ROOT / "paper_results" / "32_dn_direct_tus_true_biophysics_roadmap" / "dn32_required_parameter_manifest.csv"


@dataclass(frozen=True)
class AcousticDoseContractField:
    field_name: str
    unit: str
    required: bool
    purpose: str
    acceptance_criterion: str


@dataclass(frozen=True)
class AcousticDoseAudit:
    dataset_id: str
    source_type: str
    local_pressure_map_present: bool
    voxel_spacing_present: bool
    dn_mask_present: bool
    off_target_mask_present: bool
    skull_model_present: bool
    thermal_model_present: bool
    cavitation_metric_present: bool
    local_pressure_kpa_available: bool
    acoustic_gate_pass: bool
    rejection_reasons: str


@dataclass(frozen=True)
class MechanosensitiveChannelSpec:
    cell_type: str
    channel: str
    membrane_area_m2: float | None
    channel_density_S_per_m2: float | None
    e_rev_mV: float | None
    p_ca_fraction: float | None
    popen_half_pressure_kpa: float | None
    popen_slope_kpa: float | None
    tau_activation_ms: float | None
    tau_inactivation_ms: float | None
    literature_anchor: str
    calibration_status: str


@dataclass(frozen=True)
class MechanotransductionAudit:
    cell_type: str
    channel: str
    complete_spec: bool
    local_pressure_kpa: float | None
    vm_mV: float
    popen: float
    current_pA: float
    ca_current_fraction_pA: float
    current_gate: str
    rejection_reasons: str


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _as_csv_value(value: Any) -> Any:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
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


def build_acoustic_contract_fields() -> list[AcousticDoseContractField]:
    return [
        AcousticDoseContractField("pressure_map_path", "file path", True, "voxelwise local pressure input", "file exists and shape is recorded"),
        AcousticDoseContractField("pressure_unit", "kPa or Pa", True, "unit conversion into kPa", "explicit unit; no unitless pressure"),
        AcousticDoseContractField("voxel_spacing_mm", "mm", True, "spatial scaling for DN/off-target masks", "three positive spacings"),
        AcousticDoseContractField("carrier_frequency_hz", "Hz", True, "acoustic and channel response context", "positive value"),
        AcousticDoseContractField("prf_hz", "Hz", True, "pulse repetition frequency", "positive value"),
        AcousticDoseContractField("duty_cycle", "fraction", True, "time-averaged exposure", "0 < duty <= 1"),
        AcousticDoseContractField("sonication_duration_ms", "ms", True, "stimulation duration", "positive value"),
        AcousticDoseContractField("dn_mask_path", "file path", True, "target mask", "non-empty DN mask"),
        AcousticDoseContractField("pc_offtarget_mask_path", "file path", True, "PC/off-target exposure control", "non-empty off-target mask"),
        AcousticDoseContractField("skull_model_source", "text/metadata", True, "skull-aware propagation provenance", "not synthetic/demo if calibrated gate is requested"),
        AcousticDoseContractField("temperature_rise_c", "degC", True, "thermal safety gate", "finite value below selected safety threshold"),
        AcousticDoseContractField("mechanical_index", "MI", True, "cavitation-related safety gate", "finite value below selected safety threshold"),
        AcousticDoseContractField("focus_overlap_fraction", "fraction", True, "DN targeting quality", "reported and above target threshold"),
        AcousticDoseContractField("off_target_pc_exposure_ratio", "ratio", True, "PC comparator/off-target exclusion", "reported and below off-target threshold"),
    ]


def audit_acoustic_dataset(metadata: dict[str, Any] | None = None) -> AcousticDoseAudit:
    metadata = metadata or {}
    checks = {
        "local_pressure_map_present": bool(metadata.get("pressure_map_path")),
        "voxel_spacing_present": bool(metadata.get("voxel_spacing_mm")),
        "dn_mask_present": bool(metadata.get("dn_mask_path")),
        "off_target_mask_present": bool(metadata.get("pc_offtarget_mask_path")),
        "skull_model_present": bool(metadata.get("skull_model_source")) and metadata.get("skull_model_source") != "synthetic_demo",
        "thermal_model_present": "temperature_rise_c" in metadata,
        "cavitation_metric_present": "mechanical_index" in metadata,
    }
    local_pressure = checks["local_pressure_map_present"] and checks["dn_mask_present"] and checks["voxel_spacing_present"]
    gate = all(checks.values()) and local_pressure
    reasons = [name for name, passed in checks.items() if not passed]
    if not local_pressure:
        reasons.append("local_pressure_kpa_unavailable")
    return AcousticDoseAudit(
        dataset_id=str(metadata.get("dataset_id", "missing_acoustic_dataset")),
        source_type=str(metadata.get("source_type", "none")),
        local_pressure_map_present=checks["local_pressure_map_present"],
        voxel_spacing_present=checks["voxel_spacing_present"],
        dn_mask_present=checks["dn_mask_present"],
        off_target_mask_present=checks["off_target_mask_present"],
        skull_model_present=checks["skull_model_present"],
        thermal_model_present=checks["thermal_model_present"],
        cavitation_metric_present=checks["cavitation_metric_present"],
        local_pressure_kpa_available=bool(local_pressure),
        acoustic_gate_pass=bool(gate),
        rejection_reasons=";".join(reasons),
    )


def build_default_channel_specs() -> list[MechanosensitiveChannelSpec]:
    anchors = {
        "TRPC6": "Matsushita_2024_PNAS_TRPC6",
        "Piezo1": "Zhu_2023_PNAS_Piezo1",
    }
    specs: list[MechanosensitiveChannelSpec] = []
    for cell in ("DN_E", "DN_I_local", "DN_I_NO"):
        for channel in ("TRPC6", "Piezo1"):
            specs.append(
                MechanosensitiveChannelSpec(
                    cell_type=cell,
                    channel=channel,
                    membrane_area_m2=None,
                    channel_density_S_per_m2=None,
                    e_rev_mV=None,
                    p_ca_fraction=None,
                    popen_half_pressure_kpa=None,
                    popen_slope_kpa=None,
                    tau_activation_ms=None,
                    tau_inactivation_ms=None,
                    literature_anchor=anchors[channel],
                    calibration_status="blocked_missing_dn_specific_parameters",
                )
            )
    return specs


def channel_spec_complete(spec: MechanosensitiveChannelSpec) -> bool:
    required = (
        spec.membrane_area_m2,
        spec.channel_density_S_per_m2,
        spec.e_rev_mV,
        spec.p_ca_fraction,
        spec.popen_half_pressure_kpa,
        spec.popen_slope_kpa,
        spec.tau_activation_ms,
        spec.tau_inactivation_ms,
    )
    return all(value is not None and math.isfinite(float(value)) for value in required)


def pressure_to_popen(local_pressure_kpa: float, half_kpa: float, slope_kpa: float) -> float:
    slope = max(1e-9, float(slope_kpa))
    return 1.0 / (1.0 + math.exp(-(float(local_pressure_kpa) - float(half_kpa)) / slope))


def compute_ms_current_pA(
    spec: MechanosensitiveChannelSpec,
    *,
    local_pressure_kpa: float | None,
    vm_mV: float,
) -> MechanotransductionAudit:
    complete = channel_spec_complete(spec)
    reasons: list[str] = []
    if local_pressure_kpa is None:
        reasons.append("missing_local_pressure_kpa")
    if not complete:
        reasons.append("incomplete_channel_spec")
    if not complete or local_pressure_kpa is None:
        return MechanotransductionAudit(
            cell_type=spec.cell_type,
            channel=spec.channel,
            complete_spec=complete,
            local_pressure_kpa=local_pressure_kpa,
            vm_mV=float(vm_mV),
            popen=0.0,
            current_pA=0.0,
            ca_current_fraction_pA=0.0,
            current_gate="blocked_no_current",
            rejection_reasons=";".join(reasons),
        )
    popen = pressure_to_popen(local_pressure_kpa, float(spec.popen_half_pressure_kpa), float(spec.popen_slope_kpa))
    conductance_s = float(spec.channel_density_S_per_m2) * float(spec.membrane_area_m2)
    current_a = conductance_s * popen * ((float(vm_mV) - float(spec.e_rev_mV)) * 1.0e-3)
    current_pA = current_a * 1.0e12
    ca_pA = current_pA * float(spec.p_ca_fraction)
    return MechanotransductionAudit(
        cell_type=spec.cell_type,
        channel=spec.channel,
        complete_spec=True,
        local_pressure_kpa=float(local_pressure_kpa),
        vm_mV=float(vm_mV),
        popen=popen,
        current_pA=current_pA,
        ca_current_fraction_pA=ca_pA,
        current_gate="computed_from_complete_spec",
        rejection_reasons="",
    )


def build_summary(acoustic: AcousticDoseAudit, audits: list[MechanotransductionAudit], *, seed: int) -> dict[str, Any]:
    current_nonzero = [row for row in audits if abs(row.current_pA) > 1e-12]
    return {
        "generated_at_utc": utc_now(),
        "module": MODULE_NAME,
        "seed": int(seed),
        "claim_boundary": "contract layer only; no real DN direct current without acoustic and channel calibration",
        "acoustic_gate_pass": acoustic.acoustic_gate_pass,
        "mechanosensitive_specs_total": len(audits),
        "complete_channel_specs": sum(1 for row in audits if row.complete_spec),
        "nonzero_current_rows": len(current_nonzero),
        "all_default_currents_zero": len(current_nonzero) == 0,
        "current_gate": "blocked_no_current" if len(current_nonzero) == 0 else "computed_from_complete_spec",
        "next_required_data": [
            "skull-aware DN acoustic map with masks and safety metrics",
            "DN_E/DN_I_local/DN_I_NO TRPC6/Piezo density and pressure-Popen curves",
            "cell-type calcium/ephys validation under PRF x duty x pressure",
        ],
    }


def build_report_zh(summary: dict[str, Any]) -> str:
    return f"""# DN33 声剂量与机械敏感通道合同层

Generated UTC: `{summary['generated_at_utc']}`

## 1. 结论

DN33 实现了 DN32A/B 的第一版代码接口：声剂量合同和 TRPC6/Piezo 机械敏感通道合同。当前默认状态下：

- acoustic_gate_pass = `{summary['acoustic_gate_pass']}`
- complete_channel_specs = `{summary['complete_channel_specs']}`
- nonzero_current_rows = `{summary['nonzero_current_rows']}`
- all_default_currents_zero = `{summary['all_default_currents_zero']}`

因此，当前仍不能产生 DN direct TUS current。这个结果是预期的：真实声场和 DN 特异通道参数没有补齐前，模型必须保持 no-current-by-default。

## 2. 方程接口

未来只有在参数完整时才允许计算：

`I_ms = g_density * membrane_area * Popen(local_pressure_kPa) * (Vm - Erev)`

其中 `Popen` 需要由 DN 细胞型实验或可信模型拟合；不能从 DN30 proxy accepted window 反推。

## 3. 下一步

1. 接入 skull-aware acoustic map，输出 DN local pressure、PC off-target exposure、temperature rise 和 mechanical index。
2. 为 DN_E / DN_I_local / DN_I_NO 分别填入 TRPC6/Piezo density、Erev、Ca fraction、Popen half/slope、activation/inactivation tau。
3. 用 DN calcium/ephys 响应曲线验证 pressure-to-current，而不是直接拟合 DN_E 最终 firing rate。
"""


def run_experiment(output_dir: Path = DEFAULT_OUTPUT_DIR, *, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    acoustic_fields = build_acoustic_contract_fields()
    acoustic_audit = audit_acoustic_dataset()
    specs = build_default_channel_specs()
    audits = [compute_ms_current_pA(spec, local_pressure_kpa=None, vm_mV=-60.0) for spec in specs]
    summary = build_summary(acoustic_audit, audits, seed=seed)
    outputs = {
        "acoustic_dose_contract": write_csv(output_dir / "dn33_acoustic_dose_contract.csv", [asdict(row) for row in acoustic_fields]),
        "acoustic_dose_audit": write_csv(output_dir / "dn33_acoustic_dose_audit.csv", [asdict(acoustic_audit)]),
        "mechanosensitive_channel_specs": write_csv(output_dir / "dn33_mechanosensitive_channel_specs.csv", [asdict(row) for row in specs]),
        "mechanotransduction_current_audit": write_csv(output_dir / "dn33_mechanotransduction_current_audit.csv", [asdict(row) for row in audits]),
        "contract_summary": str(output_dir / "dn33_contract_summary.json"),
        "report": str(output_dir / "dn33_acoustic_mechanotransduction_contract_report_zh.md"),
        "provenance": str(output_dir / "provenance.json"),
    }
    write_json(Path(outputs["contract_summary"]), summary)
    Path(outputs["report"]).write_text(build_report_zh(summary), encoding="utf-8")
    write_json(
        Path(outputs["provenance"]),
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "seed": int(seed),
            "outputs": outputs,
            "source_dn32_manifest": str(DN32_MANIFEST),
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
