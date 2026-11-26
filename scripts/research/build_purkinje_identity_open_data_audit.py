#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v61_purkinje_identity_search"
RAW_ROOT = PACK_ROOT / "raw"
METADATA_ROOT = PACK_ROOT / "metadata"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = METADATA_ROOT / "evidence_contract.json"
OUTPUT = DERIVED_ROOT / "purkinje_identity_open_data_audit.json"
CANDIDATE_OUTPUT = DERIVED_ROOT / "purkinje_identity_candidate_matrix.csv"


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def load_bioc_passages(path: Path) -> list[dict[str, Any]]:
    collection = json.loads(path.read_text(encoding="utf-8"))[0]
    return collection["documents"][0]["passages"]


def passage_text(passages: list[dict[str, Any]]) -> str:
    return "\n".join(row.get("text", "") for row in passages)


def pubmed_abstract(path: Path) -> str:
    root = ET.parse(path).getroot()
    return " ".join(
        "".join(item.itertext()) for item in root.findall(".//AbstractText")
    )


def parse_swc(path: Path) -> dict[str, Any]:
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        fields = stripped.split()
        rows.append(
            {
                "id": int(fields[0]),
                "type": int(fields[1]),
                "x": float(fields[2]),
                "y": float(fields[3]),
                "z": float(fields[4]),
                "radius": float(fields[5]),
                "parent": int(fields[6]),
            }
        )
    coordinates = np.asarray(
        [[row["x"], row["y"], row["z"]] for row in rows], dtype=np.float64
    )
    centered = coordinates - coordinates.mean(axis=0)
    singular_values = np.linalg.svd(centered, compute_uv=False)
    variance = singular_values**2
    variance_fraction = variance / variance.sum()
    soma_rows = [row for row in rows if row["type"] == 1]
    dendrite_rows = [row for row in rows if row["type"] == 3]
    return {
        "node_count": len(rows),
        "soma_node_count": len(soma_rows),
        "dendrite_node_count": len(dendrite_rows),
        "other_node_count": len(rows) - len(soma_rows) - len(dendrite_rows),
        "coordinate_extent": {
            axis: float(coordinates[:, index].max() - coordinates[:, index].min())
            for index, axis in enumerate("xyz")
        },
        "coordinate_minimum": {
            axis: float(coordinates[:, index].min())
            for index, axis in enumerate("xyz")
        },
        "coordinate_maximum": {
            axis: float(coordinates[:, index].max())
            for index, axis in enumerate("xyz")
        },
        "soma_radius_median": float(
            np.median([row["radius"] for row in soma_rows])
        ),
        "principal_variance_fraction": [float(value) for value in variance_fraction],
        "third_axis_variance_fraction": float(variance_fraction[-1]),
        "near_planar_morphology": bool(variance_fraction[-1] < 0.05),
        "root_count": sum(row["parent"] == -1 for row in rows),
        "parent_reference_complete": all(
            row["parent"] == -1 or 1 <= row["parent"] <= len(rows) for row in rows
        ),
    }


def score_candidate(
    *,
    candidate_id: str,
    species_rat: bool,
    adult: bool,
    purkinje_specific: bool,
    multi_soma_or_layer: bool,
    file_level_access: bool,
    derivative_license: bool,
    raw_or_annotation: bool,
    animal_or_section_identity: bool,
    evidence_class: str,
    permitted_use: str,
    blocker: str,
) -> dict[str, Any]:
    fields = {
        "species_rat": species_rat,
        "adult": adult,
        "purkinje_specific": purkinje_specific,
        "multi_soma_or_layer": multi_soma_or_layer,
        "file_level_access": file_level_access,
        "derivative_license": derivative_license,
        "raw_or_annotation": raw_or_annotation,
        "animal_or_section_identity": animal_or_section_identity,
    }
    return {
        "candidate_id": candidate_id,
        "evidence_class": evidence_class,
        **fields,
        "requirements_passed": sum(fields.values()),
        "requirements_total": len(fields),
        "upgrade_eligible": all(fields.values()),
        "permitted_use": permitted_use,
        "primary_blocker": blocker,
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def build_audit() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_purkinje_identity_candidate_scoring":
        raise ValueError("v61 evidence contract is not frozen")
    paths = {
        name: (
            RAW_ROOT / name
            if name in {"PMC6592903_Fig4.jpg", "alxP.CNG.swc", "alxP.png"}
            else METADATA_ROOT / name
        )
        for name in contract["input_sha256"]
    }
    for name, expected_digest in contract["input_sha256"].items():
        if digest(paths[name]) != expected_digest:
            raise ValueError(f"v61 input hash mismatch: {name}")

    aged_oa = (METADATA_ROOT / "PMC11027960_oa_file.xml").read_text(
        encoding="utf-8"
    )
    aged_crossref = json.loads(
        (METADATA_ROOT / "crossref_10.1002_cne.25610.json").read_text(
            encoding="utf-8"
        )
    )["message"]
    aged_passages = load_bioc_passages(METADATA_ROOT / "PMC11027960_bioc.json")
    aged_text = passage_text(aged_passages)
    vpa_passages = load_bioc_passages(METADATA_ROOT / "PMC6592903_bioc.json")
    vpa_text = passage_text(vpa_passages)
    pv_abstract = pubmed_abstract(METADATA_ROOT / "pubmed_pv_subtypes.xml")
    neuromorpho = json.loads(
        (METADATA_ROOT / "neuromorpho_rat_purkinje_api.json").read_text(
            encoding="utf-8"
        )
    )
    neuron_rows = neuromorpho.get("_embedded", {}).get("neuronResources", [])
    eligible_morphologies = [
        row
        for row in neuron_rows
        if row.get("age_classification") == "adult"
        and "Soma" in str(row.get("domain"))
        and "3D" in str(row.get("attributes"))
    ]
    neuron_861 = json.loads(
        (METADATA_ROOT / "neuromorpho_neuron_861.json").read_text(
            encoding="utf-8"
        )
    )
    terms = (METADATA_ROOT / "neuromorpho_terms.html").read_text(
        encoding="utf-8", errors="replace"
    )
    cil_tls = (METADATA_ROOT / "cil_39010_tls_audit.txt").read_text(
        encoding="utf-8", errors="replace"
    )
    swc_audit = parse_swc(RAW_ROOT / "alxP.CNG.swc")
    figure = Image.open(RAW_ROOT / "PMC6592903_Fig4.jpg")

    candidates = [
        score_candidate(
            candidate_id="aged_rat_calbindin_cne_25610",
            species_rat=True,
            adult=True,
            purkinje_specific=True,
            multi_soma_or_layer=True,
            file_level_access=False,
            derivative_license=False,
            raw_or_annotation=False,
            animal_or_section_identity=False,
            evidence_class="paper_level_purkinje_identity_and_stereology",
            permitted_use="aggregate biological identity support only",
            blocker="No open raw images or machine-readable soma annotations; version-of-record license is CC BY-NC-ND 4.0.",
        ),
        score_candidate(
            candidate_id="vpa_rat_calbindin_srep_45667",
            species_rat=True,
            adult=True,
            purkinje_specific=True,
            multi_soma_or_layer=True,
            file_level_access=True,
            derivative_license=True,
            raw_or_annotation=False,
            animal_or_section_identity=False,
            evidence_class="cc_by_representative_figure_and_aggregate_counts",
            permitted_use="morphological recognition and aggregate trend support",
            blocker="Full images and animal-level annotations are available only on reasonable request.",
        ),
        score_candidate(
            candidate_id="pv_purkinje_subtypes_mcn_103650",
            species_rat=False,
            adult=True,
            purkinje_specific=False,
            multi_soma_or_layer=True,
            file_level_access=False,
            derivative_license=False,
            raw_or_annotation=False,
            animal_or_section_identity=False,
            evidence_class="mouse_pv_subtype_constraint",
            permitted_use="negative identity constraint only",
            blocker="Mouse aggregate evidence demonstrates PV heterogeneity but supplies no open adult-rat soma truth.",
        ),
        score_candidate(
            candidate_id="neuromorpho_861_alxP",
            species_rat=True,
            adult=True,
            purkinje_specific=True,
            multi_soma_or_layer=False,
            file_level_access=True,
            derivative_license=True,
            raw_or_annotation=True,
            animal_or_section_identity=True,
            evidence_class="single_cell_3d_morphology",
            permitted_use="research morphology prior only",
            blocker="One reconstructed cell cannot define population identity or a soma-layer mask.",
        ),
        score_candidate(
            candidate_id="cil_39010_p9_rat_purkinje",
            species_rat=True,
            adult=False,
            purkinje_specific=True,
            multi_soma_or_layer=False,
            file_level_access=False,
            derivative_license=False,
            raw_or_annotation=False,
            animal_or_section_identity=False,
            evidence_class="developmental_single_cell_image_discovery",
            permitted_use="none until verified access is restored",
            blocker="P9 single-cell image; repository TLS certificate expired on 2026-08-01.",
        ),
    ]
    upgrade_candidates = [row for row in candidates if row["upgrade_eligible"]]

    payload = {
        "schema_version": "dnsca.purkinje_identity_open_data_audit.v1",
        "status": "no_open_adult_rat_purkinje_soma_layer_truth_morphology_prior_only",
        "contract": contract,
        "search_date": "2026-08-02",
        "candidate_count": len(candidates),
        "upgrade_eligible_candidate_count": len(upgrade_candidates),
        "candidate_matrix": candidates,
        "source_audits": {
            "aged_rat_calbindin": {
                "pmc_open_access_api_error": "idIsNotOpenAccess" in aged_oa,
                "pmc_manuscript_license": aged_passages[0]
                .get("infons", {})
                .get("license"),
                "crossref_license_urls": [
                    row.get("URL") for row in aged_crossref.get("license", [])
                ],
                "calbindin_restricted_to_purkinje_in_cerebellum": (
                    "expression in the cerebellum is restricted to PCs" in aged_text
                ),
                "open_raw_images": False,
                "open_soma_annotations": False,
            },
            "vpa_rat_calbindin": {
                "oa_license_cc_by": any(
                    "Creative Commons Attribution 4.0" in row.get("text", "")
                    or "Creative Commons Attribution 4.0"
                    in str(row.get("infons", {}).get("license", ""))
                    for row in vpa_passages
                ),
                "full_dataset_on_reasonable_request": (
                    "available from the corresponding author on reasonable request"
                    in vpa_text
                ),
                "representative_figure_dimensions": list(figure.size),
                "open_representative_figure": True,
                "open_raw_images": False,
                "open_soma_annotations": False,
            },
            "pv_subtype_constraint": {
                "publication_doi": "10.1016/j.mcn.2021.103650",
                "abstract_states_pv_subpopulation": (
                    "parvalbumin labels a subpopulation of PCs" in pv_abstract
                ),
                "abstract_states_high_low_expression": (
                    "high and low expression" in pv_abstract
                ),
                "effect_on_v60": (
                    "PV object distributions cannot be relabeled as complete Purkinje soma distributions."
                ),
            },
            "neuromorpho_rat_purkinje": {
                "api_result_count": len(neuron_rows),
                "adult_soma_3d_result_count": len(eligible_morphologies),
                "adult_soma_3d_neuron_ids": [
                    row["neuron_id"] for row in eligible_morphologies
                ],
                "neuron_861_metadata": {
                    key: neuron_861.get(key)
                    for key in (
                        "neuron_id",
                        "neuron_name",
                        "archive",
                        "age_classification",
                        "species",
                        "strain",
                        "stain",
                        "domain",
                        "attributes",
                        "physical_Integrity",
                        "soma_surface",
                        "surface",
                        "volume",
                    )
                },
                "cc_by_4_license_verified": (
                    "Creative Commons Attribution 4.0 International License" in terms
                ),
                "swc_audit": swc_audit,
            },
            "cell_image_library": {
                "image_id": 39010,
                "certificate_not_after": (
                    re.search(r"notAfter=(.+)", cil_tls).group(1)
                    if re.search(r"notAfter=(.+)", cil_tls)
                    else None
                ),
                "verified_download_completed": False,
                "reason": "Repository TLS certificate was expired at the 2026-08-02 audit.",
            },
        },
        "gates": {
            "open_adult_rat_purkinje_morphology_prior_available": True,
            "open_adult_rat_multi_soma_annotation_available": False,
            "open_adult_rat_purkinje_soma_layer_truth_available": False,
            "v60_pv_objects_may_be_reclassified_as_purkinje": False,
            "purkinje_specific_identity_available": False,
            "purkinje_soma_layer_mask_available": False,
            "direct_DN_parameter_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "required_next_data": [
            "Request raw calbindin-D28k cerebellar images, animal/session identifiers and soma coordinates or masks from the adult-rat studies.",
            "Obtain at least two independent adult-rat Purkinje-identified animals for morphology/classifier validation; one SWC is insufficient.",
            "Require blinded Purkinje soma annotations with explicit negative examples from molecular and deep cerebellar regions.",
            "Register resulting soma coordinates to WHS v4 before replacing the v60 PV proxy.",
        ],
        "blockers": [
            "No searched source provides open adult-rat multi-soma or soma-layer ground truth with reusable files.",
            "The only open adult-rat 3D Purkinje morphology found is one cell and cannot train or validate a population classifier.",
            "The reusable VPA paper figure is aggregate and lacks raw pixel-level or soma-level annotations.",
            "PV is an incomplete and heterogeneous Purkinje marker, so v60 cannot be upgraded by marker name alone.",
            "No candidate links Purkinje identity to subject-specific skull acoustics or direct DN ultrasound physiology.",
        ],
        "source_sha256": {
            str(path.relative_to(ROOT)): digest(path) for path in paths.values()
        },
    }
    return payload, candidates


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    args = parser.parse_args()
    payload, candidates = build_audit()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / OUTPUT.name).write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    write_csv(args.output_dir / CANDIDATE_OUTPUT.name, candidates)
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
