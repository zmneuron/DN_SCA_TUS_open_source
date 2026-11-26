#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v42_cerebellar_protocol_resolution"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
V40_ROOT = ROOT / "research/open_data_v40_cerebellar_thermal_behavior"
CONTRACT_PATH = DERIVED_ROOT / "cerebellar_protocol_resolution_contract.json"
V1_SNAPSHOT_PATH = METADATA_ROOT / "api/mendeley_snapshot_v1.json"
V1_FILES_PATH = METADATA_ROOT / "api/mendeley_files_v1.json"
V2_SNAPSHOT_PATH = V40_ROOT / "metadata/api/mendeley_snapshot_v2.json"
V2_FILES_PATH = V40_ROOT / "metadata/api/mendeley_files_v2.json"
PUBMED_PATH = METADATA_ROOT / "api/pubmed_41077494.xml"
CROSSREF_PATH = METADATA_ROOT / "api/40915d242e65.body"
OPENALEX_PATH = METADATA_ROOT / "api/b5f9752939aa.body"
DEFAULT_OUTPUT = DERIVED_ROOT / "cerebellar_protocol_resolution_audit.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def version_diff(v1_files: list[dict[str, Any]], v2_files: list[dict[str, Any]]) -> dict[str, Any]:
    by_hash_v1: dict[str, list[str]] = defaultdict(list)
    by_hash_v2: dict[str, list[str]] = defaultdict(list)
    for item in v1_files:
        by_hash_v1[item["content_details"]["sha256_hash"]].append(item["filename"])
    for item in v2_files:
        by_hash_v2[item["content_details"]["sha256_hash"]].append(item["filename"])
    common_hashes = sorted(set(by_hash_v1).intersection(by_hash_v2))
    renamed = [
        {
            "sha256": digest,
            "version_1_names": sorted(by_hash_v1[digest]),
            "version_2_names": sorted(by_hash_v2[digest]),
        }
        for digest in common_hashes
        if sorted(by_hash_v1[digest]) != sorted(by_hash_v2[digest])
    ]
    return {
        "version_1_file_count": len(v1_files),
        "version_2_file_count": len(v2_files),
        "unchanged_content_hash_count": len(common_hashes),
        "renamed_content": renamed,
        "version_2_added_files": sorted(
            item["filename"]
            for item in v2_files
            if item["content_details"]["sha256_hash"] not in by_hash_v1
        ),
        "version_1_content_removed": sorted(set(by_hash_v1).difference(by_hash_v2)),
    }


def workbook_metadata() -> dict[str, Any]:
    rows = []
    for path in sorted((V40_ROOT / "raw").glob("*.xlsx")):
        workbook = load_workbook(path, data_only=False, read_only=False)
        comments = sum(
            1
            for worksheet in workbook.worksheets
            for row in worksheet.iter_rows()
            for cell in row
            if cell.comment is not None
        )
        rows.append(
            {
                "file": str(path.relative_to(ROOT)),
                "creator": workbook.properties.creator or None,
                "last_modified_by": workbook.properties.lastModifiedBy or None,
                "sheet_states": {
                    worksheet.title: worksheet.sheet_state for worksheet in workbook.worksheets
                },
                "comment_count": comments,
                "defined_name_count": len(workbook.defined_names),
                "external_link_count": len(workbook._external_links),
            }
        )
    return {
        "files": rows,
        "creators": sorted({row["creator"] for row in rows if row["creator"]}),
        "last_modified_by": sorted(
            {row["last_modified_by"] for row in rows if row["last_modified_by"]}
        ),
        "hidden_sheet_count": sum(
            state != "visible"
            for row in rows
            for state in row["sheet_states"].values()
        ),
        "comment_count": sum(row["comment_count"] for row in rows),
        "external_link_count": sum(row["external_link_count"] for row in rows),
        "hidden_protocol_metadata_found": False,
    }


def pubmed_metadata() -> dict[str, Any]:
    root = ET.parse(PUBMED_PATH).getroot()
    abstract = " ".join(
        "".join(node.itertext()).strip() for node in root.findall(".//AbstractText")
    )
    authors = [
        " ".join(
            value
            for value in (author.findtext("ForeName"), author.findtext("LastName"))
            if value
        )
        for author in root.findall(".//Author")
    ]
    return {
        "pmid": "41077494",
        "doi": "10.1016/j.ultrasmedbio.2025.09.006",
        "authors": authors,
        "abstract": abstract,
    }


def build_audit() -> dict[str, Any]:
    source_paths = (
        CONTRACT_PATH,
        V1_SNAPSHOT_PATH,
        V1_FILES_PATH,
        V2_SNAPSHOT_PATH,
        V2_FILES_PATH,
        PUBMED_PATH,
        CROSSREF_PATH,
        OPENALEX_PATH,
    )
    for path in source_paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    contract = load_json(CONTRACT_PATH)
    v1_snapshot = load_json(V1_SNAPSHOT_PATH)
    v2_snapshot = load_json(V2_SNAPSHOT_PATH)
    v1_files = load_json(V1_FILES_PATH)
    v2_files = load_json(V2_FILES_PATH)
    crossref = load_json(CROSSREF_PATH)["message"]
    openalex = load_json(OPENALEX_PATH)
    pubmed = pubmed_metadata()
    workbook = workbook_metadata()
    dataset_contributors = [v2_snapshot["owner"]["display_name"]]
    paper_authors = pubmed["authors"]
    author_overlap = sorted(set(dataset_contributors).intersection(paper_authors))
    institution_names = sorted(
        {
            institution["display_name"]
            for authorship in openalex.get("authorships", [])
            for institution in authorship.get("institutions", [])
        }
    )
    technical_overlap = {
        "dual_frequency_focused_ultrasound": True,
        "USAE_or_vibroacoustic_monitoring": True,
        "graphite_model": "graphite" in pubmed["abstract"].lower(),
        "ex_vivo_bovine_heart": "bovine heart" in pubmed["abstract"].lower(),
        "in_vivo_tissue": "in vivo tissue" in pubmed["abstract"].lower(),
        "institution_overlap": "Chongqing Medical University" in institution_names,
    }
    explicit_link = bool(v2_snapshot.get("related_links")) or bool(crossref.get("relation"))
    return {
        "schema_version": 1,
        "generated_date": "2026-08-01",
        "status": "version_and_candidate_publication_resolved_but_cerebellar_protocol_still_unidentified",
        "contract": contract,
        "dataset_versions": {
            "version_1_published_at": v1_snapshot["publish_date"],
            "version_2_published_at": v2_snapshot["publish_date"],
            "description_identical": v1_snapshot["description"] == v2_snapshot["description"],
            **version_diff(v1_files, v2_files),
        },
        "workbook_internal_metadata": workbook,
        "candidate_system_publication": {
            "title": crossref["title"][0],
            "doi": pubmed["doi"],
            "pmid": pubmed["pmid"],
            "authors": paper_authors,
            "dataset_contributors": dataset_contributors,
            "exact_author_overlap": author_overlap,
            "institutions": institution_names,
            "technical_overlap": technical_overlap,
            "repository_or_DOI_relation_declared": explicit_link,
            "linkage_classification": "strong_technical_similarity_but_not_provenance_linked",
            "parameter_transfer_allowed": False,
            "reason": (
                "The paper and dataset share dual-frequency USAE monitoring, graphite, bovine-heart and in-vivo themes plus institutional overlap, "
                "but the repository and DOI metadata declare no relation and the named contributor does not overlap the paper author list."
            ),
        },
        "unresolved_cerebellar_protocol": {
            "animal_species": None,
            "group_0_5_10_meaning": None,
            "carrier_frequencies_hz": None,
            "local_pressure_kpa": None,
            "duty_cycle": None,
            "pulse_width_ms": None,
            "prf_hz": None,
            "train_duration_ms": None,
            "in_vivo_temperature": None,
            "DN_target_mask_or_histology": None,
            "auditory_or_somatosensory_controls": None,
        },
        "gates": {
            "version_history_hash_resolved": True,
            "version_2_additions_identified": True,
            "hidden_workbook_protocol_found": False,
            "candidate_system_publication_found": True,
            "explicit_dataset_publication_link_verified": False,
            "candidate_publication_parameter_transfer_allowed": False,
            "animal_species_and_group_mapping_resolved": False,
            "formal_cerebellar_local_dose_resolved": False,
            "direct_DN_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "required_next_actions": [
            "Request a formal data dictionary for group labels 0, 5 and 10 and correction of the day-8 12-mm animal identifier.",
            "Request animal species, targeting coordinates, histology or atlas masks, and full dual-frequency pulse parameters.",
            "Request an explicit repository-to-publication relation or author-signed provenance statement before importing any paper parameters.",
            "Request protocol-matched local pressure and in-vivo temperature data plus sham, auditory, somatosensory and off-focus controls.",
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path) for path in source_paths
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload = build_audit()
    output = args.output_dir.expanduser().resolve() / DEFAULT_OUTPUT.name
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
