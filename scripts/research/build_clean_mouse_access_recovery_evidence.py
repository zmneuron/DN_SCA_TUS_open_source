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
PACK_ROOT = ROOT / "research/open_data_v64_clean_mouse_access_recovery"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
DEFAULT_OUTPUT = DERIVED_ROOT / "clean_mouse_access_recovery_evidence.json"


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


def status_codes(path: Path) -> list[int]:
    return [int(value) for value in re.findall(r"^HTTP/\S+\s+(\d{3})", path.read_text(encoding="utf-8"), re.MULTILINE)]


def build_evidence() -> dict[str, Any]:
    contract_path = METADATA_ROOT / "evidence_contract.json"
    article_path = METADATA_ROOT / "PMC10690554_article.html"
    bioc_path = METADATA_ROOT / "PMC10690554_bioc.xml"
    pubmed_path = METADATA_ROOT / "pubmed_38047084.xml"
    crossref_path = METADATA_ROOT / "crossref_10.1016_j.isci.2023.108372.json"
    oa_path = METADATA_ROOT / "PMC10690554_oa_file.xml"
    draft_path = DERIVED_ROOT / "clean_mouse_data_request_draft.md"
    manifest_path = DERIVED_ROOT / "requested_data_manifest.template.json"
    probe_paths = {
        "waterbutler_root_headers": METADATA_ROOT / "osf_probes/waterbutler_root.headers",
        "waterbutler_root_body": METADATA_ROOT / "osf_probes/waterbutler_root.body.json",
        "api_files_headers": METADATA_ROOT / "osf_probes/api_files.headers",
        "api_files_body": METADATA_ROOT / "osf_probes/api_files.body.json",
        "project_zip_headers": METADATA_ROOT / "osf_probes/project_zip.headers",
        "project_zip_body": METADATA_ROOT / "osf_probes/project_zip.body.json",
        "public_title_index": METADATA_ROOT / "osf_probes/public_title_index.body.json",
        "guid_resolution_headers": METADATA_ROOT / "osf_probes/guid_resolution.headers",
        "guid_resolution_body": METADATA_ROOT / "osf_probes/guid_resolution.body.json",
        "oa_package_headers": METADATA_ROOT / "pmc_access/oa_package_https.headers",
        "oa_package_body": METADATA_ROOT / "pmc_access/oa_package_https.body.xml",
        "supplement_headers": METADATA_ROOT / "pmc_access/supplement_download.headers",
        "supplement_body": METADATA_ROOT / "pmc_access/supplement_download_preparation.html",
    }
    required_paths = [
        contract_path,
        article_path,
        bioc_path,
        pubmed_path,
        crossref_path,
        oa_path,
        draft_path,
        manifest_path,
        *probe_paths.values(),
    ]
    for path in required_paths:
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(contract_path)
    article = article_path.read_text(encoding="utf-8")
    bioc = xml_text(bioc_path)
    pubmed = ET.parse(pubmed_path).getroot()
    crossref = load_json(crossref_path)["message"]
    oa_text = oa_path.read_text(encoding="utf-8")
    manifest = load_json(manifest_path)

    doi = contract["publication"]["doi"]
    pubmed_dois = {
        (node.text or "").strip()
        for node in pubmed.findall(".//ArticleId")
        if node.get("IdType") == "doi"
    }
    if doi not in pubmed_dois:
        raise ValueError("PubMed DOI does not match frozen contract")
    if "https://osf.io/4qsed/" not in article or "Data and code availability" not in article:
        raise ValueError("Publication availability statement or OSF identifier missing")
    if contract["publication"]["lead_contact_email"] not in article:
        raise ValueError("Lead-contact email is not supported by the article")
    licenses = [item.get("URL", "") for item in crossref.get("license", [])]
    if not any("creativecommons.org/licenses/by/4.0" in value for value in licenses):
        raise ValueError("Article CC BY 4.0 license not verified")
    if "PMC10690554.tar.gz" not in oa_text or 'license="CC BY"' not in oa_text:
        raise ValueError("PMC OA package listing not verified")
    if contract["request_policy"]["request_status"] != "not_sent":
        raise ValueError("Request status must remain not_sent")
    if contract["request_policy"]["automatic_contact_allowed"]:
        raise ValueError("Automatic contact is prohibited")
    if manifest["license"]["research_reuse_allowed"]:
        raise ValueError("An unreceived manifest cannot grant reuse rights")

    design_checks = {
        "conditional_adult_deafening_supported": "Pou4f3+/DTR" in bioc and "diphtheria toxin" in bioc,
        "cochlear_and_utricular_coablation_supported": (
            "ablation of hair cells in the cochlear and utricles" in bioc
            and "nearly complete hair cell loss in the cochleae and utricles" in bioc
        ),
        "normal_hearing_and_deafened_groups_supported": "normal hearing" in bioc and "deafened" in bioc,
        "awake_wide_field_calcium_supported": "wide-field calcium imaging in awake" in bioc,
        "auditory_visual_somatosensory_motor_rois_supported": all(
            term in bioc for term in ("Auditory, visual, somatosensory, and motor responses",)
        ),
        "sham_and_pressure_series_supported": "responses to sham and US at different pressures" in bioc,
        "two_center_frequencies_supported": "270 kHz" in bioc and "916 kHz" in bioc,
        "surface_temperature_measurement_supported": "temperature change at the brain surface" in bioc,
        "no_direct_cortical_activation_reported_for_tested_parameters": "Direct cortical activation is not observed with the tested FUS parameters" in bioc,
        "high_pressure_non_auditory_and_damage_risk_reported": "non-auditory sensory confounds" in bioc and "spreading depolarization" in bioc,
    }
    if not all(design_checks.values()):
        raise ValueError("Published experimental-design extraction is incomplete")

    osf_status = {
        "waterbutler_status_codes": status_codes(probe_paths["waterbutler_root_headers"]),
        "api_files_status_codes": status_codes(probe_paths["api_files_headers"]),
        "project_zip_status_codes": status_codes(probe_paths["project_zip_headers"]),
        "guid_resolution_status_codes": status_codes(probe_paths["guid_resolution_headers"]),
        "public_title_index_result_count": len(load_json(probe_paths["public_title_index"]).get("data", [])),
        "waterbutler_message": load_json(probe_paths["waterbutler_root_body"]).get("message_short"),
        "api_files_error": load_json(probe_paths["api_files_body"])["errors"][0]["detail"],
        "project_zip_message": load_json(probe_paths["project_zip_body"]).get("message_short"),
        "anonymous_file_inventory_available": False,
        "anonymous_project_archive_downloaded": False,
        "project_deleted_or_private_proven": False,
    }
    pmc_status = {
        "oa_listing_declares_tgz": True,
        "oa_package_https_status_codes": status_codes(probe_paths["oa_package_headers"]),
        "supplement_download_status_codes": status_codes(probe_paths["supplement_headers"]),
        "supplement_response_is_pdf": probe_paths["supplement_body"].read_bytes().startswith(b"%PDF"),
        "oa_package_downloaded": False,
        "supplement_pdf_downloaded": False,
    }
    gates = {
        "publication_identity_verified": True,
        "article_CC_BY_4_0_verified": True,
        "paper_declares_public_OSF_data_and_code": True,
        "lead_contact_verified": True,
        "published_deaf_control_design_verified": True,
        "published_non_auditory_high_pressure_risk_verified": True,
        "anonymous_OSF_file_inventory_available": False,
        "anonymous_OSF_raw_data_downloaded": False,
        "animal_level_raw_records_available": False,
        "trial_level_raw_traces_available": False,
        "request_draft_available": draft_path.is_file(),
        "request_sent": False,
        "auditory_confound_excluded_for_reported_design": True,
        "vestibular_coablation_present": True,
        "pure_auditory_ablation_design": False,
        "auditory_vs_vestibular_effect_separable": False,
        "somatosensory_or_non_auditory_route_isolated": False,
        "direct_cortical_response_supported_for_tested_parameters": False,
        "direct_DN_subtype_response_available": False,
        "parameter_transfer_to_DN_protocol_allowed": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    return {
        "schema_version": 1,
        "evidence_id": "open_data_v64_clean_mouse_access_recovery",
        "status": "paper_declared_public_clean_mouse_data_currently_not_anonymously_retrievable_request_not_sent",
        "publication": contract["publication"],
        "published_design_audit": design_checks,
        "osf_access_audit": osf_status,
        "pmc_access_audit": pmc_status,
        "request_and_acceptance": {
            "request_status": contract["request_policy"]["request_status"],
            "automatic_contact_allowed": contract["request_policy"]["automatic_contact_allowed"],
            "request_draft_path": str(draft_path.relative_to(ROOT)),
            "manifest_template_path": str(manifest_path.relative_to(ROOT)),
            "formal_acceptance_requirements": contract["formal_acceptance_requirements"],
        },
        "gates": gates,
        "mechanism_decision": {
            "status": "hypothesis_only_mechanism_competition",
            "identified_mechanisms": [],
            "supported_constraints": [
                "the reported adult Pou4f3-DTR intervention co-ablates cochlear and utricular hair cells",
                "tested parameters did not yield a direct wide-field cortical calcium response",
                "higher pressures can introduce non-auditory responses, heating or tissue-damage-associated depolarization",
            ],
            "claim_boundary": "The article and metadata support aggregate design-level constraints, but the cochlear-plus-utricular co-ablation does not separate auditory from vestibular causal effects. Current anonymous OSF and PMC supplementary access did not yield animal- or trial-level raw files, so no quantitative fit or DN transfer is allowed.",
        },
        "required_next_actions": [
            "Have an authorized human review and send the access-recovery draft to the verified lead contact.",
            "Ask OSF support to reconcile the publication's public-data statement with current anonymous API and WaterButler behavior.",
            "On receipt, verify license, animal/trial pairing, raw traces, ABR, local dose, temperature and histology before import.",
            "Add auditory-only and vestibular-only interventions because the reported Pou4f3-DTR design co-ablates cochlear and utricular hair cells.",
            "Use the dataset only to constrain auditory and non-auditory cortical routes; repeat the design during rat DN subtype recording for direct-DN claims.",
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
