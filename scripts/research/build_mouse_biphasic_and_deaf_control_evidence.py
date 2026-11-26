#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v32_mouse_biphasic_eeg"
METADATA_ROOT = PACK_ROOT / "metadata"
RAW_ROOT = PACK_ROOT / "raw"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "mouse_biphasic_and_deaf_control_contract.json"
DEFAULT_OUTPUT = DERIVED_ROOT / "mouse_biphasic_and_deaf_control_evidence.json"

SOURCE_PATHS = (
    CONTRACT_PATH,
    METADATA_ROOT / "openneuro_dataset_query.json",
    METADATA_ROOT / "openneuro_recursive_file_query.json",
    METADATA_ROOT / "PMC11850526_article.html",
    METADATA_ROOT / "PMC13159160_article.html",
    METADATA_ROOT / "crossref_article.json",
    METADATA_ROOT / "github/repository.json",
    METADATA_ROOT / "github/tree.json",
    RAW_ROOT / "dataset_description.json",
    RAW_ROOT / "README.txt",
    RAW_ROOT / "participants.tsv",
    RAW_ROOT / "vis_stim_42d7af3.tar.gz",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def plain_text(document: str) -> str:
    text = re.sub(r"<[^>]+>", " ", document)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def require_tokens(text: str, tokens: tuple[str, ...], label: str) -> None:
    missing = [token for token in tokens if token not in text]
    if missing:
        raise ValueError(f"{label} missing required tokens: {missing}")


def build_evidence() -> dict[str, Any]:
    missing = [path for path in SOURCE_PATHS if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing v32 evidence sources: {missing}")

    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_evidence_scoring":
        raise ValueError("v32 contract must be frozen before scoring")

    dataset_query = json.loads((METADATA_ROOT / "openneuro_dataset_query.json").read_text(encoding="utf-8"))
    snapshot = dataset_query["data"]["dataset"]["latestSnapshot"]
    recursive_query = json.loads((METADATA_ROOT / "openneuro_recursive_file_query.json").read_text(encoding="utf-8"))
    files = recursive_query["data"]["dataset"]["latestSnapshot"]["files"]
    participants = pd.read_csv(RAW_ROOT / "participants.tsv", sep="\t")
    cohort_counts = {str(key): int(value) for key, value in participants["cohort"].value_counts().to_dict().items()}

    article_2025 = plain_text((METADATA_ROOT / "PMC11850526_article.html").read_text(encoding="utf-8"))
    require_tokens(
        article_2025,
        (
            "simultaneous exposure to tDUS and blinking light can increase",
            "prior exposure to tDUS can reduce subsequent brain activity",
            "tDUS alone",
            "complete dataset is available at OpenNeuro",
        ),
        "PMC11850526",
    )
    article_2026 = plain_text((METADATA_ROOT / "PMC13159160_article.html").read_text(encoding="utf-8"))
    require_tokens(
        article_2026,
        (
            "primary visual cortex (V1) of deafened mice",
            "pressure‐dependent manner",
            "available from the corresponding author upon reasonable request",
        ),
        "PMC13159160",
    )

    bids = json.loads((RAW_ROOT / "dataset_description.json").read_text(encoding="utf-8"))
    readme = (RAW_ROOT / "README.txt").read_text(encoding="utf-8")
    license_conflict = bids.get("License") == "CC0" and all(
        token in readme
        for token in (
            "academic and non-commercial research",
            "Redistribution, modification, or commercial use is prohibited",
        )
    )
    eeg_files = [file for file in files if not file["directory"] and file["filename"].endswith(".eeg")]
    raw_eeg_bytes = sum(int(file["size"] or 0) for file in eeg_files)

    source_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in SOURCE_PATHS}
    return {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "animal_biphasic_and_deaf_auditory_control_trends_available_without_DN_somatosensory_or_formal_raw_fit",
        "contract": contract,
        "openneuro_biphasic_evidence": {
            "dataset": "OpenNeuro ds005688",
            "version": snapshot["tag"],
            "dataset_doi": snapshot["description"]["DatasetDOI"],
            "repository_declared_license": snapshot["description"]["License"],
            "embedded_BIDS_license": bids.get("License"),
            "README_restriction_present": True,
            "license_conflict": license_conflict,
            "formal_raw_data_use_allowed": False,
            "participant_count": int(len(participants)),
            "cohort_counts": cohort_counts,
            "raw_ECoG_file_count": len(eeg_files),
            "raw_ECoG_bytes_listed": raw_eeg_bytes,
            "complete_raw_ECoG_downloaded": False,
            "local_readouts": ["visual_cortex_ECoG", "somatosensory_cortex_ECoG"],
            "simultaneous_enhancement_reported": True,
            "post_exposure_suppression_reported": True,
            "ultrasound_only_during_activation_reported": False,
            "auditory_control_present": False,
            "somatosensory_control_present": False,
            "DN_recording_present": False,
            "permitted_interpretation": "Non-DN animal biphasic timing trend only, pending license clarification.",
        },
        "deaf_mouse_V1_evidence": {
            "citation": "He et al., Ultrasound Modulation of Visual Circuits in Mice Independent of Auditory Confound",
            "doi": "10.1002/advs.202515991",
            "publication_date": "2026-03-19",
            "species": "Mus musculus",
            "auditory_abolished_design": True,
            "local_readout": "two-photon calcium imaging in V1",
            "sparse_direct_response_reported": True,
            "pressure_dependence_reported": True,
            "excitatory_and_inhibitory_visual_circuit_effects_reported": True,
            "somatosensory_control_present": False,
            "DN_recording_present": False,
            "raw_data_access": "corresponding_author_upon_reasonable_request",
            "open_raw_data_available": False,
            "parameter_fit_allowed": False,
            "permitted_interpretation": "Auditory mediation is not necessary for all cortical ultrasound responses; this does not exclude somatosensory mediation or establish DN response.",
        },
        "evidence_gates": {
            "animal_biphasic_timing_trend_available": True,
            "auditory_abolished_direct_cortical_trend_available": True,
            "auditory_route_globally_excluded": False,
            "somatosensory_route_excluded": False,
            "direct_DN_response_identified": False,
            "formal_raw_parameter_fit_allowed": False,
            "direct_DN_optimization_allowed": False,
            "state_dependent_TUS_mechanism_matrix_allowed": False,
            "SCA_TUS_efficacy_testing_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "required_next_data": [
            "Clarify the ds005688 license conflict before downloading or redistributing the complete raw ECoG dataset.",
            "Obtain open animal-paired DN recordings with auditory-abolished or auditory-matched controls.",
            "Add an isolated somatosensory control or ablation arm under matched ultrasound exposure.",
            "Retain DN-focus, off-focus and sham conditions with animal-level identities.",
        ],
        "source_hashes": source_hashes,
    }


def write_read_only_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.chmod(0o644)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o444)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = build_evidence()
    output = args.output_dir.expanduser().resolve() / DEFAULT_OUTPUT.name
    write_read_only_json(output, payload)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
