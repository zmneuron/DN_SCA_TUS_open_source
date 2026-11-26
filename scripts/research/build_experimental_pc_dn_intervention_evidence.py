#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "research/open_data_v18_experimental_pc_dn_intervention"
DEFAULT_OUTPUT_DIR = SOURCE_ROOT / "derived"

REDISTRIBUTABLE_RAW_ASSETS = {
    "raw/PMC3084242.xml": "Creative Commons Attribution License",
    "raw/PMC3748751.xml": "Creative Commons Attribution License",
    "raw/PMC5902160.xml": "Creative Commons Attribution License",
}

FORBIDDEN_FULLTEXT_ASSETS = (
    "metadata/PMC3791757.html",
    "raw/PMC3268051_bioc.xml",
    "raw/PMC3791757_bioc.xml",
)

STUDIES = [
    {
        "study_id": "bengtsson2011",
        "citation": "Bengtsson, Ekerot and Jorntell, PLoS One (2011)",
        "doi": "10.1371/journal.pone.0018822",
        "pmid": "21552556",
        "pmcid": "PMC3084242",
        "species_state": "anesthetized cat",
        "intervention": "peripheral input or synchronized climbing-fiber activation changing Purkinje output",
        "recording": "in vivo whole-cell deep cerebellar nuclear recording",
        "aggregate_finding": "Purkinje background supplies tonic inhibitory noise; simple-spike recruitment inhibits DCN without a general rebound, while strongly synchronized input can evoke rebound.",
        "supports_rate_inhibition": True,
        "supports_state_dependent_rebound": True,
        "supports_rate_timing_separation": False,
        "open_fulltext_retained": True,
        "open_trial_level_data": False,
        "quantitative_fit_allowed": False,
    },
    {
        "study_id": "person_raman2012",
        "citation": "Person and Raman, Nature (2012)",
        "doi": "10.1038/nature10732",
        "pmid": "22198670",
        "pmcid": "PMC3268051",
        "species_state": "mouse slice and in vivo",
        "intervention": "synchronous Purkinje inhibition using dynamic clamp and molecular-layer stimulation",
        "recording": "cerebellar nuclear electrophysiology",
        "aggregate_finding": "Synchronous Purkinje inhibition can lock cerebellar nuclear spike timing.",
        "supports_rate_inhibition": False,
        "supports_state_dependent_rebound": True,
        "supports_rate_timing_separation": True,
        "open_fulltext_retained": False,
        "open_trial_level_data": False,
        "quantitative_fit_allowed": False,
    },
    {
        "study_id": "witter2013",
        "citation": "Witter et al., Frontiers in Neural Circuits (2013)",
        "doi": "10.3389/fncir.2013.00133",
        "pmid": "23970855",
        "pmcid": "PMC3748751",
        "species_state": "anesthetized mouse",
        "intervention": "direct optogenetic activation of Purkinje cells",
        "recording": "in vivo cerebellar nuclear whole-cell and extracellular recording",
        "aggregate_finding": "Graded Purkinje activation proportionally inhibits nuclear neurons; brief activation evokes GABAergic IPSPs and stronger inhibition can be followed by rebound.",
        "supports_rate_inhibition": True,
        "supports_state_dependent_rebound": True,
        "supports_rate_timing_separation": False,
        "open_fulltext_retained": True,
        "open_trial_level_data": False,
        "quantitative_fit_allowed": False,
    },
    {
        "study_id": "chaumont2013",
        "citation": "Chaumont et al., PNAS (2013)",
        "doi": "10.1073/pnas.1302310110",
        "pmid": "24046366",
        "pmcid": "PMC3791757",
        "species_state": "mouse in vivo",
        "intervention": "spatially restricted optogenetic activation of Purkinje cells",
        "recording": "cerebellar nuclear tetrode recording",
        "aggregate_finding": "Focal Purkinje activation strongly inhibits a spatially restricted subset of nuclear neurons; rebound was absent from most recorded cells.",
        "supports_rate_inhibition": True,
        "supports_state_dependent_rebound": True,
        "supports_rate_timing_separation": False,
        "open_fulltext_retained": False,
        "open_trial_level_data": False,
        "quantitative_fit_allowed": False,
    },
    {
        "study_id": "sarnaik_raman2018",
        "citation": "Sarnaik and Raman, eLife (2018)",
        "doi": "10.7554/eLife.29546",
        "pmid": "29659351",
        "pmcid": "PMC5902160",
        "species_state": "awake head-fixed mouse",
        "intervention": "direct optogenetic activation of Purkinje cells",
        "recording": "direct extracellular cerebellar nuclear recording",
        "aggregate_finding": "Purkinje light steps transiently and persistently suppress nuclear rate and can produce post-stimulus elevation, whereas trains have weaker rate effects but alter millisecond spike timing.",
        "supports_rate_inhibition": True,
        "supports_state_dependent_rebound": True,
        "supports_rate_timing_separation": True,
        "open_fulltext_retained": True,
        "open_trial_level_data": False,
        "quantitative_fit_allowed": False,
    },
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def verify_source_assets() -> dict[str, Any]:
    missing = [relative for relative in REDISTRIBUTABLE_RAW_ASSETS if not (SOURCE_ROOT / relative).is_file()]
    if missing:
        raise FileNotFoundError(missing)
    license_failures = []
    for relative, required_phrase in REDISTRIBUTABLE_RAW_ASSETS.items():
        if required_phrase not in (SOURCE_ROOT / relative).read_text(encoding="utf-8"):
            license_failures.append(relative)
    if license_failures:
        raise ValueError(f"redistributable license marker absent: {license_failures}")
    retained_forbidden = [relative for relative in FORBIDDEN_FULLTEXT_ASSETS if (SOURCE_ROOT / relative).exists()]
    if retained_forbidden:
        raise ValueError(f"non-redistributable full text retained: {retained_forbidden}")
    return {
        "redistributable_raw_assets_verified": sorted(REDISTRIBUTABLE_RAW_ASSETS),
        "forbidden_fulltext_assets_absent": sorted(FORBIDDEN_FULLTEXT_ASSETS),
    }


def build_download_audit() -> dict[str, Any]:
    crosswalk = load_json(SOURCE_ROOT / "queries/repository_crosswalk_summary.json")
    retries = load_json(SOURCE_ROOT / "queries/repository_retry_summary.json")
    elife = load_json(SOURCE_ROOT / "metadata/elife_29546_api.json")
    datacite_counts = [entry["sources"]["datacite"].get("count", 0) for entry in crosswalk.values()]
    dryad_counts = [entry["sources"]["dryad"].get("count", 0) for entry in crosswalk.values() if entry["sources"]["dryad"].get("ok")]
    dandi_paths = sorted((SOURCE_ROOT / "queries").glob("dandi_*.json"))
    dandi_counts = [len(load_json(path).get("results", [])) for path in dandi_paths]
    additional_files = elife.get("additionalFiles", [])
    source_data_files = [item for item in additional_files if "source data" in item.get("label", "").lower()]
    return {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "repository_search_complete_no_open_trial_level_pc_dn_dataset_found",
        "successful_fulltext_downloads": sorted(REDISTRIBUTABLE_RAW_ASSETS),
        "open_trial_level_dataset_count": 0,
        "repository_checks": {
            "datacite_dataset_count": sum(datacite_counts),
            "dryad_dataset_count": sum(dryad_counts),
            "dandi_dataset_count": sum(dandi_counts),
            "zenodo": "HTTP 400 recorded for all retried candidates",
            "figshare": "HTTP 403 recorded for all retried candidates",
            "elife_additional_file_labels": [item.get("label") for item in additional_files],
            "elife_source_data_file_count": len(source_data_files),
            "pmc_open_access_tarball": "OA API URLs were returned but attempted HTTPS archive downloads returned 404",
        },
        "query_assets": {
            "repository_crosswalk_summary": str(SOURCE_ROOT / "queries/repository_crosswalk_summary.json"),
            "repository_retry_summary": str(SOURCE_ROOT / "queries/repository_retry_summary.json"),
            "dandi_queries": [str(path) for path in dandi_paths],
        },
        "recorded_failures": retries,
        "decision": "No downloadable spike-time, event-time, trial-level or animal-identity-stable PC-intervention/CN-recording dataset was verified. Aggregate paper results may constrain direction only.",
    }


def build_minimum_data_contract() -> dict[str, Any]:
    required_fields = [
        "animal_id",
        "cell_id",
        "cell_type",
        "cell_identity_method",
        "cn_or_dn_location",
        "pc_intervention_timestamps",
        "light_intensity",
        "pulse_duration",
        "pulse_frequency",
        "train_duration",
        "raw_spike_times",
        "trial_id",
        "control_condition",
        "baseline_window",
        "during_window",
        "post_window",
        "rebound_label",
        "burst_label",
        "exclusion_criteria",
        "license",
        "sha256",
    ]
    return {
        "schema_version": 1,
        "contract_id": "experimental-pc-intervention-direct-cn-recording-v1",
        "generated_date": "2026-07-31",
        "required_fields": required_fields,
        "required_controls": ["no-light_or_sham", "within-animal_baseline", "stable_trial_identity"],
        "validation_scope": "PC-to-DN/CN pathway rate, burst, pause and rebound causality only",
        "does_not_count_as": ["direct DN ultrasound data", "local DN acoustic dose data", "SCA efficacy data"],
        "fail_closed_rules": [
            "Reject records without animal-level identity and trial-level timestamps.",
            "Reject figure-digitized or aggregate-only values for parameter fitting.",
            "Reject data without a redistribution or analysis license.",
            "Do not unlock direct-DN ultrasound optimization after this contract passes.",
        ],
    }


def build_evidence() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    asset_checks = verify_source_assets()
    download_audit = build_download_audit()
    minimum_contract = build_minimum_data_contract()
    source_paths = sorted(
        path
        for folder in ("metadata", "queries", "raw")
        for path in (SOURCE_ROOT / folder).glob("*")
        if path.is_file()
    )
    v17_path = ROOT / "research/open_data_v17_pc_dn_source_silencing/derived/source_silencing_audit.json"
    v17 = load_json(v17_path)
    evidence = {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "experimental_pc_dn_aggregate_mechanism_available_raw_event_data_absent",
        "scope": "experimental Purkinje-pathway intervention with direct cerebellar nuclear recording; not ultrasound",
        "source_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in source_paths},
        "asset_checks": asset_checks,
        "candidate_study_count": len(STUDIES),
        "candidate_studies": STUDIES,
        "aggregate_evidence_gates": {
            "experimental_pc_activation_suppresses_cn_supported": True,
            "experimental_pc_cn_rate_causality_supported": True,
            "rebound_is_state_and_synchrony_dependent": True,
            "rate_timing_separation_supported": True,
            "open_trial_level_pc_dn_dataset_count": 0,
        },
        "v17_model_concordance": {
            "gross_rate_direction_qualitatively_concordant": bool(
                v17["model_decision"]["frozen_model_pc_to_dn_e_inhibitory_rate_causality_demonstrated"]
            ),
            "source_silencing_effect_hz": v17["primary_causal_result"]["mean"],
            "source_silencing_effect_magnitude_calibration_allowed": False,
            "burst_stabilization_experimentally_validated_from_open_raw_data": False,
            "millisecond_pause_or_rebound_transfer_identified": False,
            "interpretation": "The sign of the frozen model gross-rate effect agrees qualitatively with experimental PC activation studies. Aggregate literature cannot calibrate the v17 magnitude, burst effect or timing transfer.",
        },
        "model_decision": {
            "aggregate_pc_to_cn_inhibitory_mechanism_supported": True,
            "raw_parameter_fit_allowed": False,
            "figure_digitization_for_parameter_fit_allowed": False,
            "direct_dn_ultrasound_demonstrated": False,
            "auditory_somatosensory_pathway_excluded": False,
            "direct_dn_optimization_allowed": False,
            "state_dependent_tus_allowed": False,
            "formal_candidate_promotion_allowed": False,
            "parameter_retuning_allowed": False,
        },
        "required_next_validation": [
            "Obtain open or author-shared trial-level PC intervention timestamps and direct DN/CN spike times with stable animal and cell identities.",
            "Validate rate, burst, pause and rebound endpoints without digitizing aggregate figures for fitting.",
            "Build separate direct, auditory-matched and somatosensory-matched ultrasound datasets before any direct-DN parameter optimization.",
            "Keep SCA state-dependent TUS testing and candidate promotion blocked.",
        ],
        "download_audit_status": download_audit["status"],
        "minimum_data_contract_id": minimum_contract["contract_id"],
    }
    return evidence, download_audit, minimum_contract


def write_candidate_csv(path: Path) -> None:
    fieldnames = list(STUDIES[0])
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(STUDIES)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    evidence, download_audit, minimum_contract = build_evidence()
    evidence_path = output_dir / "experimental_pc_dn_intervention_evidence.json"
    evidence_path.write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (output_dir / "download_attempt_audit.json").write_text(
        json.dumps(download_audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output_dir / "minimum_experimental_data_contract.json").write_text(
        json.dumps(minimum_contract, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    write_candidate_csv(output_dir / "candidate_studies.csv")
    print(json.dumps(evidence, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
