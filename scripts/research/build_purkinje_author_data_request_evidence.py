#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v62_purkinje_author_data_request"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
DEFAULT_OUTPUT = DERIVED_ROOT / "purkinje_author_data_request_evidence.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def build_evidence() -> dict[str, Any]:
    contract_path = METADATA_ROOT / "request_contract.json"
    aged_contact_path = METADATA_ROOT / "contact_evidence_aged_rat.json"
    vpa_contact_path = METADATA_ROOT / "contact_evidence_vpa_rat.json"
    aged_draft_path = DERIVED_ROOT / "aged_rat_calbindin_request_draft.md"
    vpa_draft_path = DERIVED_ROOT / "vpa_rat_calbindin_request_draft.md"
    manifest_path = DERIVED_ROOT / "requested_data_manifest.template.json"
    aged_excerpt_path = METADATA_ROOT / "PMC11027960_contact_excerpt.txt"
    vpa_excerpt_path = METADATA_ROOT / "PMC6592903_contact_excerpt.txt"
    v61_contract_path = (
        ROOT / "research/open_data_v61_purkinje_identity_search/metadata/evidence_contract.json"
    )
    required_paths = [
        contract_path,
        aged_contact_path,
        vpa_contact_path,
        aged_draft_path,
        vpa_draft_path,
        manifest_path,
        aged_excerpt_path,
        vpa_excerpt_path,
        v61_contract_path,
    ]
    for path in required_paths:
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(contract_path)
    aged_contact = load_json(aged_contact_path)
    vpa_contact = load_json(vpa_contact_path)
    manifest = load_json(manifest_path)
    v61_contract = load_json(v61_contract_path)

    studies = {study["study_id"]: study for study in contract["studies"]}
    if contract["request_policy"]["request_status"] != "not_sent":
        raise ValueError("Request contract must remain not_sent")
    if contract["request_policy"]["automatic_contact_allowed"]:
        raise ValueError("Automatic author contact is prohibited")
    if any(study["request_status"] != "not_sent" for study in studies.values()):
        raise ValueError("Every study request must remain not_sent")
    if aged_contact["email"] != studies[aged_contact["study_id"]]["email"]:
        raise ValueError("Aged-rat contact email does not match the frozen contract")
    if vpa_contact["email"] is not None or studies[vpa_contact["study_id"]]["email"] is not None:
        raise ValueError("Unverified VPA contact email must remain null")
    if not aged_contact["email_verified"] or vpa_contact["email_verified"]:
        raise ValueError("Contact verification states violate the frozen evidence")
    aged_excerpt = aged_excerpt_path.read_text(encoding="utf-8")
    vpa_excerpt = vpa_excerpt_path.read_text(encoding="utf-8")
    if (
        aged_contact["email"] not in aged_excerpt
        or aged_contact["corresponding_author"] not in aged_excerpt
    ):
        raise ValueError("Aged-rat contact excerpt does not support the frozen contact")
    if (
        vpa_contact["corresponding_author"] not in vpa_excerpt
        or "email=NOT_EXPOSED_ON_ARTICLE_PAGE" not in vpa_excerpt
    ):
        raise ValueError("VPA contact excerpt does not support the fail-closed email state")
    if manifest["license"]["research_reuse_allowed"]:
        raise ValueError("An unreceived manifest template cannot grant a license")

    acceptance = contract["acceptance_policy"]
    gates = {
        "aged_rat_corresponding_author_identity_verified": aged_contact[
            "contact_identity_verified"
        ],
        "aged_rat_corresponding_author_email_verified": aged_contact["email_verified"],
        "vpa_rat_corresponding_author_identity_verified": vpa_contact[
            "contact_identity_verified"
        ],
        "vpa_rat_corresponding_author_email_verified": vpa_contact["email_verified"],
        "request_drafts_available": aged_draft_path.is_file() and vpa_draft_path.is_file(),
        "request_sent": False,
        "raw_files_received": acceptance["raw_files_received"],
        "reusable_license_verified": acceptance["reusable_license_verified"],
        "animal_section_pairing_verified": acceptance["animal_section_pairing_verified"],
        "raw_image_annotation_pairing_verified": acceptance[
            "raw_image_annotation_pairing_verified"
        ],
        "negative_samples_verified": False,
        "minimum_two_independent_adult_rats_verified": False,
        "purkinje_classifier_training_allowed": acceptance[
            "purkinje_classifier_training_allowed"
        ],
        "direct_DN_parameter_optimization_allowed": acceptance[
            "direct_DN_parameter_optimization_allowed"
        ],
        "formal_candidate_promotion_allowed": acceptance[
            "formal_candidate_promotion_allowed"
        ],
    }
    if any(
        gates[key]
        for key in (
            "request_sent",
            "raw_files_received",
            "reusable_license_verified",
            "purkinje_classifier_training_allowed",
            "direct_DN_parameter_optimization_allowed",
            "formal_candidate_promotion_allowed",
        )
    ):
        raise ValueError("Unreceived author data must keep all downstream gates closed")

    return {
        "schema_version": 1,
        "evidence_id": "open_data_v62_purkinje_author_data_request",
        "status": "purkinje_author_request_package_ready_but_not_sent_and_no_raw_data_received",
        "request_policy": contract["request_policy"],
        "contact_audit": {
            "aged_rat": aged_contact,
            "vpa_rat": vpa_contact,
            "verified_email_count": sum(
                int(contact["email_verified"])
                for contact in (aged_contact, vpa_contact)
            ),
            "unverified_emails_were_not_inferred": True,
        },
        "requested_assets": contract["requested_assets"],
        "license_terms_requested": contract["license_terms_requested"],
        "acceptance_contract": acceptance,
        "manifest_template": {
            "path": str(manifest_path.relative_to(ROOT)),
            "required_file_fields": sorted(manifest["files"][0]),
            "requires_animal_level_identity": True,
            "requires_raw_annotation_pairing": True,
            "requires_negative_samples": True,
            "minimum_independent_adult_rats": acceptance[
                "minimum_independent_adult_rats"
            ],
        },
        "v61_dependency": {
            "contract_id": v61_contract.get(
                "contract_id", "open_data_v61_purkinje_identity_search_contract"
            ),
            "open_adult_rat_multi_soma_annotation_available": False,
            "paper_figure_only_may_define_pc_layer_truth": v61_contract[
                "candidate_decision_rules"
            ]["paper_figure_only_may_define_pc_layer_truth"],
            "single_cell_swc_may_define_pc_layer_truth": v61_contract[
                "candidate_decision_rules"
            ]["single_cell_swc_may_define_pc_layer_truth"],
        },
        "gates": gates,
        "mechanism_decision": {
            "status": "hypothesis_only_mechanism_competition",
            "identified_mechanisms": [],
            "reason": "A request package and a contact route are not physiological, acoustic, or Purkinje population evidence.",
        },
        "required_next_actions": [
            "Manually verify the VPA-study email before sending any message.",
            "Have an authorized human review and send one or both request drafts.",
            "On receipt, preserve raw files read-only and verify every SHA-256 and license term.",
            "Reject any dataset lacking animal-section identity, paired annotations, negative samples, or at least two independent adult rats.",
            "Keep direct-DN optimization and formal promotion closed after Purkinje training eligibility because subject-specific acoustics and direct DN physiology remain absent.",
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path) for path in required_paths
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = build_evidence()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output_path = args.output_dir / DEFAULT_OUTPUT.name
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
