from __future__ import annotations

import csv
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

os.environ.setdefault("HDF5_USE_FILE_LOCKING", "FALSE")

import h5py

from paper_results._settings import (
    CANONICAL_TUS_H5,
    CANONICAL_TUS_RECOVERY_SELECTION,
    CANONICAL_TUS_RECOVERY_SELECTION_NOTE,
    CANONICAL_TUS_RECOVERY_SIM_PARAM_OVERRIDES,
)

PAPER_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PAPER_ROOT.parent


@dataclass(frozen=True)
class ReportSourceBundle:
    summary_normal_vs_sca_csv: Path
    summary_tus_vs_sca_csv: Path
    canonical_tus_h5: Path
    manifest_json: Path


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_sources() -> ReportSourceBundle:
    return ReportSourceBundle(
        summary_normal_vs_sca_csv=PAPER_ROOT / "02_sca_pathology" / "figures" / "SummaryTable_SpikeStats.csv",
        summary_tus_vs_sca_csv=PAPER_ROOT
        / "04_sca_tus_recovery"
        / "figures"
        / "TUS_DN_ELECTROPHYS_SummaryTable_SpikeStats_vs_SCA.csv",
        canonical_tus_h5=PAPER_ROOT / "data" / "tus_sca" / CANONICAL_TUS_H5,
        manifest_json=PAPER_ROOT / "manifest.json",
    )


def ensure_sources_exist(sources: ReportSourceBundle) -> None:
    missing = [
        str(path)
        for path in (
            sources.summary_normal_vs_sca_csv,
            sources.summary_tus_vs_sca_csv,
            sources.canonical_tus_h5,
        )
        if not path.exists()
    ]
    if missing:
        raise FileNotFoundError("Missing required report sources: " + "; ".join(missing))


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _require_float(value: str, context: str) -> float:
    try:
        return float(value)
    except Exception as exc:
        raise ValueError(f"Cannot parse float for {context}: {value!r}") from exc


def _find_metric_value(
    rows: list[dict[str, str]],
    *,
    cell_type: str,
    metric: str,
    column: str,
    context: str,
) -> float:
    for row in rows:
        if row.get("cell_type") == cell_type and row.get("metric") == metric:
            return _require_float(row.get(column, ""), context=f"{context}:{cell_type}:{metric}:{column}")
    raise KeyError(f"Missing row in {context}: cell_type={cell_type}, metric={metric}, column={column}")


def _metric_rows(rows: list[dict[str, str]], *, metric: str) -> list[dict[str, str]]:
    return [row for row in rows if row.get("metric") == metric]


def _min_run_count(rows: list[dict[str, str]], *, run_columns: tuple[str, ...]) -> int:
    values: list[int] = []
    for row in rows:
        for column in run_columns:
            raw = row.get(column, "")
            if raw == "":
                continue
            values.append(int(_require_float(raw, f"run_count:{column}")))
    if not values:
        raise ValueError(f"No run counts found for columns: {run_columns}")
    return min(values)


def _max_fdr(rows: list[dict[str, str]], *, fdr_column: str) -> float:
    values: list[float] = []
    for row in rows:
        raw = row.get(fdr_column, "")
        if raw == "":
            continue
        values.append(_require_float(raw, f"fdr:{fdr_column}"))
    if not values:
        raise ValueError(f"No FDR values found for column: {fdr_column}")
    return max(values)


def _load_manifest_session_id(manifest_path: Path) -> str:
    if not manifest_path.exists():
        return "unknown"
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        return str(payload.get("session_id", "unknown"))
    except Exception:
        return "unknown"


def _load_h5_metadata(path: Path) -> dict[str, Any]:
    with h5py.File(path, "r", locking=False) as handle:
        if "metadata" not in handle:
            raise KeyError(f"metadata group missing in {path}")
        attrs = handle["metadata"].attrs
        out: dict[str, Any] = {}
        for key in attrs.keys():
            value = attrs[key]
            if hasattr(value, "item"):
                try:
                    value = value.item()
                except Exception:
                    pass
            out[str(key)] = value
        return out


def _require_metadata_attr(metadata: dict[str, Any], key: str) -> Any:
    if key not in metadata:
        raise KeyError(f"Required canonical TUS metadata field missing: {key}")
    value = metadata[key]
    if isinstance(value, (bytes, bytearray)):
        value = value.decode("utf-8", errors="ignore")
    if str(value).strip() == "":
        raise ValueError(f"Canonical TUS metadata field is empty: {key}")
    return value


def _load_json_metadata_attr(metadata: dict[str, Any], key: str, default: Any) -> Any:
    value = metadata.get(key, default)
    if isinstance(value, (bytes, bytearray)):
        value = value.decode("utf-8", errors="ignore")
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return default
        return json.loads(value)
    return value


def _nested_float(payload: Any, path: tuple[str, ...], default: float = 0.0) -> float:
    cur = payload
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            return float(default)
        cur = cur[key]
    try:
        return float(cur)
    except Exception:
        return float(default)


def _nested_int(payload: Any, path: tuple[str, ...], default: int = 0) -> int:
    cur = payload
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            return int(default)
        cur = cur[key]
    try:
        return int(cur)
    except Exception:
        return int(default)


def _nested_bool(payload: Any, path: tuple[str, ...], default: bool = False) -> bool:
    cur = payload
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            return bool(default)
        cur = cur[key]
    if isinstance(cur, str):
        return cur.strip().lower() in {"1", "true", "yes", "on"}
    return bool(cur)


def compute_report_values() -> dict[str, Any]:
    sources = load_sources()
    ensure_sources_exist(sources)

    normal_rows = _read_csv(sources.summary_normal_vs_sca_csv)
    tus_rows = _read_csv(sources.summary_tus_vs_sca_csv)
    tus_meta = _load_h5_metadata(sources.canonical_tus_h5)
    tus_model_mode = str(_require_metadata_attr(tus_meta, "tus_model_mode"))
    sim_param_overrides = _load_json_metadata_attr(tus_meta, "sim_param_overrides_json", {})
    tus_metadata_audit = _load_json_metadata_attr(tus_meta, "tus_metadata_audit_json", {})
    if not tus_metadata_audit:
        tus_metadata_audit = {
            "direct_drive_by_type": _load_json_metadata_attr(
                tus_meta,
                "tus_direct_drive_by_type_json",
                {},
            ),
            "pressure_range_by_type": _load_json_metadata_attr(
                tus_meta,
                "tus_pressure_range_by_type_json",
                {},
            ),
            "current_amplitude_range_by_type": _load_json_metadata_attr(
                tus_meta,
                "tus_current_amplitude_range_by_type_json",
                {},
            ),
            "stimulus_timing": _load_json_metadata_attr(
                tus_meta,
                "tus_stimulus_timing_json",
                {},
            ),
            "targeting_summary": _load_json_metadata_attr(
                tus_meta,
                "tus_targeting_summary_json",
                {},
            ),
        }
    if not isinstance(sim_param_overrides, dict):
        raise TypeError("Canonical TUS metadata sim_param_overrides_json must decode to a dict")
    if not isinstance(tus_metadata_audit, dict):
        tus_metadata_audit = {}
    direct_drive = tus_metadata_audit.get("direct_drive_by_type", {})
    pressure_range = tus_metadata_audit.get("pressure_range_by_type", {})
    current_range = tus_metadata_audit.get("current_amplitude_range_by_type", {})
    stimulus_timing = tus_metadata_audit.get("stimulus_timing", {})
    targeting_summary = tus_metadata_audit.get("targeting_summary", {})
    construction = tus_metadata_audit.get("construction", {}) if isinstance(tus_metadata_audit, dict) else {}
    if not isinstance(construction, dict):
        construction = {}
    position_source = str(tus_meta.get("position_source", construction.get("position_source", "")) or "")
    if not position_source:
        position_source = "legacy_missing_construction_gate"
    intervention_label = str(tus_meta.get("tus_intervention_label", "") or "")
    if not intervention_label:
        intervention_label = (
            "sca_tus_calibrated_overlay"
            if bool(sim_param_overrides)
            else "sca_tus_stim_only"
        )
    effect_claim_scope = str(tus_meta.get("tus_effect_claim_scope", "") or "")
    if not effect_claim_scope and bool(sim_param_overrides):
        effect_claim_scope = (
            "Legacy H5 contains network calibration overrides; treat as calibrated overlay, not TUS-only recovery evidence."
        )

    values: dict[str, Any] = {
        "report.generated_at_utc": utc_now_iso(),
        "report.manifest_session_id": _load_manifest_session_id(sources.manifest_json),
        "report.source.summary_normal_vs_sca_csv": str(sources.summary_normal_vs_sca_csv),
        "report.source.summary_tus_vs_sca_csv": str(sources.summary_tus_vs_sca_csv),
        "report.source.canonical_tus_h5": str(sources.canonical_tus_h5),
        "normal.pc.mfr_hz": _find_metric_value(
            normal_rows,
            cell_type="Purkinje Cell",
            metric="mfr_hz",
            column="normal_median",
            context="SummaryTable_SpikeStats",
        ),
        "normal.dn_e.mfr_hz": _find_metric_value(
            normal_rows,
            cell_type="DN Excitatory",
            metric="mfr_hz",
            column="normal_median",
            context="SummaryTable_SpikeStats",
        ),
        "normal.dn_i.mfr_hz": _find_metric_value(
            normal_rows,
            cell_type="DN Inhibitory",
            metric="mfr_hz",
            column="normal_median",
            context="SummaryTable_SpikeStats",
        ),
        "sca.pc.mfr_hz": _find_metric_value(
            normal_rows,
            cell_type="Purkinje Cell",
            metric="mfr_hz",
            column="sca_median",
            context="SummaryTable_SpikeStats",
        ),
        "sca.dn_e.mfr_hz": _find_metric_value(
            normal_rows,
            cell_type="DN Excitatory",
            metric="mfr_hz",
            column="sca_median",
            context="SummaryTable_SpikeStats",
        ),
        "sca.dn_i.mfr_hz": _find_metric_value(
            normal_rows,
            cell_type="DN Inhibitory",
            metric="mfr_hz",
            column="sca_median",
            context="SummaryTable_SpikeStats",
        ),
        "tus.pc.mfr_hz": _find_metric_value(
            tus_rows,
            cell_type="Purkinje Cell",
            metric="mfr_hz",
            column="tus_median",
            context="TUS_DN_ELECTROPHYS_SummaryTable_SpikeStats_vs_SCA",
        ),
        "tus.dn_e.mfr_hz": _find_metric_value(
            tus_rows,
            cell_type="DN Excitatory",
            metric="mfr_hz",
            column="tus_median",
            context="TUS_DN_ELECTROPHYS_SummaryTable_SpikeStats_vs_SCA",
        ),
        "tus.dn_i.mfr_hz": _find_metric_value(
            tus_rows,
            cell_type="DN Inhibitory",
            metric="mfr_hz",
            column="tus_median",
            context="TUS_DN_ELECTROPHYS_SummaryTable_SpikeStats_vs_SCA",
        ),
        "tus.window.start_ms": _require_float(str(tus_meta.get("stim_start", "nan")), "tus metadata stim_start"),
        "tus.window.stop_ms": _require_float(str(tus_meta.get("stim_stop", "nan")), "tus metadata stim_stop"),
        "tus.prf_hz": _require_float(str(tus_meta.get("prf_hz", "nan")), "tus metadata prf_hz"),
        "tus.duty_cycle": _require_float(str(tus_meta.get("duty_cycle", "nan")), "tus metadata duty_cycle"),
        "tus.carrier_freq_hz": _require_float(
            str(tus_meta.get("carrier_freq_hz", "500000.0")),
            "tus metadata carrier_freq_hz",
        ),
        "tus.max_pressure_kpa": _require_float(
            str(tus_meta.get("tus_max_pressure_kpa", "nan")),
            "tus metadata tus_max_pressure_kpa",
        ),
        "tus.mi_estimate": _require_float(
            str(tus_meta.get("mi_estimate", "nan")),
            "tus metadata mi_estimate",
        ),
        "tus.i_sppa_water_est_w_cm2": _require_float(
            str(tus_meta.get("i_sppa_water_est_w_cm2", "nan")),
            "tus metadata i_sppa_water_est_w_cm2",
        ),
        "tus.i_spta_water_est_w_cm2": _require_float(
            str(tus_meta.get("i_spta_water_est_w_cm2", "nan")),
            "tus metadata i_spta_water_est_w_cm2",
        ),
        "tus.model": str(tus_meta.get("tus_model", "sonic_surrogate")),
        "tus.mode": tus_model_mode,
        "tus.selection_label": CANONICAL_TUS_RECOVERY_SELECTION,
        "tus.selection_note": CANONICAL_TUS_RECOVERY_SELECTION_NOTE,
        "tus.intervention_label": intervention_label,
        "tus.effect_claim_scope": effect_claim_scope,
        "tus.network_calibration_overlay_enabled": bool(sim_param_overrides),
        "tus.position_source": position_source,
        "tus.gid_position_alignment": str(
            tus_meta.get(
                "gid_position_alignment",
                construction.get("gid_position_alignment", "legacy_missing_construction_gate"),
            )
        ),
        "tus.semantics": str(
            tus_meta.get(
                "tus_semantics",
                "I_stim carries SONIC/NICE-equivalent surrogate current mapped from pressure bins",
            )
        ),
        "tus.sonic_calibration_source": str(tus_meta.get("sonic_calibration_source", "unknown")),
        "tus.pc_gain_pA_per_kpa": _require_float(
            str(tus_meta.get("sonic_pc_gain_pA_per_kpa", "nan")),
            "tus metadata sonic_pc_gain_pA_per_kpa",
        ),
        "tus.dn_gain_pA_per_kpa": _require_float(
            str(tus_meta.get("sonic_dn_gain_pA_per_kpa", "nan")),
            "tus metadata sonic_dn_gain_pA_per_kpa",
        ),
        "tus.locked_w_pc_to_dn_e": _require_float(
            str(
                sim_param_overrides.get(
                    "w__purkinje_to_dn_excitatory_glutamatergic",
                    CANONICAL_TUS_RECOVERY_SIM_PARAM_OVERRIDES["w__purkinje_to_dn_excitatory_glutamatergic"],
                )
            ),
            "tus metadata sim_param_overrides_json:w__purkinje_to_dn_excitatory_glutamatergic",
        ),
        "tus.locked_w_pc_to_dn_i": _require_float(
            str(
                sim_param_overrides.get(
                    "w__purkinje_to_dn_inhibitory_gabaergic",
                    CANONICAL_TUS_RECOVERY_SIM_PARAM_OVERRIDES["w__purkinje_to_dn_inhibitory_gabaergic"],
                )
            ),
            "tus metadata sim_param_overrides_json:w__purkinje_to_dn_inhibitory_gabaergic",
        ),
        "tus.locked_dn_i_tonic_current_pA": _require_float(
            str(
                sim_param_overrides.get(
                    "I_e__dn_inhibitory_gabaergic",
                    CANONICAL_TUS_RECOVERY_SIM_PARAM_OVERRIDES["I_e__dn_inhibitory_gabaergic"],
                )
            ),
            "tus metadata sim_param_overrides_json:I_e__dn_inhibitory_gabaergic",
        ),
        "tus.pc_direct_drive": _nested_bool(
            direct_drive,
            ("purkinje_cell", "nonzero_direct_surrogate_current"),
            False,
        ),
        "tus.dn_e_direct_drive": _nested_bool(
            direct_drive,
            ("dn_excitatory_glutamatergic", "nonzero_direct_surrogate_current"),
            False,
        ),
        "tus.dn_i_direct_drive": _nested_bool(
            direct_drive,
            ("dn_inhibitory_gabaergic", "nonzero_direct_surrogate_current"),
            False,
        ),
        "tus.pc_direct_drive_cells": _nested_int(
            targeting_summary,
            ("pc_direct_drive_cells",),
            0,
        ),
        "tus.dn_direct_drive_cells": _nested_int(
            targeting_summary,
            ("dn_direct_drive_cells",),
            0,
        ),
        "tus.pc_current_min_pA": _nested_float(
            current_range,
            ("purkinje_cell", "min_pA"),
            0.0,
        ),
        "tus.pc_current_max_pA": _nested_float(
            current_range,
            ("purkinje_cell", "max_pA"),
            0.0,
        ),
        "tus.dn_e_current_max_pA": _nested_float(
            current_range,
            ("dn_excitatory_glutamatergic", "max_pA"),
            0.0,
        ),
        "tus.dn_i_current_max_pA": _nested_float(
            current_range,
            ("dn_inhibitory_gabaergic", "max_pA"),
            0.0,
        ),
        "tus.pc_pressure_min_kpa": _nested_float(
            pressure_range,
            ("purkinje_cell", "p_min_above_cutoff_kpa"),
            0.0,
        ),
        "tus.pc_pressure_max_kpa": _nested_float(
            pressure_range,
            ("purkinje_cell", "p_max_above_cutoff_kpa"),
            _require_float(
                str(tus_meta.get("tus_max_pressure_kpa", "nan")),
                "tus metadata tus_max_pressure_kpa",
            ),
        ),
        "tus.nominal_pulse_count": _nested_int(
            stimulus_timing,
            ("nominal_pulse_count",),
            0,
        ),
        "tus.scheduled_pulse_count": _nested_int(
            stimulus_timing,
            ("scheduled_pulse_count",),
            0,
        ),
        "tus.nominal_period_ms": _nested_float(
            stimulus_timing,
            ("nominal_period_ms",),
            0.0,
        ),
        "tus.scheduled_effective_prf_hz": _nested_float(
            stimulus_timing,
            ("scheduled_effective_prf_hz",),
            _require_float(str(tus_meta.get("prf_hz", "0.0")), "tus metadata prf_hz"),
        ),
        "tus.scheduled_on_duration_ms": _nested_float(
            stimulus_timing,
            ("scheduled_on_duration_ms",),
            0.0,
        ),
        "tus.source_scaffold": str(tus_meta.get("source_scaffold", "unknown")),
        "tus.run_id": str(tus_meta.get("run_id", tus_meta.get("manifest_session_id", "unknown"))),
    }
    values["tus.pc_over_sca_ratio"] = values["tus.pc.mfr_hz"] / values["sca.pc.mfr_hz"]
    values["tus.dn_e_over_sca_ratio"] = values["tus.dn_e.mfr_hz"] / values["sca.dn_e.mfr_hz"]
    values["tus.dn_i_over_sca_ratio"] = values["tus.dn_i.mfr_hz"] / values["sca.dn_i.mfr_hz"]
    normal_sca_mfr_rows = _metric_rows(normal_rows, metric="mfr_hz")
    tus_sca_mfr_rows = _metric_rows(tus_rows, metric="mfr_hz")
    values["report.mainline_min_n_runs"] = min(
        _min_run_count(normal_sca_mfr_rows, run_columns=("normal_n_runs", "sca_n_runs")),
        _min_run_count(tus_sca_mfr_rows, run_columns=("sca_n_runs", "tus_n_runs")),
    )
    values["report.mainline_max_fdr_mfr"] = max(
        _max_fdr(normal_sca_mfr_rows, fdr_column="p_fdr_bh_run_level"),
        _max_fdr(tus_sca_mfr_rows, fdr_column="p_fdr_bh_run_level"),
    )
    values["report.mainline_evidence_strength"] = (
        "confirmatory"
        if int(values["report.mainline_min_n_runs"]) >= 10 and float(values["report.mainline_max_fdr_mfr"]) <= 0.05
        else "directional_only"
    )
    return values


def format_scalar(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)

