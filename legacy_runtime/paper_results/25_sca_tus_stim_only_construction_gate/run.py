#!/usr/bin/env python3
"""Stage-gated SCA+TUS stim-only construction assay.

This module is intentionally non-canonical. It reruns SCA scaffold + PC-targeted
TUS without explicit PC-DN/DN_I calibration overrides, then gates construction
metadata and endpoint direction before any n=10 candidate replacement is allowed.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

os.environ.setdefault("HDF5_USE_FILE_LOCKING", "FALSE")

MODULE_DIR = Path(__file__).resolve().parent
PAPER_ROOT = MODULE_DIR.parent
PROJECT_ROOT = PAPER_ROOT.parent
DATA_ROOT = PAPER_ROOT / "data" / "sca_tus_stim_only_construction_gate"
FIGURES_DIR = MODULE_DIR / "figures"

os.chdir(PROJECT_ROOT)
for path in (PROJECT_ROOT, PAPER_ROOT):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

from paper_results._manifest import append_manifest_entry, list_files_recursive  # noqa: E402
from paper_results._settings import (  # noqa: E402
    ACTIVE_WINDOW_RATE_POLICY,
    CANONICAL_ANALYSIS_END_MS,
    CANONICAL_ANALYSIS_START_MS,
    CANONICAL_PARAMS_SNAPSHOT_JSON,
    CANONICAL_PAPER_READBACK_TARGETS,
    CANONICAL_RATE_POLICY,
    CANONICAL_SCA_PATHOLOGY_SIM_PARAM_OVERRIDES,
    CANONICAL_TUS_RECOVERY_TUS_CONFIG,
    reset_output_dir,
)
from paper_results.validate_results import (  # noqa: E402
    _check_tus_construction_metadata,
    _check_tus_direct_drive_audit,
    load_h5_metadata_attrs,
)

MODULE_NAME = "25_sca_tus_stim_only_construction_gate"
STAGES: dict[str, dict[str, int | str]] = {
    "smoke": {"n_runs": 1, "seed_base": 26062500, "data_subdir": "smoke_n1"},
    "n6": {"n_runs": 6, "seed_base": 26062600, "data_subdir": "n6"},
    "n10_candidate": {"n_runs": 10, "seed_base": 26062700, "data_subdir": "n10_candidate"},
}
CELL_TYPES = ("Purkinje Cell", "DN Excitatory", "DN Inhibitory")
CELL_SHORT = {"Purkinje Cell": "pc", "DN Excitatory": "dn_e", "DN Inhibitory": "dn_i"}
SOURCE_SCAFFOLD = "dentate_nucleus_20260108SCA.hdf5"
NORMAL_SCAFFOLD = "dentate_nucleus_20260107.hdf5"
OUTPUT_H5_NAME = "sca_tus_stim_only.h5"
BASELINE_H5_NAME = "sca_paired_baseline.h5"
BASE_PATHOLOGY_LABEL = "sca_pc_tonic_plus_pc_dn_e_weight"
BASE_PATHOLOGY_OVERRIDES = dict(CANONICAL_SCA_PATHOLOGY_SIM_PARAM_OVERRIDES)
SCA_SCAFFOLD_POPULATION_SIZES = {
    "Purkinje Cell": 360,
    "DN Excitatory": 225,
    "DN Inhibitory": 144,
    "IO": 112,
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def is_true(value: Any) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes", "y", "pass"}


def safe_float(value: Any, default: float = math.nan) -> float:
    try:
        out = float(value)
    except Exception:
        return default
    return out if math.isfinite(out) else default


def safe_int(value: Any, default: int = 0) -> int:
    try:
        if value is None or str(value).strip() == "":
            return default
        return int(float(value))
    except Exception:
        return default


def json_safe(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(v) for v in value]
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return value


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return str(path)
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return str(path)


def write_json(path: Path, payload: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(json_safe(payload), ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return str(path)


def configure_spike_analysis(output_dir: Path):
    os.environ["DN_SCA_POPULATION_SIZES_JSON"] = json.dumps(SCA_SCAFFOLD_POPULATION_SIZES, sort_keys=True)
    analysis_dir = PROJECT_ROOT / "analysis"
    if str(analysis_dir) not in sys.path:
        sys.path.insert(0, str(analysis_dir))
    import paper_plot_spike as pps  # type: ignore

    pps.OUTPUT_DIR = str(output_dir)
    pps.ANALYSIS_START_MS = CANONICAL_ANALYSIS_START_MS
    pps.ANALYSIS_END_MS = CANONICAL_ANALYSIS_END_MS
    pps.SPIKE_STATS_ANALYSIS_START_MS = CANONICAL_ANALYSIS_START_MS
    pps.SPIKE_STATS_ANALYSIS_END_MS = CANONICAL_ANALYSIS_END_MS
    pps.ISI_ANALYSIS_START_MS = CANONICAL_ANALYSIS_START_MS
    pps.ISI_ANALYSIS_END_MS = CANONICAL_ANALYSIS_END_MS
    pps.INST_RATE_HIST_ANALYSIS_START_MS = CANONICAL_ANALYSIS_START_MS
    pps.INST_RATE_HIST_ANALYSIS_END_MS = CANONICAL_ANALYSIS_END_MS
    return pps


def analyze_h5_batch(h5_paths: list[str], output_dir: Path) -> dict[str, list[str]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    pps = configure_spike_analysis(output_dir)
    summary_csvs: list[str] = []
    per_neuron_csvs: list[str] = []
    for h5_path in h5_paths:
        pps.analyze_and_plot(h5_path)
        stem = Path(h5_path).stem
        summary = output_dir / f"SpikeStats_{stem}.csv"
        per_neuron = output_dir / f"SpikeStatsPerNeuron_{stem}.csv"
        if not summary.exists():
            raise FileNotFoundError(f"Missing SpikeStats CSV after analysis: {summary}")
        if not per_neuron.exists():
            raise FileNotFoundError(f"Missing SpikeStatsPerNeuron CSV after analysis: {per_neuron}")
        summary_csvs.append(str(summary))
        per_neuron_csvs.append(str(per_neuron))
    return {"summary_csvs": summary_csvs, "per_neuron_csvs": per_neuron_csvs}


def sca_reference_per_neuron_csvs(n_runs: int) -> list[str]:
    root = PAPER_ROOT / "02_sca_pathology" / "figures" / "run_level" / "sca"
    paths = [
        root / f"SpikeStatsPerNeuron_dentate_nucleus_20260108SCA__run{idx:03d}.csv"
        for idx in range(1, int(n_runs) + 1)
    ]
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing SCA reference per-neuron CSVs: {missing}")
    return [str(path) for path in paths]


def condition_per_neuron_csvs(h5_paths: list[str], output_dir: Path) -> dict[str, list[str]]:
    return analyze_h5_batch(h5_paths, output_dir)


def aggregate_run_level(
    sca_per_neuron_csvs: list[str],
    tus_per_neuron_csvs: list[str],
    out_csv: Path,
    rate_policy: str,
) -> str:
    env = dict(os.environ)
    env["DN_SCA_POPULATION_SIZES_JSON"] = json.dumps(SCA_SCAFFOLD_POPULATION_SIZES, sort_keys=True)
    subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "analysis" / "aggregate_run_level_stats.py"),
            "--condition",
            f"SCA={','.join(sca_per_neuron_csvs)}",
            "--condition",
            f"TUS={','.join(tus_per_neuron_csvs)}",
            "--out",
            str(out_csv),
            "--rate-policy",
            rate_policy,
        ],
        cwd=PROJECT_ROOT,
        env=env,
        check=True,
    )
    return str(out_csv)


def copy_sca_reference_summary_csvs(n_runs: int, output_dir: Path) -> list[str]:
    """Copy SCA per-run summary CSVs for descriptive endpoint tables."""
    src_root = PAPER_ROOT / "02_sca_pathology" / "figures" / "run_level" / "sca"
    dst = output_dir / "sca_reference"
    dst.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for idx in range(1, int(n_runs) + 1):
        src = src_root / f"SpikeStats_dentate_nucleus_20260108SCA__run{idx:03d}.csv"
        if not src.exists():
            raise FileNotFoundError(f"Missing SCA reference summary CSV: {src}")
        target = dst / src.name
        shutil.copy2(src, target)
        copied.append(str(target))
    return copied


def metric_from_summary_csv(path: Path, cell_type: str, column: str) -> float | None:
    for row in read_csv(path):
        if row.get("cell_type") == cell_type and row.get("policy") == "single_neuron_summary":
            value = safe_float(row.get(column))
            return value if math.isfinite(value) else None
    return None


def run_level_metric(path: Path, cell_type: str, metric: str, condition: str, statistic: str) -> float | None:
    col = f"{condition.lower()}_{statistic}"
    for row in read_csv(path):
        if row.get("cell_type") == cell_type and row.get("metric") == metric:
            value = safe_float(row.get(col))
            return value if math.isfinite(value) else None
    return None


def existing_normal_sca_endpoint(cell_type: str) -> tuple[float | None, float | None]:
    summary = PAPER_ROOT / "02_sca_pathology" / "figures" / "SummaryTable_SpikeStats.csv"
    normal = sca = None
    for row in read_csv(summary):
        if row.get("cell_type") == cell_type and row.get("metric") == "mfr_hz":
            normal = safe_float(row.get("normal_median"))
            sca = safe_float(row.get("sca_median"))
            break
    return (
        normal if isinstance(normal, (int, float)) and math.isfinite(normal) else None,
        sca if isinstance(sca, (int, float)) and math.isfinite(sca) else None,
    )


def closer_to_normal(normal: float | None, sca: float | None, tus: float | None) -> bool:
    if normal is None or sca is None or tus is None:
        return False
    return abs(tus - normal) <= abs(sca - normal)


def condition_specific_scope_row() -> dict[str, Any]:
    return {
        "gate": "matched_or_condition_specific_scaffold_scope",
        "pass": True,
        "message": (
            f"Paired SCA and SCA+TUS share matched source scaffold {SOURCE_SCAFFOLD}; "
            f"Normal reference uses condition-specific scaffold {NORMAL_SCAFFOLD}."
        ),
        "normal_scaffold": NORMAL_SCAFFOLD,
        "sca_scaffold": SOURCE_SCAFFOLD,
        "tus_scaffold": SOURCE_SCAFFOLD,
        "sca_vs_tus_scope": "matched_scaffold",
        "normal_vs_sca_scope": "condition_specific_scaffold_explicitly_marked",
    }


def metadata_gate_rows(h5_paths: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for h5_path in h5_paths:
        path = Path(h5_path)
        ok_construction, msg_construction = _check_tus_construction_metadata(path)
        ok_direct, msg_direct = _check_tus_direct_drive_audit(path)
        attrs = load_h5_metadata_attrs(path)
        rows.extend(
            [
                {
                    "gate": "construction_metadata",
                    "run_h5": str(path),
                    "pass": bool(ok_construction),
                    "message": msg_construction,
                    "tus_intervention_label": attrs.get("tus_intervention_label", ""),
                    "position_source": attrs.get("position_source", ""),
                    "source_scaffold": attrs.get("source_scaffold", ""),
                },
                {
                    "gate": "pc_dominant_direct_drive",
                    "run_h5": str(path),
                    "pass": bool(ok_direct),
                    "message": msg_direct,
                    "tus_intervention_label": attrs.get("tus_intervention_label", ""),
                    "position_source": attrs.get("position_source", ""),
                    "source_scaffold": attrs.get("source_scaffold", ""),
                },
            ]
        )
        sim_overrides = str(attrs.get("sim_param_overrides_json", "")).strip()
        label = str(attrs.get("tus_intervention_label", "")).strip()
        overlay = str(attrs.get("network_calibration_overlay_enabled", "")).strip().lower()
        source_scaffold = Path(str(attrs.get("source_scaffold", ""))).name
        rows.append(
            {
                "gate": "stim_only_label_and_override_scope",
                "run_h5": str(path),
                "pass": label == "sca_tus_stim_only"
                and sim_overrides == "{}"
                and overlay in {"false", "0"}
                and source_scaffold == SOURCE_SCAFFOLD,
                "message": (
                    f"label={label}, overrides={sim_overrides}, overlay={overlay}, "
                    f"source_scaffold={source_scaffold}"
                ),
                "tus_intervention_label": label,
                "position_source": attrs.get("position_source", ""),
                "source_scaffold": attrs.get("source_scaffold", ""),
            }
        )
    return rows


def metadata_json(attrs: dict[str, Any], key: str) -> Any:
    raw = attrs.get(key, "{}")
    try:
        return json.loads(str(raw))
    except Exception:
        return None


def project_path(path_text: str | Path) -> Path:
    path = Path(str(path_text))
    return path if path.is_absolute() else PROJECT_ROOT / path


def finite_values(values: list[Any]) -> list[float]:
    out: list[float] = []
    for value in values:
        parsed = safe_float(value)
        if math.isfinite(parsed):
            out.append(parsed)
    return out


def mean_value(values: list[float]) -> float:
    vals = finite_values(values)
    return sum(vals) / len(vals) if vals else math.nan


def percentile_value(values: list[float], q: float) -> float:
    vals = sorted(finite_values(values))
    if not vals:
        return math.nan
    if len(vals) == 1:
        return float(vals[0])
    pos = (len(vals) - 1) * float(q) / 100.0
    low = int(math.floor(pos))
    high = int(math.ceil(pos))
    if low == high:
        return float(vals[low])
    frac = pos - low
    return float(vals[low] * (1.0 - frac) + vals[high] * frac)


def median_value(values: list[float]) -> float:
    return percentile_value(values, 50.0)


def zero_filled_stats(active_values: list[float], n_total: int) -> dict[str, float]:
    vals = finite_values(active_values)
    n = max(int(n_total), len(vals), 0)
    padded = [0.0] * max(n - len(vals), 0) + vals[:n]
    return {
        "mean": mean_value(padded),
        "median": median_value(padded),
        "p25": percentile_value(padded, 25.0),
        "p75": percentile_value(padded, 75.0),
    }


def load_yaml_config(path: Path) -> dict[str, Any]:
    import yaml  # type: ignore

    with path.open("r", encoding="utf-8") as handle:
        payload = yaml.safe_load(handle)
    if not isinstance(payload, dict):
        raise TypeError(f"YAML config did not load as a mapping: {path}")
    return payload


def hdf5_placement_count(scaffold_path: str | Path, cell_type: str) -> int:
    import h5py  # type: ignore

    total = 0
    with h5py.File(project_path(scaffold_path), "r") as handle:
        root = handle.get(f"placement/{cell_type}")
        if root is None:
            return 0
        for chunk in root.values():
            if "position" in chunk:
                total += int(chunk["position"].shape[0])
    return int(total)


def hdf5_connectivity_summary(scaffold_path: str | Path, connection_name: str) -> dict[str, int]:
    import h5py  # type: ignore

    out = {
        "inc_chunks": 0,
        "inc_rows": 0,
        "out_chunks": 0,
        "out_rows": 0,
    }
    with h5py.File(project_path(scaffold_path), "r") as handle:
        root = handle.get(f"connectivity/{connection_name}")
        if root is None:
            return out
        for direction in ("inc", "out"):
            group = root.get(direction)
            if group is None:
                continue
            for chunk in group.values():
                if "global_locs" in chunk:
                    out[f"{direction}_chunks"] += 1
                    out[f"{direction}_rows"] += int(chunk["global_locs"].shape[0])
    return out


def yaml_connection_audit(connection_name: str) -> dict[str, Any]:
    config = load_yaml_config(PROJECT_ROOT / "dentate_nucleus_20260108SCA.yaml")
    connection = config["connectivity"][connection_name]
    synapse = config["simulations"]["nest_basal_activity"]["connection_models"][connection_name]["synapse"]
    presynaptic_type = str(connection["presynaptic"]["cell_types"][0])
    postsynaptic_type = str(connection["postsynaptic"]["cell_types"][0])
    receptor_id = safe_int(synapse.get("receptor_type"), default=-1)
    target_constants = (
        config["simulations"]["nest_basal_activity"]["cell_models"]
        .get(postsynaptic_type, {})
        .get("constants", {})
    )
    e_rev = safe_float(target_constants.get(f"E_rev{receptor_id}"))
    return {
        "connection_name": connection_name,
        "strategy": str(connection.get("strategy", "")),
        "indegree": safe_int(connection.get("indegree"), default=0),
        "presynaptic_type": presynaptic_type,
        "postsynaptic_type": postsynaptic_type,
        "presynaptic_labels": ";".join(connection.get("presynaptic", {}).get("morphology_labels", [])),
        "postsynaptic_labels": ";".join(connection.get("postsynaptic", {}).get("morphology_labels", [])),
        "synapse_model": str(synapse.get("model", "")),
        "receptor_type": receptor_id,
        "target_receptor_e_rev_mv": e_rev,
        "target_receptor_semantics": "inhibitory" if math.isfinite(e_rev) and e_rev < 0.0 else "not_inhibitory",
        "yaml_weight": safe_float(synapse.get("weight")),
        "yaml_delay_ms": safe_float(synapse.get("delay")),
    }


def readback_item(attrs: dict[str, Any], key: str) -> dict[str, Any]:
    items = metadata_json(attrs, "param_override_readback_items_json")
    if isinstance(items, dict) and isinstance(items.get(key), dict):
        return dict(items[key])
    return {}


def runtime_weight_readback(attrs: dict[str, Any], key: str) -> dict[str, Any]:
    item = readback_item(attrs, key)
    return {
        "expected": safe_float(item.get("expected")),
        "actual_mean": safe_float(item.get("actual_mean")),
        "n_connections_or_nodes": safe_int(item.get("n_connections_or_nodes"), default=0),
        "status": str(item.get("status", "")),
    }


def paired_baseline_gate_rows(baseline_h5s: list[str], tus_h5s: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if len(baseline_h5s) != len(tus_h5s):
        return [
            {
                "gate": "paired_baseline_cardinality",
                "pass": False,
                "message": f"baseline_n={len(baseline_h5s)}, tus_n={len(tus_h5s)}",
            }
        ]
    expected_base = dict(BASE_PATHOLOGY_OVERRIDES)
    for baseline_path, tus_path in zip(baseline_h5s, tus_h5s):
        base_attrs = load_h5_metadata_attrs(Path(baseline_path))
        tus_attrs = load_h5_metadata_attrs(Path(tus_path))
        base_pathology_baseline = metadata_json(base_attrs, "base_pathology_overrides_json")
        base_pathology_tus = metadata_json(tus_attrs, "base_pathology_overrides_json")
        tus_overlay = metadata_json(tus_attrs, "sim_param_overrides_json")
        baseline_overlay = metadata_json(base_attrs, "sim_param_overrides_json")
        checks = {
            "same_source_scaffold": Path(str(base_attrs.get("source_scaffold", ""))).name
            == Path(str(tus_attrs.get("source_scaffold", ""))).name
            == SOURCE_SCAFFOLD,
            "same_seed_python": int(base_attrs.get("seed_python", -1)) == int(tus_attrs.get("seed_python", -2)),
            "same_seed_nest": int(base_attrs.get("seed_nest", -1)) == int(tus_attrs.get("seed_nest", -2)),
            "same_run_index": int(base_attrs.get("run_index", -1)) == int(tus_attrs.get("run_index", -2)),
            "baseline_no_tus": not is_true(base_attrs.get("tus_enabled")),
            "tus_enabled": is_true(tus_attrs.get("tus_enabled")),
            "baseline_base_pathology": base_pathology_baseline == expected_base,
            "tus_base_pathology": base_pathology_tus == expected_base,
            "baseline_overlay_empty": baseline_overlay == {},
            "tus_overlay_empty": tus_overlay == {},
        }
        rows.append(
            {
                "gate": "paired_sca_baseline_same_base_state",
                "baseline_h5": str(baseline_path),
                "run_h5": str(tus_path),
                "pass": all(checks.values()),
                "message": (
                    f"checks={checks}; base_pathology={expected_base}; "
                    f"baseline_overlay={baseline_overlay}; tus_overlay={tus_overlay}"
                ),
                "base_pathology_label": BASE_PATHOLOGY_LABEL,
                "base_pathology_overrides_json": json.dumps(expected_base, ensure_ascii=False, sort_keys=True),
            }
        )
    return rows


def pc_dn_i_connection_audit_rows(baseline_h5s: list[str], tus_h5s: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    conn_name = "purkinje_to_dn_inhibitory_gabaergic"
    ref_conn_name = "purkinje_to_dn_excitatory_glutamatergic"
    weight_key = f"w__{conn_name}"
    ref_weight_key = f"w__{ref_conn_name}"
    yaml_audit = yaml_connection_audit(conn_name)
    for baseline_h5, tus_h5 in zip(baseline_h5s, tus_h5s):
        base_attrs = load_h5_metadata_attrs(Path(baseline_h5))
        tus_attrs = load_h5_metadata_attrs(Path(tus_h5))
        scaffold_name = Path(str(base_attrs.get("source_scaffold") or SOURCE_SCAFFOLD)).name
        post_count = hdf5_placement_count(scaffold_name, "dn_inhibitory_gabaergic")
        source_count = hdf5_placement_count(scaffold_name, "purkinje_cell")
        conn_summary = hdf5_connectivity_summary(scaffold_name, conn_name)
        expected_rows = int(yaml_audit["indegree"]) * int(post_count)
        baseline_readback = runtime_weight_readback(base_attrs, weight_key)
        tus_readback = runtime_weight_readback(tus_attrs, weight_key)
        baseline_ref = runtime_weight_readback(base_attrs, ref_weight_key)
        tus_ref = runtime_weight_readback(tus_attrs, ref_weight_key)
        runtime_weight = safe_float(tus_readback.get("actual_mean"))
        runtime_ref_weight = safe_float(tus_ref.get("actual_mean"))
        abs_weight_ratio = (
            abs(runtime_weight) / abs(runtime_ref_weight)
            if math.isfinite(runtime_weight) and math.isfinite(runtime_ref_weight) and runtime_ref_weight != 0.0
            else math.nan
        )
        checks = {
            "yaml_source_pc": yaml_audit["presynaptic_type"] == "purkinje_cell",
            "yaml_target_dn_i": yaml_audit["postsynaptic_type"] == "dn_inhibitory_gabaergic",
            "yaml_receptor_inhibitory": yaml_audit["receptor_type"] == 2
            and yaml_audit["target_receptor_semantics"] == "inhibitory",
            "yaml_weight_negative": safe_float(yaml_audit["yaml_weight"]) < 0.0,
            "hdf5_rows_match_fixed_indegree": conn_summary["inc_rows"] == expected_rows
            and conn_summary["out_rows"] == expected_rows
            and expected_rows > 0,
            "baseline_runtime_readback_pass": baseline_readback["status"] == "pass"
            and safe_float(baseline_readback["actual_mean"]) < 0.0
            and safe_int(baseline_readback["n_connections_or_nodes"]) == expected_rows,
            "tus_runtime_readback_pass": tus_readback["status"] == "pass"
            and safe_float(tus_readback["actual_mean"]) < 0.0
            and safe_int(tus_readback["n_connections_or_nodes"]) == expected_rows,
            "stim_only_same_pc_dn_i_weight": math.isfinite(safe_float(baseline_readback["actual_mean"]))
            and math.isfinite(safe_float(tus_readback["actual_mean"]))
            and abs(safe_float(baseline_readback["actual_mean"]) - safe_float(tus_readback["actual_mean"])) < 1e-9,
        }
        rows.append(
            {
                "gate": "construction_pc_to_dn_i_connection_receptor_audit",
                "pass": all(checks.values()),
                "message": (
                    f"PC->DN_I source={yaml_audit['presynaptic_type']}, target={yaml_audit['postsynaptic_type']}, "
                    f"receptor={yaml_audit['receptor_type']}({yaml_audit['target_receptor_semantics']}), "
                    f"yaml_weight={yaml_audit['yaml_weight']}, runtime_weight={runtime_weight}, "
                    f"hdf5_rows={conn_summary['inc_rows']}, expected={expected_rows}, "
                    f"abs_weight_ratio_vs_PC_DN_E={abs_weight_ratio}"
                ),
                "baseline_h5": str(baseline_h5),
                "run_h5": str(tus_h5),
                "source_scaffold": scaffold_name,
                "run_index": safe_int(tus_attrs.get("run_index"), default=0),
                "source_pc_count": source_count,
                "target_dn_i_count": post_count,
                "expected_fixed_indegree_rows": expected_rows,
                "hdf5_inc_rows": conn_summary["inc_rows"],
                "hdf5_out_rows": conn_summary["out_rows"],
                "synapse_model": yaml_audit["synapse_model"],
                "receptor_type": yaml_audit["receptor_type"],
                "target_receptor_e_rev_mv": yaml_audit["target_receptor_e_rev_mv"],
                "yaml_weight": yaml_audit["yaml_weight"],
                "baseline_runtime_weight": baseline_readback["actual_mean"],
                "tus_runtime_weight": tus_readback["actual_mean"],
                "baseline_runtime_status": baseline_readback["status"],
                "tus_runtime_status": tus_readback["status"],
                "pc_to_dn_e_runtime_weight_reference": runtime_ref_weight,
                "pc_to_dn_i_abs_weight_ratio_vs_pc_to_dn_e": abs_weight_ratio,
                "checks_json": json.dumps(checks, ensure_ascii=False, sort_keys=True),
                "interpretation": (
                    "PC->DN_I is present, inhibitory by receptor and sign, and unchanged between paired baseline and "
                    "stim-only TUS; DN_I endpoint failure is not caused by a missing or sign-flipped PC->DN_I edge."
                ),
            }
        )
    return rows


def endpoint_rows(stage: str, n_runs: int, summary_csv: Path, active_summary_csv: Path, tus_summary_csvs: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    first_tus_summary = Path(tus_summary_csvs[0])
    for cell_type in CELL_TYPES:
        normal_median, sca_median_existing = existing_normal_sca_endpoint(cell_type)
        sca_median = run_level_metric(summary_csv, cell_type, "mfr_hz", "sca", "median")
        tus_median = run_level_metric(summary_csv, cell_type, "mfr_hz", "tus", "median")
        active_sca_median = run_level_metric(active_summary_csv, cell_type, "mfr_hz", "sca", "median")
        active_tus_median = run_level_metric(active_summary_csv, cell_type, "mfr_hz", "tus", "median")
        tus_population_mean = metric_from_summary_csv(first_tus_summary, cell_type, "mfr_hz_mean")
        tus_active_median = metric_from_summary_csv(first_tus_summary, cell_type, "mfr_hz_median")
        rows.append(
            {
                "stage": stage,
                "n_runs": int(n_runs),
                "cell_type": cell_type,
                "metric": "mfr_hz",
                "normal_endpoint_median_hz": normal_median,
                "sca_endpoint_median_hz": sca_median,
                "sca_endpoint_median_from_02_hz": sca_median_existing,
                "tus_endpoint_median_hz": tus_median,
                "endpoint_closer_to_normal": closer_to_normal(normal_median, sca_median, tus_median),
                "active_window_sca_median_hz": active_sca_median,
                "active_window_tus_median_hz": active_tus_median,
                "first_tus_population_mean_hz": tus_population_mean,
                "first_tus_active_neuron_median_hz": tus_active_median,
                "endpoint_policy": CANONICAL_RATE_POLICY,
                "active_policy": ACTIVE_WINDOW_RATE_POLICY,
            }
        )
    return rows


def csv_row_for_cell(path: Path, cell_type: str) -> dict[str, str] | None:
    for row in read_csv(path):
        if row.get("cell_type") == cell_type:
            return row
    return None


def per_neuron_values(path: Path, cell_type: str, metric: str) -> list[float]:
    vals: list[float] = []
    for row in read_csv(path):
        if row.get("cell_type") != cell_type:
            continue
        value = safe_float(row.get(metric))
        if math.isfinite(value):
            vals.append(value)
    return vals


def dn_i_metric_separation_rows(
    stage: str,
    *,
    baseline_h5s: list[str],
    tus_h5s: list[str],
    baseline_summary_csvs: list[str],
    tus_summary_csvs: list[str],
    baseline_per_neuron_csvs: list[str],
    tus_per_neuron_csvs: list[str],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    condition_specs = (
        ("sca_paired_baseline", baseline_h5s, baseline_summary_csvs, baseline_per_neuron_csvs),
        ("sca_tus_stim_only", tus_h5s, tus_summary_csvs, tus_per_neuron_csvs),
    )
    for condition, h5s, summary_csvs, per_neuron_csvs in condition_specs:
        for h5_path, summary_path, per_neuron_path in zip(h5s, summary_csvs, per_neuron_csvs):
            attrs = load_h5_metadata_attrs(Path(h5_path))
            scaffold_name = Path(str(attrs.get("source_scaffold") or SOURCE_SCAFFOLD)).name
            scaffold_n = hdf5_placement_count(scaffold_name, "dn_inhibitory_gabaergic")
            summary_row = csv_row_for_cell(Path(summary_path), "DN Inhibitory") or {}
            active_values = per_neuron_values(Path(per_neuron_path), "DN Inhibitory", "mfr_hz")
            scaffold_stats = zero_filled_stats(active_values, scaffold_n)
            summary_denominator = safe_int(summary_row.get("n_neurons_total"), default=0)
            active_n = safe_int(summary_row.get("n_neurons_active"), default=len(active_values))
            known_stats = {
                "mean": safe_float(summary_row.get("mfr_hz_mean")),
                "median": safe_float(summary_row.get("mfr_hz_median")),
                "p25": safe_float(summary_row.get("mfr_hz_p25")),
                "p75": safe_float(summary_row.get("mfr_hz_p75")),
            }
            rows.append(
                {
                    "stage": stage,
                    "condition": condition,
                    "run_index": safe_int(attrs.get("run_index"), default=0),
                    "source_h5": str(h5_path),
                    "source_scaffold": scaffold_name,
                    "scaffold_dn_i_count": scaffold_n,
                    "summary_zero_fill_denominator": summary_denominator,
                    "denominator_matches_scaffold": summary_denominator == scaffold_n,
                    "n_active": active_n,
                    "active_fraction_scaffold": active_n / scaffold_n if scaffold_n else math.nan,
                    "active_fraction_summary_denominator": active_n / summary_denominator if summary_denominator else math.nan,
                    "zero_fill_endpoint_median_known_denominator_hz": known_stats["median"],
                    "zero_fill_endpoint_median_scaffold_denominator_hz": scaffold_stats["median"],
                    "population_mean_known_denominator_hz": known_stats["mean"],
                    "population_mean_scaffold_denominator_hz": scaffold_stats["mean"],
                    "active_neuron_median_hz": median_value(active_values),
                    "active_neuron_mean_hz": mean_value(active_values),
                    "active_neuron_count_from_per_neuron_csv": len(active_values),
                    "metric_policy_note": (
                        "known-denominator fields reproduce existing SpikeStats; scaffold-denominator fields "
                        "recompute DN_I using the paired SCA HDF5 placement count."
                    ),
                }
            )
    return rows


def dn_i_metric_gate_rows(stage: str, n_runs: int, metric_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    required = (
        "zero_fill_endpoint_median_known_denominator_hz",
        "zero_fill_endpoint_median_scaffold_denominator_hz",
        "population_mean_scaffold_denominator_hz",
        "active_neuron_median_hz",
    )
    has_all = bool(metric_rows) and all(
        all(math.isfinite(safe_float(row.get(key))) for key in required)
        for row in metric_rows
    )
    mismatches = [
        row for row in metric_rows
        if not bool(row.get("denominator_matches_scaffold"))
    ]
    mismatch_msg = "; ".join(
        f"{row.get('condition')} run{row.get('run_index')}: "
        f"summary_n={row.get('summary_zero_fill_denominator')} vs scaffold_n={row.get('scaffold_dn_i_count')}"
        for row in mismatches[:4]
    )
    return [
        {
            "gate": "construction_dn_i_metric_separation_audit",
            "pass": has_all,
            "message": (
                "DN_I zero-fill endpoint, population mean, and active-neuron median are reported separately; "
                f"rows={len(metric_rows)}"
            ),
            "stage": stage,
            "n_runs": int(n_runs),
        },
        {
            "gate": "construction_dn_i_population_denominator_matches_scaffold",
            "pass": len(mismatches) == 0,
            "message": (
                "DN_I SpikeStats denominator matches paired scaffold placement count."
                if not mismatches else
                f"DN_I denominator mismatch detected: {mismatch_msg}"
            ),
            "stage": stage,
            "n_runs": int(n_runs),
        },
    ]


def endpoint_gate_rows(stage: str, n_runs: int, endpoints: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_type = {row["cell_type"]: row for row in endpoints}
    rows: list[dict[str, Any]] = []
    for cell_type in ("Purkinje Cell", "DN Excitatory"):
        row = by_type[cell_type]
        rows.append(
            {
                "gate": f"endpoint_primary_{CELL_SHORT[cell_type]}_closer_to_normal",
                "pass": bool(row["endpoint_closer_to_normal"]),
                "message": (
                    f"{cell_type}: N={row['normal_endpoint_median_hz']}, "
                    f"SCA={row['sca_endpoint_median_hz']}, TUS={row['tus_endpoint_median_hz']}"
                ),
                "stage": stage,
                "n_runs": int(n_runs),
            }
        )
    dni = by_type["DN Inhibitory"]
    rows.append(
        {
            "gate": "endpoint_dn_i_layered_guardrail",
            "pass": bool(dni["endpoint_closer_to_normal"]),
            "message": (
                "DN_I layered: "
                f"endpoint_zero_fill N/SCA/TUS={dni['normal_endpoint_median_hz']}/"
                f"{dni['sca_endpoint_median_hz']}/{dni['tus_endpoint_median_hz']} Hz; "
                f"first_tus_population_mean={dni['first_tus_population_mean_hz']} Hz; "
                f"first_tus_active_neuron_median={dni['first_tus_active_neuron_median_hz']} Hz"
            ),
            "stage": stage,
            "n_runs": int(n_runs),
        }
    )
    if int(n_runs) >= 6:
        for summary_path, label in (
            (MODULE_DIR / "figures" / str(stage) / "TUS_STIM_ONLY_SummaryTable_SpikeStats_vs_SCA.csv", "population"),
            (MODULE_DIR / "figures" / str(stage) / "TUS_STIM_ONLY_SummaryTable_SpikeStats_vs_SCA_active_window.csv", "active"),
        ):
            rows.append(
                {
                    "gate": f"run_level_summary_n_ge_6_{label}",
                    "pass": summary_path.exists(),
                    "message": f"run-level summary present: {summary_path}",
                    "stage": stage,
                    "n_runs": int(n_runs),
                }
            )
    return rows


def transfer_audit_rows(
    stage: str,
    n_runs: int,
    endpoints: list[dict[str, Any]],
    dn_i_metric_rows_in: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    by_type = {row["cell_type"]: row for row in endpoints}
    pc = by_type["Purkinje Cell"]
    dne = by_type["DN Excitatory"]
    pc_delta = safe_float(pc["tus_endpoint_median_hz"]) - safe_float(pc["sca_endpoint_median_hz"])
    dne_delta = safe_float(dne["tus_endpoint_median_hz"]) - safe_float(dne["sca_endpoint_median_hz"])
    pass_transfer = math.isfinite(pc_delta) and math.isfinite(dne_delta) and pc_delta > 0.0 and dne_delta < 0.0
    rows = [
        {
            "gate": "pc_to_dn_e_transfer_audit",
            "pass": pass_transfer,
            "message": (
                "Expected inhibitory transfer: PC_TUS-PC_SCA > 0 and DN_E_TUS-DN_E_SCA < 0; "
                f"observed pc_delta={pc_delta}, dn_e_delta={dne_delta}"
            ),
            "stage": stage,
            "n_runs": int(n_runs),
            "pc_delta_tus_minus_sca_hz": pc_delta,
            "dn_e_delta_tus_minus_sca_hz": dne_delta,
        }
    ]
    if dn_i_metric_rows_in:
        by_run: dict[int, dict[str, dict[str, Any]]] = {}
        for row in dn_i_metric_rows_in:
            by_run.setdefault(safe_int(row.get("run_index"), default=0), {})[str(row.get("condition"))] = row
        population_deltas: list[float] = []
        active_median_deltas: list[float] = []
        endpoint_deltas: list[float] = []
        active_fraction_deltas: list[float] = []
        for pair in by_run.values():
            base = pair.get("sca_paired_baseline")
            tus = pair.get("sca_tus_stim_only")
            if not base or not tus:
                continue
            population_deltas.append(
                safe_float(tus.get("population_mean_scaffold_denominator_hz"))
                - safe_float(base.get("population_mean_scaffold_denominator_hz"))
            )
            active_median_deltas.append(
                safe_float(tus.get("active_neuron_median_hz"))
                - safe_float(base.get("active_neuron_median_hz"))
            )
            endpoint_deltas.append(
                safe_float(tus.get("zero_fill_endpoint_median_scaffold_denominator_hz"))
                - safe_float(base.get("zero_fill_endpoint_median_scaffold_denominator_hz"))
            )
            active_fraction_deltas.append(
                safe_float(tus.get("active_fraction_scaffold"))
                - safe_float(base.get("active_fraction_scaffold"))
            )
        pop_delta = median_value(population_deltas)
        active_delta = median_value(active_median_deltas)
        endpoint_delta = median_value(endpoint_deltas)
        active_fraction_delta = median_value(active_fraction_deltas)
        network_suppression_detected = (
            math.isfinite(pc_delta)
            and pc_delta > 0.0
            and math.isfinite(pop_delta)
            and math.isfinite(active_delta)
            and pop_delta < 0.0
            and active_delta < 0.0
        )
        endpoint_policy_conflict = (
            math.isfinite(endpoint_delta)
            and math.isfinite(pop_delta)
            and math.isfinite(active_delta)
            and endpoint_delta > 0.0
            and pop_delta < 0.0
            and active_delta < 0.0
        )
        classification = (
            "mixed_endpoint_policy_conflict_with_network_suppression"
            if endpoint_policy_conflict else
            "network_suppression_detected"
            if network_suppression_detected else
            "dn_i_transfer_unclear_or_not_detected"
        )
        rows.append(
            {
                "gate": "dn_i_specific_transfer_audit",
                "pass": math.isfinite(pop_delta) and math.isfinite(active_delta) and math.isfinite(endpoint_delta),
                "message": (
                    f"classification={classification}; pc_delta={pc_delta}; "
                    f"DN_I population_mean_delta={pop_delta}; active_median_delta={active_delta}; "
                    f"zero_fill_endpoint_delta={endpoint_delta}; active_fraction_delta={active_fraction_delta}"
                ),
                "stage": stage,
                "n_runs": int(n_runs),
                "classification": classification,
                "pc_delta_tus_minus_sca_hz": pc_delta,
                "dn_i_population_mean_delta_tus_minus_sca_hz": pop_delta,
                "dn_i_active_median_delta_tus_minus_sca_hz": active_delta,
                "dn_i_zero_fill_endpoint_delta_tus_minus_sca_hz": endpoint_delta,
                "dn_i_active_fraction_delta_tus_minus_sca": active_fraction_delta,
                "guardrail_calibration_decision": (
                    "Do not escalate to n>=6. First fix/report scaffold-aware DN_I denominator; if endpoint "
                    "remains mandatory, evaluate a calibrated-overlay PC->DN_I guardrail candidate rather than "
                    "calling stim-only recovery."
                ),
            }
        )
    return rows


def stage_paths(stage: str) -> dict[str, Path]:
    subdir = str(STAGES[stage]["data_subdir"])
    data_dir = DATA_ROOT / subdir
    figures_dir = FIGURES_DIR / stage
    return {
        "data_dir": data_dir,
        "baseline_data_dir": data_dir / "sca_baseline",
        "tus_data_dir": data_dir / "sca_tus_stim_only",
        "figures_dir": figures_dir,
        "run_level_baseline_dir": figures_dir / "run_level" / "sca_baseline",
        "run_level_tus_dir": figures_dir / "run_level" / "tus",
        "run_level_ref_dir": figures_dir / "run_level" / "reference",
        "summary_csv": figures_dir / "TUS_STIM_ONLY_SummaryTable_SpikeStats_vs_SCA.csv",
        "active_summary_csv": figures_dir / "TUS_STIM_ONLY_SummaryTable_SpikeStats_vs_SCA_active_window.csv",
    }


def run_condition_simulation(
    stage: str,
    *,
    condition: str,
    tus_enabled: bool,
    n_runs: int,
    seed_base: int,
    data_dir: Path,
    output_name: str,
) -> list[str]:
    import run_batch_tus as _rbt  # noqa: WPS433

    reset_output_dir(str(data_dir))
    previous_config = dict(_rbt.TUS_CONFIG)
    previous_sca_mode = os.environ.get("DN_SCA_MODE")
    try:
        os.environ["DN_SCA_MODE"] = "tus" if tus_enabled else "sca"
        _rbt.TUS_CONFIG.update(
            {
                "yaml_config": "dentate_nucleus_20260108SCA.yaml",
                "search_pattern": SOURCE_SCAFFOLD,
                "selected_hdf5": SOURCE_SCAFFOLD,
                "tus_enabled": bool(tus_enabled),
                "params_json_path": CANONICAL_PARAMS_SNAPSHOT_JSON,
                "output_dir_tus": str(data_dir),
                "output_filename_tus": output_name,
                "output_dir_basal": str(data_dir),
                "output_filename_basal": output_name,
                "tus_model": CANONICAL_TUS_RECOVERY_TUS_CONFIG["tus_model"],
                "tus_surrogate_mode": CANONICAL_TUS_RECOVERY_TUS_CONFIG["tus_surrogate_mode"],
                "focus_target_types": None,
                "manual_focus_center": None,
                "base_pathology_label": BASE_PATHOLOGY_LABEL,
                "base_pathology_overrides": dict(BASE_PATHOLOGY_OVERRIDES),
                "sim_param_overrides": {},
                "weight_override": None,
                "readback_validation_targets": dict(CANONICAL_PAPER_READBACK_TARGETS),
                "readback_validate_overrides": True,
                "readback_validation_require_clean": True,
                "module_name": f"{MODULE_NAME}_{stage}_{condition}",
                "n_runs": int(n_runs),
                "seed_base": int(seed_base),
                "tus_max_pressure_kpa": float(CANONICAL_TUS_RECOVERY_TUS_CONFIG["tus_max_pressure_kpa"]),
                "prf_hz": float(CANONICAL_TUS_RECOVERY_TUS_CONFIG["prf_hz"]),
                "duty_cycle": float(CANONICAL_TUS_RECOVERY_TUS_CONFIG["duty_cycle"]),
                "tus_intervention_label": "sca_tus_stim_only" if tus_enabled else "",
            }
        )
        sim_results = _rbt.run_tus_simulation()
    finally:
        _rbt.TUS_CONFIG.clear()
        _rbt.TUS_CONFIG.update(previous_config)
        if previous_sca_mode is None:
            os.environ.pop("DN_SCA_MODE", None)
        else:
            os.environ["DN_SCA_MODE"] = previous_sca_mode
    if not sim_results:
        raise RuntimeError(f"{stage} {condition} produced no outputs")
    return [str(result["output_h5"]) for result in sim_results]


def run_stim_only_simulation(stage: str, n_runs: int, seed_base: int, data_dir: Path) -> list[str]:
    return run_condition_simulation(
        stage,
        condition="sca_tus_stim_only",
        tus_enabled=True,
        n_runs=n_runs,
        seed_base=seed_base,
        data_dir=data_dir,
        output_name=OUTPUT_H5_NAME,
    )


def write_report(
    stage: str,
    gate_rows: list[dict[str, Any]],
    endpoint_table: list[dict[str, Any]],
    stage_pass: bool,
    dn_i_metric_rows_in: list[dict[str, Any]] | None = None,
) -> str:
    failed = [row for row in gate_rows if not is_true(row.get("pass"))]
    endpoint_lines = [
        "| Cell type | Normal | SCA | TUS stim-only | Closer to Normal | DN_I population/active note |",
        "|---|---:|---:|---:|---|---|",
    ]
    for row in endpoint_table:
        note = ""
        if row["cell_type"] == "DN Inhibitory":
            note = (
                f"population mean={row['first_tus_population_mean_hz']}; "
                f"active median={row['first_tus_active_neuron_median_hz']}"
            )
        endpoint_lines.append(
            f"| {row['cell_type']} | {row['normal_endpoint_median_hz']} | "
            f"{row['sca_endpoint_median_hz']} | {row['tus_endpoint_median_hz']} | "
            f"`{row['endpoint_closer_to_normal']}` | {note} |"
        )
    gate_lines = [
        "| Gate | Status | Message |",
        "|---|---|---|",
    ]
    for row in gate_rows:
        gate_lines.append(
            f"| {row.get('gate')} | `{'PASS' if is_true(row.get('pass')) else 'FAIL'}` | {row.get('message', '')} |"
        )
    dn_i_lines = [
        "| Condition | Run | Scaffold n | Summary n | Zero-fill median | Scaffold-zero median | Population mean | Active median | Active fraction |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    if dn_i_metric_rows_in:
        for row in dn_i_metric_rows_in:
            dn_i_lines.append(
                f"| {row.get('condition')} | {row.get('run_index')} | {row.get('scaffold_dn_i_count')} | "
                f"{row.get('summary_zero_fill_denominator')} | "
                f"{row.get('zero_fill_endpoint_median_known_denominator_hz')} | "
                f"{row.get('zero_fill_endpoint_median_scaffold_denominator_hz')} | "
                f"{row.get('population_mean_scaffold_denominator_hz')} | "
                f"{row.get('active_neuron_median_hz')} | {row.get('active_fraction_scaffold')} |"
            )
    else:
        dn_i_lines.append("| NA |  |  |  |  |  |  |  |  |")
    if stage == "smoke":
        next_statement = "If PASS, n>=6 construction gate may run."
    elif stage == "n6":
        next_statement = "If PASS, n=10 candidate replacement gate may run."
    else:
        next_statement = "If PASS, candidate replacement can be discussed only after protected-mainline strict validation and report refresh."
    text = f"""# SCA+TUS stim-only construction gate: {stage}

Generated UTC: `{utc_now()}`

## Scope

This stage tests a paired contrast: `sca_paired_baseline` versus `sca_tus_stim_only`. Both conditions use the same SCA scaffold, seed schedule, and base pathology overrides `{BASE_PATHOLOGY_OVERRIDES}`. The TUS condition adds PC-dominant surrogate current with `sim_param_overrides={{}}`; it does not apply the historical PC-DN/DN_I calibrated overlay and does not overwrite the protected canonical TUS H5.

Scaffold scope is explicit: paired SCA versus SCA+TUS uses matched scaffold `{SOURCE_SCAFFOLD}`; Normal reference remains condition-specific because Normal uses `{NORMAL_SCAFFOLD}`.

## Overall Gate

- Stage pass: `{'PASS' if stage_pass else 'FAIL'}`
- Failed gates: `{len(failed)}`
- Next action: {next_statement if stage_pass else 'Stop; do not escalate to the next stage.'}

## Construction And Endpoint Gates

{chr(10).join(gate_lines)}

## Endpoint Summary

{chr(10).join(endpoint_lines)}

## DN_I Metric Separation

{chr(10).join(dn_i_lines)}

## Interpretation Boundary

- This is TUS surrogate-current evidence, not sonophore, cavitation, or mechanosensitive-channel evidence.
- PC->DN_E transfer is gated explicitly: a PC firing increase must be accompanied by a DN_E decrease for the inhibitory PC-DN_E mechanism to pass.
- DN_I is reported as a layered guardrail: endpoint zero-filled median, population mean, and active-neuron median are not interchangeable. The denominator must match the paired scaffold before DN_I smoke can pass.
- n=10 output, if reached, is a candidate replacement gate only; canonical replacement remains blocked until protected-mainline validation and report refresh pass.
"""
    path = MODULE_DIR / f"sca_tus_stim_only_{stage}_gate_report_zh.md"
    path.write_text(text, encoding="utf-8")
    return str(path)


def run_stage(stage: str, *, n_runs: int | None = None, seed_base: int | None = None, force: bool = False) -> dict[str, Any]:
    if stage not in STAGES:
        raise KeyError(f"Unknown stage {stage!r}; expected one of {sorted(STAGES)}")
    if stage == "n6" and not previous_stage_pass("smoke"):
        raise RuntimeError("DN_I smoke gate has not passed; n>=6 is blocked.")
    if stage == "n10_candidate":
        if not previous_stage_pass("smoke"):
            raise RuntimeError("DN_I smoke gate has not passed; n=10 candidate replacement is blocked.")
        if not previous_stage_pass("n6"):
            raise RuntimeError("n>=6 gate has not passed; n=10 candidate replacement is blocked.")
    n = int(n_runs if n_runs is not None else STAGES[stage]["n_runs"])
    seed = int(seed_base if seed_base is not None else STAGES[stage]["seed_base"])
    paths = stage_paths(stage)
    if force:
        reset_output_dir(str(paths["figures_dir"]))
    else:
        paths["figures_dir"].mkdir(parents=True, exist_ok=True)

    baseline_h5s = run_condition_simulation(
        stage,
        condition="sca_paired_baseline",
        tus_enabled=False,
        n_runs=n,
        seed_base=seed,
        data_dir=paths["baseline_data_dir"],
        output_name=BASELINE_H5_NAME,
    )
    tus_h5s = run_stim_only_simulation(stage, n, seed, paths["tus_data_dir"])
    baseline_analysis = analyze_h5_batch(baseline_h5s, paths["run_level_baseline_dir"])
    tus_analysis = analyze_h5_batch(tus_h5s, paths["run_level_tus_dir"])
    aggregate_run_level(
        baseline_analysis["per_neuron_csvs"],
        tus_analysis["per_neuron_csvs"],
        paths["summary_csv"],
        CANONICAL_RATE_POLICY,
    )
    aggregate_run_level(
        baseline_analysis["per_neuron_csvs"],
        tus_analysis["per_neuron_csvs"],
        paths["active_summary_csv"],
        ACTIVE_WINDOW_RATE_POLICY,
    )

    endpoint_table = endpoint_rows(
        stage,
        n,
        paths["summary_csv"],
        paths["active_summary_csv"],
        tus_analysis["summary_csvs"],
    )
    dn_i_metrics = dn_i_metric_separation_rows(
        stage,
        baseline_h5s=baseline_h5s,
        tus_h5s=tus_h5s,
        baseline_summary_csvs=baseline_analysis["summary_csvs"],
        tus_summary_csvs=tus_analysis["summary_csvs"],
        baseline_per_neuron_csvs=baseline_analysis["per_neuron_csvs"],
        tus_per_neuron_csvs=tus_analysis["per_neuron_csvs"],
    )
    gate_rows: list[dict[str, Any]] = []
    gate_rows.append(condition_specific_scope_row())
    gate_rows.extend(paired_baseline_gate_rows(baseline_h5s, tus_h5s))
    gate_rows.extend(metadata_gate_rows(tus_h5s))
    gate_rows.extend(pc_dn_i_connection_audit_rows(baseline_h5s, tus_h5s))
    gate_rows.extend(dn_i_metric_gate_rows(stage, n, dn_i_metrics))
    gate_rows.extend(endpoint_gate_rows(stage, n, endpoint_table))
    gate_rows.extend(transfer_audit_rows(stage, n, endpoint_table, dn_i_metrics))
    construction_pass = all(
        is_true(row.get("pass"))
        for row in gate_rows
        if str(row.get("gate", "")).startswith(("construction", "pc_dominant", "stim_only", "matched"))
        or row.get("gate") == "matched_or_condition_specific_scaffold_scope"
    )
    endpoint_pass = all(
        is_true(row.get("pass"))
        for row in gate_rows
        if str(row.get("gate", "")).startswith("endpoint_")
    )
    stage_pass = bool(construction_pass and endpoint_pass and all(is_true(row.get("pass")) for row in gate_rows))

    output_paths = [
        write_csv(MODULE_DIR / f"{stage}_gate_checks.csv", gate_rows),
        write_csv(MODULE_DIR / f"{stage}_endpoint_summary.csv", endpoint_table),
        write_csv(MODULE_DIR / f"{stage}_dn_i_metric_separation.csv", dn_i_metrics),
        write_json(
            MODULE_DIR / f"{stage}_gate_summary.json",
            {
                "generated_at_utc": utc_now(),
                "module": MODULE_NAME,
                "stage": stage,
                "n_runs": n,
                "seed_base": seed,
                "stage_pass": stage_pass,
                "construction_pass": construction_pass,
                "endpoint_pass": endpoint_pass,
                "canonical_overwrite": False,
                "tus_intervention_label": "sca_tus_stim_only",
                "sim_param_overrides": {},
                "scaffold_scope": condition_specific_scope_row(),
                "base_pathology_label": BASE_PATHOLOGY_LABEL,
                "base_pathology_overrides": dict(BASE_PATHOLOGY_OVERRIDES),
                "baseline_h5s": baseline_h5s,
                "tus_h5s": tus_h5s,
                "summary_csv": str(paths["summary_csv"]),
                "active_summary_csv": str(paths["active_summary_csv"]),
                "dn_i_metric_separation_csv": str(MODULE_DIR / f"{stage}_dn_i_metric_separation.csv"),
            },
        ),
        write_report(stage, gate_rows, endpoint_table, stage_pass, dn_i_metrics),
    ]
    output_paths.extend(tus_analysis["summary_csvs"])
    output_paths.extend(tus_analysis["per_neuron_csvs"])
    output_paths.extend(baseline_analysis["summary_csvs"])
    output_paths.extend(baseline_analysis["per_neuron_csvs"])
    output_paths.extend([str(paths["summary_csv"]), str(paths["active_summary_csv"])])
    output_paths.extend(baseline_h5s)
    output_paths.extend(tus_h5s)
    append_manifest_entry(
        module=MODULE_NAME,
        stage=f"{stage}_stim_only_gate",
        inputs=[
            SOURCE_SCAFFOLD,
            str(PAPER_ROOT / "02_sca_pathology" / "figures" / "SummaryTable_SpikeStats.csv"),
        ],
        outputs=sorted(set(output_paths + list_files_recursive(str(paths["figures_dir"])))),
        parameters={
            "stage": stage,
            "n_runs": n,
            "seed_base": seed,
            "tus_intervention_label": "sca_tus_stim_only",
            "sim_param_overrides": {},
            "base_pathology_label": BASE_PATHOLOGY_LABEL,
            "base_pathology_overrides": dict(BASE_PATHOLOGY_OVERRIDES),
            "canonical_overwrite": False,
            "pressure_kpa": float(CANONICAL_TUS_RECOVERY_TUS_CONFIG["tus_max_pressure_kpa"]),
            "prf_hz": float(CANONICAL_TUS_RECOVERY_TUS_CONFIG["prf_hz"]),
            "duty_cycle": float(CANONICAL_TUS_RECOVERY_TUS_CONFIG["duty_cycle"]),
        },
        notes={
            "stage_pass": stage_pass,
            "construction_pass": construction_pass,
            "endpoint_pass": endpoint_pass,
            "claim_boundary": "stim-only TUS surrogate-current gate; no calibrated overlay and no canonical overwrite",
            "paired_baseline": "SCA no-TUS baseline and SCA+TUS stim-only share scaffold, seed, and base pathology overrides",
        },
    )
    return {
        "stage": stage,
        "n_runs": n,
        "seed_base": seed,
        "stage_pass": stage_pass,
        "construction_pass": construction_pass,
        "endpoint_pass": endpoint_pass,
        "failed_gates": [row for row in gate_rows if not is_true(row.get("pass"))],
        "baseline_h5s": baseline_h5s,
        "tus_h5s": tus_h5s,
        "outputs": sorted(set(output_paths)),
    }


def previous_stage_pass(stage: str) -> bool:
    path = MODULE_DIR / f"{stage}_gate_summary.json"
    if not path.exists():
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return False
    return bool(payload.get("stage_pass"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stage",
        choices=("smoke", "n6", "n10_candidate", "all"),
        default="all",
        help="Stage to run. 'all' runs smoke -> n6 -> n10_candidate with stop rules.",
    )
    parser.add_argument("--n-runs", type=int, default=None, help="Override n_runs for a single explicit stage.")
    parser.add_argument("--seed-base", type=int, default=None, help="Override seed_base for a single explicit stage.")
    parser.add_argument("--force", action="store_true", help="Regenerate the selected stage output directories.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.stage != "all":
        result = run_stage(args.stage, n_runs=args.n_runs, seed_base=args.seed_base, force=args.force)
        print(json.dumps({k: v for k, v in result.items() if k != "outputs"}, ensure_ascii=False, indent=2))
        return 0 if result["stage_pass"] else 2
    if args.n_runs is not None or args.seed_base is not None:
        raise ValueError("--n-runs/--seed-base overrides are only valid with an explicit single stage")

    results: list[dict[str, Any]] = []
    for stage in ("smoke", "n6", "n10_candidate"):
        if stage == "n6" and not results[-1]["stage_pass"]:
            print("[25] smoke failed; n>=6 is blocked.", flush=True)
            break
        if stage == "n10_candidate" and not results[-1]["stage_pass"]:
            print("[25] n>=6 failed; n=10 candidate replacement is blocked.", flush=True)
            break
        result = run_stage(stage, force=args.force)
        results.append(result)
        if not result["stage_pass"]:
            break

    final = {
        "module": MODULE_NAME,
        "completed_stages": [row["stage"] for row in results],
        "stage_pass": {row["stage"]: row["stage_pass"] for row in results},
        "canonical_overwrite": False,
        "n10_candidate_entered": any(row["stage"] == "n10_candidate" for row in results),
        "n10_candidate_pass": next((row["stage_pass"] for row in results if row["stage"] == "n10_candidate"), False),
    }
    write_json(MODULE_DIR / "overall_gate_summary.json", final)
    print(json.dumps(final, ensure_ascii=False, indent=2))
    return 0 if results and results[-1]["stage_pass"] else 2


if __name__ == "__main__":
    code = main()
    if os.environ.get("DN_SCA_FAST_EXIT_AFTER_NEST", "1") != "0":
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        finally:
            os._exit(code)
    raise SystemExit(code)
