#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v67_vestibular_specific_control_design"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
DEFAULT_OUTPUT = DERIVED_ROOT / "vestibular_specific_control_design_evidence.json"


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


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pubmed_dois(path: Path) -> set[str]:
    return {
        (node.text or "").strip()
        for node in ET.parse(path).getroot().findall(".//ArticleId")
        if node.get("IdType") == "doi"
    }


def build_evidence() -> dict[str, Any]:
    paths = {
        "contract": METADATA_ROOT / "evidence_contract.json",
        "oc90_article": METADATA_ROOT / "PMC2567131_article.html",
        "afferent_article": METADATA_ROOT / "PMC2580812_article.html",
        "oc90_pubmed": METADATA_ROOT / "pubmed_18355969.xml",
        "afferent_pubmed": METADATA_ROOT / "pubmed_18661184.xml",
        "otop1_vor_pubmed": METADATA_ROOT / "pubmed_30969887.xml",
        "oc90_crossref": METADATA_ROOT / "crossref_10.1016_j.neuroscience.2008.01.055.json",
        "afferent_crossref": METADATA_ROOT / "crossref_10.1007_s10162-008-0132-0.json",
        "otop1_vor_crossref": METADATA_ROOT / "crossref_10.1152_jn.00811.2018.json",
        "europepmc": METADATA_ROOT / "search/europepmc_oc90.json",
        "github": METADATA_ROOT / "search/github.json",
        "datacite": METADATA_ROOT / "search/datacite_oc90.json",
    }
    for path in paths.values():
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(paths["contract"])
    oc90_text = html_text(paths["oc90_article"])
    afferent_text = html_text(paths["afferent_article"])
    if contract["frozen_date"] != "2026-08-02":
        raise ValueError("Unexpected freeze date")
    if "10.1016/j.neuroscience.2008.01.055" not in pubmed_dois(paths["oc90_pubmed"]):
        raise ValueError("Oc90 DOI mismatch")
    if "10.1007/s10162-008-0132-0" not in pubmed_dois(paths["afferent_pubmed"]):
        raise ValueError("Otoconia-afferent DOI mismatch")
    if "10.1152/jn.00811.2018" not in pubmed_dois(paths["otop1_vor_pubmed"]):
        raise ValueError("Otop1 VOR DOI mismatch")

    model_checks = {
        "oc90_normal_hearing_by_abr_dpoae": (
            "Oc90 null mice had normal hearing, as measured by auditory brainstem responses (ABRs) and distortion products of otoacoustic emissions (DPOAEs)"
            in oc90_text
        ),
        "otop1_normal_abr_dpoae_reported": (
            "ABR thresholds and DPOAE amplitudes were also normal for the Otop1"
            in oc90_text
        ),
        "otop1_and_nox3_lack_otoconia": (
            "two mutant strains of mice that lack otoconia" in afferent_text
        ),
        "macular_afferents_remain_spontaneously_active": (
            "macular primary afferent neurons exhibit robust resting discharge activity"
            in afferent_text
        ),
    }
    if not all(model_checks.values()):
        raise ValueError("Vestibular-control design extraction incomplete")

    repository_audit = {
        "biostudies_exact_doi_hits": 0,
        "zenodo_exact_doi_hits": 0,
        "datacite_linked_dataset_hits": len(load_json(paths["datacite"]).get("data", [])),
        "github_search_result_count": int(load_json(paths["github"]).get("total_count", 0)),
        "github_exact_raw_data_repository_verified": False,
        "animal_level_ultrasound_records_available": False,
    }
    gates = {
        "auditory_intact_otoconia_deficient_model_supported": True,
        "otoconia_deficiency_is_complete_vestibular_ablation": False,
        "protocol_matched_ultrasound_control_available": False,
        "animal_level_ultrasound_records_available": False,
        "auditory_vs_vestibular_effect_separable_now": False,
        "future_vestibular_specific_control_design_supported": True,
        "direct_DN_subtype_response_available": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    return {
        "schema_version": 1,
        "evidence_id": "open_data_v67_vestibular_specific_control_design",
        "status": "auditory_intact_otoconia_deficient_models_support_future_control_design_without_ultrasound_response_data",
        "frozen_contract": contract,
        "model_characterization": model_checks,
        "repository_audit": repository_audit,
        "gates": gates,
        "mechanism_competition": {
            "identified_mechanisms": [],
            "claim_boundary": "Oc90-null and Otop1-tilted mice support a future auditory-intact, otoconia-impaired control design. No protocol-matched ultrasound response dataset was found, otoconia deficiency is not complete vestibular ablation, and no DN parameter transfer is allowed.",
        },
        "required_next_actions": contract["required_future_matrix"],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path) for path in paths.values()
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
    (args.output_dir / DEFAULT_OUTPUT.name).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
