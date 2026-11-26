#!/usr/bin/env python3
"""
validate_results.py

Two-layer validation for paper results:
1) integrity_checks: artifacts exist, structure/schema is complete.
2) scientific_checks: numerical/semantic checks against scientific criteria.

Outputs:
- paper_results/validation_report.json
- paper_results/validation_report.md
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

os.environ["HDF5_USE_FILE_LOCKING"] = "FALSE"

import h5py
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from paper_results._settings import (  # noqa: E402
    CANONICAL_ANALYSIS_END_MS,
    CANONICAL_ANALYSIS_START_MS,
    CANONICAL_NORMAL_H5,
    CANONICAL_SCA_H5,
    CANONICAL_TUS_H5,
    CANONICAL_TUS_HEALTHY_H5,
    CANONICAL_TUS_RECOVERY_SELECTION,
    CANONICAL_TUS_RECOVERY_SIM_PARAM_OVERRIDES,
    CANONICAL_TUS_RECOVERY_TUS_CONFIG,
    MIN_RUN_LEVEL_REPLICATES,
)
from paper_results._report_data import compute_report_values  # noqa: E402
from paper_results._run_context import run_in_paper_results_context  # noqa: E402

PAPER_ROOT = Path(__file__).resolve().parent
DOCS_ROOT = PROJECT_ROOT / "docs"
DATA = PAPER_ROOT / "data"
REPORT_JSON = PAPER_ROOT / "validation_report.json"
REPORT_MD = PAPER_ROOT / "validation_report.md"

# Validation thresholds
PC_ACTIVE_NEURON_QC_RANGE = (50.0, 60.0)
DN_E_ACTIVE_NEURON_QC_RANGE = (30.0, 50.0)
DN_I_ACTIVE_NEURON_QC_RANGE = (10.0, 20.0)
IO_ACTIVE_NEURON_QC_RANGE = (0.0, 10.0)
DN_E_SCA_MIN_RATIO = 1.2
PC_SCA_MAX_RATIO = 0.95
CONFIRMATORY_MIN_RUNS = 10
BIOLOGICAL_TUS_EVIDENCE_MATRIX = DOCS_ROOT / "biological_tus_evidence_matrix_zh.md"
MODEL_NATURE_REVIEW = DOCS_ROOT / "model_nature_review_zh.md"
PC_DN_PARAMETER_AUDIT = DOCS_ROOT / "pc_dn_parameter_audit.csv"
MORPHOLOGY_PROVENANCE_TABLE = DOCS_ROOT / "morphology_provenance_table.csv"
STRUCTURE_AUDIT_DIR = PAPER_ROOT / "10_structure_audit"
STRUCTURE_AUDIT_REPORT = STRUCTURE_AUDIT_DIR / "structure_audit_report_zh.md"
STRUCTURE_PLACEMENT_SUMMARY = STRUCTURE_AUDIT_DIR / "placement_summary.csv"
STRUCTURE_CONNECTIVITY_SUMMARY = STRUCTURE_AUDIT_DIR / "connectivity_summary.csv"
STRUCTURE_ABLATION_MATRIX = STRUCTURE_AUDIT_DIR / "pc_dn_mechanism_ablation_matrix.csv"
STRUCTURE_METHOD_FIGURE = STRUCTURE_AUDIT_DIR / "Figure_Structure_Method_Schematic.png"
TUS_CORRECTNESS_AUDIT_STAGE = PAPER_ROOT / "13_tus_prf_duty_parameter_sensitivity" / "bidirectional_lookup_n1_square"
TUS_CORRECTNESS_AUDIT_JSON = TUS_CORRECTNESS_AUDIT_STAGE / "correctness_audit_summary.json"
TUS_CORRECTNESS_AUDIT_CSV = TUS_CORRECTNESS_AUDIT_STAGE / "correctness_audit.csv"


@dataclass
class CheckResult:
    layer: str
    name: str
    ok: bool
    message: str
    required_default: bool = True
    required_strict: bool = True
    evidence: str = ""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _to_json_safe(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _to_json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_json_safe(v) for v in value]
    if isinstance(value, np.generic):
        return value.item()
    return value


def load_h5_metadata_attrs(h5_path: Path) -> dict[str, Any]:
    try:
        with h5py.File(h5_path, "r", locking=False) as handle:
            if "metadata" not in handle:
                return {}
            return {k: handle["metadata"].attrs[k] for k in handle["metadata"].attrs.keys()}
    except Exception:
        return {}


def check_h5_structure(h5_path: Path) -> tuple[bool, str]:
    try:
        with h5py.File(h5_path, "r", locking=False) as handle:
            has_rec = "recorders" in handle
            has_meta = "metadata" in handle
            if has_rec and has_meta:
                return True, "metadata+recorders present"
            return False, f"metadata={has_meta}, recorders={has_rec}"
    except Exception as exc:
        return False, f"cannot read h5: {exc}"


def _to_float_or_none(v: Any) -> float | None:
    try:
        out = float(v)
    except Exception:
        return None
    if not np.isfinite(out):
        return None
    return out


def _to_bool(v: Any) -> bool:
    if isinstance(v, (bytes, bytearray)):
        v = v.decode("utf-8", errors="ignore")
    if isinstance(v, str):
        return v.strip().lower() in {"1", "true", "yes", "on"}
    if isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, (int, float)):
        return float(v) != 0.0
    return bool(v)


def _decode_attr_value(value: Any) -> Any:
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="ignore")
    if isinstance(value, np.generic):
        return value.item()
    return value


def _matches_cell_type_key(name_lower: str, cell_type_key: str) -> bool:
    if cell_type_key == "purkinje":
        return "purkinje" in name_lower
    if cell_type_key == "dn_e":
        return ("dn_e" in name_lower) or ("excitatory" in name_lower)
    if cell_type_key == "dn_i":
        return ("dn_i" in name_lower) or ("inhibitory" in name_lower)
    if cell_type_key == "io":
        return ("io" in name_lower) or ("olive" in name_lower)
    return False


def _load_metadata_json_attr(attrs: dict[str, Any], key: str, default: Any) -> Any:
    value = _decode_attr_value(attrs.get(key, default))
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return default
        return json.loads(value)
    return value


def get_active_neuron_median_mfr_from_h5(
    h5_path: Path,
    cell_type_key: str,
    t0: float = CANONICAL_ANALYSIS_START_MS,
    t1: float = CANONICAL_ANALYSIS_END_MS,
) -> float | None:
    try:
        with h5py.File(h5_path, "r", locking=False) as handle:
            duration = float(handle["metadata"].attrs.get("duration_ms", 1500.0))
            t1_eff = min(float(t1), duration)
            t0_eff = max(0.0, float(t0))
            if t1_eff <= t0_eff:
                return None
            window_s = (t1_eff - t0_eff) / 1000.0
            if window_s <= 0:
                return None

            mfrs: list[float] = []
            matched_population = False
            for rec_name in handle.get("recorders", {}):
                grp = handle["recorders"][rec_name]
                name_lower = rec_name.lower()
                if not _matches_cell_type_key(name_lower, cell_type_key):
                    continue
                matched_population = True
                if "spike" not in name_lower:
                    continue
                if "times" not in grp or "senders" not in grp:
                    continue

                times = grp["times"][:]
                senders = grp["senders"][:]
                if len(times) == 0:
                    continue
                mask = (times >= t0_eff) & (times < t1_eff)
                t = times[mask]
                s = senders[mask]
                if len(t) == 0:
                    continue
                for uid in np.unique(s):
                    n_spikes = int(np.sum(s == uid))
                    mfrs.append(float(n_spikes / window_s))
            if not mfrs:
                if matched_population:
                    return 0.0
                return None
            return float(np.median(np.asarray(mfrs, dtype=float)))
    except Exception:
        return None


def get_mfr_baseline_vs_stim(
    h5_path: Path,
    stim_start: float = 800.0,
    stim_stop: float = 1200.0,
    baseline_start: float = 600.0,
) -> tuple[float | None, float | None]:
    baseline = get_active_neuron_median_mfr_from_h5(h5_path, "purkinje", t0=baseline_start, t1=stim_start)
    stim = get_active_neuron_median_mfr_from_h5(h5_path, "purkinje", t0=stim_start, t1=stim_stop)
    return baseline, stim


def _read_csv_rows(csv_path: Path) -> list[dict[str, str]]:
    with open(csv_path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _find_summary_metric(
    rows: list[dict[str, str]],
    *,
    cell_type: str,
    metric: str,
    column: str,
) -> float | None:
    for row in rows:
        if row.get("cell_type") == cell_type and row.get("metric") == metric:
            return _to_float_or_none(row.get(column))
    return None


def _find_spikestats_metric(csv_path: Path, *, cell_type: str, column: str) -> float | None:
    if not csv_path.exists():
        return None
    try:
        with open(csv_path, newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if row.get("cell_type") == cell_type:
                    return _to_float_or_none(row.get(column))
    except Exception:
        return None
    return None


def _closer_to_normal(normal: float | None, sca: float | None, candidate: float | None) -> bool:
    if normal is None or sca is None or candidate is None:
        return False
    return abs(candidate - normal) < abs(sca - normal)


def _parse_report_manifest_session(text: str) -> str | None:
    match = re.search(r"Manifest session:\s*`([^`]+)`", text)
    return match.group(1) if match else None


def _parse_report_markers(text: str) -> dict[str, str]:
    markers: dict[str, str] = {}
    for key, value in re.findall(r"<!-- AUTO_VALUE:([^=]+)=([^\n]+) -->", text):
        markers[key.strip()] = value.strip()
    return markers


def _normalize_rendered_report(text: str) -> str:
    text = re.sub(r"(Generated(?: at)? \(UTC\): `)[^`]+(`)", r"\1<TIMESTAMP>\2", text)
    return text


def _check_report_freshness(report_path: Path, expected_text: str, label: str) -> tuple[bool, str]:
    if not report_path.exists():
        return False, f"{label} missing: {report_path}"
    actual_text = report_path.read_text(encoding="utf-8")
    if _normalize_rendered_report(actual_text) == _normalize_rendered_report(expected_text):
        return True, "rendered content matches current canonical values"

    actual_session = _parse_report_manifest_session(actual_text) or "missing"
    expected_session = _parse_report_manifest_session(expected_text) or "missing"
    actual_markers = _parse_report_markers(actual_text)
    expected_markers = _parse_report_markers(expected_text)
    mismatched_marker_keys = sorted(
        key for key in set(actual_markers) | set(expected_markers) if actual_markers.get(key) != expected_markers.get(key)
    )
    return False, (
        f"render mismatch; session={actual_session}, expected={expected_session}, "
        f"marker_mismatches={len(mismatched_marker_keys)}"
    )


def _check_canonical_tus_metadata(tus_h5_path: Path) -> tuple[bool, str]:
    attrs = load_h5_metadata_attrs(tus_h5_path)
    if not attrs:
        return False, "metadata attrs missing"

    tus_enabled = _to_bool(attrs.get("tus_enabled"))
    stim_start = _to_float_or_none(attrs.get("stim_start"))
    stim_stop = _to_float_or_none(attrs.get("stim_stop"))
    prf_hz = _to_float_or_none(attrs.get("prf_hz"))
    tus_mode = attrs.get("tus_model_mode")
    checks = [
        tus_enabled,
        stim_start is not None and stim_stop is not None and stim_stop > stim_start,
        prf_hz is not None and prf_hz > 0.0,
        tus_mode is not None and str(tus_mode).strip() != "",
        stim_start is not None
        and stim_stop is not None
        and CANONICAL_ANALYSIS_START_MS >= stim_start
        and CANONICAL_ANALYSIS_END_MS <= stim_stop,
    ]
    return bool(all(checks)), (
        f"tus_enabled={tus_enabled}, stim=[{stim_start},{stim_stop}], "
        f"prf_hz={prf_hz}, mode={tus_mode}"
    )


def _check_tus_metadata_required_fields(tus_h5_path: Path) -> tuple[bool, str]:
    attrs = load_h5_metadata_attrs(tus_h5_path)
    required = [
        "run_id",
        "manifest_session_id",
        "module_name",
        "source_scaffold",
        "duration_ms",
        "tus_enabled",
        "effective_targets_json",
        "n_stim_cells_by_type_json",
        "pressure_summary_by_type_json",
        "stim_start",
        "stim_stop",
        "prf_hz",
        "tus_model_mode",
        "tus_metadata_audit_json",
        "tus_direct_drive_by_type_json",
        "tus_pressure_range_by_type_json",
        "tus_current_amplitude_range_by_type_json",
        "tus_stimulus_timing_json",
        "tus_targeting_summary_json",
        "tus_intervention_label",
        "tus_effect_claim_scope",
        "network_calibration_overlay_enabled",
        "position_source",
        "gid_position_alignment",
        "position_summary_by_type_json",
        "placement_gid_alignment_by_type_json",
    ]
    missing = [k for k in required if k not in attrs]
    if missing:
        return False, "missing metadata fields: " + ", ".join(missing)
    return True, "required TUS metadata fields present"


def _check_tus_construction_metadata(tus_h5_path: Path) -> tuple[bool, str]:
    attrs = load_h5_metadata_attrs(tus_h5_path)
    if not attrs:
        return False, "metadata attrs missing"
    try:
        pressure_summary = _load_metadata_json_attr(attrs, "pressure_summary_by_type_json", {})
        sim_param_overrides = _load_metadata_json_attr(attrs, "sim_param_overrides_json", {})
        timing = _load_metadata_json_attr(attrs, "tus_stimulus_timing_json", {})
        position_summary = _load_metadata_json_attr(attrs, "position_summary_by_type_json", {})
        placement_alignment = _load_metadata_json_attr(
            attrs,
            "placement_gid_alignment_by_type_json",
            {},
        )
    except Exception as exc:
        return False, f"cannot parse construction metadata JSON: {exc}"

    if not isinstance(sim_param_overrides, dict):
        return False, "sim_param_overrides_json did not decode to a dict"
    if not isinstance(timing, dict):
        return False, "tus_stimulus_timing_json did not decode to a dict"
    if not isinstance(position_summary, dict) or not isinstance(placement_alignment, dict):
        return False, "placement summary/alignment metadata did not decode to dicts"

    position_source = str(_decode_attr_value(attrs.get("position_source", ""))).strip()
    pressure_position_source = str(pressure_summary.get("_position_source", "")).strip()
    label = str(_decode_attr_value(attrs.get("tus_intervention_label", ""))).strip()
    overlay_attr = _to_bool(attrs.get("network_calibration_overlay_enabled", False))
    has_overrides = bool(sim_param_overrides)
    expected_label = "sca_tus_calibrated_overlay" if has_overrides else "sca_tus_stim_only"
    claim_scope = str(_decode_attr_value(attrs.get("tus_effect_claim_scope", ""))).strip()

    required_timing = [
        "prf_hz",
        "scheduled_effective_prf_hz",
        "nominal_pulse_count",
        "scheduled_pulse_count",
    ]
    missing_timing = [key for key in required_timing if key not in timing]
    if missing_timing:
        return False, "stimulus timing missing fields: " + ", ".join(missing_timing)

    required_types = {
        "purkinje_cell",
        "dn_excitatory_glutamatergic",
        "dn_inhibitory_gabaergic",
        "io",
    }
    missing_positions = sorted(required_types - set(position_summary))
    missing_alignment = sorted(required_types - set(placement_alignment))

    failures: list[str] = []
    if position_source != "real_hdf5_placement":
        failures.append(f"position_source={position_source!r}")
    if pressure_position_source != "real_hdf5_placement":
        failures.append(f"pressure_summary._position_source={pressure_position_source!r}")
    if label != expected_label:
        failures.append(f"label={label!r} expected {expected_label!r}")
    if overlay_attr != has_overrides:
        failures.append(f"overlay_attr={overlay_attr} overrides_present={has_overrides}")
    if not claim_scope:
        failures.append("tus_effect_claim_scope missing")
    if label == "sca_tus_stim_only" and has_overrides:
        failures.append("stim-only label has network overrides")
    if label == "sca_tus_calibrated_overlay" and not has_overrides:
        failures.append("calibrated overlay label has no overrides")
    if missing_positions:
        failures.append("position_summary missing " + ",".join(missing_positions))
    if missing_alignment:
        failures.append("placement_alignment missing " + ",".join(missing_alignment))

    for cell_type, summary in position_summary.items():
        if not isinstance(summary, dict):
            failures.append(f"{cell_type} position summary not dict")
            continue
        count = _to_float_or_none(summary.get("count"))
        min_um = summary.get("min_um")
        max_um = summary.get("max_um")
        if count is None or count <= 0:
            failures.append(f"{cell_type} position count invalid")
        if not (isinstance(min_um, list) and isinstance(max_um, list) and len(min_um) == 3 and len(max_um) == 3):
            failures.append(f"{cell_type} position ranges invalid")

    nominal_prf = _to_float_or_none(timing.get("prf_hz")) or 0.0
    scheduled_prf = _to_float_or_none(timing.get("scheduled_effective_prf_hz")) or 0.0
    prf_note = (
        f"nominal_prf={nominal_prf:.3f}, scheduled_prf={scheduled_prf:.3f}, "
        f"nominal/scheduled pulses={timing.get('nominal_pulse_count')}/{timing.get('scheduled_pulse_count')}"
    )
    if failures:
        return False, "; ".join(failures[:10]) + "; " + prf_note
    return True, (
        f"position_source=real_hdf5_placement, label={label}, "
        f"overrides={len(sim_param_overrides)}, {prf_note}"
    )


def _check_tus_direct_drive_audit(tus_h5_path: Path) -> tuple[bool, str]:
    attrs = load_h5_metadata_attrs(tus_h5_path)
    if not attrs:
        return False, "metadata attrs missing"
    try:
        direct = _load_metadata_json_attr(attrs, "tus_direct_drive_by_type_json", {})
        current = _load_metadata_json_attr(attrs, "tus_current_amplitude_range_by_type_json", {})
        timing = _load_metadata_json_attr(attrs, "tus_stimulus_timing_json", {})
        targeting = _load_metadata_json_attr(attrs, "tus_targeting_summary_json", {})
        families = _load_metadata_json_attr(attrs, "n_stim_families_json", {})
    except Exception as exc:
        return False, f"cannot parse TUS audit JSON attrs: {exc}"

    def _nested(payload: Any, *keys: str, default: Any = None) -> Any:
        cur = payload
        for key in keys:
            if not isinstance(cur, dict) or key not in cur:
                return default
            cur = cur[key]
        return cur

    mode = str(_decode_attr_value(attrs.get("tus_model_mode", ""))).strip()
    pc_direct = bool(_nested(direct, "purkinje_cell", "nonzero_direct_surrogate_current", default=False))
    dn_e_direct = bool(_nested(direct, "dn_excitatory_glutamatergic", "nonzero_direct_surrogate_current", default=False))
    dn_i_direct = bool(_nested(direct, "dn_inhibitory_gabaergic", "nonzero_direct_surrogate_current", default=False))
    pc_cells = int(_nested(targeting, "pc_direct_drive_cells", default=0) or 0)
    dn_cells = int(_nested(targeting, "dn_direct_drive_cells", default=0) or 0)
    pc_current_max = _to_float_or_none(_nested(current, "purkinje_cell", "max_pA", default=0.0)) or 0.0
    dn_e_current_max = _to_float_or_none(_nested(current, "dn_excitatory_glutamatergic", "max_pA", default=0.0)) or 0.0
    dn_i_current_max = _to_float_or_none(_nested(current, "dn_inhibitory_gabaergic", "max_pA", default=0.0)) or 0.0
    scheduled_pulses = int(_nested(timing, "scheduled_pulse_count", default=0) or 0)
    prf_hz = _to_float_or_none(attrs.get("prf_hz")) or 0.0
    stim_start = _to_float_or_none(attrs.get("stim_start")) or 0.0
    stim_stop = _to_float_or_none(attrs.get("stim_stop")) or 0.0
    resolution_ms = _to_float_or_none(_nested(timing, "nest_resolution_ms", default=0.1)) or 0.1
    nominal_period_ms = 1000.0 / prf_hz if prf_hz > 0.0 else 0.0
    period_steps = max(1, int(round(nominal_period_ms / resolution_ms))) if nominal_period_ms > 0.0 else 0
    start_step = int(round(stim_start / resolution_ms))
    stop_step = int(round(stim_stop / resolution_ms))
    expected_scheduled = 0
    t_step = start_step
    while period_steps > 0 and t_step < stop_step:
        expected_scheduled += 1
        t_step += period_steps

    if mode not in {"pc_dominant", "pc_bidirectional_lookup"}:
        return False, f"unsupported PC-targeted TUS mode for mainline audit: {mode!r}"
    checks = [
        pc_direct,
        not dn_e_direct,
        not dn_i_direct,
        pc_cells > 0,
        dn_cells == 0,
        int(families.get("pc", 0)) == pc_cells,
        int(families.get("dn", 0)) == 0,
        (pc_current_max > 0.0 or mode == "pc_bidirectional_lookup"),
        dn_e_current_max == 0.0,
        dn_i_current_max == 0.0,
        scheduled_pulses == expected_scheduled,
    ]
    return bool(all(checks)), (
        "pc_direct={pc_direct}, dn_e_direct={dn_e_direct}, dn_i_direct={dn_i_direct}, "
        "pc_cells={pc_cells}, dn_cells={dn_cells}, pc_Imax={pc_current_max:.2f} pA, "
        "dn_Imax=({dn_e_current_max:.2f},{dn_i_current_max:.2f}) pA, scheduled_pulses={scheduled_pulses}/{expected_scheduled}"
    ).format(
        pc_direct=pc_direct,
        dn_e_direct=dn_e_direct,
        dn_i_direct=dn_i_direct,
        pc_cells=pc_cells,
        dn_cells=dn_cells,
        pc_current_max=pc_current_max,
        dn_e_current_max=dn_e_current_max,
        dn_i_current_max=dn_i_current_max,
        scheduled_pulses=scheduled_pulses,
        expected_scheduled=expected_scheduled,
    )


def _check_pc_biophysical_lookup_gate(tus_h5_path: Path) -> tuple[bool, str]:
    attrs = load_h5_metadata_attrs(tus_h5_path)
    if not attrs:
        return False, "metadata attrs missing"
    try:
        pc_lookup = _load_metadata_json_attr(attrs, "pc_sonic_lookup_response_by_type_json", {})
        direct = _load_metadata_json_attr(attrs, "tus_direct_drive_by_type_json", {})
        current = _load_metadata_json_attr(attrs, "tus_current_amplitude_range_by_type_json", {})
    except Exception as exc:
        return False, f"cannot parse lookup metadata JSON: {exc}"

    tus_model = str(_decode_attr_value(attrs.get("tus_model", ""))).strip()
    tus_mode = str(_decode_attr_value(attrs.get("tus_model_mode", ""))).strip()
    lookup_sha = str(_decode_attr_value(attrs.get("pc_sonic_lookup_sha256", ""))).strip()
    if tus_model != "sonic_biophysical_lookup" or tus_mode != "pc_bidirectional_lookup":
        return False, f"not lookup mainline: tus_model={tus_model!r}, tus_model_mode={tus_mode!r}"
    if len(lookup_sha) != 64:
        return False, f"lookup SHA missing or invalid: {lookup_sha!r}"

    pc = pc_lookup.get("purkinje_cell", {}) if isinstance(pc_lookup, dict) else {}
    if not isinstance(pc, dict) or not pc.get("enabled", False):
        return False, "purkinje_cell lookup response metadata missing or disabled"
    window_counts = pc.get("window_counts", {}) if isinstance(pc.get("window_counts", {}), dict) else {}
    evidence_counts = pc.get("evidence_counts", {}) if isinstance(pc.get("evidence_counts", {}), dict) else {}
    has_extrapolation = bool(pc.get("lookup_extrapolation_used", False))
    has_validated_suppression = bool(pc.get("has_suppressive_validated", False))
    has_candidate_suppression = bool(pc.get("has_suppressive_candidate", False))
    has_negative = bool(pc.get("has_negative_current", False))
    has_positive = bool(pc.get("has_positive_current", False))

    dn_e_direct = bool(
        direct.get("dn_excitatory_glutamatergic", {}).get("nonzero_direct_surrogate_current", False)
        if isinstance(direct, dict)
        else False
    )
    dn_i_direct = bool(
        direct.get("dn_inhibitory_gabaergic", {}).get("nonzero_direct_surrogate_current", False)
        if isinstance(direct, dict)
        else False
    )
    dn_e_max = _to_float_or_none(
        current.get("dn_excitatory_glutamatergic", {}).get("max_pA", 0.0)
        if isinstance(current, dict)
        else 0.0
    ) or 0.0
    dn_i_max = _to_float_or_none(
        current.get("dn_inhibitory_gabaergic", {}).get("max_pA", 0.0)
        if isinstance(current, dict)
        else 0.0
    ) or 0.0
    dn_direct_zero = not dn_e_direct and not dn_i_direct and dn_e_max == 0.0 and dn_i_max == 0.0

    failures: list[str] = []
    if has_extrapolation:
        failures.append("lookup_extrapolation_used")
    if not dn_direct_zero:
        failures.append(f"DN direct current nonzero: DN_E={dn_e_max}, DN_I={dn_i_max}")
    if has_negative and not has_validated_suppression:
        failures.append("negative PC current without suppressive_validated")
    if has_validated_suppression and "suppressive_validated" not in window_counts:
        failures.append("validated suppression flag without suppressive_validated window")
    if has_candidate_suppression and has_negative and "heuristic_only" in evidence_counts:
        failures.append("heuristic/candidate suppression injected as negative current")
    if failures:
        return False, "; ".join(failures)
    return True, (
        f"lookup_sha={lookup_sha[:12]}..., windows={window_counts}, evidence={evidence_counts}, "
        f"pc_positive={has_positive}, pc_negative={has_negative}, validated_suppression={has_validated_suppression}, "
        "DN direct current=0"
    )


def _check_locked_tus_canonical_config(tus_h5_path: Path) -> tuple[bool, str]:
    attrs = load_h5_metadata_attrs(tus_h5_path)
    if not attrs:
        return False, "metadata attrs missing"

    sim_param_overrides = _load_metadata_json_attr(attrs, "sim_param_overrides_json", {})
    if not isinstance(sim_param_overrides, dict):
        return False, "sim_param_overrides_json did not decode to a dict"

    actual_model = str(_decode_attr_value(attrs.get("tus_model", ""))).strip()
    actual_mode = str(_decode_attr_value(attrs.get("tus_model_mode", ""))).strip()
    if actual_model == "sonic_surrogate" and actual_mode == "pc_dominant":
        legacy_expected = {
            "prf_hz": 700.0,
            "duty_cycle": 0.3,
            "tus_max_pressure_kpa": 60.0,
        }
        legacy_mismatches: list[str] = []
        for key, expected in legacy_expected.items():
            actual = _to_float_or_none(_decode_attr_value(attrs.get(key)))
            if actual is None or abs(actual - expected) > 1e-6:
                legacy_mismatches.append(f"{key}={actual} expected legacy {expected}")
        for key, expected in CANONICAL_TUS_RECOVERY_SIM_PARAM_OVERRIDES.items():
            actual = _to_float_or_none(sim_param_overrides.get(key))
            if actual is None or abs(actual - float(expected)) > 1e-6:
                legacy_mismatches.append(f"{key}={actual} expected {float(expected)}")
        if legacy_mismatches:
            return False, "legacy pc_dominant canonical mismatch: " + "; ".join(legacy_mismatches[:8])
        return True, (
            "historical pc_dominant calibrated overlay canonical confirmed; "
            "not bidirectional lookup replacement evidence"
        )

    expected_scalars = {
        "prf_hz": float(CANONICAL_TUS_RECOVERY_TUS_CONFIG["prf_hz"]),
        "duty_cycle": float(CANONICAL_TUS_RECOVERY_TUS_CONFIG["duty_cycle"]),
        "tus_max_pressure_kpa": float(CANONICAL_TUS_RECOVERY_TUS_CONFIG["tus_max_pressure_kpa"]),
    }
    mismatches: list[str] = []
    for key, expected in expected_scalars.items():
        actual = _to_float_or_none(_decode_attr_value(attrs.get(key)))
        if actual is None or abs(actual - expected) > 1e-6:
            mismatches.append(f"{key}={actual} expected {expected}")

    expected_model = str(CANONICAL_TUS_RECOVERY_TUS_CONFIG["tus_model"]).strip()
    if actual_model != expected_model:
        mismatches.append(f"tus_model={actual_model!r} expected {expected_model!r}")
    expected_mode = str(CANONICAL_TUS_RECOVERY_TUS_CONFIG["tus_surrogate_mode"]).strip()
    if actual_mode != expected_mode:
        mismatches.append(f"tus_model_mode={actual_mode!r} expected {expected_mode!r}")

    for key, expected in CANONICAL_TUS_RECOVERY_SIM_PARAM_OVERRIDES.items():
        actual = _to_float_or_none(sim_param_overrides.get(key))
        if actual is None or abs(actual - float(expected)) > 1e-6:
            mismatches.append(f"{key}={actual} expected {float(expected)}")

    if mismatches:
        return False, (
            f"locked paper canonical {CANONICAL_TUS_RECOVERY_SELECTION} mismatch: "
            + "; ".join(mismatches[:8])
            + (" ..." if len(mismatches) > 8 else "")
        )
    return True, (
        f"locked paper canonical {CANONICAL_TUS_RECOVERY_SELECTION} confirmed: "
        f"prf={expected_scalars['prf_hz']:.1f}, duty={expected_scalars['duty_cycle']:.3f}, "
        f"pressure={expected_scalars['tus_max_pressure_kpa']:.1f}, "
        f"w_pc_to_dn_e={float(CANONICAL_TUS_RECOVERY_SIM_PARAM_OVERRIDES['w__purkinje_to_dn_excitatory_glutamatergic']):.2f}, "
        f"w_pc_to_dn_i={float(CANONICAL_TUS_RECOVERY_SIM_PARAM_OVERRIDES['w__purkinje_to_dn_inhibitory_gabaergic']):.2f}, "
        f"I_e_dn_i={float(CANONICAL_TUS_RECOVERY_SIM_PARAM_OVERRIDES['I_e__dn_inhibitory_gabaergic']):.1f}"
    )


def _check_phase_locking_frequency_consistency(project_root: Path, canonical_tus_h5: Path) -> tuple[bool, str]:
    script_path = project_root / "analysis" / "compare_sca_vs_tus.py"
    if not script_path.exists():
        return False, "analysis/compare_sca_vs_tus.py missing"

    attrs = load_h5_metadata_attrs(canonical_tus_h5)
    prf = _to_float_or_none(attrs.get("prf_hz"))
    if prf is None:
        return False, "canonical TUS prf_hz missing"

    text = script_path.read_text(encoding="utf-8", errors="ignore")
    hardcoded_40 = "tus_freq_hz = 40.0" in text or "tus_freq_hz=40.0" in text
    if hardcoded_40 and abs(prf - 40.0) > 1e-6:
        return False, f"hardcoded phase-locking freq=40Hz, metadata prf_hz={prf:.1f}"
    return True, f"phase-locking config compatible with metadata prf_hz={prf:.1f}"


def _check_advanced_semantics_non_tus(paper_root: Path) -> tuple[bool, str]:
    adv_dir = paper_root / "07_spectral_firing" / "figures" / "advanced"
    if not adv_dir.exists():
        return False, "advanced dir missing; rerun paper_results/07_spectral_firing/run.py"

    tus_data_dir = paper_root / "data" / "tus_sca"
    tus_stems: set[str] = set()
    for h5_path in tus_data_dir.glob("*.h5"):
        attrs = load_h5_metadata_attrs(h5_path)
        if _to_bool(attrs.get("tus_enabled", False)):
            tus_stems.add(h5_path.stem)
    if not tus_stems:
        return False, "no metadata-confirmed TUS .h5 under data/tus_sca"

    leaks = []
    for path in adv_dir.glob("Figure_ModulationIndex_*.png"):
        stem = path.stem.replace("Figure_ModulationIndex_", "")
        if stem not in tus_stems:
            leaks.append(path.name)
    if leaks:
        return False, "non-TUS modulation figures: " + ", ".join(leaks[:3]) + (" ..." if len(leaks) > 3 else "")
    return True, "no non-TUS modulation semantic leakage"


def _check_spikestats_consistency(paper_root: Path) -> tuple[bool, str]:
    tol_abs = 1.0
    tol_rel = 0.02
    mismatches: list[str] = []
    missing_files: list[str] = []

    def _get_mfr_from_spikestats(csv_path: Path, file_stem: str, cell_type_map: dict[str, str]) -> dict[str, float]:
        if not csv_path.exists():
            return {}
        out: dict[str, float] = {}
        with open(csv_path, newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                fname = row.get("file", "").replace(".h5", "").replace(".hdf5", "")
                if file_stem and file_stem not in fname:
                    continue
                ct = row.get("cell_type", "")
                try:
                    mfr = float(row.get("mfr_hz_median", 0))
                except (TypeError, ValueError):
                    continue
                key = cell_type_map.get(ct, ct)
                out[key] = mfr
        return out

    def _same(a: float | None, b: float | None) -> bool:
        if a is None or b is None:
            return False
        return abs(a - b) <= tol_abs or (abs(a - b) / max(abs(a), 1e-9)) <= tol_rel

    ct_map = {"Purkinje Cell": "PC", "DN Excitatory": "DN_E", "DN Inhibitory": "DN_I"}

    s01 = paper_root / "01_health_baseline" / "figures" / "SpikeStats_dentate_nucleus_20260107.csv"
    s07_norm = paper_root / "07_spectral_firing" / "figures" / "SpikeStats_dentate_nucleus_20260107.csv"
    if not s01.exists() or not s07_norm.exists():
        missing_files.append(f"missing normal comparison files: {s01.name if not s01.exists() else ''} {s07_norm.name if not s07_norm.exists() else ''}".strip())
    else:
        m01 = _get_mfr_from_spikestats(s01, "dentate_nucleus_20260107", ct_map)
        m07 = _get_mfr_from_spikestats(s07_norm, "dentate_nucleus_20260107", ct_map)
        for key in set(m01) | set(m07):
            if not _same(m01.get(key), m07.get(key)):
                mismatches.append(f"01 vs 07 normal {key}: {m01.get(key)} vs {m07.get(key)}")

    s02_sca = paper_root / "02_sca_pathology" / "figures" / "SpikeStats_dentate_nucleus_20260108SCA.csv"
    s07_sca = paper_root / "07_spectral_firing" / "figures" / "SpikeStats_dentate_nucleus_20260108SCA.csv"
    if not s02_sca.exists() or not s07_sca.exists():
        missing_files.append(f"missing sca comparison files: {s02_sca.name if not s02_sca.exists() else ''} {s07_sca.name if not s07_sca.exists() else ''}".strip())
    else:
        m02 = _get_mfr_from_spikestats(s02_sca, "dentate_nucleus_20260108SCA", ct_map)
        m07 = _get_mfr_from_spikestats(s07_sca, "dentate_nucleus_20260108SCA", ct_map)
        for key in set(m02) | set(m07):
            if not _same(m02.get(key), m07.get(key)):
                mismatches.append(f"02 vs 07 sca {key}: {m02.get(key)} vs {m07.get(key)}")

    stem = "tus_dn_electrophys"
    s04 = paper_root / "04_sca_tus_recovery" / "figures" / f"SpikeStats_{stem}.csv"
    s07 = paper_root / "07_spectral_firing" / "figures" / f"SpikeStats_{stem}.csv"
    if not s04.exists() or not s07.exists():
        missing_files.append(f"missing tus comparison files: {s04.name if not s04.exists() else ''} {s07.name if not s07.exists() else ''}".strip())
    else:
        m04 = _get_mfr_from_spikestats(s04, stem, ct_map)
        m07 = _get_mfr_from_spikestats(s07, stem, ct_map)
        for key in set(m04) | set(m07):
            if not _same(m04.get(key), m07.get(key)):
                mismatches.append(f"04 vs 07 tus {key}: {m04.get(key)} vs {m07.get(key)}")

    if missing_files:
        return False, "; ".join(missing_files[:5]) + (" ..." if len(missing_files) > 5 else "")
    if mismatches:
        return False, "; ".join(mismatches[:5]) + (" ..." if len(mismatches) > 5 else "")
    return True, "01/02/04 vs 07 consistent"


def _check_csv_window_columns(csv_path: Path) -> tuple[bool, str]:
    if not csv_path.exists():
        return False, f"missing file: {csv_path.name}"
    with open(csv_path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        return False, f"no rows: {csv_path.name}"
    row = rows[0]
    if "analysis_start_ms" not in row or "analysis_end_ms" not in row:
        return False, f"missing analysis_start_ms/analysis_end_ms in {csv_path.name}"
    start = _to_float_or_none(row.get("analysis_start_ms"))
    end = _to_float_or_none(row.get("analysis_end_ms"))
    if start is None or end is None:
        return False, f"invalid analysis window values in {csv_path.name}"
    ok = abs(start - CANONICAL_ANALYSIS_START_MS) < 1e-9 and abs(end - CANONICAL_ANALYSIS_END_MS) < 1e-9
    if not ok:
        return False, (
            f"window mismatch in {csv_path.name}: "
            f"[{start}, {end}] expected [{CANONICAL_ANALYSIS_START_MS}, {CANONICAL_ANALYSIS_END_MS}]"
        )
    return True, f"window aligned [{start}, {end}]"


def _slug(label: str) -> str:
    return re.sub(r"[^0-9a-zA-Z]+", "_", str(label).strip().lower()).strip("_")


def _check_run_level_summary(
    csv_path: Path,
    label_a: str,
    label_b: str,
    *,
    min_runs: int = MIN_RUN_LEVEL_REPLICATES,
) -> tuple[bool, str]:
    if not csv_path.exists():
        return False, f"missing file: {csv_path.name}"
    with open(csv_path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        return False, f"no rows: {csv_path.name}"

    slug_a = _slug(label_a)
    slug_b = _slug(label_b)
    required_cols = {
        "inference_level",
        "p_mannwhitneyu_run_level",
        "p_fdr_bh_run_level",
        f"{slug_a}_n_runs",
        f"{slug_b}_n_runs",
        f"{slug_a}_run_ci_low",
        f"{slug_a}_run_ci_high",
        f"{slug_b}_run_ci_low",
        f"{slug_b}_run_ci_high",
        "delta_run_ci_low",
        "delta_run_ci_high",
        f"cliffs_delta_{slug_b}_vs_{slug_a}",
    }
    missing_cols = [col for col in sorted(required_cols) if col not in rows[0]]
    if missing_cols:
        return False, f"missing run-level columns in {csv_path.name}: {', '.join(missing_cols)}"

    bad_inference = [row.get("inference_level", "") for row in rows if row.get("inference_level") != "run"]
    if bad_inference:
        return False, f"non-run inference rows present in {csv_path.name}"

    run_counts_a = [_to_float_or_none(row.get(f"{slug_a}_n_runs")) for row in rows]
    run_counts_b = [_to_float_or_none(row.get(f"{slug_b}_n_runs")) for row in rows]
    min_a = min((int(v) for v in run_counts_a if v is not None), default=0)
    min_b = min((int(v) for v in run_counts_b if v is not None), default=0)
    if min_a < min_runs or min_b < min_runs:
        return False, (
            f"insufficient independent runs in {csv_path.name}: "
            f"{label_a} min_n_runs={min_a}, {label_b} min_n_runs={min_b}, expected >= {min_runs}"
        )

    for idx, row in enumerate(rows, start=1):
        finite_fields = {
            "p_mannwhitneyu_run_level": _to_float_or_none(row.get("p_mannwhitneyu_run_level")),
            "p_fdr_bh_run_level": _to_float_or_none(row.get("p_fdr_bh_run_level")),
            f"{slug_a}_run_ci_low": _to_float_or_none(row.get(f"{slug_a}_run_ci_low")),
            f"{slug_a}_run_ci_high": _to_float_or_none(row.get(f"{slug_a}_run_ci_high")),
            f"{slug_b}_run_ci_low": _to_float_or_none(row.get(f"{slug_b}_run_ci_low")),
            f"{slug_b}_run_ci_high": _to_float_or_none(row.get(f"{slug_b}_run_ci_high")),
            "delta_run_ci_low": _to_float_or_none(row.get("delta_run_ci_low")),
            "delta_run_ci_high": _to_float_or_none(row.get("delta_run_ci_high")),
            f"cliffs_delta_{slug_b}_vs_{slug_a}": _to_float_or_none(row.get(f"cliffs_delta_{slug_b}_vs_{slug_a}")),
        }
        missing_finite = [name for name, value in finite_fields.items() if value is None]
        if missing_finite:
            return False, f"row {idx} has missing/NaN run-level stats in {csv_path.name}: {', '.join(missing_finite)}"

    return True, (
        f"run-level inference confirmed ({label_a} min_n_runs={min_a}, "
        f"{label_b} min_n_runs={min_b})"
    )


def _parse_mfr_ratio_from_summary(summary_csv: Path) -> tuple[float | None, float | None]:
    dn_e_norm = dn_e_sca = pc_norm = pc_sca = None
    with open(summary_csv, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            metric = row.get("metric", "")
            if metric != "mfr_hz":
                continue
            ct = row.get("cell_type", "")
            if "DN Excitatory" in ct:
                dn_e_norm = _to_float_or_none(row.get("normal_median"))
                dn_e_sca = _to_float_or_none(row.get("sca_median"))
            if "Purkinje" in ct:
                pc_norm = _to_float_or_none(row.get("normal_median"))
                pc_sca = _to_float_or_none(row.get("sca_median"))
    ratio_dn = (dn_e_sca / dn_e_norm) if (dn_e_sca is not None and dn_e_norm and dn_e_norm > 0) else None
    ratio_pc = (pc_sca / pc_norm) if (pc_sca is not None and pc_norm and pc_norm > 0) else None
    return ratio_dn, ratio_pc


def _check_required_outputs(paths: list[Path], label: str) -> tuple[bool, str]:
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        return False, f"{label} missing required outputs: {missing}"
    return True, f"{label} required outputs present ({len(paths)})"


def _check_04_recovery_summary(summary_csv: Path) -> tuple[bool, str]:
    if not summary_csv.exists():
        return False, f"missing file: {summary_csv.name}"
    expected_cell_types = {"Purkinje Cell", "DN Excitatory", "DN Inhibitory"}
    rows_by_type: dict[str, dict[str, str]] = {}
    with open(summary_csv, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("metric") == "mfr_hz" and row.get("cell_type") in expected_cell_types:
                rows_by_type[str(row["cell_type"])] = row
    missing_types = sorted(expected_cell_types - set(rows_by_type))
    if missing_types:
        return False, f"04 recovery summary missing mfr_hz rows for: {', '.join(missing_types)}"
    for cell_type, row in rows_by_type.items():
        required_values = {
            "sca_median": _to_float_or_none(row.get("sca_median")),
            "tus_median": _to_float_or_none(row.get("tus_median")),
            "ratio_median_tus_over_sca": _to_float_or_none(row.get("ratio_median_tus_over_sca")),
            "cliffs_delta_tus_vs_sca": _to_float_or_none(row.get("cliffs_delta_tus_vs_sca")),
            "p_mannwhitneyu_run_level": _to_float_or_none(row.get("p_mannwhitneyu_run_level")),
            "p_fdr_bh_run_level": _to_float_or_none(row.get("p_fdr_bh_run_level")),
        }
        missing_values = [name for name, value in required_values.items() if value is None]
        if missing_values:
            return False, f"04 recovery summary row for {cell_type} missing values: {', '.join(missing_values)}"
    return True, "04 recovery summary contains finite run-level recovery metrics for PC/DN_E/DN_I"


def _check_paper_endpoint_primary_recovery(path_02_summary: Path, path_04_summary: Path) -> tuple[bool, str]:
    normal_sca_rows = _read_csv_rows(path_02_summary)
    sca_tus_rows = _read_csv_rows(path_04_summary)
    details: list[str] = []
    ok_all = True
    for cell_type in ("Purkinje Cell", "DN Excitatory"):
        normal = _find_summary_metric(normal_sca_rows, cell_type=cell_type, metric="mfr_hz", column="normal_median")
        sca = _find_summary_metric(normal_sca_rows, cell_type=cell_type, metric="mfr_hz", column="sca_median")
        tus = _find_summary_metric(sca_tus_rows, cell_type=cell_type, metric="mfr_hz", column="tus_median")
        closer = _closer_to_normal(normal, sca, tus)
        ok_all = ok_all and closer
        details.append(
            f"{cell_type}: N={normal}, S={sca}, T={tus}, closer={closer}"
        )
    return ok_all, "; ".join(details)


def _check_paper_endpoint_dn_i_guardrail(path_02_summary: Path, path_04_summary: Path) -> tuple[bool, str]:
    normal_sca_rows = _read_csv_rows(path_02_summary)
    sca_tus_rows = _read_csv_rows(path_04_summary)
    normal = _find_summary_metric(normal_sca_rows, cell_type="DN Inhibitory", metric="mfr_hz", column="normal_median")
    sca = _find_summary_metric(normal_sca_rows, cell_type="DN Inhibitory", metric="mfr_hz", column="sca_median")
    tus = _find_summary_metric(sca_tus_rows, cell_type="DN Inhibitory", metric="mfr_hz", column="tus_median")
    sca_delta = None if normal is None or sca is None else abs(sca - normal)
    tus_delta = None if normal is None or tus is None else abs(tus - normal)
    if normal is None or sca is None or tus is None or sca_delta is None or tus_delta is None:
        return False, f"DN Inhibitory guardrail values missing: N={normal}, S={sca}, T={tus}"
    if sca_delta == 0:
        ok = tus_delta == 0
        return ok, (
            f"DN Inhibitory guardrail: N={normal}, S={sca}, T={tus}, "
            f"SCA already equals Normal; TUS_delta={tus_delta}, pass={ok}"
        )
    ok = tus_delta <= sca_delta
    return ok, (
        f"DN Inhibitory guardrail: N={normal}, S={sca}, T={tus}, "
        f"SCA_delta={sca_delta}, TUS_delta={tus_delta}, pass={ok}"
    )


def _find_condition_rate_policy_metric(
    rows: list[dict[str, str]],
    *,
    cell_type: str,
    metric: str,
    condition: str,
    statistic: str,
    rate_policy: str,
) -> float | None:
    column = f"{_slug(condition)}_{statistic}"
    for row in rows:
        if (
            row.get("cell_type") == cell_type
            and row.get("metric") == metric
            and row.get("rate_policy") == rate_policy
        ):
            return _to_float_or_none(row.get(column))
    return None


def _check_dn_i_layered_gate(path_02_summary: Path, path_04_summary: Path, tus_h5_path: Path) -> tuple[bool, str]:
    normal_sca_rows = _read_csv_rows(path_02_summary)
    sca_tus_rows = _read_csv_rows(path_04_summary)
    endpoint_normal = _find_condition_rate_policy_metric(
        normal_sca_rows,
        cell_type="DN Inhibitory",
        metric="mfr_hz",
        condition="Normal",
        statistic="median",
        rate_policy="population_with_silent_zero_fill",
    )
    endpoint_sca = _find_condition_rate_policy_metric(
        normal_sca_rows,
        cell_type="DN Inhibitory",
        metric="mfr_hz",
        condition="SCA",
        statistic="median",
        rate_policy="population_with_silent_zero_fill",
    )
    endpoint_tus = _find_condition_rate_policy_metric(
        sca_tus_rows,
        cell_type="DN Inhibitory",
        metric="mfr_hz",
        condition="TUS",
        statistic="median",
        rate_policy="population_with_silent_zero_fill",
    )
    tus_spikestats = (
        PAPER_ROOT
        / "04_sca_tus_recovery"
        / "figures"
        / f"SpikeStats_{tus_h5_path.stem}.csv"
    )
    population_tus_mean = _find_spikestats_metric(
        tus_spikestats,
        cell_type="DN Inhibitory",
        column="mfr_hz_mean",
    )
    active_tus_median = get_active_neuron_median_mfr_from_h5(tus_h5_path, "dn_i")
    values = {
        "endpoint_normal": endpoint_normal,
        "endpoint_sca": endpoint_sca,
        "endpoint_tus": endpoint_tus,
        "population_tus_mean": population_tus_mean,
        "active_tus_median": active_tus_median,
    }
    missing = [key for key, value in values.items() if value is None]
    ok_endpoint = (
        endpoint_normal is not None
        and endpoint_sca is not None
        and endpoint_tus is not None
        and abs(endpoint_tus - endpoint_normal) <= abs(endpoint_sca - endpoint_normal)
    )
    if missing:
        return False, "DN_I layered metrics missing: " + ", ".join(missing)
    return bool(ok_endpoint), (
        "DN_I layered gate: "
        f"endpoint_zero_fill N/SCA/TUS={endpoint_normal}/{endpoint_sca}/{endpoint_tus} Hz; "
        f"population_tus_mean={population_tus_mean} Hz; "
        f"active_tus_median={active_tus_median} Hz; endpoint_pass={ok_endpoint}"
    )


def _check_paper_endpoint_legacy_complete_axis_recovery(path_02_summary: Path, path_04_summary: Path) -> tuple[bool, str]:
    normal_sca_rows = _read_csv_rows(path_02_summary)
    sca_tus_rows = _read_csv_rows(path_04_summary)
    details: list[str] = []
    ok_all = True
    for cell_type in ("Purkinje Cell", "DN Excitatory", "DN Inhibitory"):
        normal = _find_summary_metric(normal_sca_rows, cell_type=cell_type, metric="mfr_hz", column="normal_median")
        sca = _find_summary_metric(normal_sca_rows, cell_type=cell_type, metric="mfr_hz", column="sca_median")
        tus = _find_summary_metric(sca_tus_rows, cell_type=cell_type, metric="mfr_hz", column="tus_median")
        closer = _closer_to_normal(normal, sca, tus)
        ok_all = ok_all and closer
        details.append(
            f"{cell_type}: N={normal}, S={sca}, T={tus}, closer={closer}"
        )
    return ok_all, "; ".join(details)


def _check_paper_endpoint_supportive_recovery(path_02_summary: Path, path_04_summary: Path) -> tuple[bool, str]:
    normal_sca_rows = _read_csv_rows(path_02_summary)
    sca_tus_rows = _read_csv_rows(path_04_summary)
    support_metrics = (
        ("Purkinje Cell", "cv2"),
        ("DN Excitatory", "burst_index"),
    )
    details: list[str] = []
    ok_all = True
    for cell_type, metric in support_metrics:
        normal = _find_summary_metric(normal_sca_rows, cell_type=cell_type, metric=metric, column="normal_median")
        sca = _find_summary_metric(normal_sca_rows, cell_type=cell_type, metric=metric, column="sca_median")
        tus = _find_summary_metric(sca_tus_rows, cell_type=cell_type, metric=metric, column="tus_median")
        closer = _closer_to_normal(normal, sca, tus)
        ok_all = ok_all and closer
        details.append(
            f"{cell_type}:{metric} N={normal}, S={sca}, T={tus}, closer={closer}"
        )
    return ok_all, "; ".join(details)


def _check_paper_endpoint_known_gap(path_02_summary: Path, path_04_summary: Path) -> tuple[bool, str]:
    normal_sca_rows = _read_csv_rows(path_02_summary)
    sca_tus_rows = _read_csv_rows(path_04_summary)
    normal = _find_summary_metric(normal_sca_rows, cell_type="DN Excitatory", metric="cv2", column="normal_median")
    sca = _find_summary_metric(normal_sca_rows, cell_type="DN Excitatory", metric="cv2", column="sca_median")
    tus = _find_summary_metric(sca_tus_rows, cell_type="DN Excitatory", metric="cv2", column="tus_median")
    closer = _closer_to_normal(normal, sca, tus)
    return closer, f"DN Excitatory:cv2 N={normal}, S={sca}, T={tus}, closer={closer}"


def _check_prf_duty_pc_bidirectional_network_evidence(paper_root: Path) -> tuple[bool, str]:
    candidates = [
        paper_root / "13_tus_prf_duty_parameter_sensitivity" / "bidirectional_n6" / "summary_grid.csv",
        paper_root / "13_tus_prf_duty_parameter_sensitivity" / "exploratory_n6_lookup" / "summary_grid.csv",
        paper_root / "13_tus_prf_duty_parameter_sensitivity" / "smoke_lookup_isolated_fast" / "summary_grid.csv",
        paper_root / "13_tus_prf_duty_parameter_sensitivity" / "smoke_lookup_isolated" / "summary_grid.csv",
        paper_root / "13_tus_prf_duty_parameter_sensitivity" / "smoke_lookup_suppression" / "summary_grid.csv",
        paper_root / "13_tus_prf_duty_parameter_sensitivity" / "smoke_lookup" / "summary_grid.csv",
    ]
    existing = [path for path in candidates if path.exists()]
    if not existing:
        return False, "no real-network bidirectional lookup PRF-duty summary found"
    path = existing[0]
    rows = _read_csv_rows(path)
    positive: list[str] = []
    negative: list[str] = []
    modes: set[str] = set()
    for row in rows:
        if str(row.get("status", "ok")) != "ok":
            continue
        modes.add(str(row.get("tus_model_mode", "")))
        pc = _to_float_or_none(row.get("pc_mfr_hz"))
        sca = _to_float_or_none(row.get("pc_mfr_hz_sca"))
        if pc is None or sca is None:
            continue
        delta = pc - sca
        slug = str(row.get("combo_slug", "unknown"))
        if delta > 0.0:
            positive.append(f"{slug}:{delta:.3f}")
        if delta < 0.0:
            negative.append(f"{slug}:{delta:.3f}")
    ranked_path = path.parent / "ranked_candidates.csv"
    treatment_gate: list[str] = []
    suppression_treatment_gate: list[str] = []
    if ranked_path.exists():
        ranked_rows = _read_csv_rows(ranked_path)
        for row in ranked_rows:
            if str(row.get("status", "ok")) != "ok":
                continue
            slug = str(row.get("combo_slug", "unknown"))
            gate = str(row.get("candidate_gate_pass", "")).strip().lower() in {
                "true",
                "1",
                "yes",
                "pass",
            }
            if gate:
                treatment_gate.append(slug)
            pc = _to_float_or_none(row.get("pc_mfr_hz"))
            sca = _to_float_or_none(row.get("pc_mfr_hz_sca"))
            if pc is not None and sca is not None and pc < sca and gate:
                suppression_treatment_gate.append(slug)
    ok = "pc_bidirectional_lookup" in modes and bool(positive) and bool(negative)
    return ok, (
        f"path={path}, modes={sorted(modes)}, "
        f"positive_pc_delta={positive[:3]}, negative_pc_delta={negative[:3]}, "
        f"treatment_gate_pass={treatment_gate[:3]}, "
        f"suppressive_treatment_gate_pass={suppression_treatment_gate[:3]}"
    )


def _check_suppressive_sca_recovery_conflict_gate(paper_root: Path) -> tuple[bool, str]:
    ranked_path = (
        paper_root
        / "13_tus_prf_duty_parameter_sensitivity"
        / "smoke_lookup_suppression_scale"
        / "ranked_candidates.csv"
    )
    if not ranked_path.exists():
        return False, f"suppression-scale smoke ranked_candidates.csv missing: {ranked_path}"
    rows = [
        row
        for row in _read_csv_rows(ranked_path)
        if str(row.get("status", "ok")) == "ok"
    ]
    if not rows:
        return False, f"no successful suppression-scale rows in {ranked_path}"

    suppressive_rows: list[str] = []
    suppressive_gate_pass: list[str] = []
    treatment_gate_pass: list[str] = []
    details: list[str] = []
    for row in rows:
        slug = str(row.get("combo_slug", "unknown"))
        pc = _to_float_or_none(row.get("pc_mfr_hz"))
        pc_sca = _to_float_or_none(row.get("pc_mfr_hz_sca"))
        dn_e = _to_float_or_none(row.get("dn_e_mfr_hz"))
        dn_e_sca = _to_float_or_none(row.get("dn_e_mfr_hz_sca"))
        scale = _to_float_or_none(row.get("pc_sonic_validated_suppression_current_scale"))
        windows = str(row.get("pc_lookup_response_windows", ""))
        has_negative = str(row.get("pc_lookup_has_negative_current", "")).strip().lower() in {
            "true",
            "1",
            "yes",
            "pass",
        }
        gate = str(row.get("candidate_gate_pass", "")).strip().lower() in {
            "true",
            "1",
            "yes",
            "pass",
        }
        eligible = str(row.get("candidate_confirmation_eligible", "")).strip().lower() in {
            "true",
            "1",
            "yes",
            "pass",
        }
        is_suppressive = has_negative or "suppressive" in windows.lower()
        if is_suppressive:
            suppressive_rows.append(slug)
        if is_suppressive and (gate or eligible):
            suppressive_gate_pass.append(slug)
        if gate or eligible:
            treatment_gate_pass.append(slug)
        if pc is not None and pc_sca is not None and dn_e is not None and dn_e_sca is not None:
            details.append(
                f"{slug}:scale={scale},PC_delta_vs_SCA={pc - pc_sca:.1f},DN_E_delta_vs_SCA={dn_e - dn_e_sca:.1f}"
            )

    ok = bool(suppressive_rows) and not suppressive_gate_pass and not treatment_gate_pass
    return ok, (
        f"path={ranked_path}, suppressive_rows={suppressive_rows[:6]}, "
        f"suppressive_recovery_gate_pass={suppressive_gate_pass[:6]}, "
        f"any_treatment_gate_pass={treatment_gate_pass[:6]}, details={details[:6]}; "
        "expected outcome is no SCA recovery escalation for PC suppressive branch"
    )


def _check_biphasic_suppressive_n1_candidate_gate(paper_root: Path) -> tuple[bool, str]:
    stage = paper_root / "13_tus_prf_duty_parameter_sensitivity" / "smoke_lookup_biphasic_candidate"
    ranked_path = stage / "ranked_candidates.csv"
    metadata_path = stage / "tus_protocol_metadata.csv"
    run_level_path = stage / "run_level_firing_rates.csv"
    if not ranked_path.exists() or not metadata_path.exists() or not run_level_path.exists():
        return False, (
            "missing biphasic candidate artifacts: "
            f"{ranked_path}; {metadata_path}; {run_level_path}"
        )

    rows = [
        row
        for row in _read_csv_rows(ranked_path)
        if str(row.get("status", "ok")) == "ok"
    ]
    metadata_rows = _read_csv_rows(metadata_path)
    run_rows = _read_csv_rows(run_level_path)
    meta_by_slug = {str(row.get("combo_slug", "")): row for row in metadata_rows}
    run_by_slug_cell = {
        (str(row.get("combo_slug", "")), str(row.get("cell_type_short", ""))): row
        for row in run_rows
    }
    passing: list[str] = []
    failures: list[str] = []
    for row in rows:
        slug = str(row.get("combo_slug", "unknown"))
        meta = meta_by_slug.get(slug, {})
        dni_run = run_by_slug_cell.get((slug, "dn_i"), {})
        source_h5 = Path(str(dni_run.get("source_h5", "")))
        active_median = get_active_neuron_median_mfr_from_h5(source_h5, "dn_i") if source_h5.exists() else None
        dni_endpoint = _to_float_or_none(row.get("dn_i_mfr_hz"))
        dni_population_mean = _to_float_or_none(dni_run.get("mfr_hz_mean"))
        dni_active_fraction = _to_float_or_none(dni_run.get("active_fraction"))
        windows = str(row.get("pc_lookup_response_windows", ""))
        adapter_mode = str(row.get("pc_sonic_validated_suppression_adapter_mode", ""))
        has_negative = str(row.get("pc_lookup_has_negative_current", "")).strip().lower() in {
            "true",
            "1",
            "yes",
            "pass",
        }
        checks = {
            "suppressive_validated_window": "suppressive_validated" in windows,
            "negative_pc_current": has_negative,
            "adaptive_recovery_biphasic": adapter_mode == "adaptive_recovery_biphasic",
            "primary_recovery_pass": str(row.get("primary_recovery_pass", "")).strip().lower()
            in {"true", "1", "yes", "pass"},
            "dni_guardrail_pass": str(row.get("dni_guardrail_pass", "")).strip().lower()
            in {"true", "1", "yes", "pass"},
            "metadata_gate_pass": str(row.get("metadata_gate_pass", "")).strip().lower()
            in {"true", "1", "yes", "pass"},
            "candidate_confirmation_eligible": str(
                row.get("candidate_confirmation_eligible", "")
            ).strip().lower()
            in {"true", "1", "yes", "pass"},
            "dn_direct_zero": str(meta.get("dn_direct_negative_control_pass", "")).strip().lower()
            in {"true", "1", "yes", "pass"},
            "dni_endpoint_zero_fill_present": dni_endpoint is not None,
            "dni_population_mean_present": dni_population_mean is not None,
            "dni_active_fraction_present": dni_active_fraction is not None,
            "dni_active_median_present": active_median is not None,
            "dni_layered_guardrail": (
                dni_endpoint is not None
                and dni_population_mean is not None
                and dni_active_fraction is not None
                and active_median is not None
                and 0.0 <= dni_endpoint <= 5.0
                and 0.0 <= dni_population_mean <= 15.0
                and 0.0 <= dni_active_fraction <= 1.0
                and 0.0 <= active_median <= 20.0
            ),
        }
        if all(checks.values()):
            passing.append(
                f"{slug}:PC={row.get('pc_mfr_hz')},DN_E={row.get('dn_e_mfr_hz')},"
                f"DN_I_endpoint={dni_endpoint},DN_I_population={dni_population_mean},"
                f"DN_I_active_median={active_median},DN_I_active_fraction={dni_active_fraction}"
            )
        else:
            failed = [key for key, value in checks.items() if not value]
            failures.append(f"{slug}:{failed}")

    ok = bool(passing)
    return ok, (
        f"path={ranked_path}, passing={passing[:3]}, failures={failures[:3]}; "
        "n=1 only, not n>=6/n=10/canonical replacement"
    )


def _check_tus_data_correctness_audit() -> tuple[bool, str]:
    if not TUS_CORRECTNESS_AUDIT_JSON.exists() or not TUS_CORRECTNESS_AUDIT_CSV.exists():
        return False, (
            "missing TUS correctness audit artifacts: "
            f"{TUS_CORRECTNESS_AUDIT_JSON}; {TUS_CORRECTNESS_AUDIT_CSV}"
        )
    try:
        summary = json.loads(TUS_CORRECTNESS_AUDIT_JSON.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, f"cannot parse TUS correctness audit summary: {exc}"
    try:
        rows = _read_csv_rows(TUS_CORRECTNESS_AUDIT_CSV)
    except Exception as exc:
        return False, f"cannot read TUS correctness audit CSV: {exc}"

    n_rows = int(summary.get("n_rows", -1))
    n_pass = int(summary.get("n_pass", -1))
    current_pass = int(summary.get("current_recording_pass", -1))
    mechanism_pass = int(summary.get("mechanism_label_pass", -1))
    network_pass = int(summary.get("network_response_pass", -1))
    biphasic_rows = int(summary.get("n_biphasic_not_sustained_suppression_rows", -1))
    dn_zero = int(summary.get("n_dn_direct_current_zero_pass", -1))
    extrapolation = int(summary.get("n_lookup_extrapolation_used", -1))
    failure_rows = summary.get("failure_rows", [])
    all_pass = bool(summary.get("all_pass", False))

    csv_checks = {
        "rows_present": len(rows) == n_rows == 25,
        "row_pass_all": all(str(row.get("row_pass", "")).strip().lower() == "true" for row in rows),
        "current_recording_all": all(
            str(row.get("current_recording_pass", "")).strip().lower() == "true" for row in rows
        ),
        "mechanism_label_all": all(
            str(row.get("mechanism_label_pass", "")).strip().lower() == "true" for row in rows
        ),
        "network_response_all": all(
            str(row.get("network_response_pass", "")).strip().lower() == "true" for row in rows
        ),
        "waveform_match_all": all(
            str(row.get("pc_waveform_amplitudes_match_metadata", "")).strip().lower() == "true"
            for row in rows
        ),
        "dn_direct_zero_all": all(
            str(row.get("dn_direct_current_zero_pass", "")).strip().lower() == "true" for row in rows
        ),
    }
    summary_checks = {
        "summary_all_pass": all_pass,
        "n_pass_25": n_pass == 25,
        "current_pass_25": current_pass == 25,
        "mechanism_pass_25": mechanism_pass == 25,
        "network_pass_25": network_pass == 25,
        "biphasic_rows_3": biphasic_rows == 3,
        "dn_zero_25": dn_zero == 25,
        "no_lookup_extrapolation": extrapolation == 0,
        "no_failure_rows": not failure_rows,
    }
    failed = [name for name, ok in {**summary_checks, **csv_checks}.items() if not ok]
    if failed:
        return False, (
            f"failed={failed}; summary n_rows={n_rows}, n_pass={n_pass}, current={current_pass}, "
            f"mechanism={mechanism_pass}, network={network_pass}, biphasic={biphasic_rows}, "
            f"dn_zero={dn_zero}, extrapolation={extrapolation}, failure_rows={failure_rows}"
        )
    return True, (
        f"path={TUS_CORRECTNESS_AUDIT_JSON}; rows={n_rows}, current_recording_pass={current_pass}, "
        f"mechanism_label_pass={mechanism_pass}, network_response_pass={network_pass}, "
        f"biphasic_not_sustained={biphasic_rows}, dn_direct_zero={dn_zero}; "
        "Result36-41 remain n=1 exploratory evidence"
    )


def _check_paper_statistical_strength(
    path_02_summary: Path,
    path_04_summary: Path,
) -> tuple[bool, str]:
    report_values = compute_report_values()
    min_runs = int(report_values["report.mainline_min_n_runs"])
    max_fdr = float(report_values["report.mainline_max_fdr_mfr"])
    strength = str(report_values["report.mainline_evidence_strength"])
    if min_runs >= CONFIRMATORY_MIN_RUNS and max_fdr <= 0.05:
        return True, f"{strength}: n_runs={min_runs}, max_fdr={max_fdr:.4f}"
    return True, (
        f"{strength}: n_runs={min_runs}, max_fdr={max_fdr:.4f}; "
        f"confirmatory threshold requires n_runs>={CONFIRMATORY_MIN_RUNS} and FDR<=0.05"
    )


def _check_biological_evidence_artifacts() -> tuple[bool, str]:
    required = {
        "biological_tus_evidence_matrix_zh.md": BIOLOGICAL_TUS_EVIDENCE_MATRIX,
        "model_nature_review_zh.md": MODEL_NATURE_REVIEW,
        "pc_dn_parameter_audit.csv": PC_DN_PARAMETER_AUDIT,
        "morphology_provenance_table.csv": MORPHOLOGY_PROVENANCE_TABLE,
        "structure_audit_report_zh.md": STRUCTURE_AUDIT_REPORT,
        "placement_summary.csv": STRUCTURE_PLACEMENT_SUMMARY,
        "connectivity_summary.csv": STRUCTURE_CONNECTIVITY_SUMMARY,
        "pc_dn_mechanism_ablation_matrix.csv": STRUCTURE_ABLATION_MATRIX,
        "Figure_Structure_Method_Schematic.png": STRUCTURE_METHOD_FIGURE,
    }
    missing = [name for name, path in required.items() if not path.exists()]
    if missing:
        return False, f"missing biological/provenance artifacts: {', '.join(missing)}"
    text = BIOLOGICAL_TUS_EVIDENCE_MATRIX.read_text(encoding="utf-8")
    markers = [
        "single-cell-calibrated SONIC/NICE surrogate current",
        "DN_I guardrail",
        "文献支持、模型校准、探索性假设",
        "healthy+TUS cost",
    ]
    missing_markers = [marker for marker in markers if marker not in text]
    if missing_markers:
        return False, f"evidence matrix missing required markers: {', '.join(missing_markers)}"
    morphology_text = MORPHOLOGY_PROVENANCE_TABLE.read_text(encoding="utf-8")
    structure_text = STRUCTURE_AUDIT_REPORT.read_text(encoding="utf-8")
    structure_markers = [
        "SWC-informed spatial/connectivity scaffold + NEST enhanced-EGLIF electrophysiology",
        "PC->DN_E",
        "PC->DN_I",
        "condition-specific scaffold",
    ]
    missing_structure_markers = [
        marker for marker in structure_markers if marker not in structure_text
    ]
    if missing_structure_markers:
        return False, (
            "structure audit missing required markers: "
            + ", ".join(missing_structure_markers)
        )
    if "source_not_provenance_complete" not in morphology_text:
        return False, "morphology provenance table must preserve incomplete-source markers"
    return True, (
        "biological/TUS/morphology/structure provenance artifacts present and contain required guardrail markers"
    )


def _check_scaffold_comparison_scope(
    normal_h5: Path,
    sca_h5: Path,
    tus_sca_h5: Path,
) -> tuple[bool, str]:
    paths = {
        "Normal": normal_h5,
        "SCA": sca_h5,
        "TUS": tus_sca_h5,
    }
    source_by_condition: dict[str, str] = {}
    missing: list[str] = []
    for condition, path in paths.items():
        attrs = load_h5_metadata_attrs(path)
        source = str(_decode_attr_value(attrs.get("source_scaffold", ""))).strip()
        if not source:
            missing.append(condition)
        else:
            source_by_condition[condition] = os.path.basename(source)
    if missing:
        return False, "source_scaffold missing for: " + ", ".join(missing)

    unique_sources = sorted(set(source_by_condition.values()))
    if len(unique_sources) == 1:
        return True, f"matched scaffold confirmed: {unique_sources[0]}"

    structure_text = (
        STRUCTURE_AUDIT_REPORT.read_text(encoding="utf-8", errors="ignore")
        if STRUCTURE_AUDIT_REPORT.exists()
        else ""
    )
    if "condition-specific scaffold" not in structure_text:
        return False, (
            "comparison uses different source scaffolds without condition-specific scaffold marker: "
            + ", ".join(f"{k}={v}" for k, v in source_by_condition.items())
        )
    return True, (
        "condition-specific scaffold explicitly marked; not a matched-connectome comparison: "
        + ", ".join(f"{k}={v}" for k, v in source_by_condition.items())
    )


def run_validation(strict: bool) -> tuple[list[CheckResult], bool]:
    from paper_results.generate_reports import (
        AUDIT_REPORT,
        LITERATURE_REPORT,
        TUS_PARAMETER_REPORT,
        _render_audit_report,
        _render_literature_report,
        _render_tus_parameter_report,
    )

    checks: list[CheckResult] = []

    def add(
        layer: str,
        name: str,
        ok: bool,
        message: str,
        required_default: bool = True,
        required_strict: bool = True,
        evidence: str = "",
    ) -> None:
        checks.append(
            CheckResult(
                layer=layer,
                name=name,
                ok=bool(ok),
                message=str(message),
                required_default=bool(required_default),
                required_strict=bool(required_strict),
                evidence=str(evidence),
            )
        )

    normal_h5 = DATA / "normal" / CANONICAL_NORMAL_H5
    sca_h5 = DATA / "sca" / CANONICAL_SCA_H5
    tus_healthy_h5 = DATA / "tus_healthy" / CANONICAL_TUS_HEALTHY_H5
    tus_sca_h5 = DATA / "tus_sca" / CANONICAL_TUS_H5

    # Integrity layer
    for name, path in [
        ("01 canonical normal h5", normal_h5),
        ("02 canonical sca h5", sca_h5),
        ("03 canonical tus_healthy h5", tus_healthy_h5),
        ("04 canonical tus_sca h5", tus_sca_h5),
    ]:
        add("integrity", name, path.exists(), f"path={path}", evidence=str(path))
        if path.exists():
            ok, msg = check_h5_structure(path)
            add("integrity", f"{name} structure", ok, msg, evidence=str(path))

    path_02_summary = PAPER_ROOT / "02_sca_pathology" / "figures" / "SummaryTable_SpikeStats.csv"
    path_04_summary = PAPER_ROOT / "04_sca_tus_recovery" / "figures" / "TUS_DN_ELECTROPHYS_SummaryTable_SpikeStats_vs_SCA.csv"
    path_07_advanced = PAPER_ROOT / "07_spectral_firing" / "figures" / "advanced"
    path_06_mechanism_combined = PAPER_ROOT / "06_mechanism" / "figures" / f"Figure_Mechanism_Combined_{tus_sca_h5.stem}.png"
    path_07_required_advanced = [
        path_07_advanced / f"Figure_PhasePlane_{tus_sca_h5.stem}.png",
        path_07_advanced / f"Figure_ModulationIndex_{tus_sca_h5.stem}.png",
        path_07_advanced / f"Figure_SynchXCorr_{tus_sca_h5.stem}.png",
    ]
    report_values = compute_report_values() if path_02_summary.exists() and path_04_summary.exists() and tus_sca_h5.exists() else None
    add("integrity", "02 summary table exists", path_02_summary.exists(), f"path={path_02_summary}", evidence=str(path_02_summary))
    add("integrity", "04 summary table exists", path_04_summary.exists(), f"path={path_04_summary}", evidence=str(path_04_summary))
    add("integrity", "07 advanced dir exists", path_07_advanced.exists(), f"path={path_07_advanced}", evidence=str(path_07_advanced))
    ok_mech, msg_mech = _check_required_outputs([path_06_mechanism_combined], "06 mechanism")
    add("integrity", "06 mechanism combined figure exists", ok_mech, msg_mech, evidence=str(path_06_mechanism_combined))
    ok_adv_required, msg_adv_required = _check_required_outputs(path_07_required_advanced, "07 advanced")
    add("integrity", "07 advanced required figures exist", ok_adv_required, msg_adv_required, evidence=str(path_07_advanced))
    ok_bio_docs, msg_bio_docs = _check_biological_evidence_artifacts()
    add(
        "integrity",
        "biological mechanism and TUS provenance artifacts",
        ok_bio_docs,
        msg_bio_docs,
        required_default=False,
        required_strict=True,
        evidence=f"{BIOLOGICAL_TUS_EVIDENCE_MATRIX}; {MODEL_NATURE_REVIEW}; {PC_DN_PARAMETER_AUDIT}",
    )
    if report_values is not None:
        report_specs = [
            ("literature report freshness", LITERATURE_REPORT, _render_literature_report(report_values)),
            ("tus parameter report freshness", TUS_PARAMETER_REPORT, _render_tus_parameter_report(report_values)),
            ("paper mainline truth matrix freshness", AUDIT_REPORT, _render_audit_report(report_values)),
        ]
        for label, path, expected_text in report_specs:
            ok_report, msg_report = _check_report_freshness(path, expected_text, label)
            add(
                "integrity",
                label,
                ok_report,
                msg_report,
                required_default=False,
                required_strict=True,
                evidence=str(path),
            )

    if tus_sca_h5.exists():
        ok_meta_fields, msg_meta_fields = _check_tus_metadata_required_fields(tus_sca_h5)
        add(
            "integrity",
            "04 canonical TUS metadata required fields",
            ok_meta_fields,
            msg_meta_fields,
            required_default=False,
            required_strict=True,
            evidence=str(tus_sca_h5),
        )
        ok_construction, msg_construction = _check_tus_construction_metadata(tus_sca_h5)
        add(
            "integrity",
            "04 canonical TUS construction metadata gate",
            ok_construction,
            msg_construction,
            required_default=False,
            required_strict=True,
            evidence=str(tus_sca_h5),
        )
        ok_tus_audit, msg_tus_audit = _check_tus_direct_drive_audit(tus_sca_h5)
        add(
            "integrity",
            "04 canonical TUS direct-drive audit",
            ok_tus_audit,
            msg_tus_audit,
            required_default=False,
            required_strict=True,
            evidence=str(tus_sca_h5),
        )
        ok_lookup_gate, msg_lookup_gate = _check_pc_biophysical_lookup_gate(tus_sca_h5)
        attrs_for_lookup = load_h5_metadata_attrs(tus_sca_h5)
        current_mode_for_lookup = str(_decode_attr_value(attrs_for_lookup.get("tus_model_mode", ""))).strip()
        lookup_required = current_mode_for_lookup == "pc_bidirectional_lookup"
        add(
            "integrity",
            "04 PC biophysical lookup mainline gate",
            ok_lookup_gate if lookup_required else True,
            msg_lookup_gate if lookup_required else "legacy canonical is not a lookup candidate; gate deferred until rerun",
            required_default=False,
            required_strict=lookup_required,
            evidence=str(tus_sca_h5),
        )
        ok_locked_tus, msg_locked_tus = _check_locked_tus_canonical_config(tus_sca_h5)
        add(
            "integrity",
            "04 canonical TUS matches locked paper canonical",
            ok_locked_tus,
            msg_locked_tus,
            required_default=False,
            required_strict=True,
            evidence=str(tus_sca_h5),
        )

    ok_scaffold_scope, msg_scaffold_scope = _check_scaffold_comparison_scope(
        normal_h5,
        sca_h5,
        tus_sca_h5,
    )
    add(
        "integrity",
        "matched/condition-specific scaffold comparison scope",
        ok_scaffold_scope,
        msg_scaffold_scope,
        required_default=False,
        required_strict=True,
        evidence=f"{normal_h5}; {sca_h5}; {tus_sca_h5}",
    )
    ok_pc_bidir_network, msg_pc_bidir_network = _check_prf_duty_pc_bidirectional_network_evidence(PAPER_ROOT)
    add(
        "scientific",
        "PRF-duty real-network PC bidirectional evidence",
        ok_pc_bidir_network,
        msg_pc_bidir_network,
        required_default=False,
        required_strict=False,
        evidence=str(PAPER_ROOT / "13_tus_prf_duty_parameter_sensitivity"),
    )
    ok_suppression_conflict, msg_suppression_conflict = _check_suppressive_sca_recovery_conflict_gate(PAPER_ROOT)
    add(
        "scientific",
        "PC suppressive branch SCA-recovery conflict gate",
        ok_suppression_conflict,
        msg_suppression_conflict,
        required_default=False,
        required_strict=False,
        evidence=str(
            PAPER_ROOT
            / "13_tus_prf_duty_parameter_sensitivity"
            / "smoke_lookup_suppression_scale"
        ),
    )
    ok_biphasic_candidate, msg_biphasic_candidate = _check_biphasic_suppressive_n1_candidate_gate(PAPER_ROOT)
    add(
        "scientific",
        "PC validated biphasic suppressive n=1 candidate gate",
        ok_biphasic_candidate,
        msg_biphasic_candidate,
        required_default=False,
        required_strict=False,
        evidence=str(
            PAPER_ROOT
            / "13_tus_prf_duty_parameter_sensitivity"
            / "smoke_lookup_biphasic_candidate"
        ),
    )
    ok_tus_correctness, msg_tus_correctness = _check_tus_data_correctness_audit()
    add(
        "integrity",
        "TUS data correctness audit for bidirectional n=1 grid",
        ok_tus_correctness,
        msg_tus_correctness,
        required_default=True,
        required_strict=True,
        evidence=f"{TUS_CORRECTNESS_AUDIT_JSON}; {TUS_CORRECTNESS_AUDIT_CSV}",
    )

    for csv_path in [path_02_summary, path_04_summary]:
        ok_window, msg_window = _check_csv_window_columns(csv_path)
        add(
            "integrity",
            f"analysis window consistency: {csv_path.name}",
            ok_window,
            msg_window,
            required_default=False,
            required_strict=True,
            evidence=str(csv_path),
        )

    ok_summary_02, msg_summary_02 = _check_run_level_summary(path_02_summary, "Normal", "SCA")
    add(
        "integrity",
        "02 main summary uses run-level inference",
        ok_summary_02,
        msg_summary_02,
        required_default=False,
        required_strict=True,
        evidence=str(path_02_summary),
    )
    ok_summary_04, msg_summary_04 = _check_run_level_summary(path_04_summary, "SCA", "TUS")
    add(
        "integrity",
        "04 main summary uses run-level inference",
        ok_summary_04,
        msg_summary_04,
        required_default=False,
        required_strict=True,
        evidence=str(path_04_summary),
    )

    # Scientific layer
    if normal_h5.exists():
        pc = get_active_neuron_median_mfr_from_h5(normal_h5, "purkinje")
        dn_e = get_active_neuron_median_mfr_from_h5(normal_h5, "dn_e")
        dn_i = get_active_neuron_median_mfr_from_h5(normal_h5, "dn_i")
        io = get_active_neuron_median_mfr_from_h5(normal_h5, "io")

        add(
            "scientific",
            "01 active-neuron QC metrics present",
            all(v is not None for v in [pc, dn_e, dn_i, io]),
            f"pc={pc}, dn_e={dn_e}, dn_i={dn_i}, io={io}",
            required_default=False,
            required_strict=True,
            evidence=str(normal_h5),
        )

        if pc is not None:
            add(
                "scientific",
                "01 PC active-neuron QC range",
                PC_ACTIVE_NEURON_QC_RANGE[0] <= pc <= PC_ACTIVE_NEURON_QC_RANGE[1],
                f"PC={pc:.3f}Hz",
            )
        else:
            add("scientific", "01 PC active-neuron QC range", False, "PC metric missing", required_default=False, required_strict=True)
        if dn_e is not None:
            add(
                "scientific",
                "01 DN_E active-neuron QC range",
                DN_E_ACTIVE_NEURON_QC_RANGE[0] <= dn_e <= DN_E_ACTIVE_NEURON_QC_RANGE[1],
                f"DN_E={dn_e:.3f}Hz",
            )
        else:
            add("scientific", "01 DN_E active-neuron QC range", False, "DN_E metric missing", required_default=False, required_strict=True)
        if dn_i is not None:
            add(
                "scientific",
                "01 DN_I active-neuron QC range",
                DN_I_ACTIVE_NEURON_QC_RANGE[0] <= dn_i <= DN_I_ACTIVE_NEURON_QC_RANGE[1],
                f"DN_I={dn_i:.3f}Hz",
            )
        else:
            add("scientific", "01 DN_I active-neuron QC range", False, "DN_I metric missing", required_default=False, required_strict=True)
        if io is not None:
            add(
                "scientific",
                "01 IO active-neuron QC range",
                IO_ACTIVE_NEURON_QC_RANGE[0] <= io <= IO_ACTIVE_NEURON_QC_RANGE[1],
                f"IO={io:.3f}Hz",
            )
        else:
            add("scientific", "01 IO active-neuron QC range", False, "IO metric missing", required_default=False, required_strict=True)

    if path_02_summary.exists():
        ratio_dn, ratio_pc = _parse_mfr_ratio_from_summary(path_02_summary)
        add(
            "scientific",
            "02 paper endpoint pathology metrics present",
            ratio_dn is not None and ratio_pc is not None,
            f"DN_E_ratio={ratio_dn}, PC_ratio={ratio_pc}",
            required_default=False,
            required_strict=True,
            evidence=str(path_02_summary),
        )
        if ratio_dn is not None:
            add("scientific", "02 paper endpoint DN_E pathology ratio", ratio_dn >= DN_E_SCA_MIN_RATIO, f"ratio={ratio_dn:.3f}")
        if ratio_pc is not None:
            add("scientific", "02 paper endpoint PC pathology ratio", ratio_pc <= PC_SCA_MAX_RATIO, f"ratio={ratio_pc:.3f}")

    ok_04_recovery, msg_04_recovery = _check_04_recovery_summary(path_04_summary)
    add(
        "scientific",
        "04 paper endpoint run-level recovery metrics present",
        ok_04_recovery,
        msg_04_recovery,
        required_default=False,
        required_strict=True,
        evidence=str(path_04_summary),
    )
    if path_02_summary.exists() and path_04_summary.exists():
        ok_primary_axis, msg_primary_axis = _check_paper_endpoint_primary_recovery(path_02_summary, path_04_summary)
        add(
            "scientific",
            "paper endpoint primary PC/DN_E recovery toward Normal",
            ok_primary_axis,
            msg_primary_axis,
            required_default=False,
            required_strict=True,
            evidence=f"{path_02_summary}; {path_04_summary}",
        )
        ok_dn_i_guardrail, msg_dn_i_guardrail = _check_paper_endpoint_dn_i_guardrail(path_02_summary, path_04_summary)
        add(
            "scientific",
            "paper endpoint DN_I guardrail not pushed away from Normal",
            ok_dn_i_guardrail,
            msg_dn_i_guardrail,
            required_default=False,
            required_strict=True,
            evidence=f"{path_02_summary}; {path_04_summary}",
        )
        ok_dn_i_layered, msg_dn_i_layered = _check_dn_i_layered_gate(
            path_02_summary,
            path_04_summary,
            tus_sca_h5,
        )
        add(
            "scientific",
            "DN_I layered endpoint/population/active gate",
            ok_dn_i_layered,
            msg_dn_i_layered,
            required_default=False,
            required_strict=True,
            evidence=f"{path_02_summary}; {path_04_summary}; {tus_sca_h5}",
        )
        ok_legacy_axis, msg_legacy_axis = _check_paper_endpoint_legacy_complete_axis_recovery(path_02_summary, path_04_summary)
        add(
            "scientific",
            "legacy complete-axis recovery toward Normal",
            ok_legacy_axis,
            msg_legacy_axis,
            required_default=False,
            required_strict=False,
            evidence=f"{path_02_summary}; {path_04_summary}",
        )
        ok_support, msg_support = _check_paper_endpoint_supportive_recovery(path_02_summary, path_04_summary)
        add(
            "scientific",
            "paper endpoint supportive recovery metrics",
            ok_support,
            msg_support,
            required_default=False,
            required_strict=False,
            evidence=f"{path_02_summary}; {path_04_summary}",
        )
        ok_gap, msg_gap = _check_paper_endpoint_known_gap(path_02_summary, path_04_summary)
        add(
            "scientific",
            "paper endpoint DN_E cv2 recovery status",
            ok_gap,
            msg_gap,
            required_default=False,
            required_strict=False,
            evidence=f"{path_02_summary}; {path_04_summary}",
        )
        ok_strength, msg_strength = _check_paper_statistical_strength(path_02_summary, path_04_summary)
        add(
            "scientific",
            "paper endpoint statistical strength classification",
            ok_strength,
            msg_strength,
            required_default=False,
            required_strict=False,
            evidence=f"{path_02_summary}; {path_04_summary}",
        )

    if tus_healthy_h5.exists():
        baseline, stim = get_mfr_baseline_vs_stim(tus_healthy_h5)
        add(
            "scientific",
            "03 tus_healthy active-neuron QC baseline/stim metrics present",
            baseline is not None and stim is not None,
            f"baseline={baseline}, stim={stim}",
            required_default=False,
            required_strict=True,
            evidence=str(tus_healthy_h5),
        )
        if baseline is not None and stim is not None and baseline > 1e-9:
            rel_change = abs(stim - baseline) / baseline
            add(
                "scientific",
                "03 tus_healthy active-neuron QC has non-trivial modulation",
                rel_change >= 0.01,
                f"relative_change={rel_change:.4f}",
                required_default=False,
                required_strict=True,
            )

    if tus_sca_h5.exists():
        ok_meta, msg_meta = _check_canonical_tus_metadata(tus_sca_h5)
        add("scientific", "04 canonical tus metadata semantics", ok_meta, msg_meta, evidence=str(tus_sca_h5))

    ok_consistency, msg_consistency = _check_spikestats_consistency(PAPER_ROOT)
    add("scientific", "cross-module spikestats consistency", ok_consistency, msg_consistency)

    ok_phase, msg_phase = _check_phase_locking_frequency_consistency(PROJECT_ROOT, tus_sca_h5)
    add("scientific", "phase-locking frequency semantics", ok_phase, msg_phase)

    ok_adv, msg_adv = _check_advanced_semantics_non_tus(PAPER_ROOT)
    add("scientific", "advanced non-TUS semantics", ok_adv, msg_adv)

    if strict:
        overall = all(chk.ok or not chk.required_strict for chk in checks)
    else:
        overall = all(chk.ok or not chk.required_default for chk in checks)
    return checks, overall


def write_reports(checks: list[CheckResult], strict: bool, overall: bool) -> None:
    failed_default = [c for c in checks if (not c.ok) and c.required_default]
    failed_strict = [c for c in checks if (not c.ok) and c.required_strict]
    payload = {
        "generated_at_utc": _utc_now_iso(),
        "strict_mode": strict,
        "overall_pass": overall,
        "summary": {
            "total_checks": len(checks),
            "failed_default": len(failed_default),
            "failed_strict": len(failed_strict),
            "integrity_checks": len([c for c in checks if c.layer == "integrity"]),
            "scientific_checks": len([c for c in checks if c.layer == "scientific"]),
        },
        "checks": [_to_json_safe(asdict(c)) for c in checks],
    }
    REPORT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = []
    lines.append("# Validation Report")
    lines.append("")
    lines.append(f"- Generated (UTC): `{payload['generated_at_utc']}`")
    lines.append(f"- Mode: `{'strict' if strict else 'default'}`")
    lines.append(f"- Overall: `{'PASS' if overall else 'FAIL'}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Total checks: `{payload['summary']['total_checks']}`")
    lines.append(f"- Failed (default-blocking): `{payload['summary']['failed_default']}`")
    lines.append(f"- Failed (strict-blocking): `{payload['summary']['failed_strict']}`")
    lines.append("")
    lines.append("## Checks")
    lines.append("")
    lines.append("| Layer | Name | Status | Default Blocking | Strict Blocking | Message |")
    lines.append("|---|---|---|---|---|---|")
    for chk in checks:
        status = "PASS" if chk.ok else "FAIL"
        lines.append(
            f"| {chk.layer} | {chk.name} | {status} | "
            f"{'yes' if chk.required_default else 'no'} | {'yes' if chk.required_strict else 'no'} | "
            f"{chk.message} |"
        )
    lines.append("")
    REPORT_MD.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate paper_results outputs")
    parser.add_argument("--strict", action="store_true", help="Enable strict scientific validation gates")
    args = parser.parse_args()

    print("=" * 60)
    print("  Paper Results Validation")
    print("=" * 60)
    checks, overall = run_validation(strict=bool(args.strict))
    write_reports(checks, strict=bool(args.strict), overall=overall)

    for chk in checks:
        status = "PASS" if chk.ok else "FAIL"
        print(f"  [{chk.layer}] {chk.name}: {status}  ({chk.message})")
    print("=" * 60)
    print("  Overall:", "PASS" if overall else "FAIL")
    print(f"  Report JSON: {REPORT_JSON}")
    print(f"  Report MD  : {REPORT_MD}")
    return 0 if overall else 1


if __name__ == "__main__":
    raise SystemExit(run_in_paper_results_context("validate_results", main))
