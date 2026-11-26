#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v6_lcn_convergent"
RAW_ROOT = PACK_ROOT / "raw/manuscript_assets"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_downloads(manifest: dict[str, Any]) -> dict[str, str]:
    hashes = {}
    for row in manifest["files"]:
        path = RAW_ROOT / row["filename"]
        if not path.is_file():
            raise FileNotFoundError(path)
        actual = sha256(path)
        if actual != row["sha256"]:
            raise ValueError(f"hash mismatch: {path}")
        hashes[str(path.relative_to(ROOT))] = actual
    return hashes


def build_pack() -> dict[str, Any]:
    download_manifest = json.loads(
        (METADATA_ROOT / "download_manifest.json").read_text(encoding="utf-8")
    )
    source_hashes = validate_downloads(download_manifest)
    europepmc_path = PACK_ROOT / "biorxiv/europepmc_core.json"
    if not europepmc_path.is_file():
        raise FileNotFoundError(europepmc_path)
    europepmc = json.loads(europepmc_path.read_text(encoding="utf-8"))
    records = europepmc.get("resultList", {}).get("result", [])
    if len(records) != 1:
        raise ValueError("expected one bioRxiv Europe PMC record")
    biorxiv_record = records[0]
    source_hashes[str(europepmc_path.relative_to(ROOT))] = sha256(europepmc_path)
    return {
        "schema_version": 1,
        "generated_date": "2026-07-30",
        "dataset_id": "research-square-rs-8129088-v1-lcn-auditory-aggregate",
        "source_doi": "10.21203/rs.3.rs-8129088/v1",
        "source_status": "preprint",
        "license": "CC-BY-4.0",
        "evidence_status": "aggregate_network_evidence_raw_data_unavailable",
        "data_availability": {
            "public_raw_eeg": False,
            "public_analysis_code": False,
            "statement": "Data are available from the corresponding authors upon reasonable request.",
            "biorxiv_doi": biorxiv_record.get("doi"),
            "europe_pmc_has_data": biorxiv_record.get("hasData"),
            "europe_pmc_has_supplement": biorxiv_record.get("hasSuppl"),
            "europe_pmc_has_pdf": biorxiv_record.get("hasPDF"),
        },
        "experimental_design": {
            "species": "Rattus norvegicus",
            "strain": "Sprague Dawley",
            "sex": "male",
            "age_weeks": [8, 10],
            "initial_animal_count": 8,
            "analysis_animal_counts": {"LCN": 6, "sham": 6, "AUD": 5},
            "design": "within-subject randomized post-baseline session order",
            "conditions": ["baseline", "sham_uncoupled", "LCN_tFUS", "AUD_tFUS"],
            "recordings": ["contralateral_M1_EEG", "ipsilateral_M1_EEG", "contralateral_Au1_EEG"],
            "direct_dn_recording": False,
            "dn_subtype_identity": False,
            "cochlear_blockade": False,
            "somatosensory_matched_control": False,
            "off_focus_control": "AUD target is a sensory-route comparator, not a geometrically dose-matched DN off-focus control",
        },
        "sonication": {
            "carrier_frequency_hz": 350000.0,
            "duty_cycle_fraction": 0.5,
            "pulse_repetition_frequency_hz": 1000.0,
            "pulse_duration_s": 0.0005,
            "pulse_train_duration_s": 0.3,
            "pulse_train_repetition_interval_s": 3.0,
            "isppa_w_per_cm2": 2.54,
            "transducer_aperture_m": 0.025,
            "focal_length_m": 0.0235,
            "lateral_fwhm_m": 0.005,
            "axial_fwhm_m": 0.029,
            "calibration_medium": "degassed deionized water",
            "hydrophone_model": "ONDA HNR-0500",
            "in_situ_skull_pressure_reported": False,
            "temperature_reported": False,
            "mechanical_index_reported": False,
        },
        "aggregate_observations": {
            "LCN_trial_count": 1228,
            "sham_trial_count": 1119,
            "LCN_p1_n1_uv": {
                "contralateral_M1": {"mean": 28.2, "sem": 6.1},
                "ipsilateral_M1": {"mean": 15.5, "sem": 5.3},
                "auditory_cortex": {"mean": 49.3, "sem": 4.9},
            },
            "LCN_vs_baseline_p_value": 0.03,
            "LCN_contralateral_vs_ipsilateral_M1_p_value": 0.03,
            "LCN_early_gamma_lateralization": True,
            "AUD_motor_lateralization_detected": False,
            "auditory_cortex_activation_during_LCN": True,
            "auditory_cortex_activation_during_AUD": True,
        },
        "mechanism_constraints": [
            "Pure auditory-only explanations are insufficient for the reported LCN-specific M1 lateralization.",
            "Pure direct-target-only explanations are insufficient for auditory cortex activation during both targets.",
            "A convergent target-bias plus sensory-drive route is directionally compatible with the aggregate observations.",
        ],
        "allowed_uses": [
            "Qualitative competition between auditory-only, target-only and convergent network models.",
            "Direction and time-window checks for LCN-to-DTC network engagement.",
            "Design of a future same-animal DN-focus versus auditory-control matrix.",
        ],
        "forbidden_uses": [
            "Fit DN_E, DN_I_local or DN_I_NO ultrasound conductance amplitudes.",
            "Claim direct DN cellular ultrasound activation.",
            "Quantify the fraction of direct versus auditory contribution from aggregate figures.",
            "Treat AUD targeting as a dose-matched somatosensory or DN off-focus control.",
            "Promote a formal DN-TUS candidate.",
        ],
        "source_hashes": source_hashes,
        "data_request_assets": [
            "research/open_data_v6_lcn_convergent/data_request/README.md",
            "research/open_data_v6_lcn_convergent/data_request/requested_data_manifest.template.json",
            "research/open_data_v6_lcn_convergent/data_request/author_request_draft.md",
        ],
    }


def main() -> int:
    DERIVED_ROOT.mkdir(parents=True, exist_ok=True)
    payload = build_pack()
    output = DERIVED_ROOT / "lcn_auditory_convergent_evidence.json"
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "evidence_status": payload["evidence_status"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
