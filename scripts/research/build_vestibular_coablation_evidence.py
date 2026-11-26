#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v66_vestibular_coablation"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
DEFAULT_OUTPUT = DERIVED_ROOT / "vestibular_coablation_evidence.json"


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


class _HTMLText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def html_text(path: Path) -> str:
    parser = _HTMLText()
    parser.feed(path.read_text(encoding="utf-8"))
    return " ".join(" ".join(parser.parts).split())


def pubmed_dois(path: Path) -> set[str]:
    return {
        (node.text or "").strip()
        for node in ET.parse(path).getroot().findall(".//ArticleId")
        if node.get("IdType") == "doi"
    }


def build_evidence() -> dict[str, Any]:
    paths = {
        "contract": METADATA_ROOT / "evidence_contract.json",
        "clean_mouse_excerpt": METADATA_ROOT / "PMC10690554_cochlear_utricular_excerpt.json",
        "utricle_bioc": METADATA_ROOT / "PMC3544304_bioc.xml",
        "utricle_pubmed": METADATA_ROOT / "pubmed_23100430.xml",
        "utricle_crossref": METADATA_ROOT / "crossref_10.1523_JNEUROSCI.1709-12.2012.json",
        "otolith_article": METADATA_ROOT / "PMC5552392_article.html",
        "otolith_pubmed": METADATA_ROOT / "pubmed_28618821.xml",
        "otolith_crossref": METADATA_ROOT / "crossref_10.1121_1.4984287.json",
        "otolith_oa": METADATA_ROOT / "PMC5552392_oa_file.xml",
        "europepmc": METADATA_ROOT / "search/europepmc_28618821.json",
        "biostudies": METADATA_ROOT / "search/biostudies_10.1121_1.4984287.json",
        "zenodo": METADATA_ROOT / "search/zenodo_10.1121_1.4984287.json",
        "github": METADATA_ROOT / "search/github_search.json",
        "datacite": METADATA_ROOT / "search/datacite_broad_search.json",
        "dryad": METADATA_ROOT / "search/dryad_broad_search.json",
    }
    for path in paths.values():
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(paths["contract"])
    excerpt = load_json(paths["clean_mouse_excerpt"])
    utricle = xml_text(paths["utricle_bioc"])
    otolith = html_text(paths["otolith_article"])
    europepmc = load_json(paths["europepmc"])["resultList"]["result"][0]
    biostudies = load_json(paths["biostudies"])
    zenodo = load_json(paths["zenodo"])
    github = load_json(paths["github"])

    if contract["frozen_date"] != "2026-08-02":
        raise ValueError("Unexpected evidence freeze date")
    if contract["clean_mouse_publication"]["doi"] not in {
        "10.1016/j.isci.2023.108372"
    }:
        raise ValueError("Clean-mouse publication mismatch")
    if contract["utricular_ablation_publication"]["doi"] not in pubmed_dois(paths["utricle_pubmed"]):
        raise ValueError("Utricular-ablation DOI mismatch")
    if contract["otolith_ultrasound_publication"]["doi"] not in pubmed_dois(paths["otolith_pubmed"]):
        raise ValueError("Otolith-ultrasound DOI mismatch")

    excerpt_text = " ".join(item["context"] for item in excerpt["excerpts"])
    clean_mouse_checks = {
        "cochlear_ablation_supported": "cochlear" in excerpt_text,
        "utricular_ablation_supported": "utric" in excerpt_text,
        "nearly_complete_joint_loss_supported": "nearly complete hair cell loss" in excerpt_text,
    }
    utricle_checks = {
        "six_percent_by_day_14_supported": "reduced hair cell numbers to 6% of normal by 14 days post-DT" in utricle,
        "persistent_vestibulomotor_phenotype_supported": "weak vestibulomotor phenotype was retained in most mice as late as 180 days post-DT" in utricle,
        "euthanasia_and_weight_loss_supported": "Approximately 10% of mice had to be euthanized due to sustained vestibulomotor problems and weight loss" in utricle,
    }
    otolith_checks = {
        "publication_identity_supported": europepmc.get("doi") == "10.1121/1.4984287",
        "species_supported": "oyster toadfish, Opsanus tau" in otolith,
        "five_mhz_supported": "5 MHz low-intensity focused ultrasound" in otolith,
        "single_unit_afferent_recording_supported": "Single-unit responses" in otolith and "afferent neurons" in otolith,
        "radiation_force_interpretation_supported": "radiation force" in otolith.lower(),
        "no_supplement_reported": europepmc.get("hasSuppl") == "N",
        "not_open_access_in_europepmc": europepmc.get("isOpenAccess") == "N",
    }
    if not all(clean_mouse_checks.values()):
        raise ValueError("Clean-mouse cochlear/utricular extraction incomplete")
    if not all(utricle_checks.values()):
        raise ValueError("Pou4f3-DTR vestibular phenotype extraction incomplete")
    if not all(otolith_checks.values()):
        raise ValueError("Otolith-ultrasound extraction incomplete")

    repository_audit = {
        "biostudies_result_count": int(biostudies.get("totalHits", 0)),
        "zenodo_result_count": int(zenodo.get("hits", {}).get("total", 0)),
        "github_repository_result_count": int(github.get("total_count", 0)),
        "protocol_linked_reusable_raw_dataset_verified": False,
        "animal_level_ultrasound_vestibular_raw_data_available": False,
        "trial_level_vestibular_afferent_traces_available": False,
    }
    gates = {
        "clean_mouse_cochlear_ablation_verified": True,
        "clean_mouse_utricular_ablation_verified": True,
        "vestibulomotor_phenotype_supported": True,
        "pure_auditory_ablation_design": False,
        "auditory_vs_vestibular_effect_separable": False,
        "ultrasound_can_activate_otolith_organs": True,
        "protocol_matched_vestibular_only_control_available": False,
        "animal_level_ultrasound_vestibular_raw_data_available": False,
        "vestibular_route_excluded": False,
        "direct_neural_route_identified": False,
        "direct_DN_subtype_response_available": False,
        "parameter_transfer_to_DN_protocol_allowed": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    return {
        "schema_version": 1,
        "evidence_id": "open_data_v66_vestibular_coablation",
        "status": "vestibular_coablation_invalidates_pure_auditory_interpretation_and_otolith_ultrasound_remains_unisolated_competitor",
        "frozen_contract": contract,
        "clean_mouse_coablation_audit": clean_mouse_checks,
        "pou4f3_dtr_utricular_ablation_audit": {
            **utricle_checks,
            "hair_cells_remaining_percent_day_14": 6.0,
            "persistent_phenotype_latest_reported_day": 180,
            "approximate_euthanized_fraction_percent": 10.0,
        },
        "otolith_ultrasound_audit": {
            **otolith_checks,
            "species": "oyster toadfish (Opsanus tau)",
            "carrier_frequency_mhz": 5.0,
            "recording_level": "single-unit vestibular afferent responses",
            "transfer_to_rat_dn_allowed": False,
        },
        "repository_audit": repository_audit,
        "gates": gates,
        "mechanism_competition": {
            "weakened_or_rejected": [
                "the clean-mouse intervention is a pure auditory ablation",
                "loss of clean-mouse response can be assigned uniquely to cochlear/auditory loss",
            ],
            "retained_models": [
                "auditory contribution",
                "vestibular otolith contribution",
                "somatosensory contribution",
                "direct neural contribution at an unidentified target",
                "combined sensory and direct pathways",
            ],
            "identified_mechanisms": [],
            "claim_boundary": "The Pou4f3-DTR clean-mouse intervention co-ablates cochlear and utricular hair cells, so auditory and vestibular causal effects are not separable. A 5 MHz oyster-toadfish study supports vestibular otolith afferents as an ultrasound-responsive competitor, but provides no protocol-matched rat control, no reusable animal-level raw dataset, and no DN recording.",
        },
        "required_next_actions": [
            "Acquire or generate protocol-matched auditory-only, vestibular-only, combined and sham interventions.",
            "Record ABR, vestibular afferent or vestibular-evoked signals, EMG and identity-resolved DN activity in the same animals.",
            "Use local-dose-matched DN-focus and off-focus conditions before assigning any effect to direct DN action.",
            "Keep direct DN parameter optimization and formal promotion blocked until animal-level raw data pass provenance review.",
        ],
        "source_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in paths.values()},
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
