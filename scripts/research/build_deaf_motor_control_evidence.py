#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v65_deaf_motor_control"
METADATA_ROOT = PACK_ROOT / "metadata"
RAW_ROOT = PACK_ROOT / "raw"
DERIVED_ROOT = PACK_ROOT / "derived"
DEFAULT_OUTPUT = DERIVED_ROOT / "deaf_motor_control_evidence.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def xml_text(path: Path) -> str:
    return " ".join(ET.parse(path).getroot().itertext())


def build_evidence() -> dict[str, Any]:
    contract_path = METADATA_ROOT / "evidence_contract.json"
    biostudies_path = METADATA_ROOT / "biostudies_S-EPMC6592746.json"
    bioc_path = METADATA_ROOT / "PMC6592746_bioc.xml"
    pubmed_path = METADATA_ROOT / "pubmed_30880027.xml"
    crossref_path = METADATA_ROOT / "crossref_10.1016_j.brs.2019.03.005.json"
    oa_path = METADATA_ROOT / "PMC6592746_oa_file.xml"
    figure_audit_path = METADATA_ROOT / "figure_data_audit.json"
    supplement_path = RAW_ROOT / "NIHMS1524057-supplement-1.pdf"
    supplement_text_path = DERIVED_ROOT / "NIHMS1524057-supplement-1.txt"
    request_path = DERIVED_ROOT / "deaf_motor_raw_data_request_draft.md"
    manifest_path = DERIVED_ROOT / "requested_data_manifest.template.json"
    search_paths = [
        METADATA_ROOT / "search/datacite_doi.json",
        METADATA_ROOT / "search/dryad_title.json",
        METADATA_ROOT / "search/github_repositories.json",
        METADATA_ROOT / "search/openalex_doi.json",
        METADATA_ROOT / "search/europepmc_doi.json",
        METADATA_ROOT / "search/zenodo_access_error.txt",
    ]
    figure_paths = [METADATA_ROOT / f"figures/F{index}.jpg" for index in range(1, 5)]
    required_paths = [
        contract_path,
        biostudies_path,
        bioc_path,
        pubmed_path,
        crossref_path,
        oa_path,
        figure_audit_path,
        supplement_path,
        supplement_text_path,
        request_path,
        manifest_path,
        *search_paths,
        *figure_paths,
    ]
    for path in required_paths:
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(contract_path)
    biostudies = load_json(biostudies_path)
    bioc = xml_text(bioc_path)
    pubmed = ET.parse(pubmed_path).getroot()
    crossref = load_json(crossref_path)["message"]
    oa_text = oa_path.read_text(encoding="utf-8")
    figure_audit = load_json(figure_audit_path)
    supplement_text = supplement_text_path.read_text(encoding="utf-8")
    manifest = load_json(manifest_path)

    doi = contract["publication"]["doi"]
    pubmed_dois = {
        (node.text or "").strip()
        for node in pubmed.findall(".//ArticleId")
        if node.get("IdType") == "doi"
    }
    if doi not in pubmed_dois or crossref.get("DOI") != doi:
        raise ValueError("Publication DOI mismatch")
    files = biostudies["section"].get("files", [])
    if files != [
        {"path": "NIHMS1524057-supplement-1.pdf", "size": 192100, "type": "file"}
    ]:
        raise ValueError("Unexpected BioStudies file inventory")
    if supplement_path.stat().st_size != 192100 or not supplement_path.read_bytes().startswith(b"%PDF"):
        raise ValueError("BioStudies supplement did not pass PDF and size verification")
    if "Figure S1" not in supplement_text or "Figure S2" not in supplement_text:
        raise ValueError("Supplement text extraction incomplete")
    if "idIsNotOpenAccess" not in oa_text:
        raise ValueError("PMC OA status not preserved")
    if manifest["license"]["research_reuse_allowed"]:
        raise ValueError("Unreceived raw-data manifest cannot grant reuse rights")
    if any(
        figure["individual_animal_points_visible"]
        or figure["formal_digitization_allowed"]
        for figure in figure_audit["figures"].values()
    ):
        raise ValueError("Published mean/SEM figures must not be treated as animal-level data")

    required_text = [
        "Thirty-two mice were studied",
        "Twenty-one were normal hearing",
        "eleven were genetically deaf knockout mice",
        "7 were mutant homozygous TRIOBP",
        "remaining 4 deaf mice",
        "500 kHz ultrasound signal",
        "smoothed over a 12 ms period",
        "no significant difference in mean motor responses",
        "p = 0.635",
        "R2 = 0.98",
        "p < 0.01",
        "around 80 msec",
    ]
    missing = [value for value in required_text if value not in bioc]
    if missing:
        raise ValueError(f"Published design/statistical statements missing: {missing}")

    europepmc = load_json(METADATA_ROOT / "search/europepmc_doi.json")
    europepmc_record = europepmc["resultList"]["result"][0]
    affiliation_text = " ".join(
        affiliation.get("affiliation", "")
        for author in europepmc_record.get("authorList", {}).get("author", [])
        for affiliation in author.get("authorAffiliationDetailsList", {}).get(
            "authorAffiliation", []
        )
    )
    affiliation_email = re.search(
        r"[A-Za-z0-9._%+-]+@stanford\.edu", affiliation_text
    )
    manuscript_emails = sorted(set(re.findall(r"[A-Za-z0-9._%+-]+@stanford\.edu", bioc)))
    contact_audit = {
        "europepmc_affiliation_email": affiliation_email.group(0) if affiliation_email else None,
        "manuscript_email_strings": manuscript_emails,
        "email_conflict_present": len(
            set(
                manuscript_emails
                + ([affiliation_email.group(0)] if affiliation_email else [])
            )
        )
        > 1,
        "email_manually_verified": False,
        "request_sent": False,
    }

    repository_audit = {
        "biostudies_accession_verified": biostudies.get("accno") == "S-EPMC6592746",
        "official_supplement_file_count": len(files),
        "official_supplement_pdf_downloaded": True,
        "supplement_contains_waveguide_and_hydrophone_figures": True,
        "supplement_contains_animal_level_EMG_or_ABR": False,
        "datacite_exact_doi_result_count": len(load_json(search_paths[0]).get("data", [])),
        "dryad_title_result_count": int(load_json(search_paths[1]).get("count", 0)),
        "github_repository_result_count": int(load_json(search_paths[2]).get("total_count", 0)),
        "openalex_linked_dataset_count": len(load_json(search_paths[3]).get("datasets") or []),
        "independent_animal_level_raw_repository_verified": False,
    }
    gates = {
        "publication_identity_verified": True,
        "two_independent_genetic_deaf_models_reported": True,
        "ABR_and_EMG_control_design_reported": True,
        "smoothed_envelope_eliminates_reported_ABR_without_reducing_motor_response": True,
        "deaf_and_hearing_motor_response_reported_not_different": True,
        "peripheral_auditory_necessity_excluded_for_reported_motor_design": True,
        "startle_latency_model_weakened": True,
        "official_supplement_downloaded_and_hashed": True,
        "animal_level_raw_records_available": False,
        "trial_level_EMG_traces_available": False,
        "trial_level_ABR_traces_available": False,
        "reusable_raw_data_license_verified": False,
        "corresponding_email_conflict_resolved": False,
        "somatosensory_route_excluded": False,
        "vestibular_route_excluded": False,
        "direct_neural_target_identified": False,
        "direct_DN_subtype_response_available": False,
        "parameter_transfer_to_DN_protocol_allowed": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    return {
        "schema_version": 1,
        "evidence_id": "open_data_v65_deaf_motor_control",
        "status": "dual_genetic_deaf_and_smoothed_envelope_motor_trends_available_without_raw_EMG_ABR_or_non_auditory_exclusion",
        "publication": contract["publication"],
        "published_design": contract["published_design"],
        "published_statistical_constraints": {
            "hearing_vs_samba_motor_response_p_value": 0.635,
            "emg_duration_vs_ultrasound_duration_r_squared": 0.98,
            "emg_duration_correlation_p_less_than": 0.01,
            "reported_emg_latency_ms_approx": 80,
            "typical_startle_latency_ms_upper_bound": 10,
            "statistical_unit_available_to_this_pack": "published group summaries only",
        },
        "figure_data_audit": figure_audit,
        "repository_audit": repository_audit,
        "contact_audit": contact_audit,
        "gates": gates,
        "mechanism_competition": {
            "weakened_or_rejected_for_reported_design": [
                "peripheral auditory activation is necessary for the reported motor response",
                "a brief auditory startle alone explains the reported pulse-duration-dependent EMG response",
            ],
            "retained_models": [
                "direct central motor-circuit activation at an unidentified target",
                "somatosensory or peripheral mechanoreceptor activation",
                "vestibular activation",
                "combined central and non-auditory sensory pathways",
            ],
            "identified_mechanisms": [],
            "claim_boundary": "The group-level study uses two deaf genotypes and an ABR-suppressing smoothed envelope, strongly excluding peripheral auditory necessity for its motor endpoint. It provides no animal-level raw traces, no matched somatosensory or vestibular control, no identified neural target, and no DN recording.",
        },
        "request_and_acceptance": {
            "request_status": "not_sent",
            "request_draft_path": str(request_path.relative_to(ROOT)),
            "manifest_template_path": str(manifest_path.relative_to(ROOT)),
            "formal_upgrade_requirements": contract["formal_upgrade_requirements"],
        },
        "required_next_actions": [
            "Manually resolve the two public Stanford email spellings before contacting the corresponding author.",
            "Request animal- and trial-level EMG, ABR, genotype, waveform, TTL and local-dose records with a reusable license.",
            "Add protocol-matched somatosensory, vestibular, off-focus and sham controls.",
            "Repeat the hearing-control design during rat DN_E, DN_I_local and DN_I_NO recording before any DN parameter transfer.",
        ],
        "source_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in required_paths},
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = build_evidence()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / DEFAULT_OUTPUT.name).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
