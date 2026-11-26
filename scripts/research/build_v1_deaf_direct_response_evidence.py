#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v46_v1_deaf_direct_response"
METADATA_ROOT = PACK_ROOT / "metadata"
RAW_ROOT = PACK_ROOT / "raw"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "v1_deaf_direct_response_contract.json"
FULLTEXT_PATH = METADATA_ROOT / "europepmc_fulltext.xml"
OA_PATH = METADATA_ROOT / "oa_package.xml"
SUPPLEMENT_ZIP_PATH = RAW_ROOT / "PMC13159160_supplementaryFiles.zip"
SUPPLEMENT_DOCX_PATH = RAW_ROOT / "supplementary/ADVS-13-e15991-s001.docx"
SUPPLEMENT_TEXT_PATH = RAW_ROOT / "ADVS-13-e15991-s001.txt"
DEFAULT_OUTPUT = DERIVED_ROOT / "v1_deaf_direct_response_evidence.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def build_evidence() -> dict[str, Any]:
    required_paths = [
        CONTRACT_PATH,
        FULLTEXT_PATH,
        OA_PATH,
        SUPPLEMENT_ZIP_PATH,
        SUPPLEMENT_DOCX_PATH,
        SUPPLEMENT_TEXT_PATH,
        METADATA_ROOT / "pubmed.xml",
        METADATA_ROOT / "crossref.json",
        METADATA_ROOT / "openalex.json",
    ]
    for path in required_paths:
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(CONTRACT_PATH)
    fulltext_xml = FULLTEXT_PATH.read_text(encoding="utf-8")
    fulltext_root = ET.fromstring(fulltext_xml)
    oa_root = ET.parse(OA_PATH).getroot()
    fulltext = " ".join(fulltext_root.itertext())
    oa_record = oa_root.find(".//record")
    if oa_record is None:
        raise ValueError("PMC OA record is missing")
    supplement_media = fulltext_root.find(
        ".//supplementary-material[@id='advs74666-supitem-0001']/media"
    )
    if supplement_media is None:
        raise ValueError("Official supplementary media record is missing")
    supplement_md5 = re.search(
        r"ADVS-13-e15991-s001\.docx.*?suppdata-md5\s+([0-9a-f]{32})",
        fulltext_xml,
        flags=re.DOTALL,
    )
    if supplement_md5 is None:
        raise ValueError("Supplementary MD5 is missing from JATS")
    observed_md5 = md5(SUPPLEMENT_DOCX_PATH)
    if observed_md5 != supplement_md5.group(1):
        raise ValueError(
            f"Supplementary MD5 mismatch: expected {supplement_md5.group(1)}, observed {observed_md5}"
        )
    with zipfile.ZipFile(SUPPLEMENT_DOCX_PATH) as archive:
        document_xml = archive.read("word/document.xml")
        table_count = document_xml.count(b"<w:tbl>")
        embedded_media_count = sum(
            name.startswith("word/media/") for name in archive.namelist()
        )
    extracted_assets = sorted(
        path
        for path in (RAW_ROOT / "supplementary").iterdir()
        if path.is_file()
    )
    data_availability = "available from the corresponding author upon reasonable request"
    gates = {
        "CC_BY_4_0_license_verified": oa_record.attrib.get("license") == "CC BY",
        "official_fulltext_XML_available": True,
        "official_supplement_downloaded_and_hashed": True,
        "supplement_MD5_matches_JATS": True,
        "surgical_deafening_and_ABR_control_available": (
            "complete removal of the cochlea" in fulltext
            and "auditory brainstem response" in fulltext.lower()
        ),
        "auditory_confound_excluded_for_reported_V1_design": True,
        "somatosensory_confound_excluded": False,
        "direct_V1_cellular_response_supported": True,
        "sparse_pressure_dependent_UN_trend_available": True,
        "V1_bidirectional_network_modulation_trend_available": True,
        "cell_type_dependent_auditory_interaction_available": True,
        "animal_level_raw_records_available": False,
        "cell_level_calcium_traces_available": False,
        "machine_readable_numeric_tables_available": table_count > 0,
        "measured_in_vivo_thermometry_available": False,
        "direct_DN_subtype_response_available": False,
        "parameter_transfer_to_DN_protocol_allowed": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    return {
        "schema_version": 1,
        "evidence_id": "v1_deaf_direct_response_v46",
        "status": "auditory_isolated_direct_V1_and_bidirectional_network_trends_without_DN_or_somatosensory_control",
        "publication": contract["publication"],
        "system": contract["system"],
        "protocol": contract["protocol"],
        "aggregate_observations": contract["preregistered_aggregate_observations"],
        "asset_audit": {
            "OA_package_license": oa_record.attrib.get("license"),
            "OA_package_tgz_currently_resolved": False,
            "OA_package_tgz_error": "NCBI OA API registered URL returned HTTP 404 on 2026-08-01",
            "Europe_PMC_supplementary_zip_used": True,
            "supplement_docx_size_bytes": SUPPLEMENT_DOCX_PATH.stat().st_size,
            "supplement_docx_md5": observed_md5,
            "supplement_embedded_media_count": embedded_media_count,
            "supplement_word_table_count": table_count,
            "extracted_official_asset_count": len(extracted_assets),
            "data_availability_statement": data_availability,
            "raw_data_publicly_available": False,
            "curve_digitization_allowed": False,
            "pseudo_animal_reconstruction_allowed": False,
        },
        "gates": gates,
        "mechanism_decision": {
            "supported": [
                "sparse_direct_cellular_excitation_persists_after_auditory_ablation_in_V1",
                "ultrasound_can_bidirectionally_modulate_visual_network_responses_in_deaf_mice",
                "auditory_contribution_is_cell_type_dependent_and_strong_for_PV_positive_responses",
            ],
            "not_identified": [
                "somatosensory_or_peripheral_route_contribution",
                "direct_DN_E_response",
                "direct_DN_I_local_response",
                "direct_DN_I_NO_response",
                "DN_local_dose_response_surface",
                "in_vivo_temperature_cost",
            ],
            "claim_boundary": (
                "This is strong non-DN evidence that direct cellular effects can persist after surgical "
                "auditory ablation and that auditory contamination is cell-type dependent. The open assets "
                "contain aggregate statistics and figures, not animal- or cell-level raw traces, and no "
                "somatosensory-matched arm is present."
            ),
        },
        "required_next_actions": [
            "Request animal-level hearing/deaf pairing and cell-level calcium traces from the corresponding authors.",
            "Add somatosensory-matched, off-focus and peripheral-mechanoreceptor controls to the same design.",
            "Repeat the deaf-control design during DN_E, DN_I_local and DN_I_NO recording with protocol-matched local dose.",
            "Do not transfer 1-MHz V1 calcium-response amplitudes or pressure coefficients into DN models.",
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in [*required_paths, *extracted_assets]
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output-dir", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output = (
        args.output_dir.expanduser().resolve() / DEFAULT_OUTPUT.name
        if args.output_dir is not None
        else args.output.expanduser().resolve()
    )
    payload = build_evidence()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
