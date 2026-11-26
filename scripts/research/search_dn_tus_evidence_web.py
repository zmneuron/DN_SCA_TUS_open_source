#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
USER_AGENT = "DN-SCA-TUS-evidence-search/1.0"
HTTP_TIMEOUT_SECONDS = 90.0
HTTP_RETRIES = 4
QUERIES = (
    "dentate nucleus ultrasound neuromodulation",
    "deep cerebellar nuclei focused ultrasound",
    "cerebellar nuclei ultrasound electrophysiology",
    "ultrasound neuromodulation auditory confound",
    "ultrasound neuromodulation somatosensory control",
    "ultrasound mechanosensitive channel blockade",
)

CURATED_RECORDS = (
    {
        "source": "PubMed/Elsevier/DANDI",
        "query": "manual final S1-POm tactile bidirectional and repository follow-up",
        "identifier": "PMID:42362146",
        "doi": "10.1016/j.brs.2026.103151",
        "title": "Cell-type-specific bidirectional modulation of the cortico-thalamo-cortical sensory pathway by transcranial focused ultrasound (tFUS)",
        "publication_year": 2026,
        "description": (
            "Male-rat S1 and POm recording with hindpaw tactile stimulation, tFUS and combined conditions, "
            "optotagged S1 cell types and parameter-dependent bidirectional trends. Official supplement includes "
            "dead-rat vibration-artifact and temperature-method controls, while DANDI 001877 remains Invalid with zero assets."
        ),
        "landing_url": "https://pubmed.ncbi.nlm.nih.gov/42362146/",
        "open_access": True,
        "license": "CC-BY-NC-ND-4.0",
    },
    {
        "source": "Research Square/GitHub",
        "query": "manual 2026 human deep-cerebellar-nuclei acoustic-targeting and EEG-artifact follow-up",
        "identifier": "10.21203/rs.3.rs-9650438/v1",
        "doi": "10.21203/rs.3.rs-9650438/v1",
        "title": "Neuromodulation of Deep Cerebellar Nuclei: principles for Focused Ultrasound stimulation and EEG monitoring",
        "publication_year": 2026,
        "description": (
            "CC-BY human MNI152-template DCN targeting framework using SimNIBS, PlanTUS and BabelBrain, "
            "with five-transducer comparison and 1/3-mm misalignment simulations. Official assets provide figures "
            "but no raw 3D fields, masks, hydrophone calibration or machine-readable metrics. SAFE-FUS contains "
            "unlicensed EEG artifact-cleaning scripts but no acoustic generator or raw EEG."
        ),
        "landing_url": "https://www.researchsquare.com/article/rs-9650438/v1",
        "open_access": True,
        "license": "CC-BY-4.0",
    },
    {
        "source": "PubMed/PMC/GEO",
        "query": "manual 2026 cultured DRG focused-ultrasound somatosensory-mechanism follow-up",
        "identifier": "PMID:41507368",
        "doi": "10.1038/s41598-025-34579-y",
        "title": "Molecular and biophysical characterization of cultured DRG neurons in response to focused ultrasound",
        "publication_year": 2026,
        "description": (
            "Cultured mouse DRG calcium imaging, membrane-deformation measurements and single-cell RNA-seq. "
            "Official supplementary tables and corrected GEO accession GSE275643 provide 57 matched cell records; "
            "the article incorrectly prints GSE27564. This supports a living peripheral somatosensory competitor, not DN fitting."
        ),
        "landing_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12868760/",
        "open_access": True,
        "license": "CC-BY-NC-ND-4.0",
    },
    {
        "source": "PubMed/PMC",
        "query": "manual 2026 deafened-mouse direct-cellular auditory-isolation follow-up",
        "identifier": "PMID:41853842",
        "doi": "10.1002/advs.202515991",
        "title": "Ultrasound Modulation of Visual Circuits in Mice Independent of Auditory Confound",
        "publication_year": 2026,
        "description": (
            "Two-photon V1 calcium imaging in surgically deafened mice with ABR validation, pressure and PRF "
            "series, sparse ultrasound-sensitive neurons and bidirectional visual-network modulation. The CC-BY "
            "supplement contains figures and aggregate statistics but no animal- or cell-level raw traces, and no "
            "somatosensory-matched arm is present."
        ),
        "landing_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13159160/",
        "open_access": True,
        "license": "CC-BY-4.0",
    },
    {
        "source": "Research Square",
        "query": "manual deep-cerebellar direct-sensory disambiguation follow-up",
        "identifier": "10.21203/rs.3.rs-8129088/v1",
        "doi": "10.21203/rs.3.rs-8129088/v1",
        "title": "Deep cerebellar tFUS engages cortical circuits via convergent local and sensory-driven mechanisms",
        "publication_year": 2025,
        "description": (
            "Within-subject rat baseline, sham, lateral cerebellar nucleus tFUS and auditory cortex tFUS; "
            "motor and auditory cortical EEG. Raw data available only upon reasonable request."
        ),
        "landing_url": "https://www.researchsquare.com/article/rs-8129088/v1",
        "open_access": True,
        "license": "CC-BY-4.0",
    },
    {
        "source": "PubMed/Elsevier",
        "query": "manual cerebellar cellular direct-response follow-up",
        "identifier": "PMID:37245844",
        "doi": "10.1016/j.brs.2023.05.012",
        "title": "Low-intensity ultrasound directly modulates neural activity of the cerebellar cortex",
        "publication_year": 2023,
        "description": (
            "Awake-mouse two-photon calcium imaging of cerebellar granule cells and Purkinje cells, "
            "including target/off-target and acoustic-dose comparisons. No DN recording."
        ),
        "landing_url": "https://pubmed.ncbi.nlm.nih.gov/37245844/",
        "open_access": True,
        "license": "CC-BY-NC-ND-4.0",
    },
    {
        "source": "PubMed/PMC",
        "query": "manual rat skull hydrophone acoustic follow-up",
        "identifier": "PMID:41438632",
        "doi": "10.34133/adi.0122",
        "title": "Experimental Investigation of Focused Ultrasound Transmission through Rat Skulls",
        "publication_year": 2025,
        "description": (
            "Ex vivo rat-skull hydrophone raster scans at 1, 1.5 and 2.25 MHz quantify attenuation, "
            "beam broadening and focal-shift trends. Raw pressure scans are available upon request."
        ),
        "landing_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12721916/",
        "open_access": True,
        "license": "NIH public access author manuscript; reuse license not asserted",
    },
    {
        "source": "PubMed/eLife",
        "query": "manual cerebellar nuclei disease-state source-data follow-up",
        "identifier": "PMID:39072369",
        "doi": "10.7554/eLife.91483",
        "title": "Cerebellar nuclei cells produce distinct pathogenic spike signatures in mouse models of ataxia, dystonia, and tremor",
        "publication_year": 2024,
        "description": (
            "Awake mouse cerebellar-nuclei electrophysiology with public figure source data; constrains disease-state "
            "rate, regularity, rhythmicity and pause signatures but contains no ultrasound intervention."
        ),
        "landing_url": "https://elifesciences.org/articles/91483",
        "open_access": True,
        "license": "CC-BY-4.0",
    },
)

MANUAL_AUDIT = {
    "10.21203/rs.3.rs-9650438/v1": {
        "audit_status": "verified_human_DCN_targeting_design_without_open_raw_acoustic_fields",
        "usable_evidence_tier": "tier_b_human_DCN_acoustic_design_and_navigation_prior",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "The preprint supports individualized anatomy, transducer trade-off and 1/3-mm navigation-sensitivity requirements. It uses a human MNI template and exposes only figures; no raw field, mask, calibration, convergence or rat-compatible asset can enter the formal DN acoustic gate.",
    },
    "10.1038/s41598-025-34579-y": {
        "audit_status": "verified_open_DRG_cell_level_somatosensory_competitor_with_corrected_GEO",
        "usable_evidence_tier": "tier_b_peripheral_somatosensory_cellular_source_data",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Official source tables and GSE275643 provide 57 matched DRG cells with responder, kinetic and subtype metadata. The printed GSE27564 accession is unrelated. The 20-MHz, 5-MPa cultured-cell protocol supports a peripheral sensory competitor but cannot calibrate transcranial DN responses.",
    },
    "10.1016/j.brs.2026.103151": {
        "audit_status": "verified_S1_POm_tactile_bidirectional_aggregate_DANDI_invalid",
        "usable_evidence_tier": "tier_b_cross_region_sensory_interaction_aggregate",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Final publication and official supplement support tactile-pathway bidirectionality and recording-artifact controls, but DANDI 001877 has zero assets and the design does not isolate auditory or tFUS-generated peripheral somatosensory routes.",
    },
    "10.1002/advs.202515991": {
        "audit_status": "verified_cross_region_auditory_ablation_cellular_aggregate_no_raw_traces",
        "usable_evidence_tier": "tier_b_cross_region_direct_vs_auditory_aggregate",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Surgical deafening plus ABR supports a direct V1 cellular component and cell-type-dependent auditory contamination, but no DN recording, somatosensory control or open raw traces permit DN fitting.",
    },
    "10.1016/j.brs.2023.05.012": {
        "audit_status": "verified_cerebellar_cortex_cellular_aggregate_no_public_cell_data",
        "usable_evidence_tier": "tier_b_cerebellar_upstream_cellular_aggregate",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Direct GrC/PC calcium-response evidence with target/off-target controls; no DN cells and no public cell-level dataset located.",
    },
    "10.21203/rs.3.rs-8129088/v1": {
        "audit_status": "verified_dual_preprint_lcn_auditory_aggregate_no_formal_publication_or_open_raw_repository",
        "usable_evidence_tier": "tier_b_lcn_network_disambiguation_aggregate",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Matching Research Square and bioRxiv preprints were verified, but no formal publication relation or open raw EEG repository was found. The same-animal LCN/AUD/sham cortical EEG design has no direct DN recording, auditory isolation, somatosensory-only control or dose-matched DN off-focus control.",
    },
    "10.34133/adi.0122": {
        "audit_status": "verified_rat_skull_hydrophone_aggregate_raw_scans_unavailable",
        "usable_evidence_tier": "tier_b_rat_skull_acoustic_aggregate",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Real ex vivo rat-skull acoustic transmission evidence; no registered DN field, no public pressure rasters and no thermal evaluation.",
    },
    "10.7554/elife.91483": {
        "audit_status": "verified_cn_disease_public_source_data_no_tus",
        "usable_evidence_tier": "tier_b_cn_disease_source_data",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Public awake cerebellar-nuclei disease electrophysiology supports state stratification but contains no ultrasound intervention or efficacy pairing.",
    },
    "10.5281/zenodo.18182451": {
        "audit_status": "rejected_metadata_false_positive",
        "usable_evidence_tier": "rejected",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Unrelated broad medical prediction record; ultrasound keyword context is not a neuromodulation experiment.",
    },
    "10.5281/zenodo.18186882": {
        "audit_status": "rejected_metadata_false_positive",
        "usable_evidence_tier": "rejected",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Unrelated broad medical prediction record; ultrasound keyword context is not a neuromodulation experiment.",
    },
    "10.1038/s41380-025-03033-w": {
        "audit_status": "verified_cross_region_target_engagement_publication",
        "usable_evidence_tier": "tier_c_cross_region_confound",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Amygdala human target-engagement study; no DN cell recording or DN subtype calibration.",
    },
    "10.17605/osf.io/umtzd": {
        "audit_status": "verified_cross_region_somatosensory_confound_dataset",
        "usable_evidence_tier": "tier_c_cross_region_confound",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Open somatosensory-confound resource; not a DN recording and not a DN subtype calibration source.",
    },
    "10.7554/elife.88762": {
        "audit_status": "verified_cross_region_auditory_confound_publication",
        "usable_evidence_tier": "tier_c_cross_region_confound",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Human auditory-confound evidence; no direct DN recording.",
    },
    "10.1016/j.brs.2023.03.002": {
        "audit_status": "verified_cross_region_auditory_masking_publication",
        "usable_evidence_tier": "tier_c_cross_region_confound",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Human airborne-auditory masking study; no DN recording.",
    },
    "10.17605/osf.io/p5n4q": {
        "audit_status": "verified_cross_region_motor_cortex_dataset",
        "usable_evidence_tier": "tier_c_cross_region_response",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Human motor-cortex plasticity resource; no DN recording or DN subtype identity.",
    },
    "10.11575/prism/39942": {
        "audit_status": "verified_acoustic_confound_thesis",
        "usable_evidence_tier": "tier_c_acoustic_confound",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Skull-vibration and mitigation work; useful for acoustic confound design, not direct DN physiology.",
    },
    "10.1152/jn.00701.2020": {
        "audit_status": "verified_cross_region_auditory_confound_publication",
        "usable_evidence_tier": "tier_c_cross_region_confound",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Somatosensory and motor response confound study outside DN.",
    },
    "10.1016/j.brs.2020.08.014": {
        "audit_status": "verified_cross_region_auditory_masking_publication",
        "usable_evidence_tier": "tier_c_cross_region_confound",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Human auditory masking study; no DN recording.",
    },
    "10.1101/428342": {
        "audit_status": "verified_cross_region_auditory_ablation_publication",
        "usable_evidence_tier": "tier_c_cross_region_confound",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Peripheral auditory pathway ablation study outside DN; cannot identify a direct DN mechanism.",
    },
    "10.5287/ora-14rnqqo5m": {
        "audit_status": "verified_review_or_thesis_no_direct_dn_dataset",
        "usable_evidence_tier": "background_only",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Focused-ultrasound modality resource without identity-resolved DN ultrasound recordings.",
    },
    "10.1186/s12868-016-0303-6": {
        "audit_status": "verified_cross_region_somatosensory_publication",
        "usable_evidence_tier": "tier_c_cross_region_response",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Human primary and secondary somatosensory cortex stimulation; no DN recording.",
    },
    "10.1227/neu.0000000000000365": {
        "audit_status": "verified_cross_region_somatosensory_publication",
        "usable_evidence_tier": "tier_c_cross_region_response",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Human primary somatosensory cortex stimulation; no DN recording.",
    },
    "10.5281/zenodo.45472": {
        "audit_status": "rejected_metadata_false_positive",
        "usable_evidence_tier": "rejected",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Unrelated annual-report archive returned by broad metadata matching.",
    },
    "10.1371/journal.pone.0051177": {
        "audit_status": "verified_cross_region_somatosensory_publication",
        "usable_evidence_tier": "tier_c_cross_region_response",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Human somatosensory EEG/fMRI study; no DN recording.",
    },
    "10.5281/zenodo.4976718": {
        "audit_status": "verified_non_ultrasound_dcn_electrophysiology_dataset",
        "usable_evidence_tier": "tier_d_non_ultrasound_dn_prior",
        "formal_dn_direct_use_allowed": False,
        "audit_note": "Real DCN spike data without ultrasound; usable only for pause, inhibition and rebound trends.",
    },
}


def request_json(url: str) -> Any:
    for attempt in range(HTTP_RETRIES):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
                return json.load(response)
        except Exception:
            if attempt + 1 == HTTP_RETRIES:
                raise
            time.sleep(2**attempt)
    raise RuntimeError(url)


def normalized_text(record: dict[str, Any]) -> str:
    return " ".join(
        str(record.get(key, ""))
        for key in ("title", "description", "abstract", "name", "keywords")
    ).lower()


def normalize_doi(value: Any) -> str:
    doi = str(value or "").strip().lower()
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi)
    return re.sub(r"^doi:", "", doi)


def classify(record: dict[str, Any]) -> dict[str, Any]:
    text = normalized_text(record)
    has_dn = bool(re.search(r"dentate nucleus|deep cerebellar nucle|cerebellar nucle", text))
    has_ultrasound = bool(
        re.search(r"ultrasound|ultrasonic|focused ultrasound|\btfus\b|\btus\b", text)
    )
    has_recording = bool(re.search(r"electrophysi|spike|calcium|eeg|neural recording|photometry", text))
    has_control = bool(re.search(r"auditory|deafen|masking|somatosensory|sham|off.target|blockade|knockout", text))
    if has_dn and has_ultrasound and has_recording and has_control:
        tier = "tier_a_candidate_direct_dn_controlled"
    elif has_dn and has_ultrasound and has_recording:
        tier = "tier_b_candidate_dn_ultrasound"
    elif has_dn and has_ultrasound:
        tier = "tier_c_candidate_dn_acoustic_or_method"
    elif has_ultrasound and has_control:
        tier = "tier_c_cross_region_confound_or_blockade"
    elif has_dn and has_recording:
        tier = "tier_d_non_ultrasound_dn_prior"
    else:
        tier = "screened_low_relevance"
    return {
        "evidence_tier": tier,
        "has_dn_terms": has_dn,
        "has_ultrasound_terms": has_ultrasound,
        "has_recording_terms": has_recording,
        "has_control_terms": has_control,
    }


def apply_manual_audit(record: dict[str, Any]) -> dict[str, Any]:
    audit = MANUAL_AUDIT.get(normalize_doi(record.get("doi")))
    if audit is None:
        return {
            "audit_status": "metadata_screen_only",
            "usable_evidence_tier": "unverified",
            "formal_dn_direct_use_allowed": False,
            "audit_note": "File-level provenance, license and experimental design have not been verified.",
        }
    return dict(audit)


def openalex_search(query: str) -> list[dict[str, Any]]:
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(
        {"search": query, "per-page": 50, "mailto": "open-data-audit@example.org"}
    )
    payload = request_json(url)
    rows = []
    for item in payload.get("results", []):
        rows.append(
            {
                "source": "OpenAlex",
                "query": query,
                "identifier": item.get("id"),
                "doi": item.get("doi"),
                "title": item.get("title"),
                "publication_year": item.get("publication_year"),
                "description": "",
                "landing_url": (item.get("best_oa_location") or {}).get("landing_page_url"),
                "open_access": (item.get("open_access") or {}).get("is_oa"),
            }
        )
    return rows


def datacite_search(query: str) -> list[dict[str, Any]]:
    url = "https://api.datacite.org/dois?" + urllib.parse.urlencode(
        {"query": query, "page[size]": 50}
    )
    payload = request_json(url)
    rows = []
    for item in payload.get("data", []):
        attributes = item.get("attributes", {})
        titles = attributes.get("titles") or []
        descriptions = attributes.get("descriptions") or []
        rows.append(
            {
                "source": "DataCite",
                "query": query,
                "identifier": item.get("id"),
                "doi": attributes.get("doi"),
                "title": titles[0].get("title") if titles else "",
                "publication_year": attributes.get("publicationYear"),
                "description": " ".join(value.get("description", "") for value in descriptions),
                "landing_url": attributes.get("url"),
                "open_access": None,
                "publisher": attributes.get("publisher"),
                "types": attributes.get("types"),
            }
        )
    return rows


def zenodo_search(query: str) -> list[dict[str, Any]]:
    url = "https://zenodo.org/api/records?" + urllib.parse.urlencode(
        {"q": f'"{query}"', "size": 25}
    )
    payload = request_json(url)
    rows = []
    for item in payload.get("hits", {}).get("hits", []):
        metadata = item.get("metadata", {})
        rows.append(
            {
                "source": "Zenodo",
                "query": query,
                "identifier": str(item.get("id")),
                "doi": metadata.get("doi"),
                "title": metadata.get("title"),
                "publication_year": str(metadata.get("publication_date", ""))[:4],
                "description": metadata.get("description", ""),
                "keywords": metadata.get("keywords", []),
                "landing_url": item.get("links", {}).get("self_html"),
                "open_access": metadata.get("access_right") == "open",
                "license": metadata.get("license"),
                "file_count": len(item.get("files", [])),
                "storage_size": sum(int(file.get("size", 0)) for file in item.get("files", [])),
            }
        )
    return rows


def dandi_search(query: str) -> list[dict[str, Any]]:
    url = "https://api.dandiarchive.org/api/dandisets/?" + urllib.parse.urlencode(
        {"search": query, "page_size": 25}
    )
    payload = request_json(url)
    rows = []
    for item in payload.get("results", []):
        identifier = str(item.get("identifier", ""))
        rows.append(
            {
                "source": "DANDI",
                "query": query,
                "identifier": f"DANDI:{identifier}",
                "doi": None,
                "title": item.get("name", ""),
                "publication_year": str(item.get("created", ""))[:4],
                "description": item.get("description", ""),
                "landing_url": f"https://dandiarchive.org/dandiset/{identifier}",
                "open_access": item.get("embargo_status") == "OPEN",
            }
        )
    return rows


def dryad_search(query: str) -> list[dict[str, Any]]:
    url = "https://datadryad.org/api/v2/search?" + urllib.parse.urlencode(
        {"q": f'"{query}"', "page": 1, "per_page": 25}
    )
    payload = request_json(url)
    rows = []
    for item in payload.get("_embedded", {}).get("stash:datasets", []):
        rows.append(
            {
                "source": "Dryad",
                "query": query,
                "identifier": item.get("identifier"),
                "doi": item.get("identifier"),
                "title": item.get("title", ""),
                "publication_year": str(item.get("publicationDate", ""))[:4],
                "description": item.get("abstract", ""),
                "keywords": item.get("keywords", []),
                "landing_url": item.get("sharingLink"),
                "open_access": item.get("visibility") == "public",
                "license": item.get("license"),
                "storage_size": item.get("storageSize"),
            }
        )
    return rows


def deduplicate(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged = {}
    for row in rows:
        key = str(row.get("doi") or row.get("identifier") or row.get("title", "")).lower()
        if key not in merged:
            merged[key] = row
            merged[key]["sources"] = [row["source"]]
            merged[key]["queries"] = [row["query"]]
        else:
            merged[key]["sources"] = sorted(set([*merged[key]["sources"], row["source"]]))
            merged[key]["queries"] = sorted(set([*merged[key]["queries"], row["query"]]))
            for field, value in row.items():
                if field not in {"source", "query"} and not merged[key].get(field) and value:
                    merged[key][field] = value
    output = []
    for row in merged.values():
        row.update(classify(row))
        row.update(apply_manual_audit(row))
        output.append(row)
    rank = {
        "tier_a_candidate_direct_dn_controlled": 0,
        "tier_b_candidate_dn_ultrasound": 1,
        "tier_c_candidate_dn_acoustic_or_method": 2,
        "tier_c_cross_region_confound_or_blockade": 3,
        "tier_d_non_ultrasound_dn_prior": 4,
        "screened_low_relevance": 5,
    }
    return sorted(output, key=lambda row: (rank[row["evidence_tier"]], -(int(row.get("publication_year") or 0))))


def main() -> int:
    global HTTP_RETRIES, HTTP_TIMEOUT_SECONDS
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "research/open_data_v5_goal/derived/web_evidence_inventory.json")
    parser.add_argument("--audit-existing", action="store_true")
    parser.add_argument("--http-timeout", type=float, default=90.0)
    parser.add_argument("--http-retries", type=int, default=4)
    args = parser.parse_args()
    if args.http_timeout <= 0:
        parser.error("--http-timeout must be positive")
    if args.http_retries < 1:
        parser.error("--http-retries must be at least 1")
    HTTP_TIMEOUT_SECONDS = args.http_timeout
    HTTP_RETRIES = args.http_retries
    if args.audit_existing:
        existing = json.loads(args.output.read_text(encoding="utf-8"))
        inventory = deduplicate([*existing["records"], *CURATED_RECORDS])
        failures = existing.get("failures", [])
    else:
        rows = []
        failures = []
        if args.output.is_file():
            existing = json.loads(args.output.read_text(encoding="utf-8"))
            rows.extend(existing.get("records", []))
        for query in QUERIES:
            for source, function in (
                ("OpenAlex", openalex_search),
                ("DataCite", datacite_search),
                ("Zenodo", zenodo_search),
                ("DANDI", dandi_search),
                ("Dryad", dryad_search),
            ):
                try:
                    rows.extend(function(query))
                except Exception as exc:
                    failures.append({"source": source, "query": query, "error": f"{type(exc).__name__}: {exc}"})
        inventory = deduplicate([*rows, *CURATED_RECORDS])
    tier_counts = {}
    audit_counts = {}
    for row in inventory:
        tier_counts[row["evidence_tier"]] = tier_counts.get(row["evidence_tier"], 0) + 1
        audit_counts[row["audit_status"]] = audit_counts.get(row["audit_status"], 0) + 1
    direct_dn_verified_count = sum(
        row.get("formal_dn_direct_use_allowed") is True for row in inventory
    )
    lcn_refresh_path = ROOT / "research/open_data_v48_lcn_version_repository_refresh/derived/lcn_version_repository_refresh_evidence.json"
    lcn_refresh = (
        json.loads(lcn_refresh_path.read_text(encoding="utf-8"))
        if lcn_refresh_path.is_file()
        else None
    )
    payload = {
        "schema_version": 2,
        "generated_date": "2026-08-01",
        "queries": list(QUERIES),
        "sources": ["OpenAlex", "DataCite", "Zenodo", "DANDI", "Dryad"],
        "candidate_count": len(inventory),
        "tier_counts": tier_counts,
        "audit_counts": audit_counts,
        "verified_direct_dn_dataset_count": direct_dn_verified_count,
        "direct_dn_optimization_allowed": direct_dn_verified_count > 0,
        "lcn_version_repository_refresh": {
            "status": lcn_refresh.get("status"),
            "formal_publication_found": lcn_refresh.get("gates", {}).get("formal_publication_found"),
            "verified_open_raw_EEG_repository_count": lcn_refresh.get("gates", {}).get("verified_open_raw_EEG_repository_count"),
            "zenodo_error_not_zero": lcn_refresh.get("gates", {}).get("zenodo_error_not_zero"),
            "figshare_error_not_zero": lcn_refresh.get("gates", {}).get("figshare_error_not_zero"),
            "source_asset": str(lcn_refresh_path),
        }
        if lcn_refresh is not None
        else None,
        "failures": failures,
        "records": inventory,
        "formal_interpretation": "Metadata tiers are discovery labels only. Formal direct-DN use requires a positive file-level manual audit; none is inferred from keywords.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    audit_path = args.output.with_name("web_evidence_manual_audit.csv")
    with audit_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=(
                "title",
                "doi",
                "source",
                "evidence_tier",
                "audit_status",
                "usable_evidence_tier",
                "formal_dn_direct_use_allowed",
                "audit_note",
                "landing_url",
            ),
        )
        writer.writeheader()
        for row in inventory:
            if row["evidence_tier"] != "screened_low_relevance":
                writer.writerow({field: row.get(field) for field in writer.fieldnames})
    print(json.dumps({"output": str(args.output), "candidate_count": len(inventory), "tier_counts": tier_counts, "failure_count": len(failures)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
