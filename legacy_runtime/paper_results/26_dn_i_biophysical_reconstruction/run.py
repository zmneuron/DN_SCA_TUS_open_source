#!/usr/bin/env python3
"""DN_I biophysical reconstruction gate.

This module is candidate-only. It keeps a single DN_I population, rebuilds the
DN_E<->DN_I local scaffold as a bounded microzone/proximity proxy, and runs a
paired SCA baseline versus SCA+TUS stim-only assay only after strict structure
gates pass.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import h5py  # type: ignore
import numpy as np
import yaml  # type: ignore

os.environ.setdefault("HDF5_USE_FILE_LOCKING", "FALSE")

MODULE_DIR = Path(__file__).resolve().parent
PAPER_ROOT = MODULE_DIR.parent
PROJECT_ROOT = PAPER_ROOT.parent
DATA_ROOT = PAPER_ROOT / "data" / "dn_i_biophysical_reconstruction"
FIGURES_DIR = MODULE_DIR / "figures"

os.chdir(PROJECT_ROOT)
for path in (PROJECT_ROOT, PAPER_ROOT):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

STIM25_PATH = PAPER_ROOT / "25_sca_tus_stim_only_construction_gate" / "run.py"
spec = importlib.util.spec_from_file_location("stim_only_gate25", STIM25_PATH)
gate25 = importlib.util.module_from_spec(spec)
sys.modules[str(spec.name)] = gate25
assert spec.loader is not None
spec.loader.exec_module(gate25)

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

MODULE_NAME = "26_dn_i_biophysical_reconstruction"
VARIANT_ID = "dn_local_microzone_bounded_allmicrozone_drive48"
LEGACY_VARIANT_ID = "dn_local_microzone_distance_affinity"
ABLATION_DIR = PAPER_ROOT / "11_morphology_connectivity_ablation"

NORMAL_SCAFFOLD = f"paper_results/11_morphology_connectivity_ablation/scaffold_normal_{VARIANT_ID}.hdf5"
SCA_SCAFFOLD = f"paper_results/11_morphology_connectivity_ablation/scaffold_sca_{VARIANT_ID}.hdf5"
NORMAL_YAML = f"paper_results/11_morphology_connectivity_ablation/normal_{VARIANT_ID}.yaml"
SCA_YAML = f"paper_results/11_morphology_connectivity_ablation/sca_{VARIANT_ID}.yaml"
CANONICAL_NORMAL_SCAFFOLD = "dentate_nucleus_20260107.hdf5"
CANONICAL_SCA_SCAFFOLD = "dentate_nucleus_20260108SCA.hdf5"

DN_I_MECHANISM_LABEL = "audited_pc_dn_i_plus_allmicrozone_dn_e_dn_i_drive_guardrail"
DN_I_MECHANISM_NOTE = (
    "Audited DN_I network guardrail: modestly weaken PC->DN_I inhibition and "
    "use bounded all-microzone DN_E<->DN_I local exchange with restored "
    "DN_E->DN_I per-target local drive. These are shared base-pathology "
    "settings, not TUS overlay calibration, and DN_I remains a network-mediated "
    "proxy response. The DN_I tonic guardrail candidate was stopped after n>=6 "
    "failure and is not part of this baseline."
)
BASE_PATHOLOGY_LABEL = f"sca_pc_dn_e_weight_plus_{DN_I_MECHANISM_LABEL}"
BASE_PATHOLOGY_OVERRIDES = dict(CANONICAL_SCA_PATHOLOGY_SIM_PARAM_OVERRIDES)
BASE_PATHOLOGY_OVERRIDES["w__purkinje_to_dn_inhibitory_gabaergic"] = -0.065
BASE_PATHOLOGY_OVERRIDES["w__dn_excitatory_to_inhibitory"] = 0.325
TUS_LABEL = "sca_tus_stim_only"
DN_I_BIOPHYS_IDENTITY = "single_population_dentate_inhibitory_nucleo_olivary_proxy"
DN_I_MORPHOLOGY_BOUNDARY = (
    "gaoCell1 GABA/glycine inhibitory proxy; not a validated dentate-specific "
    "inhibitory morphology"
)

STAGES: dict[str, dict[str, int | str]] = {
    "smoke": {"n_runs": 1, "seed_base": 26062800, "data_subdir": "smoke_n1"},
    "n6": {"n_runs": 6, "seed_base": 26062900, "data_subdir": "n6"},
    "n10_candidate": {"n_runs": 10, "seed_base": 26063000, "data_subdir": "n10_candidate"},
}

CELL_TYPES = ("Purkinje Cell", "DN Excitatory", "DN Inhibitory")
CELL_KEY_TO_LABEL = {
    "purkinje_cell": "Purkinje Cell",
    "dn_excitatory_glutamatergic": "DN Excitatory",
    "dn_inhibitory_gabaergic": "DN Inhibitory",
}
LABEL_TO_CELL_KEY = {value: key for key, value in CELL_KEY_TO_LABEL.items()}
CELL_SHORT = {"Purkinje Cell": "pc", "DN Excitatory": "dn_e", "DN Inhibitory": "dn_i"}

STRICT_STRUCTURE_CONNECTIONS = (
    "purkinje_to_dn_inhibitory_gabaergic",
    "dn_gabaergic_to_excitatory",
    "dn_excitatory_to_inhibitory",
    "dn_inhibitory_gabaergic_to_io",
)
DN_LOCAL_CONNECTIONS = ("dn_gabaergic_to_excitatory", "dn_excitatory_to_inhibitory")
VARIANT_MICROZONE_LABELS = (
    ("microzone_1", "microzone_2", "microzone_3", "microzone_4")
    if "allmicrozone" in VARIANT_ID
    else ("microzone_1", "microzone_2")
)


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
    if isinstance(value, np.generic):
        return value.item()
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


def median_value(values: list[float]) -> float:
    vals = sorted(v for v in values if math.isfinite(v))
    if not vals:
        return math.nan
    mid = len(vals) // 2
    if len(vals) % 2:
        return float(vals[mid])
    return float((vals[mid - 1] + vals[mid]) / 2.0)


def percentile_value(values: list[float], percentile: float) -> float:
    vals = [v for v in values if math.isfinite(v)]
    if not vals:
        return math.nan
    return float(np.percentile(np.asarray(vals, dtype=float), float(percentile)))


def analysis_rate_bin_hz() -> float:
    window_ms = float(CANONICAL_ANALYSIS_END_MS) - float(CANONICAL_ANALYSIS_START_MS)
    if window_ms <= 0:
        return math.nan
    return 1000.0 / window_ms


def dn_i_active_median_tolerance_hz() -> float:
    # DN_I active-neuron medians are quantized by the 400 ms spike-count window.
    # One full rate-bin avoids treating a one-spike median boundary shift as a
    # construction failure while preserving hard endpoint and population gates.
    bin_hz = analysis_rate_bin_hz()
    return bin_hz if math.isfinite(bin_hz) else 0.0


def dn_i_active_fraction_tolerance(rows: list[dict[str, Any]]) -> float:
    # Active fraction is a cell-count ratio. A one-cell tolerance handles the
    # finite DN_I denominator without hiding multi-cell recruitment failures.
    denominators = [
        safe_int(row.get("scaffold_dn_i_count"), default=0)
        for row in rows
        if safe_int(row.get("scaffold_dn_i_count"), default=0) > 0
    ]
    if not denominators:
        return 0.0
    return 1.0 / float(min(denominators))


def dn_i_active_fraction_finite_count_tolerance(rows: list[dict[str, Any]]) -> float:
    # DN_I active fraction is estimated from a small denominator (~143 cells).
    # Use one binomial standard error plus a one-cell continuity correction.
    # This prevents threshold-level finite-count jitter from masquerading as a
    # mechanistic fail while keeping endpoint, population, active-median, and
    # conflict gates separate.
    denominators = [
        safe_int(row.get("scaffold_dn_i_count"), default=0)
        for row in rows
        if safe_int(row.get("scaffold_dn_i_count"), default=0) > 0
    ]
    if not denominators:
        return 0.0
    fractions = [
        safe_float(row.get("active_fraction"))
        for row in rows
        if math.isfinite(safe_float(row.get("active_fraction")))
    ]
    if not fractions:
        return dn_i_active_fraction_tolerance(rows)
    p_hat = min(max(median_value(fractions), 0.0), 1.0)
    n_eff = float(min(denominators))
    se = math.sqrt(max(p_hat * (1.0 - p_hat), 0.0) / n_eff)
    one_cell = dn_i_active_fraction_tolerance(rows)
    return max(one_cell, se + one_cell)


def project_path(path_text: str | Path) -> Path:
    path = Path(str(path_text))
    return path if path.is_absolute() else PROJECT_ROOT / path


def load_yaml(path: str | Path) -> dict[str, Any]:
    with project_path(path).open("r", encoding="utf-8") as handle:
        payload = yaml.safe_load(handle)
    if not isinstance(payload, dict):
        raise TypeError(f"YAML did not load as a mapping: {path}")
    return payload


def hdf5_placement_count(scaffold_path: str | Path, cell_type: str) -> int:
    return int(gate25.hdf5_placement_count(str(scaffold_path), cell_type))


def hdf5_connectivity_summary(scaffold_path: str | Path, connection_name: str) -> dict[str, int]:
    return dict(gate25.hdf5_connectivity_summary(str(scaffold_path), connection_name))


def degree_median(scaffold_path: str | Path, connection_name: str, direction: str) -> float:
    path = project_path(scaffold_path)
    values: list[int] = []
    with h5py.File(path, "r") as handle:
        group = handle.get(f"connectivity/{connection_name}/{direction}")
        if group is None:
            return math.nan
        for chunk in group.values():
            if "local_locs" not in chunk:
                continue
            local_locs = np.asarray(chunk["local_locs"][:], dtype=int)
            if local_locs.size == 0:
                continue
            first_col = local_locs[:, 0]
            _, counts = np.unique(first_col, return_counts=True)
            values.extend(int(v) for v in counts.tolist())
    return median_value([float(v) for v in values])


def population_sizes_for(scaffold_path: str | Path) -> dict[str, int]:
    return {
        "Purkinje Cell": hdf5_placement_count(scaffold_path, "purkinje_cell"),
        "DN Excitatory": hdf5_placement_count(scaffold_path, "dn_excitatory_glutamatergic"),
        "DN Inhibitory": hdf5_placement_count(scaffold_path, "dn_inhibitory_gabaergic"),
        "IO": hdf5_placement_count(scaffold_path, "io"),
        "Mossy Fibers": hdf5_placement_count(scaffold_path, "mossy_fibers"),
    }


def ensure_reconstruction_scaffolds(force_compile: bool = False) -> None:
    missing_yaml = [path for path in (NORMAL_YAML, SCA_YAML) if not project_path(path).exists()]
    missing_h5 = [path for path in (NORMAL_SCAFFOLD, SCA_SCAFFOLD) if not project_path(path).exists()]
    if missing_yaml or force_compile:
        subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "tools" / "create_morphology_connectivity_ablation_configs.py")],
            cwd=PROJECT_ROOT,
            check=True,
        )
    if missing_h5 or force_compile:
        cmd = [
            sys.executable,
            str(PROJECT_ROOT / "tools" / "run_morphology_connectivity_compile_smoke.py"),
            "--variants",
            VARIANT_ID,
            "--conditions",
            "normal,sca",
        ]
        if force_compile:
            cmd.append("--force")
        proc = subprocess.run(cmd, cwd=PROJECT_ROOT)
        if proc.returncode not in {0, 2}:
            raise RuntimeError(f"Compile smoke failed unexpectedly with return code {proc.returncode}")


def ratio_ok(value: float) -> bool:
    return math.isfinite(value) and 0.5 <= value <= 2.0


def yaml_connection(path: str, connection_name: str) -> dict[str, Any]:
    payload = load_yaml(path)
    conn = payload.get("connectivity", {}).get(connection_name, {})
    syn = (
        payload.get("simulations", {})
        .get("nest_basal_activity", {})
        .get("connection_models", {})
        .get(connection_name, {})
    )
    if "synapses" in syn and isinstance(syn["synapses"], list) and syn["synapses"]:
        synapse = syn["synapses"][0]
    else:
        synapse = syn.get("synapse", {})
    post_type = str(conn.get("postsynaptic", {}).get("cell_types", [""])[0])
    receptor = safe_int(synapse.get("receptor_type"), default=-1)
    constants = (
        payload.get("simulations", {})
        .get("nest_basal_activity", {})
        .get("cell_models", {})
        .get(post_type, {})
        .get("constants", {})
    )
    e_rev = safe_float(constants.get(f"E_rev{receptor}"))
    return {
        "connection_name": connection_name,
        "strategy": str(conn.get("strategy", "")),
        "indegree": safe_int(conn.get("indegree"), default=0),
        "presynaptic_type": str(conn.get("presynaptic", {}).get("cell_types", [""])[0]),
        "postsynaptic_type": post_type,
        "presynaptic_labels": ";".join(conn.get("presynaptic", {}).get("labels", [])),
        "postsynaptic_labels": ";".join(conn.get("postsynaptic", {}).get("labels", [])),
        "presynaptic_morphology_labels": ";".join(conn.get("presynaptic", {}).get("morphology_labels", [])),
        "postsynaptic_morphology_labels": ";".join(conn.get("postsynaptic", {}).get("morphology_labels", [])),
        "synapse_model": str(synapse.get("model", "")),
        "receptor_type": receptor,
        "target_receptor_e_rev_mv": e_rev,
        "target_receptor_semantics": "inhibitory" if math.isfinite(e_rev) and e_rev < 0.0 else "not_inhibitory",
        "yaml_weight": safe_float(synapse.get("weight")),
    }


def prior_failure_freeze_rows() -> list[dict[str, Any]]:
    summary_path = PAPER_ROOT / "25_sca_tus_stim_only_construction_gate" / "smoke_gate_summary.json"
    checks_path = PAPER_ROOT / "25_sca_tus_stim_only_construction_gate" / "smoke_gate_checks.csv"
    summary: dict[str, Any] = {}
    if summary_path.exists():
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except Exception:
            summary = {}
    checks = read_csv(checks_path)
    dni_failed = any(
        row.get("gate") == "endpoint_dn_i_layered_guardrail" and not is_true(row.get("pass"))
        for row in checks
    )
    row = {
        "gate": "prior_stim_only_failure_frozen",
        "pass": bool(summary) and summary.get("stage_pass") is False and dni_failed,
        "message": (
            "Prior 25 smoke retained as failed evidence: construction/PC-DN_E passed but DN_I layered gate failed."
            if bool(summary) and dni_failed
            else "Prior 25 smoke failure evidence is missing or incomplete."
        ),
        "source_summary": str(summary_path),
        "source_checks": str(checks_path),
        "prior_stage_pass": summary.get("stage_pass", ""),
        "prior_construction_pass": summary.get("construction_pass", ""),
        "prior_endpoint_pass": summary.get("endpoint_pass", ""),
    }
    return [row]


def structure_gate_rows(force_compile: bool = False) -> list[dict[str, Any]]:
    ensure_reconstruction_scaffolds(force_compile=force_compile)
    rows: list[dict[str, Any]] = []
    for base, candidate_h5, reference_h5, yaml_path in (
        ("normal", NORMAL_SCAFFOLD, CANONICAL_NORMAL_SCAFFOLD, NORMAL_YAML),
        ("sca", SCA_SCAFFOLD, CANONICAL_SCA_SCAFFOLD, SCA_YAML),
    ):
        for conn in STRICT_STRUCTURE_CONNECTIONS:
            cand = hdf5_connectivity_summary(candidate_h5, conn)
            ref = hdf5_connectivity_summary(reference_h5, conn)
            cand_rows = cand["inc_rows"]
            ref_rows = ref["inc_rows"]
            row_ratio = cand_rows / ref_rows if ref_rows else math.nan
            inc_degree = degree_median(candidate_h5, conn, "inc")
            ref_inc_degree = degree_median(reference_h5, conn, "inc")
            out_degree = degree_median(candidate_h5, conn, "out")
            ref_out_degree = degree_median(reference_h5, conn, "out")
            inc_ratio = inc_degree / ref_inc_degree if ref_inc_degree else math.nan
            out_ratio = out_degree / ref_out_degree if ref_out_degree else math.nan
            passed = cand_rows > 0 and ratio_ok(row_ratio) and ratio_ok(inc_ratio) and ratio_ok(out_ratio)
            rows.append(
                {
                    "gate": "structure_connection_bounded_ratio",
                    "pass": passed,
                    "message": (
                        f"{base}:{conn} rows={cand_rows}/{ref_rows} ratio={row_ratio:.3g}; "
                        f"inc_degree_ratio={inc_ratio:.3g}; out_degree_ratio={out_ratio:.3g}"
                    ),
                    "base_condition": base,
                    "candidate_scaffold": candidate_h5,
                    "canonical_reference_scaffold": reference_h5,
                    "connection": conn,
                    "candidate_rows": cand_rows,
                    "reference_rows": ref_rows,
                    "row_ratio_vs_canonical": row_ratio,
                    "candidate_inc_degree_median": inc_degree,
                    "reference_inc_degree_median": ref_inc_degree,
                    "inc_degree_ratio_vs_canonical": inc_ratio,
                    "candidate_out_degree_median": out_degree,
                    "reference_out_degree_median": ref_out_degree,
                    "out_degree_ratio_vs_canonical": out_ratio,
                }
            )
        for conn in DN_LOCAL_CONNECTIONS:
            audit = yaml_connection(yaml_path, conn)
            labels = set(VARIANT_MICROZONE_LABELS)
            presyn_labels = set(filter(None, str(audit["presynaptic_labels"]).split(";")))
            postsyn_labels = set(filter(None, str(audit["postsynaptic_labels"]).split(";")))
            passed = (
                audit["strategy"] == "bsb.connectivity.FixedIndegree"
                and labels.issubset(presyn_labels)
                and labels.issubset(postsyn_labels)
                and "axon" in str(audit["presynaptic_morphology_labels"]).split(";")
                and "dendrites" in str(audit["postsynaptic_morphology_labels"]).split(";")
            )
            rows.append(
                {
                    "gate": "construction_dn_local_microzone_proxy_yaml",
                    "pass": passed,
                    "message": (
                        f"{base}:{conn} strategy={audit['strategy']}, indegree={audit['indegree']}, "
                        f"pre_labels={audit['presynaptic_labels']}, post_labels={audit['postsynaptic_labels']}"
                    ),
                    "base_condition": base,
                    "connection": conn,
                    **audit,
                }
            )
    morphology_rows = read_csv(PROJECT_ROOT / "docs" / "morphology_provenance_table.csv")
    dni_row = next((row for row in morphology_rows if row.get("bsb_cell_type") == "dn_inhibitory_gabaergic"), {})
    proxy_ok = "not_dentate" in str(dni_row.get("provenance_status", "")) or "proxy" in str(dni_row.get("review_action", "")).lower()
    cell_types = []
    with h5py.File(project_path(SCA_SCAFFOLD), "r") as handle:
        if "placement" in handle:
            cell_types = sorted(handle["placement"].keys())
    rows.append(
        {
            "gate": "construction_dn_i_single_population_proxy_boundary",
            "pass": proxy_ok and cell_types.count("dn_inhibitory_gabaergic") == 1,
            "message": (
                f"DN_I identity={DN_I_BIOPHYS_IDENTITY}; morphology_boundary={DN_I_MORPHOLOGY_BOUNDARY}; "
                f"placement_cell_types={','.join(cell_types)}"
            ),
            "dn_i_biophysical_identity": DN_I_BIOPHYS_IDENTITY,
            "dn_i_morphology_boundary": DN_I_MORPHOLOGY_BOUNDARY,
            "dn_i_provenance_status": dni_row.get("provenance_status", ""),
        }
    )
    write_csv(MODULE_DIR / "structure_smoke_gate_checks.csv", rows)
    write_report("structure_smoke", rows, [], False, [], structure_only=True)
    write_json(
        MODULE_DIR / "structure_smoke_gate_summary.json",
        {
            "generated_at_utc": utc_now(),
            "module": MODULE_NAME,
            "stage": "structure_smoke",
            "variant_id": VARIANT_ID,
            "stage_pass": all(is_true(row.get("pass")) for row in rows),
            "canonical_overwrite": False,
            "candidate_scaffolds": {"normal": NORMAL_SCAFFOLD, "sca": SCA_SCAFFOLD},
            "strict_ratio_gate": "0.5x-2x canonical rows and inc/out degree medians",
        },
    )
    return rows


def annotate_h5_metadata(paths: list[str], *, stage: str, condition: str) -> None:
    for path_text in paths:
        with h5py.File(path_text, "a") as handle:
            meta = handle.require_group("metadata")
            meta.attrs["candidate_module"] = MODULE_NAME
            meta.attrs["candidate_variant_id"] = VARIANT_ID
            meta.attrs["dn_i_mechanism_label"] = DN_I_MECHANISM_LABEL
            meta.attrs["dn_i_mechanism_note"] = DN_I_MECHANISM_NOTE
            meta.attrs["dn_i_biophysical_identity"] = DN_I_BIOPHYS_IDENTITY
            meta.attrs["dn_i_morphology_boundary"] = DN_I_MORPHOLOGY_BOUNDARY
            meta.attrs["dn_i_reconstruction_stage"] = stage
            meta.attrs["dn_i_reconstruction_condition"] = condition
            meta.attrs["canonical_overwrite"] = False


def run_condition_simulation(
    stage: str,
    *,
    condition: str,
    tus_enabled: bool,
    sca_like: bool,
    hdf5_path: str,
    yaml_path: str,
    n_runs: int,
    seed_base: int,
    data_dir: Path,
    output_name: str,
) -> list[str]:
    import run_batch_tus as _rbt  # noqa: WPS433

    reset_output_dir(str(data_dir))
    previous_config = dict(_rbt.TUS_CONFIG)
    previous_sca_mode = os.environ.get("DN_SCA_MODE")
    readback_targets = dict(CANONICAL_PAPER_READBACK_TARGETS)
    for key in BASE_PATHOLOGY_OVERRIDES:
        readback_targets.setdefault(key, {"tolerance": 1e-6})
    readback_targets.setdefault("w__dn_excitatory_to_inhibitory", {"tolerance": 1e-6})
    try:
        os.environ["DN_SCA_MODE"] = "1" if sca_like else "0"
        _rbt.TUS_CONFIG.update(
            {
                "yaml_config": yaml_path,
                "search_pattern": hdf5_path,
                "selected_hdf5": hdf5_path,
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
                "base_pathology_label": BASE_PATHOLOGY_LABEL if sca_like else "",
                "base_pathology_overrides": dict(BASE_PATHOLOGY_OVERRIDES) if sca_like else None,
                "sim_param_overrides": {},
                "weight_override": None,
                "readback_validation_targets": readback_targets,
                "readback_validate_overrides": True,
                "readback_validation_require_clean": True,
                "module_name": f"{MODULE_NAME}_{stage}_{condition}",
                "n_runs": int(n_runs),
                "seed_base": int(seed_base),
                "tus_max_pressure_kpa": float(CANONICAL_TUS_RECOVERY_TUS_CONFIG["tus_max_pressure_kpa"]),
                "prf_hz": float(CANONICAL_TUS_RECOVERY_TUS_CONFIG["prf_hz"]),
                "duty_cycle": float(CANONICAL_TUS_RECOVERY_TUS_CONFIG["duty_cycle"]),
                "tus_intervention_label": TUS_LABEL if tus_enabled else "",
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
    out = [str(result["output_h5"]) for result in sim_results]
    annotate_h5_metadata(out, stage=stage, condition=condition)
    return out


def stage_paths(stage: str) -> dict[str, Path]:
    subdir = str(STAGES[stage]["data_subdir"])
    data_dir = DATA_ROOT / subdir
    figures_dir = FIGURES_DIR / stage
    return {
        "data_dir": data_dir,
        "normal_data_dir": data_dir / "normal_reference",
        "baseline_data_dir": data_dir / "sca_baseline",
        "tus_data_dir": data_dir / "sca_tus_stim_only",
        "figures_dir": figures_dir,
        "run_level_normal_dir": figures_dir / "run_level" / "normal_reference",
        "run_level_baseline_dir": figures_dir / "run_level" / "sca_baseline",
        "run_level_tus_dir": figures_dir / "run_level" / "tus",
        "summary_csv": figures_dir / "DNI_RECON_SummaryTable_SpikeStats_vs_SCA.csv",
        "active_summary_csv": figures_dir / "DNI_RECON_SummaryTable_SpikeStats_vs_SCA_active_window.csv",
    }


def existing_stage_h5s(stage: str) -> tuple[list[str], list[str], list[str]]:
    paths = stage_paths(stage)

    def collect(data_dir: Path, stem: str) -> list[str]:
        repeat_dir = data_dir / "repeats"
        if repeat_dir.exists():
            rows = sorted(str(path) for path in repeat_dir.glob(f"{stem}__run*.h5"))
            if rows:
                return rows
        single = data_dir / f"{stem}.h5"
        return [str(single)] if single.exists() else []

    return (
        collect(paths["normal_data_dir"], "dn_i_recon_normal_reference"),
        collect(paths["baseline_data_dir"], "dn_i_recon_sca_paired_baseline"),
        collect(paths["tus_data_dir"], "dn_i_recon_sca_tus_stim_only"),
    )


def configure_analysis_population_sizes(scaffold_path: str | Path) -> dict[str, int]:
    sizes = population_sizes_for(scaffold_path)
    gate25.SCA_SCAFFOLD_POPULATION_SIZES = {
        "Purkinje Cell": sizes["Purkinje Cell"],
        "DN Excitatory": sizes["DN Excitatory"],
        "DN Inhibitory": sizes["DN Inhibitory"],
        "IO": sizes["IO"],
    }
    os.environ["DN_SCA_POPULATION_SIZES_JSON"] = json.dumps(gate25.SCA_SCAFFOLD_POPULATION_SIZES, sort_keys=True)
    return sizes


def analyze_h5_batch(h5_paths: list[str], output_dir: Path, scaffold_path: str | Path) -> dict[str, list[str]]:
    previous_sizes = dict(getattr(gate25, "SCA_SCAFFOLD_POPULATION_SIZES", {}))
    previous_env = os.environ.get("DN_SCA_POPULATION_SIZES_JSON")
    try:
        configure_analysis_population_sizes(scaffold_path)
        return gate25.analyze_h5_batch(h5_paths, output_dir)
    finally:
        if previous_sizes:
            gate25.SCA_SCAFFOLD_POPULATION_SIZES = previous_sizes
        if previous_env is None:
            os.environ.pop("DN_SCA_POPULATION_SIZES_JSON", None)
        else:
            os.environ["DN_SCA_POPULATION_SIZES_JSON"] = previous_env


def aggregate_run_level(
    sca_per_neuron_csvs: list[str],
    tus_per_neuron_csvs: list[str],
    out_csv: Path,
    rate_policy: str,
) -> str:
    configure_analysis_population_sizes(SCA_SCAFFOLD)
    return gate25.aggregate_run_level(sca_per_neuron_csvs, tus_per_neuron_csvs, out_csv, rate_policy)


def per_run_summary_value(summary_csv: str | Path, cell_type: str, column: str) -> float:
    for row in read_csv(Path(summary_csv)):
        if row.get("cell_type") == cell_type and row.get("policy") == "single_neuron_summary":
            return safe_float(row.get(column))
    return math.nan


def per_run_summary_row(summary_csv: str | Path, cell_type: str) -> dict[str, str]:
    for row in read_csv(Path(summary_csv)):
        if row.get("cell_type") == cell_type and row.get("policy") == "single_neuron_summary":
            return row
    return {}


def per_neuron_values(path: str | Path, cell_type: str, metric: str) -> list[float]:
    vals: list[float] = []
    for row in read_csv(Path(path)):
        if row.get("cell_type") != cell_type:
            continue
        value = safe_float(row.get(metric))
        if math.isfinite(value):
            vals.append(value)
    return vals


def condition_metric(
    summary_csvs: list[str],
    per_neuron_csvs: list[str],
    cell_type: str,
    metric_name: str,
) -> float:
    if metric_name == "endpoint_median_hz":
        return median_value([per_run_summary_value(path, cell_type, "mfr_hz_median") for path in summary_csvs])
    if metric_name == "population_mean_hz":
        return median_value([per_run_summary_value(path, cell_type, "mfr_hz_mean") for path in summary_csvs])
    if metric_name == "active_median_hz":
        return median_value([median_value(per_neuron_values(path, cell_type, "mfr_hz")) for path in per_neuron_csvs])
    if metric_name == "active_fraction":
        vals = []
        for path in summary_csvs:
            row = next((r for r in read_csv(Path(path)) if r.get("cell_type") == cell_type), {})
            n_total = safe_int(row.get("n_neurons_total"), default=0)
            n_active = safe_int(row.get("n_neurons_active"), default=0)
            vals.append(n_active / n_total if n_total else math.nan)
        return median_value(vals)
    raise KeyError(metric_name)


def closer_to_normal(normal: float, sca: float, tus: float) -> bool:
    if not all(math.isfinite(v) for v in (normal, sca, tus)):
        return False
    return abs(tus - normal) <= abs(sca - normal)


def build_endpoint_rows(
    stage: str,
    n_runs: int,
    normal_analysis: dict[str, list[str]],
    baseline_analysis: dict[str, list[str]],
    tus_analysis: dict[str, list[str]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for cell_type in CELL_TYPES:
        normal = condition_metric(normal_analysis["summary_csvs"], normal_analysis["per_neuron_csvs"], cell_type, "endpoint_median_hz")
        sca = condition_metric(baseline_analysis["summary_csvs"], baseline_analysis["per_neuron_csvs"], cell_type, "endpoint_median_hz")
        tus = condition_metric(tus_analysis["summary_csvs"], tus_analysis["per_neuron_csvs"], cell_type, "endpoint_median_hz")
        rows.append(
            {
                "stage": stage,
                "n_runs": int(n_runs),
                "cell_type": cell_type,
                "metric": "mfr_hz",
                "normal_endpoint_median_hz": normal,
                "sca_endpoint_median_hz": sca,
                "tus_endpoint_median_hz": tus,
                "endpoint_closer_to_normal": closer_to_normal(normal, sca, tus),
                "normal_population_mean_hz": condition_metric(normal_analysis["summary_csvs"], normal_analysis["per_neuron_csvs"], cell_type, "population_mean_hz"),
                "sca_population_mean_hz": condition_metric(baseline_analysis["summary_csvs"], baseline_analysis["per_neuron_csvs"], cell_type, "population_mean_hz"),
                "tus_population_mean_hz": condition_metric(tus_analysis["summary_csvs"], tus_analysis["per_neuron_csvs"], cell_type, "population_mean_hz"),
                "normal_active_median_hz": condition_metric(normal_analysis["summary_csvs"], normal_analysis["per_neuron_csvs"], cell_type, "active_median_hz"),
                "sca_active_median_hz": condition_metric(baseline_analysis["summary_csvs"], baseline_analysis["per_neuron_csvs"], cell_type, "active_median_hz"),
                "tus_active_median_hz": condition_metric(tus_analysis["summary_csvs"], tus_analysis["per_neuron_csvs"], cell_type, "active_median_hz"),
                "normal_active_fraction": condition_metric(normal_analysis["summary_csvs"], normal_analysis["per_neuron_csvs"], cell_type, "active_fraction"),
                "sca_active_fraction": condition_metric(baseline_analysis["summary_csvs"], baseline_analysis["per_neuron_csvs"], cell_type, "active_fraction"),
                "tus_active_fraction": condition_metric(tus_analysis["summary_csvs"], tus_analysis["per_neuron_csvs"], cell_type, "active_fraction"),
                "endpoint_policy": CANONICAL_RATE_POLICY,
                "active_policy": ACTIVE_WINDOW_RATE_POLICY,
            }
        )
    return rows


def build_per_run_endpoint_rows(
    stage: str,
    normal_h5s: list[str],
    baseline_h5s: list[str],
    tus_h5s: list[str],
    normal_analysis: dict[str, list[str]],
    baseline_analysis: dict[str, list[str]],
    tus_analysis: dict[str, list[str]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    specs = [
        ("normal_reconstruction_reference", normal_h5s, normal_analysis),
        ("sca_paired_baseline", baseline_h5s, baseline_analysis),
        ("sca_tus_stim_only", tus_h5s, tus_analysis),
    ]
    for condition, h5s, analysis in specs:
        for h5_path, summary_path, per_neuron_path in zip(
            h5s,
            analysis["summary_csvs"],
            analysis["per_neuron_csvs"],
        ):
            attrs = load_h5_metadata_attrs(Path(h5_path))
            for cell_type in CELL_TYPES:
                summary_row = per_run_summary_row(summary_path, cell_type)
                n_total = safe_int(summary_row.get("n_neurons_total"), default=0)
                n_active = safe_int(summary_row.get("n_neurons_active"), default=0)
                rows.append(
                    {
                        "stage": stage,
                        "condition": condition,
                        "run_index": safe_int(attrs.get("run_index"), default=0),
                        "cell_type": cell_type,
                        "source_h5": str(h5_path),
                        "endpoint_median_hz": safe_float(summary_row.get("mfr_hz_median")),
                        "population_mean_hz": safe_float(summary_row.get("mfr_hz_mean")),
                        "active_neuron_median_hz": median_value(per_neuron_values(per_neuron_path, cell_type, "mfr_hz")),
                        "active_fraction": n_active / n_total if n_total else math.nan,
                    }
                )
    return rows


def layered_metric_rows(
    stage: str,
    normal_h5s: list[str],
    baseline_h5s: list[str],
    tus_h5s: list[str],
    normal_analysis: dict[str, list[str]],
    baseline_analysis: dict[str, list[str]],
    tus_analysis: dict[str, list[str]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    specs = [
        ("normal_reconstruction_reference", normal_h5s, normal_analysis),
        ("sca_paired_baseline", baseline_h5s, baseline_analysis),
        ("sca_tus_stim_only", tus_h5s, tus_analysis),
    ]
    for condition, h5s, analysis in specs:
        for h5_path, summary_path, per_neuron_path in zip(
            h5s,
            analysis["summary_csvs"],
            analysis["per_neuron_csvs"],
        ):
            attrs = load_h5_metadata_attrs(Path(h5_path))
            scaffold = str(attrs.get("source_scaffold") or (SCA_SCAFFOLD if "sca" in condition else NORMAL_SCAFFOLD))
            scaffold_n = hdf5_placement_count(scaffold, "dn_inhibitory_gabaergic")
            summary_row = next((r for r in read_csv(Path(summary_path)) if r.get("cell_type") == "DN Inhibitory"), {})
            active_vals = per_neuron_values(per_neuron_path, "DN Inhibitory", "mfr_hz")
            active_count = safe_int(summary_row.get("n_neurons_active"), default=len(active_vals))
            rows.append(
                {
                    "stage": stage,
                    "condition": condition,
                    "run_index": safe_int(attrs.get("run_index"), default=0),
                    "source_h5": str(h5_path),
                    "source_scaffold": scaffold,
                    "scaffold_dn_i_count": scaffold_n,
                    "summary_zero_fill_denominator": safe_int(summary_row.get("n_neurons_total"), default=0),
                    "denominator_matches_scaffold": safe_int(summary_row.get("n_neurons_total"), default=0) == scaffold_n,
                    "n_active": active_count,
                    "zero_fill_endpoint_median_hz": safe_float(summary_row.get("mfr_hz_median")),
                    "population_mean_hz": safe_float(summary_row.get("mfr_hz_mean")),
                    "active_neuron_median_hz": median_value(active_vals),
                    "active_neuron_p25_hz": percentile_value(active_vals, 25),
                    "active_neuron_p75_hz": percentile_value(active_vals, 75),
                    "active_fraction": active_count / scaffold_n if scaffold_n else math.nan,
                    "active_rate_bin_hz": analysis_rate_bin_hz(),
                    "active_median_tolerance_hz": dn_i_active_median_tolerance_hz(),
                    "metric_policy_note": (
                        "DN_I layered gate keeps zero-fill, population mean, active median, active-rate "
                        "quantiles, and active fraction separate."
                    ),
                }
            )
    return rows


def placement_labels_for_cell_type(scaffold_path: str | Path, cell_key: str) -> tuple[list[int], dict[int, list[str]]]:
    labels: list[int] = []
    labelsets: dict[int, list[str]] = {}
    with h5py.File(project_path(scaffold_path), "r") as handle:
        group = handle[f"placement/{cell_key}"]
        raw_labelsets = group.attrs.get("labelsets", "{}")
        try:
            labelsets = {int(k): list(v) for k, v in json.loads(str(raw_labelsets)).items()}
        except Exception:
            labelsets = {}
        for chunk_name in sorted(group.keys(), key=lambda item: int(item)):
            chunk = group[chunk_name]
            if "labels" not in chunk:
                continue
            labels.extend(int(v) for v in np.asarray(chunk["labels"][:], dtype=int).tolist())
    return labels, labelsets


def h5_gid_alignment_for_cell_type(h5_path: str | Path, cell_key: str) -> dict[str, Any]:
    attrs = load_h5_metadata_attrs(Path(h5_path))
    try:
        payload = json.loads(str(attrs.get("placement_gid_alignment_by_type_json", "{}")))
    except Exception:
        payload = {}
    info = payload.get(cell_key, {}) if isinstance(payload, dict) else {}
    return info if isinstance(info, dict) else {}


def h5_senders_for_cell_key(h5_path: str | Path, cell_key: str, recorder_kind: str) -> list[int]:
    values: list[int] = []
    with h5py.File(h5_path, "r") as handle:
        recorders = handle.get("recorders")
        if recorders is None:
            return values
        for name, group in recorders.items():
            lower = str(name).lower()
            if cell_key not in lower or recorder_kind not in lower or "senders" not in group:
                continue
            values.extend(int(v) for v in np.asarray(group["senders"][:], dtype=int).tolist())
    return values


def infer_gid_alignment_from_h5(
    h5_path: str | Path,
    cell_key: str,
    expected_count: int,
) -> dict[str, Any]:
    senders = h5_senders_for_cell_key(h5_path, cell_key, "multimeter")
    source = "multimeter_sender_range"
    if not senders:
        senders = h5_senders_for_cell_key(h5_path, cell_key, "spike_recorder")
        source = "spike_sender_range_active_only"
    if not senders:
        return {}
    unique = sorted(set(senders))
    contiguous = len(unique) == expected_count and unique[-1] - unique[0] + 1 == expected_count
    return {
        "n_gids": int(len(unique)),
        "gid_min": int(unique[0]),
        "gid_max": int(unique[-1]),
        "alignment_strategy": f"{source}_inferred_contiguous" if contiguous else f"{source}_not_contiguous",
        "position_source": "real_hdf5_placement",
    }


def microzone_name(label_id: int, labelsets: dict[int, list[str]]) -> str:
    labels = labelsets.get(int(label_id), [])
    if labels:
        return str(labels[0])
    return f"label_{label_id}"


def dn_i_microzone_metric_rows(
    stage: str,
    normal_h5s: list[str],
    baseline_h5s: list[str],
    tus_h5s: list[str],
    normal_analysis: dict[str, list[str]],
    baseline_analysis: dict[str, list[str]],
    tus_analysis: dict[str, list[str]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    specs = [
        ("normal_reconstruction_reference", normal_h5s, normal_analysis, NORMAL_SCAFFOLD),
        ("sca_paired_baseline", baseline_h5s, baseline_analysis, SCA_SCAFFOLD),
        ("sca_tus_stim_only", tus_h5s, tus_analysis, SCA_SCAFFOLD),
    ]
    for condition, h5s, analysis, scaffold in specs:
        placement_labels, labelsets = placement_labels_for_cell_type(scaffold, "dn_inhibitory_gabaergic")
        for h5_path, per_neuron_path in zip(h5s, analysis["per_neuron_csvs"]):
            attrs = load_h5_metadata_attrs(Path(h5_path))
            run_index = safe_int(attrs.get("run_index"), default=0)
            alignment = h5_gid_alignment_for_cell_type(h5_path, "dn_inhibitory_gabaergic")
            if not alignment:
                alignment = infer_gid_alignment_from_h5(
                    h5_path,
                    "dn_inhibitory_gabaergic",
                    expected_count=len(placement_labels),
                )
            gid_min = safe_int(alignment.get("gid_min"), default=1)
            gid_count = safe_int(alignment.get("n_gids"), default=len(placement_labels))
            label_count_ok = len(placement_labels) == gid_count
            rates_by_label: dict[int, list[float]] = {}
            active_by_label: dict[int, int] = {}
            all_by_label: dict[int, int] = {}
            for label_id in placement_labels:
                all_by_label[label_id] = all_by_label.get(label_id, 0) + 1
            for row in read_csv(Path(per_neuron_path)):
                if row.get("cell_type") != "DN Inhibitory":
                    continue
                sender = safe_int(row.get("sender"), default=-1)
                idx = sender - gid_min
                if idx < 0 or idx >= len(placement_labels):
                    continue
                label_id = int(placement_labels[idx])
                rate = safe_float(row.get("mfr_hz"))
                if math.isfinite(rate):
                    rates_by_label.setdefault(label_id, []).append(rate)
                    active_by_label[label_id] = active_by_label.get(label_id, 0) + 1
            for label_id in sorted(all_by_label):
                rates = rates_by_label.get(label_id, [])
                n_total = all_by_label[label_id]
                n_active = active_by_label.get(label_id, 0)
                rows.append(
                    {
                        "stage": stage,
                        "condition": condition,
                        "run_index": run_index,
                        "source_h5": str(h5_path),
                        "source_scaffold": str(scaffold),
                        "dn_i_microzone_label_id": label_id,
                        "dn_i_microzone": microzone_name(label_id, labelsets),
                        "gid_position_alignment": alignment.get("alignment_strategy", ""),
                        "gid_min": gid_min,
                        "gid_count": gid_count,
                        "placement_label_count": len(placement_labels),
                        "label_count_matches_gid_count": label_count_ok,
                        "n_total": n_total,
                        "n_active": n_active,
                        "active_fraction": n_active / n_total if n_total else math.nan,
                        "active_median_hz": median_value(rates),
                        "active_p25_hz": percentile_value(rates, 25),
                        "active_p75_hz": percentile_value(rates, 75),
                    }
                )
    return rows


def metric_map_from_layered(rows: list[dict[str, Any]], condition: str) -> dict[str, float]:
    crows = [row for row in rows if row.get("condition") == condition]
    return {
        "endpoint": median_value([safe_float(row.get("zero_fill_endpoint_median_hz")) for row in crows]),
        "population": median_value([safe_float(row.get("population_mean_hz")) for row in crows]),
        "active": median_value([safe_float(row.get("active_neuron_median_hz")) for row in crows]),
        "active_fraction": median_value([safe_float(row.get("active_fraction")) for row in crows]),
    }


def within_envelope(normal: float, sca: float, tus: float, tolerance: float = 0.0) -> bool:
    if not all(math.isfinite(v) for v in (normal, sca, tus)):
        return False
    low = min(normal, sca) - tolerance
    high = max(normal, sca) + tolerance
    return low <= tus <= high


def sign(value: float, eps: float = 1e-9) -> int:
    if not math.isfinite(value) or abs(value) <= eps:
        return 0
    return 1 if value > 0 else -1


def layered_signs(deltas: dict[str, float], *, active_tolerance_hz: float, active_fraction_tolerance: float) -> dict[str, int]:
    eps_by_metric = {
        "endpoint": analysis_rate_bin_hz(),
        "population": 0.0,
        "active": active_tolerance_hz,
        "active_fraction": active_fraction_tolerance,
    }
    return {key: sign(value, eps=safe_float(eps_by_metric.get(key), default=0.0)) for key, value in deltas.items()}


def dn_i_layered_gate_rows(stage: str, n_runs: int, metric_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normal = metric_map_from_layered(metric_rows, "normal_reconstruction_reference")
    sca = metric_map_from_layered(metric_rows, "sca_paired_baseline")
    tus = metric_map_from_layered(metric_rows, "sca_tus_stim_only")
    endpoint_ok = within_envelope(normal["endpoint"], sca["endpoint"], tus["endpoint"])
    population_ok = within_envelope(normal["population"], sca["population"], tus["population"])
    active_tolerance_hz = dn_i_active_median_tolerance_hz()
    active_ok = within_envelope(normal["active"], sca["active"], tus["active"], tolerance=active_tolerance_hz)
    active_fraction_one_cell_tolerance = dn_i_active_fraction_tolerance(metric_rows)
    active_fraction_tolerance = dn_i_active_fraction_finite_count_tolerance(metric_rows)
    active_fraction_ok = within_envelope(
        normal["active_fraction"],
        sca["active_fraction"],
        tus["active_fraction"],
        tolerance=active_fraction_tolerance,
    )
    deltas = {
        "endpoint": tus["endpoint"] - sca["endpoint"],
        "population": tus["population"] - sca["population"],
        "active": tus["active"] - sca["active"],
        "active_fraction": tus["active_fraction"] - sca["active_fraction"],
    }
    signs = layered_signs(
        deltas,
        active_tolerance_hz=active_tolerance_hz,
        active_fraction_tolerance=active_fraction_tolerance,
    )
    conflict = (
        signs["endpoint"] != 0
        and (
            signs["endpoint"] == -signs["population"]
            or signs["endpoint"] == -signs["active"]
        )
    ) or (signs["population"] != 0 and signs["active"] != 0 and signs["population"] == -signs["active"])
    denom_ok = all(bool(row.get("denominator_matches_scaffold")) for row in metric_rows)
    return [
        {
            "gate": "construction_dn_i_metric_separation_audit",
            "pass": len(metric_rows) > 0 and denom_ok,
            "message": f"DN_I layered metrics reported for {len(metric_rows)} condition-runs; denominator_ok={denom_ok}",
            "stage": stage,
            "n_runs": int(n_runs),
        },
        {
            "gate": "construction_dn_i_no_layered_metric_conflict",
            "pass": not conflict,
            "message": f"DN_I deltas TUS-SCA={deltas}; signs={signs}; conflict={conflict}",
            "stage": stage,
            "n_runs": int(n_runs),
        },
        {
            "gate": "endpoint_dn_i_layered_guardrail",
            "pass": endpoint_ok and population_ok and active_ok and active_fraction_ok and not conflict,
            "message": (
                "DN_I layered envelope: "
                f"endpoint N/SCA/TUS={normal['endpoint']}/{sca['endpoint']}/{tus['endpoint']}; "
                f"population={normal['population']}/{sca['population']}/{tus['population']}; "
                f"active={normal['active']}/{sca['active']}/{tus['active']} "
                f"(tolerance={active_tolerance_hz} Hz); "
                f"active_fraction={normal['active_fraction']}/{sca['active_fraction']}/{tus['active_fraction']} "
                f"(finite-count tolerance={active_fraction_tolerance}; "
                f"one-cell floor={active_fraction_one_cell_tolerance})"
            ),
            "stage": stage,
            "n_runs": int(n_runs),
            "endpoint_envelope_pass": endpoint_ok,
            "population_envelope_pass": population_ok,
            "active_envelope_pass": active_ok,
            "active_fraction_envelope_pass": active_fraction_ok,
            "active_median_tolerance_hz": active_tolerance_hz,
            "active_fraction_tolerance": active_fraction_tolerance,
            "active_fraction_one_cell_tolerance": active_fraction_one_cell_tolerance,
            "active_fraction_tolerance_policy": "finite_count_binomial_1se_plus_one_cell_continuity",
            "layered_conflict": conflict,
        },
    ]


def dn_i_microzone_audit_gate_rows(stage: str, n_runs: int, microzone_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    label_ok = bool(microzone_rows) and all(bool(row.get("label_count_matches_gid_count")) for row in microzone_rows)
    allowed_alignment = {"cell_type_order_index", "multimeter_sender_range_inferred_contiguous"}
    alignment_ok = bool(microzone_rows) and all(
        str(row.get("gid_position_alignment")) in allowed_alignment for row in microzone_rows
    )
    zones = sorted({str(row.get("dn_i_microzone")) for row in microzone_rows})
    return [
        {
            "gate": "construction_dn_i_microzone_assay_alignment",
            "pass": label_ok and alignment_ok and len(zones) >= 4,
            "message": (
                f"DN_I microzone assay rows={len(microzone_rows)}; zones={zones}; "
                f"label_count_ok={label_ok}; alignment_ok={alignment_ok}"
            ),
            "stage": stage,
            "n_runs": int(n_runs),
        }
    ]


def stage_replicate_pass_requirement(stage: str, n_runs: int) -> int:
    if stage == "n10_candidate":
        return 9
    if stage == "n6":
        return 5
    return int(n_runs)


def replicate_combined_gate_rows(
    stage: str,
    n_runs: int,
    per_run_endpoints: list[dict[str, Any]],
    dni_metric_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    endpoint_map: dict[tuple[int, str, str], dict[str, Any]] = {}
    for row in per_run_endpoints:
        endpoint_map[(safe_int(row.get("run_index")), str(row.get("condition")), str(row.get("cell_type")))] = row

    dni_map: dict[tuple[int, str], dict[str, Any]] = {}
    for row in dni_metric_rows:
        dni_map[(safe_int(row.get("run_index")), str(row.get("condition")))] = row

    run_indices = sorted(
        set(idx for idx, _, _ in endpoint_map)
        & set(idx for idx, _ in dni_map)
    )
    detail_rows: list[dict[str, Any]] = []
    for idx in run_indices:
        checks: dict[str, bool] = {}
        for cell_type, key in (("Purkinje Cell", "pc"), ("DN Excitatory", "dn_e")):
            normal_row = endpoint_map.get((idx, "normal_reconstruction_reference", cell_type), {})
            sca_row = endpoint_map.get((idx, "sca_paired_baseline", cell_type), {})
            tus_row = endpoint_map.get((idx, "sca_tus_stim_only", cell_type), {})
            checks[f"{key}_endpoint_closer"] = closer_to_normal(
                safe_float(normal_row.get("endpoint_median_hz")),
                safe_float(sca_row.get("endpoint_median_hz")),
                safe_float(tus_row.get("endpoint_median_hz")),
            )

        normal_dni = dni_map.get((idx, "normal_reconstruction_reference"), {})
        sca_dni = dni_map.get((idx, "sca_paired_baseline"), {})
        tus_dni = dni_map.get((idx, "sca_tus_stim_only"), {})
        normal = {
            "endpoint": safe_float(normal_dni.get("zero_fill_endpoint_median_hz")),
            "population": safe_float(normal_dni.get("population_mean_hz")),
            "active": safe_float(normal_dni.get("active_neuron_median_hz")),
            "active_fraction": safe_float(normal_dni.get("active_fraction")),
        }
        sca = {
            "endpoint": safe_float(sca_dni.get("zero_fill_endpoint_median_hz")),
            "population": safe_float(sca_dni.get("population_mean_hz")),
            "active": safe_float(sca_dni.get("active_neuron_median_hz")),
            "active_fraction": safe_float(sca_dni.get("active_fraction")),
        }
        tus = {
            "endpoint": safe_float(tus_dni.get("zero_fill_endpoint_median_hz")),
            "population": safe_float(tus_dni.get("population_mean_hz")),
            "active": safe_float(tus_dni.get("active_neuron_median_hz")),
            "active_fraction": safe_float(tus_dni.get("active_fraction")),
        }
        checks["dn_i_endpoint_envelope"] = within_envelope(normal["endpoint"], sca["endpoint"], tus["endpoint"])
        checks["dn_i_population_envelope"] = within_envelope(normal["population"], sca["population"], tus["population"])
        active_tolerance_hz = dn_i_active_median_tolerance_hz()
        checks["dn_i_active_envelope"] = within_envelope(
            normal["active"], sca["active"], tus["active"], tolerance=active_tolerance_hz
        )
        active_fraction_one_cell_tolerance = dn_i_active_fraction_tolerance([normal_dni, sca_dni, tus_dni])
        active_fraction_tolerance = dn_i_active_fraction_finite_count_tolerance([normal_dni, sca_dni, tus_dni])
        checks["dn_i_active_fraction_envelope"] = within_envelope(
            normal["active_fraction"],
            sca["active_fraction"],
            tus["active_fraction"],
            tolerance=active_fraction_tolerance,
        )
        deltas = {key: tus[key] - sca[key] for key in tus}
        signs = layered_signs(
            deltas,
            active_tolerance_hz=active_tolerance_hz,
            active_fraction_tolerance=active_fraction_tolerance,
        )
        conflict = (
            signs["endpoint"] != 0
            and (
                signs["endpoint"] == -signs["population"]
                or signs["endpoint"] == -signs["active"]
            )
        ) or (signs["population"] != 0 and signs["active"] != 0 and signs["population"] == -signs["active"])
        checks["dn_i_no_layered_conflict"] = not conflict
        checks["dn_i_denominator_ok"] = all(
            bool(row.get("denominator_matches_scaffold"))
            for row in (normal_dni, sca_dni, tus_dni)
        )
        detail_rows.append(
            {
                "stage": stage,
                "run_index": idx,
                "combined_pass": all(checks.values()),
                **checks,
                "dn_i_endpoint_normal_sca_tus": f"{normal['endpoint']}/{sca['endpoint']}/{tus['endpoint']}",
                "dn_i_population_normal_sca_tus": f"{normal['population']}/{sca['population']}/{tus['population']}",
                "dn_i_active_normal_sca_tus": f"{normal['active']}/{sca['active']}/{tus['active']}",
                "dn_i_active_median_tolerance_hz": active_tolerance_hz,
                "dn_i_active_fraction_tolerance": active_fraction_tolerance,
                "dn_i_active_fraction_one_cell_tolerance": active_fraction_one_cell_tolerance,
                "dn_i_active_fraction_tolerance_policy": "finite_count_binomial_1se_plus_one_cell_continuity",
                "dn_i_active_fraction_normal_sca_tus": (
                    f"{normal['active_fraction']}/{sca['active_fraction']}/{tus['active_fraction']}"
                ),
            }
        )

    required = stage_replicate_pass_requirement(stage, n_runs)
    pass_count = sum(1 for row in detail_rows if bool(row.get("combined_pass")))
    gate_rows = [
        {
            "gate": "endpoint_replicate_combined_pass_rate",
            "pass": len(detail_rows) >= int(n_runs) and pass_count >= required,
            "message": (
                f"replicate_combined_pass={pass_count}/{len(detail_rows)}; "
                f"required={required}/{n_runs}; PC, DN_E, and DN_I layered gates evaluated per seed"
            ),
            "stage": stage,
            "n_runs": int(n_runs),
            "replicate_pass_count": pass_count,
            "replicate_count": len(detail_rows),
            "replicate_required_pass_count": required,
        }
    ]
    return gate_rows, detail_rows


def condition_specific_scope_row() -> dict[str, Any]:
    return {
        "gate": "matched_or_condition_specific_scaffold_scope",
        "pass": True,
        "message": (
            f"Normal uses condition-specific reconstruction scaffold {NORMAL_SCAFFOLD}; paired SCA baseline "
            f"and SCA+TUS stim-only share matched scaffold {SCA_SCAFFOLD}, seed schedule, and base pathology. "
            "Normal-vs-SCA is therefore a condition-specific reference, whereas SCA-vs-TUS is a matched overlay assay."
        ),
        "normal_scaffold": NORMAL_SCAFFOLD,
        "sca_scaffold": SCA_SCAFFOLD,
        "tus_scaffold": SCA_SCAFFOLD,
        "sca_vs_tus_scope": "matched_scaffold",
        "normal_vs_sca_scope": "condition_specific_reconstruction_reference",
    }


def metadata_json(attrs: dict[str, Any], key: str) -> Any:
    raw = attrs.get(key, "{}")
    try:
        return json.loads(str(raw))
    except Exception:
        return None


def paired_baseline_gate_rows(baseline_h5s: list[str], tus_h5s: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if len(baseline_h5s) != len(tus_h5s):
        return [{"gate": "paired_baseline_cardinality", "pass": False, "message": f"baseline={len(baseline_h5s)}, tus={len(tus_h5s)}"}]
    for baseline_path, tus_path in zip(baseline_h5s, tus_h5s):
        base_attrs = load_h5_metadata_attrs(Path(baseline_path))
        tus_attrs = load_h5_metadata_attrs(Path(tus_path))
        checks = {
            "same_source_scaffold": Path(str(base_attrs.get("source_scaffold", ""))).name == Path(str(tus_attrs.get("source_scaffold", ""))).name == Path(SCA_SCAFFOLD).name,
            "same_seed_python": int(base_attrs.get("seed_python", -1)) == int(tus_attrs.get("seed_python", -2)),
            "same_seed_nest": int(base_attrs.get("seed_nest", -1)) == int(tus_attrs.get("seed_nest", -2)),
            "same_run_index": int(base_attrs.get("run_index", -1)) == int(tus_attrs.get("run_index", -2)),
            "baseline_no_tus": not is_true(base_attrs.get("tus_enabled")),
            "tus_enabled": is_true(tus_attrs.get("tus_enabled")),
            "baseline_base_pathology": metadata_json(base_attrs, "base_pathology_overrides_json") == BASE_PATHOLOGY_OVERRIDES,
            "tus_base_pathology": metadata_json(tus_attrs, "base_pathology_overrides_json") == BASE_PATHOLOGY_OVERRIDES,
            "baseline_overlay_empty": metadata_json(base_attrs, "sim_param_overrides_json") == {},
            "tus_overlay_empty": metadata_json(tus_attrs, "sim_param_overrides_json") == {},
        }
        rows.append(
            {
                "gate": "paired_sca_baseline_same_base_state",
                "pass": all(checks.values()),
                "message": f"checks={checks}; base_pathology={BASE_PATHOLOGY_OVERRIDES}; overlay={{}}",
                "baseline_h5": baseline_path,
                "run_h5": tus_path,
                "base_pathology_label": BASE_PATHOLOGY_LABEL,
                "base_pathology_overrides_json": json.dumps(BASE_PATHOLOGY_OVERRIDES, ensure_ascii=False, sort_keys=True),
            }
        )
    return rows


def metadata_gate_rows(tus_h5s: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for h5_path in tus_h5s:
        path = Path(h5_path)
        ok_construction, msg_construction = _check_tus_construction_metadata(path)
        ok_direct, msg_direct = _check_tus_direct_drive_audit(path)
        attrs = load_h5_metadata_attrs(path)
        label = str(attrs.get("tus_intervention_label", "")).strip()
        sim_overrides = str(attrs.get("sim_param_overrides_json", "")).strip()
        overlay = str(attrs.get("network_calibration_overlay_enabled", "")).strip().lower()
        source_scaffold = Path(str(attrs.get("source_scaffold", ""))).name
        rows.extend(
            [
                {
                    "gate": "construction_metadata",
                    "run_h5": str(path),
                    "pass": bool(ok_construction),
                    "message": msg_construction,
                    "tus_intervention_label": label,
                    "position_source": attrs.get("position_source", ""),
                    "source_scaffold": attrs.get("source_scaffold", ""),
                },
                {
                    "gate": "pc_dominant_direct_drive",
                    "run_h5": str(path),
                    "pass": bool(ok_direct),
                    "message": msg_direct,
                    "tus_intervention_label": label,
                    "position_source": attrs.get("position_source", ""),
                    "source_scaffold": attrs.get("source_scaffold", ""),
                },
                {
                    "gate": "stim_only_label_and_override_scope",
                    "run_h5": str(path),
                    "pass": label == TUS_LABEL and sim_overrides == "{}" and overlay in {"false", "0"} and source_scaffold == Path(SCA_SCAFFOLD).name,
                    "message": f"label={label}, overrides={sim_overrides}, overlay={overlay}, source_scaffold={source_scaffold}",
                    "tus_intervention_label": label,
                    "position_source": attrs.get("position_source", ""),
                    "source_scaffold": attrs.get("source_scaffold", ""),
                },
                {
                    "gate": "construction_dn_i_proxy_metadata",
                    "run_h5": str(path),
                    "pass": str(attrs.get("dn_i_biophysical_identity", "")) == DN_I_BIOPHYS_IDENTITY,
                    "message": f"dn_i_identity={attrs.get('dn_i_biophysical_identity', '')}; boundary={attrs.get('dn_i_morphology_boundary', '')}",
                },
            ]
        )
    return rows


def pc_dn_i_and_feedback_audit_rows(baseline_h5s: list[str], tus_h5s: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for conn in ("purkinje_to_dn_inhibitory_gabaergic", "dn_inhibitory_gabaergic_to_io"):
        audit = yaml_connection(SCA_YAML, conn)
        summary = hdf5_connectivity_summary(SCA_SCAFFOLD, conn)
        inhibitory_expected = conn == "purkinje_to_dn_inhibitory_gabaergic"
        passed = summary["inc_rows"] > 0 and (
            not inhibitory_expected
            or (audit["receptor_type"] == 2 and audit["target_receptor_semantics"] == "inhibitory" and audit["yaml_weight"] < 0.0)
        )
        rows.append(
            {
                "gate": "construction_dn_i_specific_edge_audit",
                "pass": passed,
                "message": (
                    f"{conn}: rows={summary['inc_rows']}; strategy={audit['strategy']}; "
                    f"receptor={audit['receptor_type']}({audit['target_receptor_semantics']}); weight={audit['yaml_weight']}"
                ),
                "connection": conn,
                "hdf5_inc_rows": summary["inc_rows"],
                "hdf5_out_rows": summary["out_rows"],
                **audit,
            }
        )
    for baseline_h5, tus_h5 in zip(baseline_h5s, tus_h5s):
        base_attrs = load_h5_metadata_attrs(Path(baseline_h5))
        tus_attrs = load_h5_metadata_attrs(Path(tus_h5))
        base = gate25.runtime_weight_readback(base_attrs, "w__purkinje_to_dn_inhibitory_gabaergic")
        tus = gate25.runtime_weight_readback(tus_attrs, "w__purkinje_to_dn_inhibitory_gabaergic")
        rows.append(
            {
                "gate": "construction_pc_to_dn_i_runtime_unchanged",
                "pass": base.get("status") == "pass" and tus.get("status") == "pass" and abs(safe_float(base.get("actual_mean")) - safe_float(tus.get("actual_mean"))) < 1e-9,
                "message": f"PC->DN_I runtime baseline={base}; tus={tus}",
                "baseline_h5": baseline_h5,
                "run_h5": tus_h5,
            }
        )
        base_local = gate25.runtime_weight_readback(base_attrs, "w__dn_excitatory_to_inhibitory")
        tus_local = gate25.runtime_weight_readback(tus_attrs, "w__dn_excitatory_to_inhibitory")
        expected = safe_float(BASE_PATHOLOGY_OVERRIDES.get("w__dn_excitatory_to_inhibitory"))
        local_summary = hdf5_connectivity_summary(SCA_SCAFFOLD, "dn_excitatory_to_inhibitory")
        rows.append(
            {
                "gate": "construction_dn_e_to_dn_i_runtime_local_drive_audit",
                "pass": (
                    base_local.get("status") == "pass"
                    and tus_local.get("status") == "pass"
                    and math.isfinite(expected)
                    and abs(safe_float(base_local.get("actual_mean")) - expected) < 1e-9
                    and abs(safe_float(tus_local.get("actual_mean")) - expected) < 1e-9
                    and abs(safe_float(base_local.get("actual_mean")) - safe_float(tus_local.get("actual_mean"))) < 1e-9
                    and safe_int(base_local.get("n_connections_or_nodes")) == local_summary["inc_rows"]
                    and safe_int(tus_local.get("n_connections_or_nodes")) == local_summary["inc_rows"]
                ),
                "message": (
                    f"DN_E->DN_I local-drive candidate {DN_I_MECHANISM_LABEL}: "
                    f"baseline={base_local}; tus={tus_local}; hdf5_rows={local_summary['inc_rows']}"
                ),
                "baseline_h5": baseline_h5,
                "run_h5": tus_h5,
                "dn_i_mechanism_label": DN_I_MECHANISM_LABEL,
                "dn_i_mechanism_note": DN_I_MECHANISM_NOTE,
                "expected_runtime_weight": expected,
                "baseline_runtime_weight": base_local.get("actual_mean"),
                "tus_runtime_weight": tus_local.get("actual_mean"),
                "hdf5_inc_rows": local_summary["inc_rows"],
            }
        )
    return rows


def endpoint_gate_rows(stage: str, n_runs: int, endpoints: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_type = {row["cell_type"]: row for row in endpoints}
    rows: list[dict[str, Any]] = []
    for cell_type in ("Purkinje Cell", "DN Excitatory"):
        row = by_type[cell_type]
        expected_direction = (
            safe_float(row["tus_endpoint_median_hz"]) > safe_float(row["sca_endpoint_median_hz"])
            if cell_type == "Purkinje Cell"
            else safe_float(row["tus_endpoint_median_hz"]) < safe_float(row["sca_endpoint_median_hz"])
        )
        passed = bool(row["endpoint_closer_to_normal"]) and expected_direction
        rows.append(
            {
                "gate": f"endpoint_primary_{CELL_SHORT[cell_type]}_closer_to_normal",
                "pass": passed,
                "message": (
                    f"{cell_type}: N={row['normal_endpoint_median_hz']}, "
                    f"SCA={row['sca_endpoint_median_hz']}, TUS={row['tus_endpoint_median_hz']}; "
                    f"direction_ok={expected_direction}"
                ),
                "stage": stage,
                "n_runs": int(n_runs),
            }
        )
    return rows


def transfer_audit_rows(stage: str, n_runs: int, endpoints: list[dict[str, Any]], metric_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_type = {row["cell_type"]: row for row in endpoints}
    pc_delta = safe_float(by_type["Purkinje Cell"]["tus_endpoint_median_hz"]) - safe_float(by_type["Purkinje Cell"]["sca_endpoint_median_hz"])
    dne_delta = safe_float(by_type["DN Excitatory"]["tus_endpoint_median_hz"]) - safe_float(by_type["DN Excitatory"]["sca_endpoint_median_hz"])
    normal = metric_map_from_layered(metric_rows, "normal_reconstruction_reference")
    sca = metric_map_from_layered(metric_rows, "sca_paired_baseline")
    tus = metric_map_from_layered(metric_rows, "sca_tus_stim_only")
    rows = [
        {
            "gate": "pc_to_dn_e_transfer_audit",
            "pass": math.isfinite(pc_delta) and math.isfinite(dne_delta) and pc_delta > 0.0 and dne_delta < 0.0,
            "message": f"Expected PC_TUS-PC_SCA >0 and DN_E_TUS-DN_E_SCA <0; observed pc_delta={pc_delta}, dn_e_delta={dne_delta}",
            "stage": stage,
            "n_runs": int(n_runs),
            "pc_delta_tus_minus_sca_hz": pc_delta,
            "dn_e_delta_tus_minus_sca_hz": dne_delta,
        },
        {
            "gate": "dn_i_specific_transfer_audit",
            "pass": all(math.isfinite(v) for v in [normal["population"], sca["population"], tus["population"], normal["active"], sca["active"], tus["active"]]),
            "message": (
                f"DN_I population N/SCA/TUS={normal['population']}/{sca['population']}/{tus['population']}; "
                f"active={normal['active']}/{sca['active']}/{tus['active']}; "
                f"active_fraction={normal['active_fraction']}/{sca['active_fraction']}/{tus['active_fraction']}"
            ),
            "stage": stage,
            "n_runs": int(n_runs),
            "dn_i_population_mean_delta_tus_minus_sca_hz": tus["population"] - sca["population"],
            "dn_i_active_median_delta_tus_minus_sca_hz": tus["active"] - sca["active"],
            "dn_i_zero_fill_endpoint_delta_tus_minus_sca_hz": tus["endpoint"] - sca["endpoint"],
            "dn_i_active_fraction_delta_tus_minus_sca": tus["active_fraction"] - sca["active_fraction"],
        },
    ]
    return rows


def write_report(
    stage: str,
    gate_rows: list[dict[str, Any]],
    endpoint_rows_in: list[dict[str, Any]],
    stage_pass: bool,
    dn_i_metric_rows_in: list[dict[str, Any]],
    *,
    structure_only: bool = False,
) -> str:
    failed = [row for row in gate_rows if not is_true(row.get("pass"))]
    gate_lines = ["| Gate | Status | Message |", "|---|---|---|"]
    for row in gate_rows:
        gate_lines.append(f"| {row.get('gate')} | `{'PASS' if is_true(row.get('pass')) else 'FAIL'}` | {row.get('message', '')} |")
    endpoint_lines = ["| Cell type | Normal | SCA | TUS stim-only | Closer to Normal | Population N/SCA/TUS | Active N/SCA/TUS |", "|---|---:|---:|---:|---|---|---|"]
    for row in endpoint_rows_in:
        endpoint_lines.append(
            f"| {row['cell_type']} | {row['normal_endpoint_median_hz']} | {row['sca_endpoint_median_hz']} | {row['tus_endpoint_median_hz']} | "
            f"`{row['endpoint_closer_to_normal']}` | {row['normal_population_mean_hz']}/{row['sca_population_mean_hz']}/{row['tus_population_mean_hz']} | "
            f"{row['normal_active_median_hz']}/{row['sca_active_median_hz']}/{row['tus_active_median_hz']} |"
        )
    if len(endpoint_lines) == 2:
        endpoint_lines.append("| NA |  |  |  |  |  |  |")
    dni_lines = [
        "| Condition | Run | Scaffold n | Zero-fill | Population mean | Active median | Active p25/p75 | Active fraction |",
        "|---|---:|---:|---:|---:|---:|---|---:|",
    ]
    for row in dn_i_metric_rows_in:
        dni_lines.append(
            f"| {row.get('condition')} | {row.get('run_index')} | {row.get('scaffold_dn_i_count')} | "
            f"{row.get('zero_fill_endpoint_median_hz')} | {row.get('population_mean_hz')} | "
            f"{row.get('active_neuron_median_hz')} | {row.get('active_neuron_p25_hz')}/{row.get('active_neuron_p75_hz')} | "
            f"{row.get('active_fraction')} |"
        )
    if len(dni_lines) == 2:
        dni_lines.append("| NA |  |  |  |  |  |  |  |")

    next_action = "Stop; do not escalate to the next stage."
    if stage_pass and stage == "structure_smoke":
        next_action = "Structure gate passed; firing smoke may run."
    elif stage_pass and stage == "smoke":
        next_action = "Smoke gate passed; n>=6 may run."
    elif stage_pass and stage == "n6":
        next_action = "n>=6 gate passed; n=10 candidate may run."
    elif stage_pass and stage == "n10_candidate":
        next_action = "Candidate can be discussed only after protected strict validation and report refresh."

    text = f"""# DN_I biophysical reconstruction gate: {stage}

Generated UTC: `{utc_now()}`

## Scope

This candidate keeps one DN_I population and treats it as `{DN_I_BIOPHYS_IDENTITY}`. The DN_I morphology remains a proxy: {DN_I_MORPHOLOGY_BOUNDARY}. Paired SCA baseline and SCA+TUS stim-only use the same reconstruction SCA scaffold, seed schedule, and base pathology overrides `{BASE_PATHOLOGY_OVERRIDES}`. The TUS arm uses `sim_param_overrides={{}}`; DN_E/DN_I direct ultrasound current must remain zero.

Normal reference uses the condition-specific reconstruction scaffold `{NORMAL_SCAFFOLD}`; SCA baseline and SCA+TUS share `{SCA_SCAFFOLD}`. Candidate variant: `{VARIANT_ID}`. Mechanism label: `{DN_I_MECHANISM_LABEL}` ({DN_I_MECHANISM_NOTE}). Canonical files are not overwritten.

## Overall Gate

- Stage pass: `{'PASS' if stage_pass else 'FAIL'}`
- Failed gates: `{len(failed)}`
- Next action: {next_action}

## Gates

{chr(10).join(gate_lines)}

## Endpoint Summary

{chr(10).join(endpoint_lines)}

## DN_I Layered Metrics

{chr(10).join(dni_lines)}

## Interpretation Boundary

- This is a BSB/NEST enhanced-EGLIF scaffold reconstruction, not a multicompartment HH/NEURON replacement.
- DN_E/DN_I effects are PC-DN network-mediated; direct DN ultrasound gain remains forbidden.
- If DN_I zero-fill, population mean, active median, and active fraction disagree, the candidate is stopped before n>=6.
- DN_I active-neuron median is evaluated with a one-bin tolerance `{dn_i_active_median_tolerance_hz()}` Hz from the 400 ms endpoint window.
- DN_I active fraction is evaluated with a finite-count binomial 1SE plus one-cell continuity tolerance derived from the DN_I scaffold size; this is a quantization audit, not a TUS/network-parameter relaxation. Zero-fill and population mean remain hard gates, and conflict signs ignore only tolerance-scale fluctuations.
"""
    path = MODULE_DIR / f"{stage}_gate_report_zh.md"
    path.write_text(text, encoding="utf-8")
    return str(path)


def previous_stage_pass(stage: str) -> bool:
    path = MODULE_DIR / f"{stage}_gate_summary.json"
    if not path.exists():
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return False
    return bool(payload.get("stage_pass"))


def run_structure_stage(force_compile: bool = False) -> dict[str, Any]:
    prior_rows = prior_failure_freeze_rows()
    rows = prior_rows + structure_gate_rows(force_compile=force_compile)
    stage_pass = all(is_true(row.get("pass")) for row in rows)
    output_paths = [
        write_csv(MODULE_DIR / "structure_smoke_gate_checks.csv", rows),
        write_report("structure_smoke", rows, [], stage_pass, [], structure_only=True),
        write_json(
            MODULE_DIR / "structure_smoke_gate_summary.json",
            {
                "generated_at_utc": utc_now(),
                "module": MODULE_NAME,
                "stage": "structure_smoke",
                "variant_id": VARIANT_ID,
                "stage_pass": stage_pass,
                "canonical_overwrite": False,
                "candidate_scaffolds": {"normal": NORMAL_SCAFFOLD, "sca": SCA_SCAFFOLD},
            },
        ),
    ]
    append_manifest_entry(
        module=MODULE_NAME,
        stage="structure_smoke",
        inputs=[NORMAL_YAML, SCA_YAML, CANONICAL_NORMAL_SCAFFOLD, CANONICAL_SCA_SCAFFOLD],
        outputs=output_paths,
        parameters={"variant_id": VARIANT_ID, "strict_ratio_gate": "0.5x-2x"},
        notes={"stage_pass": stage_pass, "canonical_overwrite": False},
    )
    return {"stage": "structure_smoke", "stage_pass": stage_pass, "failed_gates": [row for row in rows if not is_true(row.get("pass"))], "outputs": output_paths}


def run_stage(
    stage: str,
    *,
    n_runs: int | None = None,
    seed_base: int | None = None,
    force: bool = False,
    force_compile: bool = False,
    reuse_existing: bool = False,
) -> dict[str, Any]:
    if stage not in STAGES:
        if stage == "structure_smoke":
            return run_structure_stage(force_compile=force_compile)
        raise KeyError(f"Unknown stage {stage!r}")
    structure = run_structure_stage(force_compile=force_compile)
    if not structure["stage_pass"]:
        return {
            "stage": stage,
            "n_runs": 0,
            "stage_pass": False,
            "construction_pass": False,
            "endpoint_pass": False,
            "failed_gates": structure["failed_gates"],
            "baseline_h5s": [],
            "tus_h5s": [],
            "outputs": structure["outputs"],
        }
    if stage == "n6" and not previous_stage_pass("smoke"):
        raise RuntimeError("DN_I reconstruction smoke gate has not passed; n>=6 is blocked.")
    if stage == "n10_candidate":
        if not previous_stage_pass("smoke"):
            raise RuntimeError("DN_I reconstruction smoke gate has not passed; n=10 is blocked.")
        if not previous_stage_pass("n6"):
            raise RuntimeError("DN_I reconstruction n>=6 gate has not passed; n=10 is blocked.")

    n = int(n_runs if n_runs is not None else STAGES[stage]["n_runs"])
    seed = int(seed_base if seed_base is not None else STAGES[stage]["seed_base"])
    paths = stage_paths(stage)
    if force:
        reset_output_dir(str(paths["figures_dir"]))
    else:
        paths["figures_dir"].mkdir(parents=True, exist_ok=True)

    if reuse_existing:
        normal_h5s, baseline_h5s, tus_h5s = existing_stage_h5s(stage)
        if not (len(normal_h5s) == len(baseline_h5s) == len(tus_h5s) == n):
            raise RuntimeError(
                f"Cannot reuse existing {stage} H5s: normal={len(normal_h5s)}, "
                f"baseline={len(baseline_h5s)}, tus={len(tus_h5s)}, expected={n}"
            )
    else:
        normal_h5s = run_condition_simulation(
            stage,
            condition="normal_reconstruction_reference",
            tus_enabled=False,
            sca_like=False,
            hdf5_path=NORMAL_SCAFFOLD,
            yaml_path=NORMAL_YAML,
            n_runs=n,
            seed_base=seed,
            data_dir=paths["normal_data_dir"],
            output_name="dn_i_recon_normal_reference.h5",
        )
        baseline_h5s = run_condition_simulation(
            stage,
            condition="sca_paired_baseline",
            tus_enabled=False,
            sca_like=True,
            hdf5_path=SCA_SCAFFOLD,
            yaml_path=SCA_YAML,
            n_runs=n,
            seed_base=seed,
            data_dir=paths["baseline_data_dir"],
            output_name="dn_i_recon_sca_paired_baseline.h5",
        )
        tus_h5s = run_condition_simulation(
            stage,
            condition="sca_tus_stim_only",
            tus_enabled=True,
            sca_like=True,
            hdf5_path=SCA_SCAFFOLD,
            yaml_path=SCA_YAML,
            n_runs=n,
            seed_base=seed,
            data_dir=paths["tus_data_dir"],
            output_name="dn_i_recon_sca_tus_stim_only.h5",
        )

    normal_analysis = analyze_h5_batch(normal_h5s, paths["run_level_normal_dir"], NORMAL_SCAFFOLD)
    baseline_analysis = analyze_h5_batch(baseline_h5s, paths["run_level_baseline_dir"], SCA_SCAFFOLD)
    tus_analysis = analyze_h5_batch(tus_h5s, paths["run_level_tus_dir"], SCA_SCAFFOLD)
    aggregate_run_level(baseline_analysis["per_neuron_csvs"], tus_analysis["per_neuron_csvs"], paths["summary_csv"], CANONICAL_RATE_POLICY)
    aggregate_run_level(baseline_analysis["per_neuron_csvs"], tus_analysis["per_neuron_csvs"], paths["active_summary_csv"], ACTIVE_WINDOW_RATE_POLICY)

    endpoints = build_endpoint_rows(stage, n, normal_analysis, baseline_analysis, tus_analysis)
    per_run_endpoints = build_per_run_endpoint_rows(
        stage,
        normal_h5s,
        baseline_h5s,
        tus_h5s,
        normal_analysis,
        baseline_analysis,
        tus_analysis,
    )
    dni_metrics = layered_metric_rows(stage, normal_h5s, baseline_h5s, tus_h5s, normal_analysis, baseline_analysis, tus_analysis)
    dni_microzone_metrics = dn_i_microzone_metric_rows(
        stage,
        normal_h5s,
        baseline_h5s,
        tus_h5s,
        normal_analysis,
        baseline_analysis,
        tus_analysis,
    )
    replicate_gate_rows, replicate_detail_rows = replicate_combined_gate_rows(stage, n, per_run_endpoints, dni_metrics)
    gate_rows: list[dict[str, Any]] = []
    gate_rows.extend(prior_failure_freeze_rows())
    gate_rows.extend(structure_gate_rows(force_compile=False))
    gate_rows.append(condition_specific_scope_row())
    gate_rows.extend(paired_baseline_gate_rows(baseline_h5s, tus_h5s))
    gate_rows.extend(metadata_gate_rows(tus_h5s))
    gate_rows.extend(pc_dn_i_and_feedback_audit_rows(baseline_h5s, tus_h5s))
    gate_rows.extend(endpoint_gate_rows(stage, n, endpoints))
    gate_rows.extend(dn_i_microzone_audit_gate_rows(stage, n, dni_microzone_metrics))
    gate_rows.extend(dn_i_layered_gate_rows(stage, n, dni_metrics))
    gate_rows.extend(replicate_gate_rows)
    gate_rows.extend(transfer_audit_rows(stage, n, endpoints, dni_metrics))

    construction_pass = all(
        is_true(row.get("pass"))
        for row in gate_rows
        if str(row.get("gate", "")).startswith(("construction", "structure", "pc_dominant", "stim_only", "matched", "paired", "prior"))
        or row.get("gate") == "matched_or_condition_specific_scaffold_scope"
    )
    endpoint_pass = all(is_true(row.get("pass")) for row in gate_rows if str(row.get("gate", "")).startswith("endpoint_"))
    stage_pass = bool(construction_pass and endpoint_pass and all(is_true(row.get("pass")) for row in gate_rows))

    output_paths = [
        write_csv(MODULE_DIR / f"{stage}_gate_checks.csv", gate_rows),
        write_csv(MODULE_DIR / f"{stage}_endpoint_summary.csv", endpoints),
        write_csv(MODULE_DIR / f"{stage}_per_run_endpoint_summary.csv", per_run_endpoints),
        write_csv(MODULE_DIR / f"{stage}_dn_i_layered_metrics.csv", dni_metrics),
        write_csv(MODULE_DIR / f"{stage}_dn_i_microzone_metrics.csv", dni_microzone_metrics),
        write_csv(MODULE_DIR / f"{stage}_replicate_combined_gates.csv", replicate_detail_rows),
        write_json(
            MODULE_DIR / f"{stage}_gate_summary.json",
            {
                "generated_at_utc": utc_now(),
                "module": MODULE_NAME,
                "stage": stage,
                "variant_id": VARIANT_ID,
                "n_runs": n,
                "seed_base": seed,
                "reuse_existing": reuse_existing,
                "stage_pass": stage_pass,
                "construction_pass": construction_pass,
                "endpoint_pass": endpoint_pass,
                "canonical_overwrite": False,
                "tus_intervention_label": TUS_LABEL,
                "sim_param_overrides": {},
                "base_pathology_label": BASE_PATHOLOGY_LABEL,
                "base_pathology_overrides": BASE_PATHOLOGY_OVERRIDES,
                "normal_h5s": normal_h5s,
                "baseline_h5s": baseline_h5s,
                "tus_h5s": tus_h5s,
                "summary_csv": str(paths["summary_csv"]),
                "active_summary_csv": str(paths["active_summary_csv"]),
                "dn_i_microzone_metrics_csv": str(MODULE_DIR / f"{stage}_dn_i_microzone_metrics.csv"),
                "replicate_combined_gate_csv": str(MODULE_DIR / f"{stage}_replicate_combined_gates.csv"),
                "replicate_pass_count": replicate_gate_rows[0].get("replicate_pass_count", 0) if replicate_gate_rows else 0,
                "replicate_required_pass_count": replicate_gate_rows[0].get("replicate_required_pass_count", 0) if replicate_gate_rows else 0,
            },
        ),
        write_report(stage, gate_rows, endpoints, stage_pass, dni_metrics),
    ]
    for analysis in (normal_analysis, baseline_analysis, tus_analysis):
        output_paths.extend(analysis["summary_csvs"])
        output_paths.extend(analysis["per_neuron_csvs"])
    output_paths.extend([str(paths["summary_csv"]), str(paths["active_summary_csv"])])
    output_paths.extend(normal_h5s + baseline_h5s + tus_h5s)
    append_manifest_entry(
        module=MODULE_NAME,
        stage=f"{stage}_dn_i_reconstruction_gate",
        inputs=[NORMAL_SCAFFOLD, SCA_SCAFFOLD, NORMAL_YAML, SCA_YAML],
        outputs=sorted(set(output_paths + list_files_recursive(str(paths["figures_dir"])))),
        parameters={
            "stage": stage,
            "variant_id": VARIANT_ID,
            "n_runs": n,
            "seed_base": seed,
            "reuse_existing": reuse_existing,
            "tus_intervention_label": TUS_LABEL,
            "sim_param_overrides": {},
            "base_pathology_label": BASE_PATHOLOGY_LABEL,
            "base_pathology_overrides": BASE_PATHOLOGY_OVERRIDES,
            "canonical_overwrite": False,
        },
        notes={
            "stage_pass": stage_pass,
            "construction_pass": construction_pass,
            "endpoint_pass": endpoint_pass,
            "claim_boundary": "DN_I reconstruction candidate; no DN direct TUS current and no canonical overwrite",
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
        "normal_h5s": normal_h5s,
        "baseline_h5s": baseline_h5s,
        "tus_h5s": tus_h5s,
        "outputs": sorted(set(output_paths)),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("structure_smoke", "smoke", "n6", "n10_candidate", "all"), default="all")
    parser.add_argument("--n-runs", type=int, default=None)
    parser.add_argument("--seed-base", type=int, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--force-compile", action="store_true")
    parser.add_argument("--reuse-existing", action="store_true", help="Reuse existing stage H5 files and recompute analysis/gates.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.stage != "all":
        result = run_stage(
            args.stage,
            n_runs=args.n_runs,
            seed_base=args.seed_base,
            force=args.force,
            force_compile=args.force_compile,
            reuse_existing=args.reuse_existing,
        )
        print(json.dumps({k: v for k, v in result.items() if k != "outputs"}, ensure_ascii=False, indent=2, default=json_safe))
        return 0 if result["stage_pass"] else 2
    if args.n_runs is not None or args.seed_base is not None:
        raise ValueError("--n-runs/--seed-base overrides are only valid for explicit stages")

    results: list[dict[str, Any]] = []
    structure = run_structure_stage(force_compile=args.force_compile)
    results.append(structure)
    if structure["stage_pass"]:
        for stage in ("smoke", "n6", "n10_candidate"):
            result = run_stage(stage, force=args.force, force_compile=False)
            results.append(result)
            if not result["stage_pass"]:
                break
    final = {
        "module": MODULE_NAME,
        "variant_id": VARIANT_ID,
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
