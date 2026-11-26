#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from dn_sca_tus.analysis.core import analyze_run
from dn_sca_tus.config import RunSpec
from dn_sca_tus.simulation.runner import run_model


ROOT = Path(__file__).resolve().parents[2]
MODEL_ID = "research.open_data_dn_tus_hypothesis_v1"
DN_E = "dn_excitatory_glutamatergic"
PROTOCOLS = {
    "enhancement": ROOT / "assets/protocols/dn_tus/mechanistic_v3/enhancement_direct_fast_v3.json",
    "suppression": ROOT / "assets/protocols/dn_tus/mechanistic_v3/suppression_local_or_tonic_v3.json",
    "biphasic": ROOT / "assets/protocols/dn_tus/mechanistic_v3/biphasic_enhancement_then_post_suppression_v3.json",
}
CONDITIONS = {
    "all-off": ("all_off", ()),
    "direct-only": ("direct_only", ()),
    "sensory-only": ("sensory_combined", ()),
    "direct-plus-sensory": ("direct_plus_sensory", ()),
    "fast-mechano-excitation-off": ("direct_only", ("fast_mechano_excitation_off",)),
    "potassium-AHP-off": ("direct_only", ("potassium_us_off",)),
    "tonic-GABA-off": ("direct_only", ("slow_tonic_gaba_off",)),
    "sensory-all-off": ("direct_plus_sensory", ("sensory_all_off",)),
    "NO-IO-off": ("direct_only", ("no_io_off",)),
}
REFERENCE_SECTIONS = (
    "channel_assets",
    "mechanism_components",
    "sensory_route_assets",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def absolutize_references(payload: dict[str, Any], source: Path) -> None:
    acoustic = payload.get("acoustic_field_asset")
    if isinstance(acoustic, dict):
        acoustic["path"] = str((source.parent / acoustic["path"]).resolve())
    for section in REFERENCE_SECTIONS:
        for reference in payload.get(section, {}).values():
            reference["path"] = str((source.parent / reference["path"]).resolve())
    sensory = payload.get("sensory_drive_asset")
    if isinstance(sensory, dict):
        sensory["path"] = str((source.parent / sensory["path"]).resolve())


def build_protocol_matrix(protocol_dir: Path) -> dict[str, dict[str, Path]]:
    protocol_dir.mkdir(parents=True, exist_ok=True)
    matrix: dict[str, dict[str, Path]] = {}
    for protocol_name, source in PROTOCOLS.items():
        base = json.loads(source.read_text(encoding="utf-8"))
        absolutize_references(base, source)
        matrix[protocol_name] = {}
        for condition, (mode, active_ablations) in CONDITIONS.items():
            payload = json.loads(json.dumps(base))
            active_ablations = list(active_ablations)
            if condition == "sensory-all-off":
                mode = "direct_only"
                active_ablations = []
            asset_dir = protocol_dir / "_ablation_assets" / protocol_name / condition
            if condition == "fast-mechano-excitation-off" and protocol_name == "enhancement":
                for cell_type, reference in payload["channel_assets"].items():
                    source_asset = Path(reference["path"])
                    asset = json.loads(source_asset.read_text(encoding="utf-8"))
                    asset["asset_id"] = f"{asset['asset_id']}__fast-off"
                    asset["mechanisms"]["fast_excitatory"]["max_conductance_ns"] = 0.0
                destination_asset = asset_dir / f"{cell_type}_fast_off.json"
                write_json(destination_asset, asset)
                reference.update(path=str(destination_asset), sha256=sha256_file(destination_asset))
            if condition == "fast-mechano-excitation-off" and protocol_name == "biphasic":
                reference = payload["mechanism_components"]["biphasic_AHP"]
                source_asset = Path(reference["path"])
                asset = json.loads(source_asset.read_text(encoding="utf-8"))
                asset["parameters"]["fast_conductance_ns"] = {
                    key: 0.0 for key in asset["parameters"]["fast_conductance_ns"]
                }
                destination_asset = asset_dir / "biphasic_fast_off.json"
                write_json(destination_asset, asset)
                reference.update(path=str(destination_asset), sha256=sha256_file(destination_asset))
                active_ablations = []
            if condition == "potassium-AHP-off" and protocol_name == "biphasic":
                reference = payload["mechanism_components"]["biphasic_AHP"]
                source_asset = Path(reference["path"])
                asset = json.loads(source_asset.read_text(encoding="utf-8"))
                asset["parameters"]["ahp_conductance_ns"] = {
                    key: 0.0 for key in asset["parameters"]["ahp_conductance_ns"]
                }
                destination_asset = asset_dir / "biphasic_ahp_off.json"
                write_json(destination_asset, asset)
                reference.update(path=str(destination_asset), sha256=sha256_file(destination_asset))
                active_ablations = []
            if condition == "tonic-GABA-off" and protocol_name == "suppression":
                reference = payload["mechanism_components"]["slow_tonic_gaba"]
                source_asset = Path(reference["path"])
                asset = json.loads(source_asset.read_text(encoding="utf-8"))
                asset["parameters"]["maximal_conductance_ns"] = {
                    key: 0.0 for key in asset["parameters"]["maximal_conductance_ns"]
                }
                destination_asset = asset_dir / "slow_tonic_gaba_off.json"
                write_json(destination_asset, asset)
                reference.update(path=str(destination_asset), sha256=sha256_file(destination_asset))
            contract = list(dict.fromkeys([*payload["ablation_contract"], *active_ablations]))
            payload["protocol_id"] = f"{base['protocol_id']}__open-data-paired__{condition}"
            payload["execution_mode"] = mode
            payload["active_ablations"] = active_ablations
            payload["ablation_contract"] = contract
            payload["matrix_metadata"] = {
                "base_protocol": str(source),
                "condition": condition,
                "paired_seed_required": True,
                "claim_boundary": "Hypothesis-only simulation; not direct DN validation.",
            }
            destination = protocol_dir / protocol_name / f"{condition}.json"
            write_json(destination, payload)
            matrix[protocol_name][condition] = destination
    return matrix


def load_manifest(path: Path) -> dict[str, Any]:
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "schema_version": 1,
        "model_id": MODEL_ID,
        "status": "running",
        "created_at_utc": utc_now(),
        "updated_at_utc": utc_now(),
        "runs": [],
    }


def run_matrix(
    *,
    output_root: Path,
    protocol_dir: Path,
    seed_base: int,
    n_runs: int,
    jobs: int,
) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=True)
    manifest_path = output_root / "open_data_n10_paired_run_manifest.json"
    manifest = load_manifest(manifest_path)
    matrix = build_protocol_matrix(protocol_dir)
    completed = {
        (row["protocol"], row["condition"]): row
        for row in manifest["runs"]
        if row.get("status") == "completed" and Path(row.get("run_dir", "")).is_dir()
    }
    pending = []
    for protocol_name, conditions in matrix.items():
        for condition, protocol_path in conditions.items():
            if (protocol_name, condition) not in completed:
                pending.append((protocol_name, condition, protocol_path))

    def execute(protocol_name: str, condition: str, protocol_path: Path) -> dict[str, Any]:
        started = time.monotonic()
        row = {
                "protocol": protocol_name,
                "condition": condition,
                "seed_base": seed_base,
                "n_runs": n_runs,
                "protocol_path": str(protocol_path),
                "protocol_sha256": sha256_file(protocol_path),
                "started_at_utc": utc_now(),
                "status": "running",
            }
        result = run_model(
            RunSpec(
                model_id=MODEL_ID,
                output_dir=output_root / "runs" / protocol_name / condition,
                n_runs=n_runs,
                seed_base=seed_base,
                stimulation_config=protocol_path,
            )
        )
        run_dir = Path(result["run_dir"])
        analyze_run(run_dir)
        row.update(
            {
                "status": "completed",
                "run_dir": str(run_dir),
                "elapsed_seconds": time.monotonic() - started,
                "completed_at_utc": utc_now(),
            }
        )
        return row

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as executor:
        futures = {}
        for protocol_name, condition, protocol_path in pending:
            key = (protocol_name, condition)
            row = {
                "protocol": protocol_name,
                "condition": condition,
                "seed_base": seed_base,
                "n_runs": n_runs,
                "protocol_path": str(protocol_path),
                "protocol_sha256": sha256_file(protocol_path),
                "started_at_utc": utc_now(),
                "status": "running",
            }
            manifest["runs"] = [
                existing
                for existing in manifest["runs"]
                if (existing.get("protocol"), existing.get("condition")) != key
            ]
            manifest["runs"].append(row)
            futures[executor.submit(execute, protocol_name, condition, protocol_path)] = key
        manifest["updated_at_utc"] = utc_now()
        write_json(manifest_path, manifest)
        for future in as_completed(futures):
            key = futures[future]
            try:
                row = future.result()
            except Exception as exc:
                row = next(
                    existing
                    for existing in manifest["runs"]
                    if (existing.get("protocol"), existing.get("condition")) == key
                )
                row.update({"status": "failed", "completed_at_utc": utc_now(), "error": f"{type(exc).__name__}: {exc}"})
                manifest["status"] = "failed"
            manifest["runs"] = [
                existing
                for existing in manifest["runs"]
                if (existing.get("protocol"), existing.get("condition")) != key
            ]
            manifest["runs"].append(row)
            manifest["updated_at_utc"] = utc_now()
            write_json(manifest_path, manifest)
    failures = [row for row in manifest["runs"] if row.get("status") != "completed"]
    if failures:
        raise RuntimeError(
            "Paired matrix has failed conditions: "
            + ", ".join(f"{row['protocol']}/{row['condition']}" for row in failures)
        )
    manifest["status"] = "completed"
    manifest["completed_at_utc"] = utc_now()
    manifest["total_simulations"] = len(PROTOCOLS) * len(CONDITIONS) * n_runs
    manifest["total_elapsed_seconds"] = sum(float(row.get("elapsed_seconds", 0.0)) for row in manifest["runs"])
    manifest["estimated_seconds_per_simulation"] = manifest["total_elapsed_seconds"] / max(
        1, manifest["total_simulations"]
    )
    write_json(manifest_path, manifest)
    return manifest


def run_index(filename: str) -> int:
    match = re.search(r"run(\d+)", filename)
    return int(match.group(1)) if match else 1


def bootstrap_ci(values: np.ndarray, seed: int = 26072899) -> tuple[float, float]:
    if values.size < 2:
        return math.nan, math.nan
    rng = np.random.default_rng(seed)
    sampled = rng.choice(values, size=(10000, values.size), replace=True).mean(axis=1)
    return float(np.quantile(sampled, 0.025)), float(np.quantile(sampled, 0.975))


def collect_effect_rows(manifest: dict[str, Any]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for record in manifest["runs"]:
        if record.get("status") != "completed":
            continue
        effects_path = Path(record["run_dir"]) / "metrics/dn_tus_effects.csv"
        effects = pd.read_csv(effects_path)
        for effect in effects.to_dict("records"):
            rows.append(
                {
                    "protocol": record["protocol"],
                    "condition": record["condition"],
                    "run_index": run_index(str(effect["file"])),
                    "seed_python": int(record["seed_base"]) + 2 * (run_index(str(effect["file"])) - 1),
                    **effect,
                }
            )
    frame = pd.DataFrame(rows)
    if frame.empty:
        raise RuntimeError("No analyzed DN-TUS effect rows were found")
    return frame


def paired_effects(frame: pd.DataFrame) -> pd.DataFrame:
    keys = ["protocol", "run_index", "population"]
    aggregate_columns = {
        "seed_python": "first",
        "pre_rate_hz": "mean",
        "during_rate_hz": "mean",
        "post_rate_hz": "mean",
        "during_delta_hz": "mean",
        "post_delta_hz": "mean",
        "during_fractional_change": "mean",
        "post_fractional_change": "mean",
    }
    frame = (
        frame.groupby(["protocol", "condition", "run_index", "population"], as_index=False)
        .agg(aggregate_columns)
    )
    baseline = frame[frame["condition"] == "all-off"][
        keys + ["during_delta_hz", "post_delta_hz"]
    ].rename(
        columns={
            "during_delta_hz": "all_off_during_delta_hz",
            "post_delta_hz": "all_off_post_delta_hz",
        }
    )
    paired = frame.merge(baseline, on=keys, how="left", validate="many_to_one")
    paired["paired_during_effect_hz"] = (
        paired["during_delta_hz"] - paired["all_off_during_delta_hz"]
    )
    paired["paired_post_effect_hz"] = paired["post_delta_hz"] - paired["all_off_post_delta_hz"]
    return paired


def summarize_mechanisms(paired: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for (protocol, condition, population), group in paired.groupby(
        ["protocol", "condition", "population"], sort=True
    ):
        during = group["paired_during_effect_hz"].to_numpy(dtype=float)
        post = group["paired_post_effect_hz"].to_numpy(dtype=float)
        during_ci = bootstrap_ci(during)
        post_ci = bootstrap_ci(post)
        rows.append(
            {
                "protocol": protocol,
                "condition": condition,
                "population": population,
                "paired_seed_count": int(len(group)),
                "mean_paired_during_effect_hz": float(np.mean(during)),
                "during_ci95_lower_hz": during_ci[0],
                "during_ci95_upper_hz": during_ci[1],
                "mean_paired_post_effect_hz": float(np.mean(post)),
                "post_ci95_lower_hz": post_ci[0],
                "post_ci95_upper_hz": post_ci[1],
            }
        )
    return pd.DataFrame(rows)


def target_reduction(summary: pd.DataFrame, protocol: str, ablation: str, window: str, sign: int) -> float:
    subset = summary[(summary.protocol == protocol) & (summary.population == DN_E)]
    direct = subset[subset.condition == "direct-only"]
    ablated = subset[subset.condition == ablation]
    if direct.empty or ablated.empty:
        return math.nan
    direct_value = sign * float(direct.iloc[0][f"mean_paired_{window}_effect_hz"])
    ablated_value = sign * float(ablated.iloc[0][f"mean_paired_{window}_effect_hz"])
    if direct_value <= 0:
        return math.nan
    return 1.0 - ablated_value / direct_value


def build_open_data_priors(output_root: Path) -> tuple[Path, Path]:
    source = ROOT / "research/open_data_v3/derived/open_tfus_session_response_priors.csv"
    frame = pd.read_csv(source)
    frame = frame[frame["qc_pass_for_descriptive_prior"].astype(bool)].copy()
    denominator = frame["median_baseline_rate_hz"].abs().clip(lower=0.1)
    frame["during_fractional_change"] = frame["median_during_delta_hz"] / denominator
    frame["post_fractional_change"] = frame["median_early_post_delta_hz"] / denominator
    animal = (
        frame.groupby(["subject_id", "unit_cell_class"], dropna=False)[
            ["during_fractional_change", "post_fractional_change"]
        ]
        .median()
        .reset_index()
    )
    loao_rows = []
    subjects = sorted(str(value) for value in animal["subject_id"].dropna().unique())
    for held_out in subjects:
        training = animal[animal["subject_id"].astype(str) != held_out]
        for cell_class, group in training.groupby("unit_cell_class", dropna=False):
            loao_rows.append(
                {
                    "held_out_subject_id": held_out,
                    "unit_cell_class": cell_class,
                    "training_animal_count": int(group["subject_id"].nunique()),
                    "training_median_during_fractional_change": float(group["during_fractional_change"].median()),
                    "training_median_post_fractional_change": float(group["post_fractional_change"].median()),
                }
            )
    loao_path = output_root / "open_data_leave_one_animal_out.csv"
    pd.DataFrame(loao_rows).to_csv(loao_path, index=False)
    classes = {}
    for cell_class, group in animal.groupby("unit_cell_class", dropna=False):
        during = group["during_fractional_change"].to_numpy(dtype=float)
        post = group["post_fractional_change"].to_numpy(dtype=float)
        classes[str(cell_class)] = {
            "animal_count": int(group["subject_id"].nunique()),
            "median_during_fractional_change": float(np.median(during)),
            "p05_during_fractional_change": float(np.quantile(during, 0.05)),
            "p95_during_fractional_change": float(np.quantile(during, 0.95)),
            "median_post_fractional_change": float(np.median(post)),
            "p05_post_fractional_change": float(np.quantile(post, 0.05)),
            "p95_post_fractional_change": float(np.quantile(post, 0.95)),
        }
    prior_path = output_root / "dimensionless_dn_transfer_prior.json"
    write_json(
        prior_path,
        {
            "schema_version": 1,
            "status": "hypothesis_only",
            "source": str(source),
            "statistical_unit": "animal after within-animal session aggregation",
            "normalization": "session median delta divided by abs baseline rate, floor 0.1 Hz",
            "classes": classes,
            "forbidden_transfers": [
                "RSU or FSU identity to DN subtype identity",
                "S1 or POm absolute current amplitude to DN",
                "cross-region expression or firing prior as direct DN ultrasound evidence",
            ],
        },
    )
    return loao_path, prior_path


def write_reports(output_root: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    frame = collect_effect_rows(manifest)
    paired = paired_effects(frame)
    paired_path = output_root / "open_data_n10_mechanism_effects.csv"
    paired.to_csv(paired_path, index=False)
    summary = summarize_mechanisms(paired)
    summary_path = output_root / "open_data_n10_mechanism_summary.csv"
    summary.to_csv(summary_path, index=False)
    loao_path, prior_path = build_open_data_priors(output_root)

    dn = summary[summary.population == DN_E].set_index(["protocol", "condition"])
    def value(protocol: str, condition: str, column: str) -> float:
        try:
            return float(dn.loc[(protocol, condition), column])
        except KeyError:
            return math.nan

    sensory_ratios = {}
    for protocol in PROTOCOLS:
        direct = abs(value(protocol, "direct-only", "mean_paired_during_effect_hz"))
        sensory = abs(value(protocol, "sensory-only", "mean_paired_during_effect_hz"))
        sensory_ratios[protocol] = sensory / direct if direct > 0 else math.nan
    confound_path = output_root / "sensory_confound_prior.json"
    write_json(
        confound_path,
        {
            "schema_version": 1,
            "status": "hypothesis_only",
            "comparison": "paired sensory-only versus direct-only DN_E during effect",
            "sensory_to_direct_absolute_ratio": sensory_ratios,
            "interpretation": "Simulation route decomposition only; open datasets do not isolate direct DN from sensory pathways.",
        },
    )

    reductions = {
        "enhancement_fast": target_reduction(summary, "enhancement", "fast-mechano-excitation-off", "during", 1),
        "suppression_tonic_gaba": target_reduction(summary, "suppression", "tonic-GABA-off", "during", -1),
        "biphasic_fast": target_reduction(summary, "biphasic", "fast-mechano-excitation-off", "during", 1),
        "biphasic_potassium_ahp": target_reduction(summary, "biphasic", "potassium-AHP-off", "post", -1),
    }
    direct_checks = {
        "enhancement_during_ci_above_zero": value("enhancement", "direct-only", "during_ci95_lower_hz") > 0,
        "suppression_during_ci_below_zero": value("suppression", "direct-only", "during_ci95_upper_hz") < 0,
        "biphasic_during_ci_above_zero": value("biphasic", "direct-only", "during_ci95_lower_hz") > 0,
        "biphasic_post_ci_below_zero": value("biphasic", "direct-only", "post_ci95_upper_hz") < 0,
    }
    ablation_checks = {
        name: bool(np.isfinite(reduction) and reduction >= 0.5)
        for name, reduction in reductions.items()
    }
    sensory_checks = {
        protocol: bool(np.isfinite(ratio) and ratio < 1.0)
        for protocol, ratio in sensory_ratios.items()
    }
    report_path = output_root / "open_data_mechanism_ablation_report.md"
    lines = [
        "# Open-data-constrained DN-TUS paired mechanism report",
        "",
        f"Generated: {utc_now()}",
        "",
        "This report is hypothesis-only simulation evidence. It does not validate a direct DN ultrasound mechanism.",
        "",
        "## Paired direction checks",
        "",
    ]
    lines.extend(f"- {name}: `{passed}`" for name, passed in direct_checks.items())
    lines.extend(["", "## Mechanism ablation reductions", ""])
    lines.extend(
        f"- {name}: `{reduction:.3f}`; >=50% gate `{ablation_checks[name]}`"
        for name, reduction in reductions.items()
    )
    lines.extend(["", "## Sensory competition", ""])
    lines.extend(
        f"- {protocol}: sensory/direct absolute ratio `{ratio:.3f}`; direct-dominant `{sensory_checks[protocol]}`"
        for protocol, ratio in sensory_ratios.items()
    )
    lines.extend(
        [
            "",
            "## Evidence boundary",
            "",
            "- Statistical pairing unit: identical simulation seed across conditions.",
            "- Open-data transfer prior: dimensionless, animal-aggregated, cross-region descriptive prior.",
            "- Formal DN_E, DN_I_local and DN_I_NO direct-ultrasound evidence remains absent.",
            "- Formal acoustic targeting, off-focus validation, blockade experiments and SCA efficacy remain blocked.",
        ]
    )
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    external_gate_path = ROOT / "research/open_data_v4_disambiguation/derived/direct_sensory_disambiguation_gate.json"
    external_gate = (
        json.loads(external_gate_path.read_text(encoding="utf-8"))
        if external_gate_path.is_file()
        else None
    )
    web_inventory_path = ROOT / "research/open_data_v5_goal/derived/web_evidence_inventory.json"
    web_audit_path = ROOT / "research/open_data_v5_goal/derived/web_evidence_manual_audit.csv"
    web_inventory = (
        json.loads(web_inventory_path.read_text(encoding="utf-8"))
        if web_inventory_path.is_file()
        else None
    )
    identifiability_path = ROOT / "research/open_data_v5_goal/derived/dn_tus_mechanism_identifiability.json"
    identifiability = (
        json.loads(identifiability_path.read_text(encoding="utf-8"))
        if identifiability_path.is_file()
        else None
    )
    lcn_auditory_path = ROOT / "research/open_data_v6_lcn_convergent/derived/lcn_auditory_convergent_evidence.json"
    lcn_auditory = (
        json.loads(lcn_auditory_path.read_text(encoding="utf-8"))
        if lcn_auditory_path.is_file()
        else None
    )
    cerebellar_cortex_path = ROOT / "research/open_data_v7_cerebellar_cortex_direct/derived/cerebellar_cortex_direct_evidence.json"
    cerebellar_cortex = (
        json.loads(cerebellar_cortex_path.read_text(encoding="utf-8"))
        if cerebellar_cortex_path.is_file()
        else None
    )
    data_availability_path = ROOT / "research/open_data_v7_cerebellar_cortex_direct/derived/dn_tus_data_availability_gate.json"
    data_availability = (
        json.loads(data_availability_path.read_text(encoding="utf-8"))
        if data_availability_path.is_file()
        else None
    )
    rat_skull_acoustics_path = ROOT / "research/open_data_v8_rat_skull_acoustics/derived/rat_skull_acoustic_prior.json"
    rat_skull_acoustics = (
        json.loads(rat_skull_acoustics_path.read_text(encoding="utf-8"))
        if rat_skull_acoustics_path.is_file()
        else None
    )
    rat_skull_sonogenetic_path = ROOT / "research/open_data_v35_rat_skull_sonogenetic_acoustics/derived/rat_skull_sonogenetic_acoustic_evidence.json"
    rat_skull_sonogenetic = (
        json.loads(rat_skull_sonogenetic_path.read_text(encoding="utf-8"))
        if rat_skull_sonogenetic_path.is_file()
        else None
    )
    safety_reproduction_path = ROOT / "research/open_data_v36_safety_reproduction/derived/safety_reproduction_audit.json"
    safety_reproduction = (
        json.loads(safety_reproduction_path.read_text(encoding="utf-8"))
        if safety_reproduction_path.is_file()
        else None
    )
    formal_temperature_provenance_path = ROOT / "research/open_data_v37_formal_temperature_provenance/derived/formal_temperature_provenance_audit.json"
    formal_temperature_provenance = (
        json.loads(formal_temperature_provenance_path.read_text(encoding="utf-8"))
        if formal_temperature_provenance_path.is_file()
        else None
    )
    formal_acoustic_provenance_path = ROOT / "research/open_data_v38_formal_acoustic_provenance/derived/formal_acoustic_provenance_audit.json"
    formal_acoustic_provenance = (
        json.loads(formal_acoustic_provenance_path.read_text(encoding="utf-8"))
        if formal_acoustic_provenance_path.is_file()
        else None
    )
    formal_local_dose_provenance_path = ROOT / "research/open_data_v39_evidence_pack_local_dose_provenance/derived/formal_local_dose_provenance_audit.json"
    formal_local_dose_provenance = (
        json.loads(formal_local_dose_provenance_path.read_text(encoding="utf-8"))
        if formal_local_dose_provenance_path.is_file()
        else None
    )
    cerebellar_thermal_behavior_path = ROOT / "research/open_data_v40_cerebellar_thermal_behavior/derived/cerebellar_thermal_behavior_evidence.json"
    cerebellar_thermal_behavior = (
        json.loads(cerebellar_thermal_behavior_path.read_text(encoding="utf-8"))
        if cerebellar_thermal_behavior_path.is_file()
        else None
    )
    local_dose_asset_registry_path = ROOT / "research/open_data_v41_local_dose_asset_registry/derived/local_dose_asset_registry_audit.json"
    local_dose_asset_registry = (
        json.loads(local_dose_asset_registry_path.read_text(encoding="utf-8"))
        if local_dose_asset_registry_path.is_file()
        else None
    )
    cerebellar_protocol_resolution_path = ROOT / "research/open_data_v42_cerebellar_protocol_resolution/derived/cerebellar_protocol_resolution_audit.json"
    cerebellar_protocol_resolution = (
        json.loads(cerebellar_protocol_resolution_path.read_text(encoding="utf-8"))
        if cerebellar_protocol_resolution_path.is_file()
        else None
    )
    cerebellar_cortex_dcn_2026_path = ROOT / "research/open_data_v43_cerebellar_cortex_dcn_2026/derived/cerebellar_cortex_dcn_2026_evidence.json"
    cerebellar_cortex_dcn_2026 = (
        json.loads(cerebellar_cortex_dcn_2026_path.read_text(encoding="utf-8"))
        if cerebellar_cortex_dcn_2026_path.is_file()
        else None
    )
    cerebellar_figure_trends_path = ROOT / "research/open_data_v44_cerebellar_figure_trends/derived/cerebellar_figure_trend_evidence.json"
    cerebellar_figure_trends = (
        json.loads(cerebellar_figure_trends_path.read_text(encoding="utf-8"))
        if cerebellar_figure_trends_path.is_file()
        else None
    )
    cerebellar_author_request_path = ROOT / "research/open_data_v45_cerebellar_author_data_request/derived/cerebellar_author_data_request_evidence.json"
    cerebellar_author_request = (
        json.loads(cerebellar_author_request_path.read_text(encoding="utf-8"))
        if cerebellar_author_request_path.is_file()
        else None
    )
    v1_deaf_direct_response_path = ROOT / "research/open_data_v46_v1_deaf_direct_response/derived/v1_deaf_direct_response_evidence.json"
    v1_deaf_direct_response = (
        json.loads(v1_deaf_direct_response_path.read_text(encoding="utf-8"))
        if v1_deaf_direct_response_path.is_file()
        else None
    )
    s1_pom_final_access_path = ROOT / "research/open_data_v47_s1_pom_final_access/derived/s1_pom_final_access_evidence.json"
    s1_pom_final_access = (
        json.loads(s1_pom_final_access_path.read_text(encoding="utf-8"))
        if s1_pom_final_access_path.is_file()
        else None
    )
    lcn_version_repository_refresh_path = ROOT / "research/open_data_v48_lcn_version_repository_refresh/derived/lcn_version_repository_refresh_evidence.json"
    lcn_version_repository_refresh = (
        json.loads(lcn_version_repository_refresh_path.read_text(encoding="utf-8"))
        if lcn_version_repository_refresh_path.is_file()
        else None
    )
    drg_somatosensory_mechanism_path = ROOT / "research/open_data_v49_drg_somatosensory_mechanism/derived/drg_somatosensory_mechanism_evidence.json"
    drg_somatosensory_mechanism = (
        json.loads(drg_somatosensory_mechanism_path.read_text(encoding="utf-8"))
        if drg_somatosensory_mechanism_path.is_file()
        else None
    )
    human_dcn_targeting_design_path = ROOT / "research/open_data_v50_human_dcn_targeting_design/derived/human_dcn_targeting_design_evidence.json"
    human_dcn_targeting_design = (
        json.loads(human_dcn_targeting_design_path.read_text(encoding="utf-8"))
        if human_dcn_targeting_design_path.is_file()
        else None
    )
    formal_navigation_provenance_path = ROOT / "research/open_data_v51_formal_navigation_provenance/derived/formal_navigation_provenance_audit.json"
    formal_navigation_provenance = (
        json.loads(formal_navigation_provenance_path.read_text(encoding="utf-8"))
        if formal_navigation_provenance_path.is_file()
        else None
    )
    navigation_shifted_field_gate_path = ROOT / "research/open_data_v52_navigation_shifted_field_gate/derived/navigation_shifted_field_gate_audit.json"
    navigation_shifted_field_gate = (
        json.loads(navigation_shifted_field_gate_path.read_text(encoding="utf-8"))
        if navigation_shifted_field_gate_path.is_file()
        else None
    )
    rat_dn_anatomy_asset_path = ROOT / "research/open_data_v53_rat_dn_anatomy_assets/derived/rat_dn_anatomy_asset_audit.json"
    rat_dn_anatomy_asset = (
        json.loads(rat_dn_anatomy_asset_path.read_text(encoding="utf-8"))
        if rat_dn_anatomy_asset_path.is_file()
        else None
    )
    ratlas_crossmodal_pc_proxy_path = ROOT / "research/open_data_v54_ratlas_crossmodal_pc_proxy/derived/ratlas_crossmodal_pc_proxy_audit.json"
    ratlas_crossmodal_pc_proxy = (
        json.loads(ratlas_crossmodal_pc_proxy_path.read_text(encoding="utf-8"))
        if ratlas_crossmodal_pc_proxy_path.is_file()
        else None
    )
    fischer_ratlas_registration_path = ROOT / "research/open_data_v55_fischer_ratlas_registration/derived/fischer_ratlas_registration_feasibility_audit.json"
    fischer_ratlas_registration = (
        json.loads(fischer_ratlas_registration_path.read_text(encoding="utf-8"))
        if fischer_ratlas_registration_path.is_file()
        else None
    )
    whs_purkinje_spatial_proxy_path = ROOT / "research/open_data_v56_purkinje_spatial_assets/derived/whs_purkinje_spatial_proxy_audit.json"
    whs_purkinje_spatial_proxy = (
        json.loads(whs_purkinje_spatial_proxy_path.read_text(encoding="utf-8"))
        if whs_purkinje_spatial_proxy_path.is_file()
        else None
    )
    whs_rat_pv_histology_path = ROOT / "research/open_data_v57_whs_purkinje_histology/derived/whs_rat_pv_histology_audit.json"
    whs_rat_pv_histology = (
        json.loads(whs_rat_pv_histology_path.read_text(encoding="utf-8"))
        if whs_rat_pv_histology_path.is_file()
        else None
    )
    whs_v4_coordinate_pilot_path = ROOT / "research/open_data_v58_whs_v4_coordinate_pilot/derived/whs_v4_coordinate_reprocessing_pilot.json"
    whs_v4_coordinate_pilot = (
        json.loads(whs_v4_coordinate_pilot_path.read_text(encoding="utf-8"))
        if whs_v4_coordinate_pilot_path.is_file()
        else None
    )
    whs_v4_section_mapping_path = ROOT / "research/open_data_v59_whs_v4_section_mapping/derived/whs_v4_section_mapping_audit.json"
    whs_v4_section_mapping = (
        json.loads(whs_v4_section_mapping_path.read_text(encoding="utf-8"))
        if whs_v4_section_mapping_path.is_file()
        else None
    )
    whs_v4_multi_animal_pv_path = ROOT / "research/open_data_v60_whs_v4_multi_animal_pv/derived/whs_v4_multi_animal_pv_audit.json"
    whs_v4_multi_animal_pv = (
        json.loads(whs_v4_multi_animal_pv_path.read_text(encoding="utf-8"))
        if whs_v4_multi_animal_pv_path.is_file()
        else None
    )
    purkinje_identity_open_data_path = ROOT / "research/open_data_v61_purkinje_identity_search/derived/purkinje_identity_open_data_audit.json"
    purkinje_identity_open_data = (
        json.loads(purkinje_identity_open_data_path.read_text(encoding="utf-8"))
        if purkinje_identity_open_data_path.is_file()
        else None
    )
    skull_vibration_control_path = ROOT / "research/open_data_v63_skull_vibration_control/derived/skull_vibration_control_evidence.json"
    skull_vibration_control = (
        json.loads(skull_vibration_control_path.read_text(encoding="utf-8"))
        if skull_vibration_control_path.is_file()
        else None
    )
    clean_mouse_access_recovery_path = ROOT / "research/open_data_v64_clean_mouse_access_recovery/derived/clean_mouse_access_recovery_evidence.json"
    clean_mouse_access_recovery = (
        json.loads(clean_mouse_access_recovery_path.read_text(encoding="utf-8"))
        if clean_mouse_access_recovery_path.is_file()
        else None
    )
    deaf_motor_control_path = ROOT / "research/open_data_v65_deaf_motor_control/derived/deaf_motor_control_evidence.json"
    deaf_motor_control = (
        json.loads(deaf_motor_control_path.read_text(encoding="utf-8"))
        if deaf_motor_control_path.is_file()
        else None
    )
    vestibular_coablation_path = ROOT / "research/open_data_v66_vestibular_coablation/derived/vestibular_coablation_evidence.json"
    vestibular_coablation = (
        json.loads(vestibular_coablation_path.read_text(encoding="utf-8"))
        if vestibular_coablation_path.is_file()
        else None
    )
    vestibular_specific_control_design_path = ROOT / "research/open_data_v67_vestibular_specific_control_design/derived/vestibular_specific_control_design_evidence.json"
    vestibular_specific_control_design = (
        json.loads(vestibular_specific_control_design_path.read_text(encoding="utf-8"))
        if vestibular_specific_control_design_path.is_file()
        else None
    )
    nociceptive_fiber_control_path = ROOT / "research/open_data_v68_nociceptive_fiber_control/derived/nociceptive_fiber_control_evidence.json"
    nociceptive_fiber_control = (
        json.loads(nociceptive_fiber_control_path.read_text(encoding="utf-8"))
        if nociceptive_fiber_control_path.is_file()
        else None
    )
    direct_dn_repository_audit_path = ROOT / "research/open_data_v69_direct_dn_repository_audit/derived/direct_dn_repository_audit.json"
    direct_dn_repository_audit = (
        json.loads(direct_dn_repository_audit_path.read_text(encoding="utf-8"))
        if direct_dn_repository_audit_path.is_file()
        else None
    )
    lcn_author_data_request_path = ROOT / "research/open_data_v70_lcn_author_data_request/derived/lcn_author_data_request_evidence.json"
    lcn_author_data_request = (
        json.loads(lcn_author_data_request_path.read_text(encoding="utf-8"))
        if lcn_author_data_request_path.is_file()
        else None
    )
    dcn_modeling_code_path = ROOT / "research/open_data_v71_dcn_modeling_code_audit/derived/dcn_modeling_code_evidence.json"
    dcn_modeling_code = (
        json.loads(dcn_modeling_code_path.read_text(encoding="utf-8"))
        if dcn_modeling_code_path.is_file()
        else None
    )
    ataxia_cn_path = ROOT / "research/open_data_v9_ataxia_cn_signatures/derived/ataxia_cn_state_constraints.json"
    ataxia_cn = (
        json.loads(ataxia_cn_path.read_text(encoding="utf-8"))
        if ataxia_cn_path.is_file()
        else None
    )
    sca_audit_path = ROOT / "results/sca_state_audit_v1/sca_state_open_data_audit.json"
    sca_audit = (
        json.loads(sca_audit_path.read_text(encoding="utf-8"))
        if sca_audit_path.is_file()
        else None
    )
    sca_state_contract_path = ROOT / "research/open_data_v10_sca_state_hypotheses/derived/sca_state_hypothesis_contract.json"
    sca_state_contract = (
        json.loads(sca_state_contract_path.read_text(encoding="utf-8"))
        if sca_state_contract_path.is_file()
        else None
    )
    sca_state_hypothesis_path = ROOT / "results/sca_state_hypothesis_v1/state_hypothesis_audit.json"
    sca_state_hypothesis = (
        json.loads(sca_state_hypothesis_path.read_text(encoding="utf-8"))
        if sca_state_hypothesis_path.is_file()
        else None
    )
    sca_tus_bridge_path = ROOT / "research/open_data_v10_sca_state_hypotheses/derived/sca_dn_tus_state_bridge_gate.json"
    sca_tus_bridge = (
        json.loads(sca_tus_bridge_path.read_text(encoding="utf-8"))
        if sca_tus_bridge_path.is_file()
        else None
    )
    sca_tus_bridge_requirements_path = ROOT / "research/open_data_v10_sca_state_hypotheses/derived/sca_dn_tus_state_bridge_requirements.md"
    inhibitory_subtype_path = ROOT / "research/open_data_v11_dn_inhibitory_subtypes/derived/dn_inhibitory_subtype_evidence.json"
    inhibitory_subtype_download_audit_path = ROOT / "research/open_data_v11_dn_inhibitory_subtypes/metadata/download_attempt_audit.json"
    inhibitory_subtype = (
        json.loads(inhibitory_subtype_path.read_text(encoding="utf-8"))
        if inhibitory_subtype_path.is_file()
        else None
    )
    sca_dn_subtype_gap_path = ROOT / "research/open_data_v12_sca_dn_subtypes/derived/sca_dn_subtype_gap_evidence.json"
    sca_dn_subtype_gap = (
        json.loads(sca_dn_subtype_gap_path.read_text(encoding="utf-8"))
        if sca_dn_subtype_gap_path.is_file()
        else None
    )
    pc_dcn_timing_audit_path = ROOT / "research/open_data_v13_pc_dcn_timing/derived/pc_dcn_timing_probe_audit.json"
    pc_dcn_timing_audit = (
        json.loads(pc_dcn_timing_audit_path.read_text(encoding="utf-8"))
        if pc_dcn_timing_audit_path.is_file()
        else None
    )
    full_network_timing_audit_path = ROOT / "research/open_data_v14_full_network_timing/derived/full_network_timing_audit.json"
    full_network_timing_audit = (
        json.loads(full_network_timing_audit_path.read_text(encoding="utf-8"))
        if full_network_timing_audit_path.is_file()
        else None
    )
    common_input_control_audit_path = ROOT / "research/open_data_v15_pc_dn_common_input_controls/derived/common_input_control_audit.json"
    common_input_control_audit = (
        json.loads(common_input_control_audit_path.read_text(encoding="utf-8"))
        if common_input_control_audit_path.is_file()
        else None
    )
    corrected_common_input_control_audit_path = ROOT / "research/open_data_v16_pc_dn_common_input_controls_corrected/derived/common_input_control_audit.json"
    corrected_common_input_control_audit = (
        json.loads(corrected_common_input_control_audit_path.read_text(encoding="utf-8"))
        if corrected_common_input_control_audit_path.is_file()
        else None
    )
    pc_dn_source_silencing_audit_path = ROOT / "research/open_data_v17_pc_dn_source_silencing/derived/source_silencing_audit.json"
    pc_dn_source_silencing_audit = (
        json.loads(pc_dn_source_silencing_audit_path.read_text(encoding="utf-8"))
        if pc_dn_source_silencing_audit_path.is_file()
        else None
    )
    experimental_pc_dn_intervention_path = ROOT / "research/open_data_v18_experimental_pc_dn_intervention/derived/experimental_pc_dn_intervention_evidence.json"
    experimental_pc_dn_intervention = (
        json.loads(experimental_pc_dn_intervention_path.read_text(encoding="utf-8"))
        if experimental_pc_dn_intervention_path.is_file()
        else None
    )
    direct_vs_sensory_control_path = ROOT / "research/open_data_v19_direct_vs_sensory_controls/derived/direct_vs_sensory_control_evidence.json"
    direct_vs_sensory_control = (
        json.loads(direct_vs_sensory_control_path.read_text(encoding="utf-8"))
        if direct_vs_sensory_control_path.is_file()
        else None
    )
    animal_obus_psd_path = ROOT / "research/open_data_v20_animal_ultrasound_electrophysiology/derived/animal_obus_psd_evidence.json"
    animal_obus_psd = (
        json.loads(animal_obus_psd_path.read_text(encoding="utf-8"))
        if animal_obus_psd_path.is_file()
        else None
    )
    direct_cellular_mechanism_path = ROOT / "research/open_data_v21_direct_cellular_mechanisms/derived/direct_cellular_mechanism_evidence.json"
    direct_cellular_mechanism = (
        json.loads(direct_cellular_mechanism_path.read_text(encoding="utf-8"))
        if direct_cellular_mechanism_path.is_file()
        else None
    )
    dn_intrinsic_mechanism_path = ROOT / "research/open_data_v22_dn_intrinsic_inhibitory_mechanisms/derived/dn_intrinsic_mechanism_evidence.json"
    dn_intrinsic_mechanism = (
        json.loads(dn_intrinsic_mechanism_path.read_text(encoding="utf-8"))
        if dn_intrinsic_mechanism_path.is_file()
        else None
    )
    dn_ahp_gaba_mechanism_path = ROOT / "research/open_data_v23_dn_ahp_gaba_mechanisms/derived/dn_ahp_gaba_mechanism_evidence.json"
    dn_ahp_gaba_mechanism = (
        json.loads(dn_ahp_gaba_mechanism_path.read_text(encoding="utf-8"))
        if dn_ahp_gaba_mechanism_path.is_file()
        else None
    )
    sca1_disease_state_path = ROOT / "research/open_data_v24_sca1_disease_state/derived/sca1_disease_state_evidence.json"
    sca1_disease_state = (
        json.loads(sca1_disease_state_path.read_text(encoding="utf-8"))
        if sca1_disease_state_path.is_file()
        else None
    )
    sca1_dcn_cell_resolved_access_path = ROOT / "research/open_data_v25_sca1_cell_resolved/derived/sca1_dcn_cell_resolved_access_evidence.json"
    sca1_dcn_cell_resolved_access = (
        json.loads(sca1_dcn_cell_resolved_access_path.read_text(encoding="utf-8"))
        if sca1_dcn_cell_resolved_access_path.is_file()
        else None
    )
    sca1_dcn_celltype_trend_path = ROOT / "research/open_data_v26_sca1_dcn_celltype_trends/derived/sca1_dcn_celltype_trend_evidence.json"
    sca1_dcn_celltype_trend = (
        json.loads(sca1_dcn_celltype_trend_path.read_text(encoding="utf-8"))
        if sca1_dcn_celltype_trend_path.is_file()
        else None
    )
    sca1_dcn_h5ad_mirror_search_path = ROOT / "research/open_data_v27_sca1_dcn_h5ad_mirror_search/derived/sca1_dcn_h5ad_mirror_search_evidence.json"
    sca1_dcn_h5ad_mirror_search = (
        json.loads(sca1_dcn_h5ad_mirror_search_path.read_text(encoding="utf-8"))
        if sca1_dcn_h5ad_mirror_search_path.is_file()
        else None
    )
    sca1_dcn_animal_pseudobulk_path = ROOT / "research/open_data_v28_sca1_dcn_animal_pseudobulk/derived/sca1_dcn_animal_pseudobulk_evidence.json"
    sca1_dcn_animal_pseudobulk = (
        json.loads(sca1_dcn_animal_pseudobulk_path.read_text(encoding="utf-8"))
        if sca1_dcn_animal_pseudobulk_path.is_file()
        else None
    )
    cerebellar_tus_2026_update_path = ROOT / "research/open_data_v29_2026_cerebellar_tus_update/derived/cerebellar_tus_2026_update_evidence.json"
    cerebellar_tus_2026_update = (
        json.loads(cerebellar_tus_2026_update_path.read_text(encoding="utf-8"))
        if cerebellar_tus_2026_update_path.is_file()
        else None
    )
    sca1_metadata_correction_path = ROOT / "research/open_data_v30_sca1_metadata_correction/derived/sca1_metadata_correction_evidence.json"
    sca1_metadata_correction = (
        json.loads(sca1_metadata_correction_path.read_text(encoding="utf-8"))
        if sca1_metadata_correction_path.is_file()
        else None
    )
    sca1_dcn_coarse_identity_path = ROOT / "research/open_data_v31_sca1_dcn_coarse_identity/derived/sca1_dcn_coarse_identity_evidence.json"
    sca1_dcn_coarse_identity = (
        json.loads(sca1_dcn_coarse_identity_path.read_text(encoding="utf-8"))
        if sca1_dcn_coarse_identity_path.is_file()
        else None
    )
    mouse_biphasic_deaf_path = ROOT / "research/open_data_v32_mouse_biphasic_eeg/derived/mouse_biphasic_and_deaf_control_evidence.json"
    mouse_biphasic_deaf = (
        json.loads(mouse_biphasic_deaf_path.read_text(encoding="utf-8"))
        if mouse_biphasic_deaf_path.is_file()
        else None
    )
    s1_pom_bidirectional_path = ROOT / "research/open_data_v33_s1_pom_bidirectional/derived/s1_pom_bidirectional_access_evidence.json"
    s1_pom_bidirectional = (
        json.loads(s1_pom_bidirectional_path.read_text(encoding="utf-8"))
        if s1_pom_bidirectional_path.is_file()
        else None
    )
    s1_pom_live_repository_path = ROOT / "research/open_data_v33_s1_pom_bidirectional/derived/s1_pom_live_repository_audit.json"
    s1_pom_live_repository = (
        json.loads(s1_pom_live_repository_path.read_text(encoding="utf-8"))
        if s1_pom_live_repository_path.is_file()
        else None
    )
    s1_artifact_control_path = ROOT / "research/open_data_v34_s1_artifact_controls/derived/s1_artifact_control_evidence.json"
    s1_artifact_control = (
        json.loads(s1_artifact_control_path.read_text(encoding="utf-8"))
        if s1_artifact_control_path.is_file()
        else None
    )
    readiness = {
        "schema_version": 1,
        "model_id": MODEL_ID,
        "status": "blocked",
        "formal_candidate_ready": False,
        "simulation_matrix_complete": all(row.get("status") == "completed" for row in manifest["runs"]),
        "paired_seed_count": int(manifest["runs"][0]["n_runs"]) if manifest["runs"] else 0,
        "simulation_checks": {
            **direct_checks,
            **{f"ablation_{key}_at_least_50_percent": value for key, value in ablation_checks.items()},
            **{f"sensory_less_than_direct_{key}": value for key, value in sensory_checks.items()},
        },
        "blockers": [
            "No Tier-A direct ultrasound data for DN_E, DN_I_local or DN_I_NO.",
            "No formal skull-aware DN-selective acoustic field.",
            "The 2026 CC-BY human DCN targeting framework adds individualized-anatomy and 1/3-mm navigation-sensitivity requirements, but provides only MNI-template figures without raw 3D fields, masks, hydrophone calibration, convergence, numeric temperature fields or rat-compatible DN/PC selectivity; it remains a design prior only.",
            "Formal DN acoustic fields now require licensed protocol-matched navigation evidence, quantified uncertainty no greater than 1 mm, hashed plus/minus 1 mm and plus/minus 3 mm shifted-field audits, preserved DN coverage and PC selectivity in the worst 1 mm condition, and explicit 3 mm failure-mode characterization; no current real field satisfies this navigation provenance gate.",
            "Navigation sensitivity summaries are no longer sufficient: formal fields require file-backed HDF5 shifted fields for every preregistered 1 mm and 3 mm direction, matching file and solver-run hashes, full-physics resimulation rather than array rolling, recalculated DN/PC/safety metrics, and an audited 3 mm stop-or-reposition rule; only a synthetic software-validation fixture currently passes this v52 structure.",
            "The CC-BY Fischer-344 atlas now provides hash- and CRC-verified bilateral dentate, interposed and fastigial masks, but it is an atlas-space ex-vivo anatomy prior; no same-animal CT/MRI registration, Purkinje-cell-layer mask, CT-HU material calibration or Fischer-to-skull coordinate transform is available, so it cannot be promoted to a formal DN/PC acoustic anatomy.",
            "Ratlas-LH file licensing is now resolved as CC-BY-NC-SA-4.0, and its common-grid MRI/micro-CT geometry plus cerebellar molecular/granule labels provide a stronger research PC off-target region proxy; however the distributed data are population templates, no HU calibration phantom was used, no explicit Purkinje-cell-layer or DN label exists, and no validated Fischer-to-Ratlas transform is available, so formal anatomy and direct-DN optimization remain blocked.",
            "The preregistered held-out Fischer-to-Ratlas whole-brain affine fit is geometrically feasible, but transferred dentate labels overlap the broad Ratlas labels 4/5 PC-region proxy by more than 99% in the final fit. This is a DN-versus-PC spatial-identifiability failure, not a transform-optimization target: DN/PC labels were excluded from fitting and the transform must not be retuned to reduce overlap. The research-only transferred DN prior, ambiguous Fischer license metadata, missing independent landmarks and missing subject-specific registration keep formal readiness and direct-DN parameter optimization closed.",
            "The CC-BY WHS SD v4.01 atlas provides a stronger research-only cerebellar cortical off-target proxy: after a preregistered whole-brain-only Fischer-to-WHS affine fit, held-out DN labels overlap the WHS molecular cerebellar layer by only about 2.1% and 5.7%. This resolves the v55 broad-region overlap only at research-proxy level. WHS label 4 is not a Purkinje-cell soma layer, label 5 leaves the deep cerebellum unspecified, the transferred DN remains cross-atlas rather than subject-specific, and no skull CT is paired to these masks; formal DN/PC anatomy and direct-DN optimization remain blocked.",
            "Four open Sprague-Dawley parvalbumin histology animals now provide real object tables, segmentation outputs and WHS v4 VisuAlign anchoring files. However, the released object tables were quantified against WHS Rat v2 while the newer anchoring targets WHS v4, and PV-positive objects are abundant in both cerebellar labels 4 and 5 with no Purkinje-specific morphology or co-label. Cross-version reuse is forbidden; the raw images must be reprocessed in WHS v4 and independently classified before any Purkinje soma-layer mask can be claimed.",
            "Public rat-skull hydrophone evidence is aggregate-only; raw pressure scans remain available upon request.",
            "The open 1 MHz rat hippocampal sonogenetic study provides hydrophone, MI and temperature sanity checks but no public raw pressure matrix, numeric skull transmission table, CT registration, DN/PC masks or native DN response.",
            "The v35 safety reproduction validates the MI formula and reported thermal trend, but candidate temperature remains unidentified; suppression has the highest nominal per-train exposure index and requires direct thermometry before any safety claim.",
            "Formal acoustic temperature values now require measured-in-situ or validated-bioheat provenance, SHA-256, protocol matching and a reusable license; no current DN field satisfies this provenance contract.",
            "Formal acoustic fields now require reusable licenses, protocol-matched hydrophone calibration within 10%, a real k-Wave backend/version, field-generation and convergence hashes, and a raw-field hash matching the condition; current research assets do not satisfy this package.",
            "Formal evidence-pack local dose now requires hashed and protocol-matched pressure and temperature evidence, reusable licenses, pressure uncertainty, calibration error within 10%, and MI consistency; no current DN evidence pack satisfies this record-level provenance chain.",
            "The July 23, 2026 CC-BY cerebellar-target dataset provides hash-verified ex-vivo thermal and animal behavior tables, but lacks exact acoustic protocol, local pressure, in-vivo thermometry, DN-resolved recording and sensory controls; one behavior condition also contains an inconsistent animal ID, so it remains trend-only.",
            "Formal local-dose hashes must now resolve to manifest-level files with matching protocol IDs and reusable licenses; modeled fields must reference an acoustic audit with open formal provenance and registered-field gates. The current v38 audit remains closed and cannot enter DN54.",
            "The v40 Mendeley version history is resolved and a technically similar dual-frequency HIFU/USAE publication was identified, but no repository/DOI relation or author overlap verifies provenance. Its acoustic parameters cannot be transferred to the cerebellar experiment, whose species, groups and local dose remain unresolved.",
            "The official supplement for the 2026 rat cerebellar cortex-versus-DCN study is now downloaded and shows sham electrode-vibration artifacts, GsMTx4 target injections and figure-level EXC/PIR examples, but no open raw trials, DN subtype recordings, local dose, auditory control or somatosensory control. The 10-kHz remote hippocampal inhibition trend cannot define a DN suppression window.",
            "Official main figures add hash-verified aggregate remote hippocampal response types, cortex-versus-DCN GsMTx4 directions, distributed cFos, LFP/PAC and acute 4-AP seizure suppression trends. They still lack DN-subtype recordings, animal-level raw data, sensory isolation and normal-health-cost measurements, so no DN parameter transfer or optimization is allowed.",
            "The 2025 bioRxiv preprint, 2025 EMBC proceeding and 2026 journal article are now resolved as a strongly supported study family, and a verified corresponding-author contact plus structured data-request draft exists. The request has not been sent and no raw files or reusable license have been received, so this acquisition route cannot satisfy any formal data gate.",
            "A 2026 CC-BY V1 two-photon study uses surgical deafening and ABR to support sparse direct cellular responses and cell-type-dependent auditory contamination. It has no DN recording, somatosensory-matched arm, animal-level raw traces or measured in-vivo thermometry, so it cannot define a direct DN parameter window.",
            "The final 2026 S1-POm tactile-pathway study and official supplement support parameter-dependent bidirectional sensory modulation and characterize a 3-10 Hz dead-rat recording artifact. DANDI 001877 remains Invalid with zero assets, and filtering the recording artifact does not exclude auditory or living peripheral somatosensory routes.",
            "No paired DN-focus versus off-focus animal matrix.",
            "No DN mechanism-specific pharmacological or genetic blockade.",
            "No independent animal replication.",
            "No paired disease-animal TUS efficacy evidence.",
            "The historical SCA scaffold resembles a nondegenerative regularized ataxia signature and cannot represent pause-prone SCA1.",
            "The two disease-state mappings pass only preregistered simulation direction checks; neither has animal-level model validation or TUS efficacy data.",
            "Disease-state models use a legacy single DN_I class and cannot receive the three-subtype DN-TUS protocols until a zero-ultrasound normal V2 bridge passes.",
            "Cell-level normal GSE160471 data reproduce five inhibitory transcriptomic types and support only a candidate i1/DN_I_NO identity prior; projection identity is unverified, DN_I_local remains non-unique and neither inhibitory subtype has disease-state parameters.",
            "The GSE160471 matrix is available only for normal pooled-mouse transcriptomic identity audit; it cannot fit animal-level, functional-current, firing or ultrasound-response parameters.",
            "GSE215336 is whole-cerebellum Purkinje/glial SCA1 data and is not accepted as anatomical deep-nuclei inhibitory-subtype disease evidence.",
            "A CC0 normal anesthetized-rat PC-DCN dataset constrains inhibitory timing only; it contains neither SCA, inhibitory-subtype identity nor ultrasound exposure.",
            "No identity-resolved SCA DN_I_NO/DN_I_local dataset or joint disease PC-DN raw recording was verified in the v12 multi-source search.",
            "The frozen normal V2 PC-to-DN_E timing probe failed its source-defined 0-5 ms event-locked compatibility gate; coarse mean-rate suppression cannot substitute for this failure.",
            "The frozen full-network all-off analysis detects event-locked structure, but its positive 2-5 ms effect conflicts with the negative normal PC-to-DCN inhibitory constraint and cannot rescue timing compatibility.",
            "The v15 common-input control is invalid because its 5000 ms circular-shift duration mismatched the authoritative 4250 ms worker duration.",
            "Corrected 4250 ms time-shift and degree-matched PC-identity controls show that the event association is indistinguishable from both null models; common network-state confounding remains unresolved.",
            "A same-seed zero-ultrasound model ablation confirms gross PC-to-DN_E inhibitory rate causality and burst stabilization, but does not identify millisecond pause/rebound transfer or experimental causality.",
            "Experimental PC-intervention/CN-recording studies support the inhibitory pathway direction and state-dependent rebound only at aggregate level; no open trial-level spike/event dataset permits parameter fitting.",
            "An open paired human TUS dataset reproduces auditory/peripheral-control ambiguity, but it has no DN recording and no isolated somatosensory-only arm; auditory and somatosensory routes remain unresolved for DN.",
            "Open CC0 mouse cortical OBUS PSD files reproduce a pressure-stratified 43-Hz response trend, but provide processed spectra only, omit raw control recordings, have ambiguous animal identifiers and contain no DN cells.",
            "Open CC-BY peripheral-neuron data show partial Piezo2 dependence of FUS excitation and residual Piezo2-independent responses; this is a non-DN mechanism competitor and cannot calibrate DN parameters.",
            "OpenNeuro ds005688 supports a non-DN animal biphasic timing trend, but its CC0 metadata conflict with restrictive README terms and it contains no auditory, somatosensory-isolation or DN arm; raw fitting remains prohibited.",
            "A mouse V1 study published on March 19, 2026 reports sparse pressure-dependent responses after deafening, showing auditory input is not necessary for all cortical responses; its raw data are request-only, no somatosensory-isolation arm exists and no DN cells were recorded.",
            "The June 26, 2026 S1-POm bidirectional study declares tFUS with and without hindpaw tactile input plus CaMKII/PV/SST tagging, but DANDI 001877 currently has zero assets and invalid status; legacy DANDI 001200 lacks resolvable per-unit optotag identity.",
            "The August 1, 2026 live repository audit found no non-empty validated DANDI 001877 assets and no alternate repository verified to contain animal-level raw traces with auditory and somatosensory controls.",
            "The FENS 2026 rat S1 artifact-control study reports a 6-ms potential reproduced by visual-cortex, earbar and sound controls but not tail stimulation; this strengthens the non-target vibration/auditory competitor and does not provide direct DN data or public trial-level traces.",
            "The closest LCN/AUD/sham network study has no public trial-level EEG and no direct DN recording.",
            "Direct cerebellar cortical GrC/PC evidence has no DN cells and no public cell-level dataset for formal calibration.",
        ],
        "artifacts": [
            str(paired_path),
            str(summary_path),
            str(report_path),
            str(loao_path),
            str(prior_path),
            str(confound_path),
            *([str(external_gate_path)] if external_gate is not None else []),
            *([str(web_inventory_path)] if web_inventory is not None else []),
            *([str(web_audit_path)] if web_audit_path.is_file() else []),
            *([str(identifiability_path)] if identifiability is not None else []),
            *([str(lcn_auditory_path)] if lcn_auditory is not None else []),
            *([str(cerebellar_cortex_path)] if cerebellar_cortex is not None else []),
            *([str(data_availability_path)] if data_availability is not None else []),
            *([str(rat_skull_acoustics_path)] if rat_skull_acoustics is not None else []),
            *([str(rat_skull_sonogenetic_path)] if rat_skull_sonogenetic is not None else []),
            *([str(safety_reproduction_path)] if safety_reproduction is not None else []),
            *([str(formal_temperature_provenance_path)] if formal_temperature_provenance is not None else []),
            *([str(formal_acoustic_provenance_path)] if formal_acoustic_provenance is not None else []),
            *([str(formal_local_dose_provenance_path)] if formal_local_dose_provenance is not None else []),
            *([str(cerebellar_thermal_behavior_path)] if cerebellar_thermal_behavior is not None else []),
            *([str(local_dose_asset_registry_path)] if local_dose_asset_registry is not None else []),
            *([str(cerebellar_protocol_resolution_path)] if cerebellar_protocol_resolution is not None else []),
            *([str(cerebellar_cortex_dcn_2026_path)] if cerebellar_cortex_dcn_2026 is not None else []),
            *([str(cerebellar_figure_trends_path)] if cerebellar_figure_trends is not None else []),
            *([str(cerebellar_author_request_path)] if cerebellar_author_request is not None else []),
            *([str(v1_deaf_direct_response_path)] if v1_deaf_direct_response is not None else []),
            *([str(s1_pom_final_access_path)] if s1_pom_final_access is not None else []),
            *([str(lcn_version_repository_refresh_path)] if lcn_version_repository_refresh is not None else []),
            *([str(drg_somatosensory_mechanism_path)] if drg_somatosensory_mechanism is not None else []),
            *([str(human_dcn_targeting_design_path)] if human_dcn_targeting_design is not None else []),
            *([str(formal_navigation_provenance_path)] if formal_navigation_provenance is not None else []),
            *([str(navigation_shifted_field_gate_path)] if navigation_shifted_field_gate is not None else []),
            *([str(rat_dn_anatomy_asset_path)] if rat_dn_anatomy_asset is not None else []),
            *([str(ratlas_crossmodal_pc_proxy_path)] if ratlas_crossmodal_pc_proxy is not None else []),
            *([str(fischer_ratlas_registration_path)] if fischer_ratlas_registration is not None else []),
            *([str(whs_purkinje_spatial_proxy_path)] if whs_purkinje_spatial_proxy is not None else []),
            *([str(whs_rat_pv_histology_path)] if whs_rat_pv_histology is not None else []),
            *([str(whs_v4_coordinate_pilot_path)] if whs_v4_coordinate_pilot is not None else []),
            *([str(whs_v4_section_mapping_path)] if whs_v4_section_mapping is not None else []),
            *([str(whs_v4_multi_animal_pv_path)] if whs_v4_multi_animal_pv is not None else []),
            *([str(purkinje_identity_open_data_path)] if purkinje_identity_open_data is not None else []),
            *([str(skull_vibration_control_path)] if skull_vibration_control is not None else []),
            *([str(clean_mouse_access_recovery_path)] if clean_mouse_access_recovery is not None else []),
            *([str(deaf_motor_control_path)] if deaf_motor_control is not None else []),
            *([str(vestibular_coablation_path)] if vestibular_coablation is not None else []),
            *([str(vestibular_specific_control_design_path)] if vestibular_specific_control_design is not None else []),
            *([str(nociceptive_fiber_control_path)] if nociceptive_fiber_control is not None else []),
            *([str(direct_dn_repository_audit_path)] if direct_dn_repository_audit is not None else []),
            *([str(lcn_author_data_request_path)] if lcn_author_data_request is not None else []),
            *([str(dcn_modeling_code_path)] if dcn_modeling_code is not None else []),
            *([str(ataxia_cn_path)] if ataxia_cn is not None else []),
            *([str(sca_audit_path)] if sca_audit is not None else []),
            *([str(sca_state_contract_path)] if sca_state_contract is not None else []),
            *([str(sca_state_hypothesis_path)] if sca_state_hypothesis is not None else []),
            *([str(sca_tus_bridge_path)] if sca_tus_bridge is not None else []),
            *([str(sca_tus_bridge_requirements_path)] if sca_tus_bridge_requirements_path.is_file() else []),
            *([str(inhibitory_subtype_path)] if inhibitory_subtype is not None else []),
            *([str(inhibitory_subtype_download_audit_path)] if inhibitory_subtype_download_audit_path.is_file() else []),
            *([str(sca_dn_subtype_gap_path)] if sca_dn_subtype_gap is not None else []),
            *([str(pc_dcn_timing_audit_path)] if pc_dcn_timing_audit is not None else []),
            *([str(full_network_timing_audit_path)] if full_network_timing_audit is not None else []),
            *([str(common_input_control_audit_path)] if common_input_control_audit is not None else []),
            *([str(corrected_common_input_control_audit_path)] if corrected_common_input_control_audit is not None else []),
            *([str(pc_dn_source_silencing_audit_path)] if pc_dn_source_silencing_audit is not None else []),
            *([str(experimental_pc_dn_intervention_path)] if experimental_pc_dn_intervention is not None else []),
            *([str(direct_vs_sensory_control_path)] if direct_vs_sensory_control is not None else []),
            *([str(animal_obus_psd_path)] if animal_obus_psd is not None else []),
            *([str(direct_cellular_mechanism_path)] if direct_cellular_mechanism is not None else []),
            *([str(dn_intrinsic_mechanism_path)] if dn_intrinsic_mechanism is not None else []),
            *([str(dn_ahp_gaba_mechanism_path)] if dn_ahp_gaba_mechanism is not None else []),
            *([str(sca1_disease_state_path)] if sca1_disease_state is not None else []),
            *([str(sca1_dcn_cell_resolved_access_path)] if sca1_dcn_cell_resolved_access is not None else []),
            *([str(sca1_dcn_celltype_trend_path)] if sca1_dcn_celltype_trend is not None else []),
            *([str(sca1_dcn_h5ad_mirror_search_path)] if sca1_dcn_h5ad_mirror_search is not None else []),
            *([str(sca1_dcn_animal_pseudobulk_path)] if sca1_dcn_animal_pseudobulk is not None else []),
            *([str(cerebellar_tus_2026_update_path)] if cerebellar_tus_2026_update is not None else []),
            *([str(sca1_metadata_correction_path)] if sca1_metadata_correction is not None else []),
            *([str(sca1_dcn_coarse_identity_path)] if sca1_dcn_coarse_identity is not None else []),
            *([str(mouse_biphasic_deaf_path)] if mouse_biphasic_deaf is not None else []),
            *([str(s1_pom_bidirectional_path)] if s1_pom_bidirectional is not None else []),
            *([str(s1_pom_live_repository_path)] if s1_pom_live_repository is not None else []),
            *([str(s1_artifact_control_path)] if s1_artifact_control is not None else []),
        ],
        "external_route_disambiguation": external_gate,
        "web_evidence_audit": {
            "verified_direct_dn_dataset_count": web_inventory.get("verified_direct_dn_dataset_count", 0),
            "direct_dn_optimization_allowed": web_inventory.get("direct_dn_optimization_allowed", False),
            "audit_counts": web_inventory.get("audit_counts", {}),
            "source_asset": str(web_inventory_path),
            "manual_audit_asset": str(web_audit_path) if web_audit_path.is_file() else None,
        }
        if web_inventory is not None
        else None,
        "mechanism_identifiability": identifiability,
        "lcn_auditory_network_evidence": lcn_auditory,
        "cerebellar_cortex_cellular_evidence": cerebellar_cortex,
        "data_availability_gate": data_availability,
        "rat_skull_acoustic_prior": rat_skull_acoustics,
        "rat_skull_sonogenetic_acoustic_evidence": rat_skull_sonogenetic,
        "safety_reproduction_audit": safety_reproduction,
        "formal_temperature_provenance_audit": formal_temperature_provenance,
        "formal_acoustic_provenance_audit": formal_acoustic_provenance,
        "formal_local_dose_provenance_audit": formal_local_dose_provenance,
        "cerebellar_thermal_behavior_evidence": cerebellar_thermal_behavior,
        "local_dose_asset_registry_audit": local_dose_asset_registry,
        "cerebellar_protocol_resolution_audit": cerebellar_protocol_resolution,
        "cerebellar_cortex_dcn_2026_evidence": cerebellar_cortex_dcn_2026,
        "cerebellar_figure_trend_evidence": cerebellar_figure_trends,
        "cerebellar_author_data_request_evidence": cerebellar_author_request,
        "v1_deaf_direct_response_evidence": v1_deaf_direct_response,
        "s1_pom_final_access_evidence": s1_pom_final_access,
        "lcn_version_repository_refresh_evidence": lcn_version_repository_refresh,
        "drg_somatosensory_mechanism_evidence": drg_somatosensory_mechanism,
        "human_dcn_targeting_design_evidence": human_dcn_targeting_design,
        "formal_navigation_provenance_audit": formal_navigation_provenance,
        "navigation_shifted_field_gate_audit": navigation_shifted_field_gate,
        "rat_dn_anatomy_asset_audit": rat_dn_anatomy_asset,
        "ratlas_crossmodal_pc_proxy_audit": ratlas_crossmodal_pc_proxy,
        "fischer_ratlas_registration_feasibility_audit": fischer_ratlas_registration,
        "whs_purkinje_spatial_proxy_audit": whs_purkinje_spatial_proxy,
        "whs_rat_pv_histology_audit": whs_rat_pv_histology,
        "whs_v4_coordinate_reprocessing_pilot": whs_v4_coordinate_pilot,
        "whs_v4_section_mapping_audit": whs_v4_section_mapping,
        "whs_v4_multi_animal_pv_audit": whs_v4_multi_animal_pv,
        "purkinje_identity_open_data_audit": purkinje_identity_open_data,
        "skull_vibration_control_evidence": skull_vibration_control,
        "clean_mouse_access_recovery_evidence": clean_mouse_access_recovery,
        "deaf_motor_control_evidence": deaf_motor_control,
        "vestibular_coablation_evidence": vestibular_coablation,
        "vestibular_specific_control_design_evidence": vestibular_specific_control_design,
        "nociceptive_fiber_control_evidence": nociceptive_fiber_control,
        "direct_dn_repository_audit": direct_dn_repository_audit,
        "lcn_author_data_request_evidence": lcn_author_data_request,
        "dcn_modeling_code_evidence": dcn_modeling_code,
        "ataxia_cn_state_constraints": ataxia_cn,
        "historical_sca_open_data_audit": sca_audit,
        "sca_state_hypothesis_contract": sca_state_contract,
        "sca_state_hypothesis_audit": sca_state_hypothesis,
        "sca_dn_tus_state_bridge_gate": sca_tus_bridge,
        "dn_inhibitory_subtype_evidence": inhibitory_subtype,
        "sca_dn_subtype_gap_evidence": sca_dn_subtype_gap,
        "pc_dcn_timing_implementation_audit": pc_dcn_timing_audit,
        "full_network_timing_audit": full_network_timing_audit,
        "pc_dn_common_input_control_audit": common_input_control_audit,
        "corrected_pc_dn_common_input_control_audit": corrected_common_input_control_audit,
        "pc_dn_source_silencing_audit": pc_dn_source_silencing_audit,
        "experimental_pc_dn_intervention_evidence": experimental_pc_dn_intervention,
        "direct_vs_sensory_control_evidence": direct_vs_sensory_control,
        "animal_obus_psd_evidence": animal_obus_psd,
        "direct_cellular_mechanism_evidence": direct_cellular_mechanism,
        "dn_intrinsic_mechanism_evidence": dn_intrinsic_mechanism,
        "dn_ahp_gaba_mechanism_evidence": dn_ahp_gaba_mechanism,
        "sca1_disease_state_evidence": sca1_disease_state,
        "sca1_dcn_cell_resolved_access_evidence": sca1_dcn_cell_resolved_access,
        "sca1_dcn_celltype_trend_evidence": sca1_dcn_celltype_trend,
        "sca1_dcn_h5ad_mirror_search_evidence": sca1_dcn_h5ad_mirror_search,
        "sca1_dcn_animal_pseudobulk_evidence": sca1_dcn_animal_pseudobulk,
        "cerebellar_tus_2026_update_evidence": cerebellar_tus_2026_update,
        "sca1_metadata_correction_evidence": sca1_metadata_correction,
        "sca1_dcn_coarse_identity_evidence": sca1_dcn_coarse_identity,
        "mouse_biphasic_and_deaf_control_evidence": mouse_biphasic_deaf,
        "s1_pom_bidirectional_access_evidence": s1_pom_bidirectional,
        "s1_pom_live_repository_audit": s1_pom_live_repository,
        "s1_artifact_control_evidence": s1_artifact_control,
        "direct_dn_optimization_allowed": False,
        "state_dependent_tus_mechanism_matrix_allowed": False,
        "sca_tus_efficacy_testing_allowed": False,
    }
    readiness_path = output_root / "open_data_hypothesis_v1_readiness.json"
    write_json(readiness_path, readiness)
    return readiness


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("pilot", "full", "analyze"), required=True)
    parser.add_argument(
        "--output-root",
        type=Path,
        default=ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired",
    )
    parser.add_argument(
        "--protocol-dir",
        type=Path,
        default=ROOT / "research/open_data_v3/derived/open_data_hypothesis_v1_protocol_matrix",
    )
    parser.add_argument("--seed-base", type=int, default=26072800)
    parser.add_argument("--jobs", type=int, default=1)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_root = args.output_root.expanduser().resolve()
    manifest_path = output_root / "open_data_n10_paired_run_manifest.json"
    if args.phase == "analyze":
        manifest = load_manifest(manifest_path)
    else:
        n_runs = 1 if args.phase == "pilot" else 10
        manifest = run_matrix(
            output_root=output_root,
            protocol_dir=args.protocol_dir.expanduser().resolve(),
            seed_base=args.seed_base,
            n_runs=n_runs,
            jobs=args.jobs,
        )
    readiness = write_reports(output_root, manifest)
    print(json.dumps({"manifest": str(manifest_path), "readiness": readiness}, indent=2))
    return 0


if __name__ == "__main__":
    exit_code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(exit_code)
