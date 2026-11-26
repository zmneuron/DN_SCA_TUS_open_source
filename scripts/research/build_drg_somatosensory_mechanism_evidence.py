#!/usr/bin/env python3
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import shlex
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
from pypdf import PdfReader
from scipy.stats import fisher_exact


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v49_drg_somatosensory_mechanism"
METADATA_ROOT = PACK_ROOT / "metadata"
PUBLICATION_ROOT = PACK_ROOT / "raw/publication"
GEO_ROOT = PACK_ROOT / "raw/geo"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "drg_somatosensory_mechanism_contract.json"
DEFAULT_OUTPUT = DERIVED_ROOT / "drg_somatosensory_mechanism_evidence.json"

PUBLICATION_FILES = (
    "article.pdf",
    "article.txt",
    "MOESM1.pdf",
    "MOESM1.txt",
    "MOESM2.xlsx",
    "MOESM3.xlsx",
    "MOESM4.xlsx",
    "MOESM5.xlsx",
    "MOESM6.xlsx",
)
GEO_FILES = (
    "GSE275643_sampleTable_matrix.txt.gz",
    "GSE275643_series_matrix.txt.gz",
    "GSE275643_tmm_counts.txt.gz",
    "GSE275643_tpm_counts.txt.gz",
)
METADATA_FILES = (
    "article.html",
    "crossref_article.json",
    "crossref_preprint.json",
    "crossref_title.json",
    "europepmc_doi.json",
    "geo_esearch_GSE27564.json",
    "geo_esummary_GSE27564.json",
    "geo_esummary_GSE275643.json",
    "GSE275643_matrix_listing.html",
    "GSE275643_soft.txt",
    "GSE275643_suppl_listing.html",
    "openalex.json",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_supplement_cell_table() -> pd.DataFrame:
    frame = pd.read_excel(PUBLICATION_ROOT / "MOESM3.xlsx", header=None)
    frame.columns = [
        "row_number",
        "sample_ID",
        "diameter_um",
        "responder",
        "kinetics",
        "cluster_Zeisel",
        "cluster_Usoskin",
        "cluster_Sharma",
    ]
    frame = frame.iloc[1:].copy()
    frame["row_number"] = pd.to_numeric(frame["row_number"], errors="raise").astype(int)
    frame["diameter_um"] = pd.to_numeric(frame["diameter_um"], errors="raise")
    return frame


def parse_geo_sample_table() -> pd.DataFrame:
    return pd.read_csv(
        GEO_ROOT / "GSE275643_sampleTable_matrix.txt.gz",
        sep="\t",
    )


@lru_cache(maxsize=None)
def read_count_matrix_index(path: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        header = shlex.split(handle.readline().strip())
        gene_ids = []
        for line_number, line in enumerate(handle, start=2):
            fields = shlex.split(line.strip())
            if len(fields) != len(header) + 1:
                raise ValueError(
                    f"{path.name}:{line_number} has {len(fields)} fields; expected {len(header) + 1}"
                )
            gene_ids.append(fields[0])
    return tuple(header), tuple(gene_ids)


def response_count_rows(frame: pd.DataFrame) -> list[dict[str, Any]]:
    counts = (
        frame.groupby(["cluster_Sharma", "responder"], dropna=False)
        .size()
        .unstack(fill_value=0)
    )
    rows = []
    for subtype, values in counts.sort_index().iterrows():
        yes = int(values.get("YES", 0))
        no = int(values.get("NO", 0))
        rows.append(
            {
                "cluster_Sharma": subtype,
                "responder_cells": yes,
                "nonresponder_cells": no,
                "total_cells": yes + no,
                "responder_fraction": yes / (yes + no),
            }
        )
    return rows


def build_evidence() -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame]:
    source_paths = [
        CONTRACT_PATH,
        *(METADATA_ROOT / name for name in METADATA_FILES),
        *(PUBLICATION_ROOT / name for name in PUBLICATION_FILES),
        *(GEO_ROOT / name for name in GEO_FILES),
    ]
    for path in source_paths:
        if not path.is_file():
            raise FileNotFoundError(path)

    contract = load_json(CONTRACT_PATH)
    article_crossref = load_json(METADATA_ROOT / "crossref_article.json")["message"]
    preprint_crossref = load_json(METADATA_ROOT / "crossref_preprint.json")["message"]
    europe_pmc = load_json(METADATA_ROOT / "europepmc_doi.json")
    wrong_geo = load_json(METADATA_ROOT / "geo_esummary_GSE27564.json")["result"]["200027564"]
    correct_geo = load_json(METADATA_ROOT / "geo_esummary_GSE275643.json")["result"]["200275643"]
    article_text = (PUBLICATION_ROOT / "article.txt").read_text(encoding="utf-8")
    supplement_text = (PUBLICATION_ROOT / "MOESM1.txt").read_text(encoding="utf-8")
    supplement_cells = parse_supplement_cell_table()
    geo_cells = parse_geo_sample_table()

    if supplement_cells["sample_ID"].duplicated().any() or geo_cells["sample_ID"].duplicated().any():
        raise ValueError("Cell sample identifiers must be unique")
    joined = supplement_cells.merge(
        geo_cells,
        on="sample_ID",
        how="outer",
        indicator=True,
        validate="one_to_one",
    )
    if set(joined["_merge"]) != {"both"}:
        raise ValueError("Official supplement and GEO sample identities do not match")
    joined = joined.drop(columns=["_merge"])

    tmm_header, tmm_genes = read_count_matrix_index(GEO_ROOT / "GSE275643_tmm_counts.txt.gz")
    tpm_header, tpm_genes = read_count_matrix_index(GEO_ROOT / "GSE275643_tpm_counts.txt.gz")
    expected_matrix_ids = {
        sample_name.removeprefix("S_")
        for sample_name in geo_cells["sample_Name"]
    }
    matrix_ids_match = set(tmm_header) == expected_matrix_ids == set(tpm_header)
    tmm_only_gene_ids = sorted(set(tmm_genes) - set(tpm_genes))
    shared_gene_count = len(set(tmm_genes) & set(tpm_genes))

    joined["ginip_subtype_proxy"] = joined["cluster_Sharma"].isin(["C-LTMR", "Mrgprd"])
    ginip_table = pd.crosstab(joined["ginip_subtype_proxy"], joined["responder"])
    ginip_yes = int(ginip_table.loc[True].get("YES", 0))
    ginip_no = int(ginip_table.loc[True].get("NO", 0))
    other_yes = int(ginip_table.loc[False].get("YES", 0))
    other_no = int(ginip_table.loc[False].get("NO", 0))
    fisher = fisher_exact([[ginip_yes, ginip_no], [other_yes, other_no]])
    responder_counts = joined["responder"].value_counts()
    kinetics_counts = joined["kinetics"].value_counts().sort_index()
    subtype_rows = response_count_rows(joined)
    subtype_frame = pd.DataFrame(subtype_rows)

    europe_pmc_results = europe_pmc.get("resultList", {}).get("result", [])
    licenses = {item.get("URL") for item in article_crossref.get("license", [])}
    official_supplement_count = 1 + len(list(PUBLICATION_ROOT.glob("MOESM*.xlsx")))
    gates = {
        "final_publication_verified": (
            article_crossref.get("DOI", "").lower() == "10.1038/s41598-025-34579-y"
            and article_crossref.get("type") == "journal-article"
            and article_crossref.get("published", {}).get("date-parts") == [[2026, 1, 8]]
        ),
        "CC_BY_NC_ND_4_0_verified": "https://creativecommons.org/licenses/by-nc-nd/4.0" in licenses,
        "preprint_metadata_verified": (
            preprint_crossref.get("DOI", "").lower() == "10.21203/rs.3.rs-6049101/v1"
            and preprint_crossref.get("type") == "posted-content"
        ),
        "PMC_open_assets_available": any(
            result.get("pmcid") == "PMC12868760"
            and result.get("hasPDF") == "Y"
            and result.get("hasSuppl") == "Y"
            for result in europe_pmc_results
        ),
        "six_official_supplementary_assets_retained": official_supplement_count == 6,
        "article_declared_GSE27564_is_mismatched": (
            wrong_geo.get("accession") == "GSE27564"
            and "myofibroblasts" in wrong_geo.get("title", "").casefold()
            and "GSE27564" in article_text
        ),
        "corrected_GSE275643_verified": (
            correct_geo.get("accession") == "GSE275643"
            and correct_geo.get("n_samples") == 57
            and "focused ultras" in correct_geo.get("title", "").casefold()
        ),
        "supplement_GEO_cell_identity_match": len(joined) == 57,
        "processed_TMM_TPM_matrices_available": (
            matrix_ids_match and len(tmm_genes) > 0 and len(tpm_genes) > 0
        ),
        "TMM_gene_ids_fully_represented_in_TPM": not tmm_only_gene_ids,
        "cell_level_response_metadata_available": set(joined["responder"]) == {"YES", "NO"},
        "cell_level_subtype_metadata_available": bool(joined["cluster_Sharma"].notna().all()),
        "cell_level_kinetic_classes_available": set(joined["kinetics"]) == {"T0", "T1", "T2", "T3"},
        "animal_identifier_per_cell_available": False,
        "raw_calcium_trace_per_cell_available": False,
        "direct_peripheral_sensory_cell_response_available": True,
        "auditory_route_required_for_in_vitro_response": False,
        "living_peripheral_somatosensory_route_is_a_supported_competitor": True,
        "protocol_matches_transcranial_DN_candidate": False,
        "direct_DN_subtype_response_available": False,
        "parameter_transfer_to_DN_protocol_allowed": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    required_true_gates = (
            "final_publication_verified",
            "CC_BY_NC_ND_4_0_verified",
            "preprint_metadata_verified",
            "PMC_open_assets_available",
            "six_official_supplementary_assets_retained",
            "article_declared_GSE27564_is_mismatched",
            "corrected_GSE275643_verified",
            "supplement_GEO_cell_identity_match",
            "processed_TMM_TPM_matrices_available",
            "cell_level_response_metadata_available",
            "cell_level_subtype_metadata_available",
            "cell_level_kinetic_classes_available",
            "direct_peripheral_sensory_cell_response_available",
            "living_peripheral_somatosensory_route_is_a_supported_competitor",
    )
    failed_required_gates = [name for name in required_true_gates if not gates[name]]
    if failed_required_gates:
        raise ValueError(
            "Frozen DRG somatosensory evidence assumptions no longer hold: "
            + ", ".join(failed_required_gates)
        )

    evidence = {
        "schema_version": 1,
        "status": "open_cell_level_DRG_somatosensory_mechanism_with_corrected_GEO_and_no_DN_transfer",
        "generated_on": "2026-08-02",
        "analysis_class": contract["analysis_class"],
        "publication": {
            **contract["publication"],
            "article_page_count": len(PdfReader(str(PUBLICATION_ROOT / "article.pdf")).pages),
            "supplement_pdf_page_count": len(PdfReader(str(PUBLICATION_ROOT / "MOESM1.pdf")).pages),
        },
        "data_availability_correction": {
            "article_declared_accession": "GSE27564",
            "declared_accession_actual_title": wrong_geo.get("title"),
            "resolved_accession": "GSE275643",
            "resolved_accession_title": correct_geo.get("title"),
            "resolution_basis": [
                "GEO title and study design match cultured DRG focused-ultrasound stimulation.",
                "All 57 NWSN cell identifiers match the official supplementary cell table one-to-one.",
                "The GEO processed matrices contain the same 57 sample identifiers.",
            ],
        },
        "open_data": {
            "cell_count": int(len(joined)),
            "TMM_gene_count": int(len(tmm_genes)),
            "TPM_gene_count": int(len(tpm_genes)),
            "shared_gene_count": shared_gene_count,
            "TMM_only_gene_id_count": len(tmm_only_gene_ids),
            "TMM_only_gene_ids": tmm_only_gene_ids,
            "processed_matrices": ["TMM_filtered", "TPM_unfiltered"],
            "raw_fastq_names_declared": int(geo_cells["raw_file"].notna().sum()),
            "raw_fastq_files_retained": 0,
            "animal_identifier_per_cell_available": False,
            "license_boundary": "The article and official supplements are CC BY-NC-ND 4.0; GEO supplies public processed data but no dataset-specific reusable license was identified in the retained metadata.",
        },
        "descriptive_reproduction": {
            "sequenced_cells": int(len(joined)),
            "responders": int(responder_counts.get("YES", 0)),
            "nonresponders": int(responder_counts.get("NO", 0)),
            "responder_fraction": float(responder_counts.get("YES", 0) / len(joined)),
            "kinetic_class_counts": {key: int(value) for key, value in kinetics_counts.items()},
            "ginip_subtype_proxy": {
                "definition": "C-LTMR or Mrgprd Sharma cluster",
                "responders": ginip_yes,
                "nonresponders": ginip_no,
                "other_responders": other_yes,
                "other_nonresponders": other_no,
                "cell_level_odds_ratio": float(fisher.statistic),
                "cell_level_fisher_p": float(fisher.pvalue),
                "interpretation": "Exploratory cell-level consistency check only; cells are nested within animals and public metadata do not identify animal membership.",
            },
            "published_aggregate_checks": {
                "twenty_MHz_five_MPa_one_ms_DRg_response_fraction": 0.52,
                "published_cell_count_for_optimal_stimulus": 192,
                "GINIP_positive_response_fraction": 0.71,
                "GINIP_negative_response_fraction": 0.47,
                "C_LTMR_response_fraction": 0.83,
                "MRGPRD_C_HTMR_response_fraction": 0.67,
            },
        },
        "acoustic_and_mechanism_boundary": {
            "carrier_frequency_hz": 20_000_000.0,
            "peak_positive_pressure_pa": 5_000_000.0,
            "pulse_duration_s": 0.001,
            "free_field_focal_diameter_m": 224e-6,
            "hydrophone_measurement_available": True,
            "cell_membrane_deformation_measurement_available": True,
            "k_wave_nonlinear_water_simulation_available": True,
            "temperature_is_analytical_estimate_not_in_vivo_DN_measurement": True,
            "cavitation_reasonably_ruled_out_by_published_model": True,
            "claim_boundary": "This is a high-frequency, high-pressure in-vitro peripheral sensory-neuron preparation. It supports a living somatosensory mechanoreceptor competitor but cannot calibrate a low-intensity transcranial DN protocol.",
        },
        "gates": gates,
        "allowed_uses": [
            "Represent living peripheral sensory neurons as a biologically plausible somatosensory competitor.",
            "Use subtype and kinetic-class directions in preregistered qualitative mechanism competition.",
            "Require peripheral sensory controls rather than treating dead-tissue vibration filtering as sufficient.",
        ],
        "forbidden_uses": [
            "Fit DN_E, DN_I_local or DN_I_NO ultrasound parameters.",
            "Transfer 20-MHz, 5-MPa cultured-cell parameters to a transcranial DN protocol.",
            "Treat 57 cells as 57 independent animals or construct animal-level confidence intervals.",
            "Use the mismatched GSE27564 accession as DRG evidence.",
            "Claim that an in-vitro auditory-free response excludes in-vivo somatosensory or auditory confounds.",
            "Open direct DN optimization or formal candidate promotion.",
        ],
        "required_next_actions": [
            "Add a somatosensory-only arm that reproduces scalp/skull vibration without focal DN dose.",
            "Record peripheral nerve or DRG activity concurrently with DN activity during DN-focused sonication.",
            "Use animal identifiers and paired direct, auditory, somatosensory and off-focus conditions for formal variance estimation.",
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in source_paths
        },
    }
    join_columns = [
        "sample_ID",
        "sample_Name",
        "responder",
        "kinetics",
        "cluster_Sharma",
        "cluster_Usoskin",
        "cluster_Zeisel",
        "diameter_um",
        "characteristics_sex",
        "mouse_age_weeks",
        "library_number",
        "raw_file",
        "ginip_subtype_proxy",
    ]
    return evidence, joined[join_columns], subtype_frame


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DERIVED_ROOT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    evidence, joined, subtype_frame = build_evidence()
    (output_dir / DEFAULT_OUTPUT.name).write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    joined.to_csv(output_dir / "drg_cell_metadata_join.csv", index=False)
    subtype_frame.to_csv(output_dir / "drg_subtype_response_counts.csv", index=False)
    print(json.dumps(evidence, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
