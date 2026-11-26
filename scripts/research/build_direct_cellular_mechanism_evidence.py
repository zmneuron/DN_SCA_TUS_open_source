#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact, spearmanr


ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "research/open_data_v21_direct_cellular_mechanisms"
RAW_ROOT = SOURCE_ROOT / "raw/zenodo_6513059"
CONTRACT_PATH = SOURCE_ROOT / "derived/direct_cellular_mechanism_contract.json"
ZENODO_PATH = SOURCE_ROOT / "metadata/zenodo_6513059.json"
DEFAULT_OUTPUT = SOURCE_ROOT / "derived"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def bootstrap_median(values: np.ndarray, seed: int) -> tuple[float, float]:
    values = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(values), size=(20000, len(values)))
    medians = np.median(values[indices], axis=1)
    low, high = np.quantile(medians, [0.025, 0.975])
    return float(low), float(high)


def bootstrap_median_ratio(
    numerator: np.ndarray, denominator: np.ndarray, seed: int
) -> tuple[float, float]:
    numerator = np.asarray(numerator, dtype=float)
    denominator = np.asarray(denominator, dtype=float)
    rng = np.random.default_rng(seed)
    numerator_indices = rng.integers(0, len(numerator), size=(20000, len(numerator)))
    denominator_indices = rng.integers(0, len(denominator), size=(20000, len(denominator)))
    ratios = np.median(numerator[numerator_indices], axis=1) / np.median(
        denominator[denominator_indices], axis=1
    )
    low, high = np.quantile(ratios, [0.025, 0.975])
    return float(low), float(high)


def numeric_columns(path: Path) -> pd.DataFrame:
    return pd.read_excel(path, header=None)


def verify_downloads() -> dict[str, Any]:
    zenodo = json.loads(ZENODO_PATH.read_text(encoding="utf-8"))
    failures = []
    files = {}
    for item in zenodo["files"]:
        path = RAW_ROOT / item["key"]
        if not path.is_file():
            failures.append({"file": item["key"], "reason": "missing"})
            continue
        actual_md5 = md5(path)
        expected_md5 = item["checksum"].split(":", 1)[-1]
        if actual_md5 != expected_md5:
            failures.append({"file": item["key"], "expected_md5": expected_md5, "actual_md5": actual_md5})
        files[str(path.relative_to(ROOT))] = {
            "sha256": sha256(path),
            "md5": actual_md5,
            "size_bytes": path.stat().st_size,
        }
    if failures:
        raise ValueError({"zenodo_hash_failures": failures})
    return {
        "dataset_doi": "10.5281/zenodo.6513059",
        "concept_doi": "10.5281/zenodo.6513058",
        "license": zenodo["metadata"]["license"]["id"],
        "resource_type": zenodo["metadata"]["resource_type"]["type"],
        "file_count": len(files),
        "files": files,
        "official_md5_manifest_verified": True,
    }


def load_thresholds(filename: str) -> tuple[np.ndarray, np.ndarray]:
    frame = numeric_columns(RAW_ROOT / filename)
    control = np.concatenate(
        [
            pd.to_numeric(frame.iloc[2:, 0], errors="coerce").dropna().to_numpy(dtype=float),
            pd.to_numeric(frame.iloc[2:, 1], errors="coerce").dropna().to_numpy(dtype=float),
        ]
    )
    knockout = np.concatenate(
        [
            pd.to_numeric(frame.iloc[2:, 3], errors="coerce").dropna().to_numpy(dtype=float),
            pd.to_numeric(frame.iloc[2:, 4], errors="coerce").dropna().to_numpy(dtype=float),
        ]
    )
    return control, knockout


def build_source_analysis() -> dict[str, Any]:
    control_threshold, knockout_threshold = load_thresholds("Figure 6E.xlsx")
    control_median = float(np.median(control_threshold))
    knockout_median = float(np.median(knockout_threshold))
    threshold_ratio = knockout_threshold / np.median(control_threshold)
    ratio_ci = bootstrap_median_ratio(knockout_threshold, control_threshold, 20260731)
    control_latency = numeric_columns(RAW_ROOT / "Figure 5B.xlsx")
    latency_difference = (
        pd.to_numeric(control_latency.iloc[:, 1], errors="coerce")
        - pd.to_numeric(control_latency.iloc[:, 0], errors="coerce")
    ).dropna().to_numpy(dtype=float)
    latency_ci = bootstrap_median(latency_difference, 20260732)
    dose = numeric_columns(RAW_ROOT / "Figure 1I.xlsx")
    energy = pd.to_numeric(dose.iloc[:, 0], errors="coerce")
    probability = pd.to_numeric(dose.iloc[:, 1], errors="coerce")
    valid_dose = energy.notna() & probability.notna()
    dose_correlation = spearmanr(energy[valid_dose], probability[valid_dose])
    fisher = fisher_exact([[83, 5], [67, 14]])
    temperature = numeric_columns(RAW_ROOT / "Figure S2.xlsx").iloc[2:, 1:].apply(
        pd.to_numeric, errors="coerce"
    ).to_numpy(dtype=float)
    return {
        "threshold_analysis": {
            "endpoint": "FUS sonication energy threshold per fiber",
            "control_fiber_count": int(len(control_threshold)),
            "piezo2_perturbed_fiber_count": int(len(knockout_threshold)),
            "control_median_nj": control_median,
            "piezo2_perturbed_median_nj": knockout_median,
            "median_threshold_ratio_perturbed_over_control": float(knockout_median / control_median),
            "bootstrap_95_ci_for_perturbed_median_nj": list(bootstrap_median(knockout_threshold, 20260733)),
            "bootstrap_95_ci_for_median_ratio": list(ratio_ci),
            "published_e50_control_nj": 158.5,
            "published_e50_piezo2_perturbed_nj": 447.5,
            "published_e50_ratio": 447.5 / 158.5,
            "fiber_level_not_animal_level": True,
        },
        "responder_analysis": {
            "control_responders": 83,
            "control_nonresponders": 5,
            "piezo2_perturbed_responders": 67,
            "piezo2_perturbed_nonresponders": 14,
            "control_response_fraction": 83 / 88,
            "piezo2_perturbed_response_fraction": 67 / 81,
            "response_fraction_difference": 67 / 81 - 83 / 88,
            "fisher_exact_p": float(fisher.pvalue),
            "interpretation": "Piezo2 perturbation reduces but does not eliminate FUS-sensitive fibers, supporting partial mechanism dependence rather than a complete mechanism identity.",
        },
        "latency_analysis": {
            "paired_fiber_count": int(len(latency_difference)),
            "fus_minus_electrical_latency_median_ms": float(np.median(latency_difference)),
            "fus_minus_electrical_latency_mean_ms": float(np.mean(latency_difference)),
            "bootstrap_95_ci_for_median_ms": list(latency_ci),
            "positive_difference_count": int(np.sum(latency_difference > 0)),
            "interpretation": "Millisecond-scale delayed FUS responses are compatible with upstream mechanosensitive-channel recruitment, but latency is not a DN-specific endpoint.",
        },
        "dose_trend_analysis": {
            "parameter_set_count": int(valid_dose.sum()),
            "spearman_rho_energy_probability": float(dose_correlation.statistic),
            "spearman_p": float(dose_correlation.pvalue),
            "direction": "positive",
            "parameter_fit_used": False,
        },
        "thermal_source_data_audit": {
            "source_table": "Figure S2.xlsx",
            "reported_value_unit": "paper-defined temperature change scale",
            "maximum_source_value": float(np.nanmax(temperature)),
            "interpretation": "Retain as the paper's thermal-control source table; do not transfer this value to the DN acoustic safety gate.",
        },
    }


def build_evidence() -> dict[str, Any]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_source_data_inspection":
        raise ValueError("v21 contract must be frozen before source-data inspection")
    download = verify_downloads()
    analysis = build_source_analysis()
    github = json.loads((SOURCE_ROOT / "metadata/github_FUSPiezo2.json").read_text(encoding="utf-8"))
    return {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "open_peripheral_cellular_piezo2_blockade_supports_partial_direct_mechanism_without_dn_data",
        "evidence_class": "aggregate_source_data_mechanism_blockade_non_dn",
        "contract": contract,
        "source": {
            "title": "Focused ultrasound excites action potentials in mammalian peripheral neurons in part through the mechanically gated ion channel PIEZO2",
            "publication_doi": "10.1073/pnas.2115821119",
            "pmcid": "PMC9173751",
            "dataset_doi": "10.5281/zenodo.6513059",
            "experimental_system": "mouse peripheral mechanosensory afferents and nerve trunks",
            "direct_dn_recording": False,
            "dn_subtype_identity": False,
            "source_data_is_aggregate_or_derived": True,
            "raw_time_domain_spike_traces": False,
            "animal_level_identity_in_source_tables": False,
        },
        "download_audit": download,
        "source_analysis": analysis,
        "provenance_audit": {
            "github_repository": github.get("html_url"),
            "github_license_declared": github.get("license") is not None,
            "github_archive_retained": False,
            "decision": "Only the Zenodo CC-BY source-data files are retained; the GitHub mirror was not retained because its repository metadata declares no license.",
        },
        "mechanism_decision": {
            "piezo2_dependent_peripheral_fus_excitation_supported": True,
            "piezo2_is_sole_fus_mechanism_supported": False,
            "piezo2_independent_residual_excitation_supported": True,
            "fast_excitation_trend_supported": True,
            "post_stimulus_suppression_identified": False,
            "direct_dn_fast_excitation_identified": False,
            "dn_e_dn_i_local_dn_i_no_data_present": False,
            "auditory_somatosensory_pathway_excluded_for_dn": False,
            "raw_dn_parameter_fit_allowed": False,
            "direct_dn_optimization_allowed": False,
            "state_dependent_tus_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "cross_model_concordance": {
            "normal_v2_fast_excitation_prior_qualitatively_concordant": True,
            "v17_source_silencing_magnitude_calibration_allowed": False,
            "piezo2_result_replaces_dn_trpc6_prior": False,
            "interpretation": "Peripheral Piezo2 data strengthen a generic fast mechanosensitive-excitation competitor, but do not identify the molecular transducer in DN and cannot calibrate the normal V2 DN model.",
        },
        "required_next_validation": [
            "Obtain direct DN_E/DN_I_local/DN_I_NO recordings with sham, auditory-matched and somatosensory-matched ultrasound conditions.",
            "Test DN-relevant mechanosensitive and thermosensitive perturbations without copying peripheral-neuron parameters.",
            "Record during and post windows separately to distinguish fast excitation from delayed adaptation or suppression.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    evidence = build_evidence()
    (output_dir / "direct_cellular_mechanism_evidence.json").write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(evidence, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
