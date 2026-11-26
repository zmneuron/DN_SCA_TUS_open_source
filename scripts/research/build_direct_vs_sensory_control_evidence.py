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


ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "research/open_data_v19_direct_vs_sensory_controls"
CONTRACT_PATH = SOURCE_ROOT / "derived/direct_vs_sensory_search_contract.json"
RADBOUD_ROOT = SOURCE_ROOT / "raw/radboud"
DEFAULT_OUTPUT = SOURCE_ROOT / "derived"

RADBOUD_FILES = {
    "Experiment_I_Dataset.xlsx": "bf0ade70ab5fd805b5772d4d341cd0922f8f82a1594243ef52fe75f79b4d93f4",
    "Experiment_I_Agg.xlsx": "d44d3ad47c46b2a6bca12a565d108106a4e6543766b899d5c564c380403978a5",
    "Experiment_II_Dataset.xlsx": "1e282fb60bf24494755878b266ee060ddfeb5b2cceb9e022c11c92e17fc0b809",
    "Experiment_II_Agg.xlsx": "c1d88c7dada086bc4e542d9ec148a7830aee1f68cbc88163c272deaee2e57344",
    "Experiment_II_Masking_1.xlsx": "fc217b6fc8bdb01925be60a5c665fe5c187d557741cc20eb9b613d32c64f9593",
    "Experiment_II_Masking_2.xlsx": "c785c587dc4f6ba290390f46d524fb9880c38cb78499f393f10c43de39d98dcc",
    "Experiment_III_Dataset.xlsx": "32ff3165206082b4236511d8e65bfcfc49fa6683de2c42cad29816b20f86b81a",
    "Experiment_III_MSO.xlsx": "a437d9e962b1d5b2bdd87f4023a668c02d926e751cd17bdf12dc7027d87914ad",
    "Experiment_IV_Dataset.xlsx": "d4c67109ddfa36a48ed2b0101e950c1de5543e675e70cb7caf7b1790e0f77ae0",
    "Experiment_IV_Agg.xlsx": "a977910b4556a9d4c8997ae9e508de589beba766fdde302a64c54f70b5b21404",
}

STUDIES = [
    {
        "study_id": "kop2024_radboud",
        "doi": "10.7554/eLife.88762",
        "dataset_doi": "10.34973/jh6z-yh31",
        "title": "Auditory confounds can drive online effects of transcranial ultrasonic stimulation in humans",
        "evidence_class": "B",
        "species": "human",
        "raw_data_downloaded": True,
        "direct_dn_recording": False,
        "auditory_control": "sound-only sham and auditory masking; active-control TUS",
        "somatosensory_control": "active-control TUS approximates peripheral exposure but no isolated somatosensory-only arm",
        "decision": "Use for auditory-confound and control-design trend validation only; never as DN evidence.",
    },
    {
        "study_id": "guo2018_cochlear",
        "doi": "10.1016/j.neuron.2018.04.036",
        "title": "Ultrasound Produces Extensive Brain Activation via a Cochlear Pathway",
        "evidence_class": "C",
        "species": "mouse",
        "raw_data_downloaded": False,
        "direct_dn_recording": False,
        "auditory_control": "cochlear pathway manipulation and auditory route experiments reported",
        "somatosensory_control": "not sufficient for isolated somatosensory route",
        "decision": "Aggregate route-direction evidence only; no parameter fitting.",
    },
    {
        "study_id": "sato2018_auditory",
        "doi": "10.1016/j.neuron.2018.05.009",
        "title": "Ultrasonic Neuromodulation Causes Widespread Cortical Activation via an Indirect Auditory Mechanism",
        "evidence_class": "C",
        "species": "mouse",
        "raw_data_downloaded": False,
        "direct_dn_recording": False,
        "auditory_control": "auditory pathway experiments and deafened-animal comparison",
        "somatosensory_control": "not sufficient for isolated somatosensory route",
        "decision": "Aggregate auditory-route evidence only; no parameter fitting.",
    },
    {
        "study_id": "guo2023_clean_mouse",
        "doi": "10.1016/j.isci.2023.108372",
        "title": "Effects of focused ultrasound in a \"clean\" mouse model of ultrasonic neuromodulation",
        "evidence_class": "C",
        "species": "mouse",
        "raw_data_downloaded": False,
        "direct_dn_recording": False,
        "auditory_control": "deafened mice and sensory comparisons; OSF data claim could not be anonymously retrieved",
        "somatosensory_control": "not sufficient for isolated somatosensory route",
        "decision": "Useful negative/threshold trend for auditory removal, not a DN direct-response dataset.",
    },
    {
        "study_id": "kop2025_somatosensory",
        "doi": "10.1016/j.brs.2025.06.009",
        "dataset_doi": "10.5281/zenodo.14052159",
        "title": "Parameter optimisation for mitigating somatosensory confounds during transcranial ultrasonic stimulation",
        "evidence_class": "C",
        "species": "human",
        "raw_data_downloaded": False,
        "direct_dn_recording": False,
        "auditory_control": "auditory stimulus/masking",
        "somatosensory_control": "somatosensory sensation characterization and parameter manipulation reported",
        "decision": "Repository DOI resolves to a CC-BY software/stimulus record without trial-level result tables; retain as route-design evidence only.",
    },
    {
        "study_id": "mohammadjavadi2019_auditory_abolition",
        "doi": "10.1016/j.brs.2019.03.005",
        "title": "Elimination of peripheral auditory pathway activation does not affect motor responses from ultrasound neuromodulation",
        "evidence_class": "C",
        "species": "mouse",
        "raw_data_downloaded": False,
        "direct_dn_recording": False,
        "auditory_control": "auditory pathway elimination experiment",
        "somatosensory_control": "not sufficient for isolated somatosensory route",
        "decision": "Conflicting aggregate auditory interpretation must remain a competing hypothesis; no raw data available here.",
    },
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bootstrap_ci(values: np.ndarray, seed: int) -> tuple[float, float]:
    values = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(values), size=(20000, len(values)))
    bootstrap_means = values[indices].mean(axis=1)
    low, high = np.quantile(bootstrap_means, [0.025, 0.975])
    return float(low), float(high)


def paired_comparison(frame: pd.DataFrame, left: str, right: str, metric: str, seed: int) -> dict[str, Any]:
    pivot = frame.pivot(index="ParticipantCode", columns="Condition", values=metric)
    if left not in pivot or right not in pivot:
        return {"left": left, "right": right, "available": False}
    values = (pivot[left] - pivot[right]).dropna().to_numpy(dtype=float)
    ci = bootstrap_ci(values, seed)
    return {
        "left": left,
        "right": right,
        "available": True,
        "n_participants": int(len(values)),
        "metric": metric,
        "mean_difference": float(values.mean()),
        "bootstrap_95_ci": list(ci),
        "ci_excludes_zero": bool(ci[0] > 0 or ci[1] < 0),
    }


def build_radboud_analysis() -> dict[str, Any]:
    experiment_i = pd.read_excel(RADBOUD_ROOT / "Experiment_I_Agg.xlsx")
    experiment_ii = pd.read_excel(RADBOUD_ROOT / "Experiment_II_Agg.xlsx")
    experiment_iv = pd.read_excel(RADBOUD_ROOT / "Experiment_IV_Agg.xlsx")
    comparisons = [
        paired_comparison(experiment_i, "500ms_TUS", "Baseline", "median_p2p_sqrt_baseCor", 1901),
        paired_comparison(experiment_i, "500ms_AC", "Baseline", "median_p2p_sqrt_baseCor", 1902),
        paired_comparison(experiment_i, "500ms_Sham", "Baseline", "median_p2p_sqrt_baseCor", 1903),
        paired_comparison(experiment_i, "500ms_TUS", "500ms_AC", "median_p2p_sqrt_baseCor", 1904),
        paired_comparison(experiment_i, "500ms_TUS", "500ms_Sham", "median_p2p_sqrt_baseCor", 1905),
        paired_comparison(experiment_i, "500ms_TUS_Mask", "500ms_TUS", "median_p2p_sqrt_baseCor", 1906),
        paired_comparison(experiment_ii, "TUS_06W_NM", "AC_06W_NM", "median_p2p_sqrt_baseCor", 1911),
        paired_comparison(experiment_ii, "TUS_19W_NM", "AC_19W_NM", "median_p2p_sqrt_baseCor", 1912),
        paired_comparison(experiment_ii, "TUS_06W_M", "AC_06W_M", "median_p2p_sqrt_baseCor", 1913),
        paired_comparison(experiment_ii, "TUS_19W_M", "AC_19W_M", "median_p2p_sqrt_baseCor", 1914),
        paired_comparison(experiment_ii, "TUS_06W_NM", "Sham", "median_p2p_sqrt_baseCor", 1915),
        paired_comparison(experiment_ii, "TUS_19W_NM", "Sham", "median_p2p_sqrt_baseCor", 1916),
    ]
    exp_i_tus_vs_ac = comparisons[3]
    exp_i_tus_vs_sham = comparisons[4]
    exp_i_tus_vs_baseline = comparisons[0]
    return {
        "schema_version": 1,
        "dataset": "Radboud Repository 10.34973/jh6z-yh31",
        "license": "CC BY 4.0",
        "endpoint": "participant-level median MEP peak-to-peak square-root baseline-corrected percentage",
        "unit_of_analysis": "human participant, not animal and not DN cell",
        "experiment_i_participant_count": int(experiment_i["ParticipantCode"].nunique()),
        "experiment_ii_participant_count": int(experiment_ii["ParticipantCode"].nunique()),
        "experiment_iv_participant_count": int(experiment_iv["ParticipantCode"].nunique()),
        "comparisons": comparisons,
        "trend_interpretation": {
            "tus_suppressed_against_baseline_in_experiment_i": exp_i_tus_vs_baseline["ci_excludes_zero"] and exp_i_tus_vs_baseline["mean_difference"] < 0,
            "active_control_also_suppressed_against_baseline": comparisons[1]["ci_excludes_zero"] and comparisons[1]["mean_difference"] < 0,
            "sound_sham_also_suppressed_against_baseline": comparisons[2]["ci_excludes_zero"] and comparisons[2]["mean_difference"] < 0,
            "tus_separable_from_active_control": exp_i_tus_vs_ac["ci_excludes_zero"],
            "tus_separable_from_sound_sham": exp_i_tus_vs_sham["ci_excludes_zero"],
            "interpretation": "In the downloaded paired human data, the Experiment I TUS effect is directionally similar to active-control and sound-sham effects, while TUS-versus-control contrasts do not exclude zero. This supports an auditory/peripheral-confound concern, not a direct neural or DN mechanism.",
        },
        "forbidden_inference": [
            "Do not map human MEP effects to DN_E, DN_I_local or DN_I_NO.",
            "Do not use participant-level MEP effect sizes to fit ultrasound membrane or network parameters.",
            "Do not claim somatosensory exclusion because this dataset lacks an isolated somatosensory-only arm.",
        ],
    }


def verify_downloads() -> dict[str, Any]:
    missing = []
    hash_failures = []
    hashes = {}
    for name, expected in RADBOUD_FILES.items():
        path = RADBOUD_ROOT / name
        if not path.is_file():
            missing.append(str(path))
            continue
        actual = sha256(path)
        hashes[str(path.relative_to(ROOT))] = actual
        if actual != expected:
            hash_failures.append({"file": name, "expected": expected, "actual": actual})
    license_path = RADBOUD_ROOT / "LICENSE.txt"
    if not license_path.is_file() or "Attribution 4.0 International" not in license_path.read_text(encoding="utf-8"):
        raise ValueError("Radboud CC BY 4.0 license file missing")
    if missing or hash_failures:
        raise ValueError({"missing": missing, "hash_failures": hash_failures})
    return {
        "dataset_doi": "10.34973/jh6z-yh31",
        "source_url": "https://webdav.data.ru.nl/dcc/DSC_2022.00004_913_v1",
        "license": "CC BY 4.0",
        "downloaded_files": hashes,
        "manifest_verification": "all selected xlsx hashes match Radboud MANIFEST.txt",
        "raw_trial_level_data_present": True,
        "animal_level_data_present": False,
        "direct_dn_recording_present": False,
    }


def build_evidence() -> dict[str, Any]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_candidate_scoring":
        raise ValueError("v19 contract must be frozen before candidate scoring")
    download = verify_downloads()
    radboud = build_radboud_analysis()
    zenodo = json.loads((SOURCE_ROOT / "metadata/zenodo_14052159.json").read_text(encoding="utf-8"))
    return {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "open_human_auditory_control_data_verified_somatosensory_and_direct_dn_gaps_persist",
        "contract": contract,
        "candidate_studies": STUDIES,
        "download_audit": download,
        "radboud_reproducible_analysis": radboud,
        "zenodo_repository_audit": {
            "concept_doi": "10.5281/zenodo.14052159",
            "resolved_record": zenodo.get("id"),
            "resolved_record_doi": zenodo.get("doi"),
            "access": zenodo.get("metadata", {}).get("access_right"),
            "license": zenodo.get("metadata", {}).get("license", {}).get("id"),
            "resource_type": zenodo.get("metadata", {}).get("resource_type", {}).get("type"),
            "contains_experiment_result_tables": False,
            "contains": [file.get("key") for file in zenodo.get("files", [])],
            "decision": "The DOI resolves to a software/stimulus record; it is not a trial-level somatosensory-result dataset.",
        },
        "evidence_gates": {
            "open_direct_dn_ultrasound_dataset_count": 0,
            "open_animal_direct_vs_auditory_dataset_count": 0,
            "open_human_direct_vs_auditory_dataset_count": 1,
            "open_trial_level_somatosensory_only_result_dataset_count": 0,
            "auditory_route_trend_supported": True,
            "somatosensory_route_trend_supported_aggregate_only": True,
            "direct_dn_mechanism_identified": False,
            "auditory_excluded": False,
            "somatosensory_excluded": False,
            "raw_dn_parameter_fit_allowed": False,
            "direct_dn_optimization_allowed": False,
            "state_dependent_tus_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "decision": "Use Radboud raw human data to validate auditory-control analysis and failure modes. It does not supply direct DN or animal somatosensory-disambiguation evidence, so all DN optimization and SCA efficacy gates remain closed.",
        "required_next_data": [
            "An animal dataset with direct DN/CN recording, TUS, auditory-only matched stimulation, somatosensory-only matched stimulation, sham and off-focus conditions.",
            "Raw trial timestamps and animal/cell identities under a redistributable license.",
            "A DN-specific dataset before any direct-DN parameter surface is optimized.",
        ],
    }


def write_candidates(path: Path) -> None:
    fields = list(STUDIES[0])
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(STUDIES)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    evidence = build_evidence()
    (output_dir / "direct_vs_sensory_control_evidence.json").write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    write_candidates(output_dir / "candidate_studies.csv")
    (output_dir / "radboud_reproducible_analysis.json").write_text(
        json.dumps(evidence["radboud_reproducible_analysis"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(evidence, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
