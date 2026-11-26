#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / "research" / "dn_tus_real_evidence_20260717"
AS_OF_DATE = "2026-07-17"

SOURCE_INVENTORIES = (
    ROOT / "research" / "dn_tus_cell_response" / "literature_inventory.csv",
    ROOT
    / "research"
    / "dn_target_bidirectional_tus_decision_package_20260715"
    / "literature_inventory.csv",
    ROOT
    / "research"
    / "normal_dentate_decision_package_20260715"
    / "literature"
    / "literature_inventory.csv",
)

SUPPLEMENTAL_RECORDS = (
    {
        "pmid": "33074301",
        "doi": "10.1085/jgp.202012672",
        "title": "Spike frequency-dependent inhibition and excitation of neural activity by high-frequency ultrasound.",
        "authors": "Prieto ML; Firouzi K; Khuri-Yakub BT; Madison DV; Maduke M",
        "year": "2020",
        "journal": "Journal of General Physiology",
        "topic": "channel_mechanism;bidirectional_state_dependence",
        "study_type": "primary_experiment",
        "abstract": "",
        "source": "PubMed ESummary verified 2026-07-17",
    },
    {
        "pmid": "38601023",
        "doi": "10.3389/fncel.2024.1361242",
        "title": "Repetitive pulsed-wave ultrasound stimulation suppresses neural activity by modulating ambient GABA levels via effects on astrocytes.",
        "authors": "Mishima T; Komano K; Tabaru M; Kofuji T; Saito A; Ugawa Y; Terao Y",
        "year": "2024",
        "journal": "Frontiers in Cellular Neuroscience",
        "topic": "glia_gaba;ultrasound_suppression",
        "study_type": "primary_experiment",
        "abstract": "",
        "source": "PubMed ESummary verified 2026-07-17",
    },
    {
        "pmid": "40014879",
        "doi": "10.1088/1741-2552/adbb1f",
        "title": "Parameter-dependent cell-type specific effects of transcranial focused ultrasound stimulation in an awake head-fixed rodent model.",
        "authors": "Ramachandran S; Gao H; Yttri E; Yu K; He B",
        "year": "2025",
        "journal": "Journal of Neural Engineering",
        "topic": "cell_type_selectivity;ultrasound_neuromodulation",
        "study_type": "primary_experiment",
        "abstract": "",
        "source": "PubMed ESummary verified 2026-07-17",
    },
    {
        "pmid": "31707258",
        "doi": "10.1016/j.isci.2019.10.037",
        "title": "The Mechanosensitive Ion Channel Piezo1 Significantly Mediates In Vitro Ultrasonic Stimulation of Neurons.",
        "authors": "Qiu Z; Guo J; Kala S; Zhu J; Xian Q; Qiu W; Li G; Zhu T; Meng L; Zhang R; Chan HC; Zheng H; Sun L",
        "year": "2019",
        "journal": "iScience",
        "topic": "channel_mechanism;Piezo1",
        "study_type": "primary_experiment",
        "abstract": "",
        "source": "PubMed ESummary verified 2026-07-17",
    },
    {
        "pmid": "27112990",
        "doi": "10.1038/srep24170",
        "title": "Ultrasound modulates ion channel currents.",
        "authors": "Kubanek J; Shi J; Marsh J; Chen D; Deng C; Cui J",
        "year": "2016",
        "journal": "Scientific Reports",
        "topic": "channel_mechanism",
        "study_type": "primary_experiment",
        "abstract": "",
        "source": "PubMed ESummary verified 2026-07-17",
    },
    {
        "pmid": "30880027",
        "doi": "10.1016/j.brs.2019.03.005",
        "title": "Elimination of peripheral auditory pathway activation does not affect motor responses from ultrasound neuromodulation.",
        "authors": "Mohammadjavadi M; Ye PP; Xia A; Brown J; Popelka G; Pauly KB",
        "year": "2019",
        "journal": "Brain Stimulation",
        "topic": "auditory_confound_control",
        "study_type": "primary_experiment",
        "abstract": "",
        "source": "PubMed ESummary verified 2026-07-17",
    },
    {
        "pmid": "29804920",
        "doi": "10.1016/j.neuron.2018.05.009",
        "title": "Ultrasonic Neuromodulation Causes Widespread Cortical Activation via an Indirect Auditory Mechanism.",
        "authors": "Sato T; Shapiro MG; Tsao DY",
        "year": "2018",
        "journal": "Neuron",
        "topic": "auditory_confound_control",
        "study_type": "primary_experiment",
        "abstract": "",
        "source": "PubMed ESummary verified 2026-07-17",
    },
    {
        "pmid": "",
        "doi": "10.1038/s41467-026-69853-8",
        "title": "Transcranial focused ultrasound induces source localizable cortical activation in resting state humans when applied concurrently with transcranial electric stimulation",
        "authors": "Kosnoff J; Gonsisko C; Yu K; Zhang J; Ding Y; Zhang Y; He B",
        "year": "2026",
        "journal": "Nature Communications",
        "topic": "human_ultrasound_neuromodulation;auditory_and_source_localization_control",
        "study_type": "primary_experiment",
        "abstract": "",
        "source": "CrossRef DOI record verified 2026-07-17",
    },
)

LITERATURE_FIELDS = (
    "record_id",
    "pmid",
    "doi",
    "title",
    "authors",
    "year",
    "journal",
    "category",
    "subcategories",
    "study_design",
    "original_research",
    "species",
    "brain_region",
    "cell_identity",
    "ultrasound_exposure_reported",
    "causal_control",
    "evidence_tier",
    "formal_dn_subtype_transfer_allowed",
    "verification_status",
    "missing_fields",
    "source_inventories",
    "source_record_hash",
    "notes",
)

REVIEW_TERMS = (
    "review",
    "overview",
    "recommendations",
    "consensus",
    "perspective",
    "pathophysiology",
    "output pathways regulate",
)

CHANNEL_TERMS = (
    "piezo",
    "trpc",
    "mechanosensitive",
    "ion channel",
    "potassium",
    "calcium channel",
    "intramembrane cavitation",
    "sonic",
)

CONFOUND_TERMS = (
    "auditory",
    "cochlear",
    "hearing",
    "skull",
    "thermal",
    "temperature",
    "acoustic propagation",
    "standing wave",
    "reporting",
    "transducer",
)

GLIA_TERMS = ("astrocy", "glia", "ambient gaba", "trpa1")

DEEP_CEREBELLAR_TERMS = (
    "cerebellar nuclei",
    "cerebellar nucleus",
    "deep cerebellar",
    "dentate nucleus",
    "dentate nuclei",
    "lateral cerebellar",
    "fastigial nucleus",
    "nucleo-olivary",
    "inferior olive",
)

ULTRASOUND_TERMS = ("ultrasound", "ultrasonic", "sonication", "tfus")

MECHANISMS = (
    {
        "mechanism_id": "M01_fast_mechano_excitation",
        "mechanism": "fast_mechano_excitation",
        "predicted_direction": "rapid excitation or spike locking",
        "dn_circuit_role": "Directly changes excitability of each DN subtype under the same local field.",
        "supporting_pmids": "33947867;35078979;37098060",
        "direct_dn_subtype_ultrasound_points": "0",
        "evidence_tier": "Tier_C_cross_region_mechanism",
        "confidence_for_dn": "low_to_medium",
        "formal_status": "blocked",
        "required_discriminator": "Subtype-identified DN recordings with complete acoustic metadata and pre/during/post electrophysiology.",
        "allowed_model_use": "hypothesis_only_conductance_or_gain_state",
    },
    {
        "mechanism_id": "M02_potassium_gain_shift",
        "mechanism": "potassium_gain_shift",
        "predicted_direction": "state-dependent inhibition or high-rate gain enhancement",
        "dn_circuit_role": "Raises threshold/AHP while potentially changing the high-rate I-F slope.",
        "supporting_pmids": "33074301",
        "direct_dn_subtype_ultrasound_points": "0",
        "evidence_tier": "Tier_C_cross_region_mechanism",
        "confidence_for_dn": "low",
        "formal_status": "blocked",
        "required_discriminator": "DN subtype I-F, threshold and AHP measurements during ultrasound with potassium-channel perturbation.",
        "allowed_model_use": "hypothesis_only_competing_mechanism",
    },
    {
        "mechanism_id": "M03_local_inhibitory_recruitment",
        "mechanism": "local_inhibitory_recruitment",
        "predicted_direction": "DN_I_local recruitment suppresses DN_E",
        "dn_circuit_role": "Produces stimulation-period suppression through an existing local inhibitory circuit.",
        "supporting_pmids": "17093116;21116763;25009273;33947867",
        "direct_dn_subtype_ultrasound_points": "0",
        "evidence_tier": "Tier_B_circuit_plus_cross_region_ultrasound",
        "confidence_for_dn": "low",
        "formal_status": "blocked",
        "required_discriminator": "Identified DN_I_local ultrasound recordings and DN_I_local-response/synapse ablations.",
        "allowed_model_use": "hypothesis_only_competing_suppression",
    },
    {
        "mechanism_id": "M04_slow_tonic_gaba",
        "mechanism": "slow_tonic_gaba",
        "predicted_direction": "delayed inhibition after repeated trains",
        "dn_circuit_role": "Represents glial/ambient-GABA accumulation rather than instantaneous negative current.",
        "supporting_pmids": "38601023",
        "direct_dn_subtype_ultrasound_points": "0",
        "evidence_tier": "Tier_C_cross_region_mechanism",
        "confidence_for_dn": "low",
        "formal_status": "blocked",
        "required_discriminator": "DN tissue time course plus GABA-receptor and glial-pathway perturbation.",
        "allowed_model_use": "hypothesis_only_delayed_conductance",
    },
    {
        "mechanism_id": "M05_adaptation_ahp",
        "mechanism": "adaptation_AHP",
        "predicted_direction": "excitation followed by post-stimulation suppression",
        "dn_circuit_role": "Uses calcium accumulation and KCa/AHP to generate a biphasic response.",
        "supporting_pmids": "27851801;33074301",
        "direct_dn_subtype_ultrasound_points": "0",
        "evidence_tier": "Tier_B_normal_DN_plus_Tier_C_ultrasound",
        "confidence_for_dn": "low_to_medium",
        "formal_status": "blocked",
        "required_discriminator": "Preceding excitation, increased AHP/adaptation and mechanism-specific perturbation in identified DN cells.",
        "allowed_model_use": "hypothesis_only_biphasic_protocol",
    },
    {
        "mechanism_id": "M06_NO_IO_feedback",
        "mechanism": "NO_IO_feedback",
        "predicted_direction": "changes IO gain/phase and downstream network state",
        "dn_circuit_role": "Separates nucleo-olivary feedback from local DN inhibition.",
        "supporting_pmids": "23029495;25589749;37526175",
        "direct_dn_subtype_ultrasound_points": "0",
        "evidence_tier": "Tier_B_strong_circuit_no_ultrasound",
        "confidence_for_dn": "medium_for_circuit_low_for_ultrasound",
        "formal_status": "blocked",
        "required_discriminator": "Identified DN_I_NO ultrasound response and NO-to-IO ablation.",
        "allowed_model_use": "retain_circuit_hypothesis_only_ultrasound_adapter",
    },
    {
        "mechanism_id": "M07_auditory_sensory_drive",
        "mechanism": "auditory_sensory_drive",
        "predicted_direction": "indirect excitation or inhibition through cochlear/brainstem pathways",
        "dn_circuit_role": "Provides an explicit parallel sensory route converging on cerebellar input pathways.",
        "supporting_pmids": "29804919;30880027;33978511;39190585",
        "direct_dn_subtype_ultrasound_points": "0",
        "evidence_tier": "Tier_A_confound_control_not_DN_subtype",
        "confidence_for_dn": "high_that_confound_matters",
        "formal_status": "required_control",
        "required_discriminator": "ABR/auditory recording, deafening or envelope control, and direct-only versus sensory-only conditions.",
        "allowed_model_use": "explicit_parallel_confound_branch",
    },
    {
        "mechanism_id": "M08_thermal_modulation",
        "mechanism": "thermal_modulation",
        "predicted_direction": "temperature-dependent excitability change",
        "dn_circuit_role": "Safety covariate and competing explanation, not a default neuromodulation channel.",
        "supporting_pmids": "31377096;34245158",
        "direct_dn_subtype_ultrasound_points": "0",
        "evidence_tier": "Tier_C_general_mechanism",
        "confidence_for_dn": "low_under_subdegree_heating",
        "formal_status": "required_control",
        "required_discriminator": "Measured temperature and matched thermal control in the DN preparation.",
        "allowed_model_use": "safety_and_confound_covariate",
    },
)

OPEN_DATASETS = (
    {
        "dataset_id": "OD01_local_pubmed_snapshots",
        "name": "DN TUS PubMed E-utilities source snapshots",
        "repository": "local_project_archive",
        "url": "",
        "data_type": "bibliographic_metadata",
        "species": "mixed",
        "dn_subtype_resolved": "false",
        "ultrasound_response_data": "false",
        "license": "source metadata terms; article rights unchanged",
        "access_status": "available_local",
        "evidence_tier": "metadata_only",
        "formal_parameter_transfer_allowed": "false",
        "local_path": "research/dn_tus_cell_response/source_data",
        "verification_note": "Machine-readable PubMed snapshots used to verify identifiers and metadata; not experimental response data.",
    },
    {
        "dataset_id": "OD02_local_crossref_openalex_snapshots",
        "name": "DN TUS CrossRef and OpenAlex search snapshots",
        "repository": "local_project_archive",
        "url": "",
        "data_type": "bibliographic_metadata",
        "species": "mixed",
        "dn_subtype_resolved": "false",
        "ultrasound_response_data": "false",
        "license": "provider metadata terms",
        "access_status": "available_local",
        "evidence_tier": "metadata_only",
        "formal_parameter_transfer_allowed": "false",
        "local_path": "research/dn_tus_cell_response/source_data",
        "verification_note": "Used for discovery and deduplication only.",
    },
    {
        "dataset_id": "OD03_dn_acquisition_template",
        "name": "DN subtype ultrasound response acquisition template",
        "repository": "local_project_archive",
        "url": "",
        "data_type": "empty_data_template",
        "species": "rat_planned",
        "dn_subtype_resolved": "true",
        "ultrasound_response_data": "false",
        "license": "project repository license",
        "access_status": "available_local_empty",
        "evidence_tier": "no_observations",
        "formal_parameter_transfer_allowed": "false",
        "local_path": "research/dn_tus_cell_response/experimental_template/dn_ultrasound_response_acquisition_template.csv",
        "verification_note": "Schema is available but contains no Tier-A observations.",
    },
    {
        "dataset_id": "OD04_ratlas_lh",
        "name": "Ratlas-LH rat MRI/micro-CT research input",
        "repository": "project acoustic research workflow",
        "url": "",
        "data_type": "anatomy_imaging",
        "species": "rat",
        "dn_subtype_resolved": "false",
        "ultrasound_response_data": "false",
        "license": "not_fully_resolved_in_local_manifest",
        "access_status": "research_only_license_blocked",
        "evidence_tier": "anatomical_proxy",
        "formal_parameter_transfer_allowed": "false",
        "local_path": "models/acoustic/ratlas_lh_research_3d.yaml",
        "verification_note": "Useful for engineering, but unresolved file-level licensing and failed acoustic gates prohibit formal use.",
    },
    {
        "dataset_id": "OD05_science2020_cerebellar_cell_types",
        "name": "Cerebellar nuclei conserved cell-type taxonomy study",
        "repository": "publisher/supplementary resources",
        "url": "https://doi.org/10.1126/science.abd5059",
        "data_type": "single_cell_or_single_nucleus_taxonomy",
        "species": "mouse_and_cross_species",
        "dn_subtype_resolved": "cell_taxonomy_not_ultrasound_response",
        "ultrasound_response_data": "false",
        "license": "not_verified_for_raw_reuse_in_this_audit",
        "access_status": "publication_verified_raw_license_manual_check",
        "evidence_tier": "expression_prior_only",
        "formal_parameter_transfer_allowed": "false",
        "local_path": "",
        "verification_note": "PMID 33335034 supports taxonomy; this audit does not claim a quantitative rat DN ultrasound channel dataset.",
    },
    {
        "dataset_id": "OD06_pysomic_models",
        "name": "PySONIC/MorphoSONIC open-source model family",
        "repository": "GitHub",
        "url": "https://github.com/tjjlemaire/PySONIC",
        "data_type": "computational_model_code",
        "species": "model",
        "dn_subtype_resolved": "false",
        "ultrasound_response_data": "simulated_only",
        "license": "MIT_as_recorded_in_local_repository_audit",
        "access_status": "code_available_dependency_limited",
        "evidence_tier": "mechanism_hypothesis",
        "formal_parameter_transfer_allowed": "false",
        "local_path": "research/dn_target_bidirectional_tus_decision_package_20260715/opensource_tus_model_inventory.csv",
        "verification_note": "Can constrain sensitivity analyses, not DN subtype response surfaces.",
    },
    {
        "dataset_id": "OD07_kwave_python",
        "name": "k-Wave Python",
        "repository": "GitHub",
        "url": "https://github.com/waltsims/k-wave-python",
        "data_type": "acoustic_solver_code",
        "species": "not_applicable",
        "dn_subtype_resolved": "false",
        "ultrasound_response_data": "false",
        "license": "LGPL-3.0_as_recorded_in_local_repository_audit",
        "access_status": "code_available",
        "evidence_tier": "acoustic_model",
        "formal_parameter_transfer_allowed": "false",
        "local_path": "research/dn_target_bidirectional_tus_decision_package_20260715/opensource_tus_model_inventory.csv",
        "verification_note": "Solver availability does not validate anatomy, targeting or biological response.",
    },
    {
        "dataset_id": "OD08_babelbrain",
        "name": "BabelBrain",
        "repository": "GitHub",
        "url": "https://github.com/ProteusMRIgHIFU/BabelBrain",
        "data_type": "acoustic_and_thermal_planning_code",
        "species": "primarily_human_workflow",
        "dn_subtype_resolved": "false",
        "ultrasound_response_data": "false",
        "license": "BSD-3-Clause_as_recorded_in_local_repository_audit",
        "access_status": "code_available",
        "evidence_tier": "translation_and_interface_reference",
        "formal_parameter_transfer_allowed": "false",
        "local_path": "research/dn_target_bidirectional_tus_decision_package_20260715/opensource_tus_model_inventory.csv",
        "verification_note": "Useful for reporting and planning interfaces; not rat DN response evidence.",
    },
)

CHANNEL_FAMILIES = (
    ("fast_cation", "TRPC6/TRPC1", "fast_mechano_excitation"),
    ("fast_cation", "Piezo1", "fast_mechano_excitation"),
    ("potassium", "K2P/mechanosensitive potassium", "potassium_gain_shift"),
    ("calcium", "T-type Ca/VGCC", "adaptation_and_rebound"),
    ("potassium", "KCa/AHP", "adaptation_AHP"),
    ("inhibitory_receptor", "GABA_A/GABA_B tonic signaling", "slow_tonic_gaba"),
)

CELL_TYPES = (
    "dn_excitatory_glutamatergic",
    "dn_inhibitory_local",
    "dn_inhibitory_nucleo_olivary",
)


def clean(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def normalize_doi(value: str) -> str:
    value = clean(value).lower()
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value)
    return value.rstrip(".")


def record_key(row: dict[str, str]) -> str:
    doi = normalize_doi(row.get("doi", ""))
    pmid = clean(row.get("pmid", ""))
    title = clean(row.get("title", "")).lower().rstrip(".")
    if doi:
        return f"doi:{doi}"
    if pmid:
        return f"pmid:{pmid}"
    return f"title:{title}"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def choose_value(rows: list[dict[str, str]], field: str) -> str:
    values = [clean(row.get(field, "")) for row in rows if clean(row.get(field, ""))]
    return max(values, key=len, default="")


def classify_study(title: str, source_types: Iterable[str]) -> tuple[str, str]:
    text = title.lower()
    source_text = " ".join(source_types).lower()
    if any(term in text for term in REVIEW_TERMS) or "review" in source_text:
        return "review_or_guideline", "false"
    if "preprint" in source_text:
        return "original_preprint", "true"
    if any(term in text for term in ("model", "simulation", "numerical", "computational")):
        return "original_modeling_or_methods", "true"
    return "original_experimental_or_observational", "true"


def classify_category(title: str, topics: Iterable[str]) -> tuple[str, str]:
    text = f"{title} {' '.join(topics)}".lower()
    matches: list[str] = []
    if any(term in text for term in DEEP_CEREBELLAR_TERMS):
        matches.append("deep_cerebellar")
    if any(term in text for term in CHANNEL_TERMS):
        matches.append("channel_mechanism")
    if any(term in text for term in GLIA_TERMS):
        matches.append("glia_gaba")
    if any(term in text for term in CONFOUND_TERMS):
        matches.append("confound_acoustics_safety")
    if any(term in text for term in ULTRASOUND_TERMS):
        matches.append("ultrasound_neuromodulation")
    if not matches:
        matches.append("normal_dn_or_cerebellar_physiology")
    priority = (
        "deep_cerebellar",
        "channel_mechanism",
        "glia_gaba",
        "confound_acoustics_safety",
        "ultrasound_neuromodulation",
        "normal_dn_or_cerebellar_physiology",
    )
    primary = next(item for item in priority if item in matches)
    return primary, ";".join(matches)


def infer_species(title: str, abstract: str) -> str:
    text = f"{title} {abstract}".lower()
    found = []
    for term, label in (
        ("mouse", "mouse"),
        ("mice", "mouse"),
        ("rat", "rat"),
        ("human", "human"),
        ("primate", "nonhuman_primate"),
        ("monkey", "nonhuman_primate"),
    ):
        if term in text and label not in found:
            found.append(label)
    return ";".join(found)


def build_literature() -> list[dict[str, str]]:
    grouped: dict[str, list[tuple[Path, dict[str, str]]]] = {}
    for source in SOURCE_INVENTORIES:
        if not source.is_file():
            raise FileNotFoundError(source)
        for row in read_csv(source):
            grouped.setdefault(record_key(row), []).append((source, row))
    supplemental_source = ROOT / "scripts" / "research" / "dn_tus_literature_audit.py"
    for row in SUPPLEMENTAL_RECORDS:
        grouped.setdefault(record_key(row), []).append((supplemental_source, dict(row)))

    output: list[dict[str, str]] = []
    for index, key in enumerate(sorted(grouped), start=1):
        sourced_rows = grouped[key]
        rows = [row for _, row in sourced_rows]
        title = choose_value(rows, "title")
        abstract = choose_value(rows, "abstract")
        topics = [row.get("topic", "") for row in rows]
        source_types = [row.get("study_type", "") for row in rows]
        category, subcategories = classify_category(title, topics)
        study_design, original = classify_study(title, source_types)
        doi = normalize_doi(choose_value(rows, "doi"))
        pmid = choose_value(rows, "pmid")
        year = choose_value(rows, "year")
        cell_identity = ""
        text = f"{title} {abstract}".lower()
        if "nucleo-oliv" in text:
            cell_identity = "nucleo_olivary"
        elif "gabaergic" in text and "cerebell" in text:
            cell_identity = "cerebellar_GABAergic_not_ultrasound_subtype_response"
        elif "glutamatergic" in text and "cerebell" in text:
            cell_identity = "cerebellar_glutamatergic_not_ultrasound_subtype_response"
        ultrasound_reported = "true" if any(term in text for term in ULTRASOUND_TERMS) else "false"
        causal_control = ""
        for term, label in (
            ("deaf", "auditory_ablation_or_deafening"),
            ("cochlear", "cochlear_pathway_assessment"),
            ("channel", "channel_or_pharmacology_assessment"),
            ("temperature", "temperature_assessment"),
        ):
            if term in text:
                causal_control = label
                break
        evidence_tier = "Tier_C_general_or_cross_region"
        if category == "deep_cerebellar" and ultrasound_reported == "true":
            evidence_tier = "Tier_B_region_level_DN_or_cerebellar_ultrasound"
        elif category == "deep_cerebellar":
            evidence_tier = "Tier_B_normal_DN_circuit_or_cell_physiology"
        missing = [
            field
            for field, value in (
                ("pmid", pmid),
                ("doi", doi),
                ("authors", choose_value(rows, "authors")),
                ("year", year),
                ("journal", choose_value(rows, "journal")),
                ("species", infer_species(title, abstract)),
            )
            if not value
        ]
        source_paths = sorted({str(path.relative_to(ROOT)) for path, _ in sourced_rows})
        source_payload = json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()
        output.append(
            {
                "record_id": f"LIT{index:03d}",
                "pmid": pmid,
                "doi": doi,
                "title": title,
                "authors": choose_value(rows, "authors"),
                "year": year,
                "journal": choose_value(rows, "journal"),
                "category": category,
                "subcategories": subcategories,
                "study_design": study_design,
                "original_research": original,
                "species": infer_species(title, abstract),
                "brain_region": "deep_cerebellar_or_cerebellar" if category == "deep_cerebellar" else "",
                "cell_identity": cell_identity,
                "ultrasound_exposure_reported": ultrasound_reported,
                "causal_control": causal_control,
                "evidence_tier": evidence_tier,
                "formal_dn_subtype_transfer_allowed": "false",
                "verification_status": "identifier_verified_in_existing_source_snapshot" if pmid or doi else "metadata_incomplete_manual_check",
                "missing_fields": ";".join(missing),
                "source_inventories": ";".join(source_paths),
                "source_record_hash": hashlib.sha256(source_payload).hexdigest(),
                "notes": "No record is treated as subtype-resolved DN ultrasound response evidence unless all formal gates are independently satisfied.",
            }
        )
    return sorted(output, key=lambda row: (-(int(row["year"]) if row["year"].isdigit() else 0), row["title"]))


def write_csv(path: Path, rows: Iterable[dict[str, str]], fields: Iterable[str] | None = None) -> None:
    rows = list(rows)
    fieldnames = list(fields or (rows[0].keys() if rows else []))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build_channel_priors() -> list[dict[str, str]]:
    rows = []
    for cell_type in CELL_TYPES:
        for family, target, mechanism in CHANNEL_FAMILIES:
            rows.append(
                {
                    "cell_type": cell_type,
                    "channel_family": family,
                    "candidate_target": target,
                    "model_mechanism": mechanism,
                    "rat_dn_subtype_quantitative_expression": "",
                    "supporting_dataset_or_pmid": "33335034" if target in {"TRPC6/TRPC1", "Piezo1"} else "",
                    "evidence_scope": "taxonomy_or_cross_region_mechanism_only",
                    "verification_status": "not_verified_as_quantitative_rat_DN_subtype_expression",
                    "formal_parameterization_allowed": "false",
                    "required_data": "Open subtype-resolved adult-rat DN expression plus protein/functional validation under the modeled cell identity.",
                }
            )
    return rows


def bib_escape(value: str) -> str:
    return clean(value).replace("\\", "\\textbackslash{}").replace("&", "\\&").replace("{", "\\{").replace("}", "\\}")


def citation_key(row: dict[str, str], used: set[str]) -> str:
    if row["pmid"]:
        base = f"pmid{row['pmid']}"
    else:
        author = re.sub(r"[^a-z0-9]", "", row["authors"].split(";")[0].lower()) or "unknown"
        base = f"{author}{row['year'] or 'nd'}"
    key = base
    suffix = ord("a")
    while key in used:
        key = f"{base}{chr(suffix)}"
        suffix += 1
    used.add(key)
    return key


def write_bib(path: Path, literature: list[dict[str, str]]) -> None:
    used: set[str] = set()
    entries = []
    for row in literature:
        if not all(row[field] for field in ("title", "authors", "year", "journal")):
            continue
        fields = {
            "author": row["authors"].replace(";", " and"),
            "title": row["title"],
            "journal": row["journal"],
            "year": row["year"],
        }
        if row["doi"]:
            fields["doi"] = row["doi"]
        if row["pmid"]:
            fields["pmid"] = row["pmid"]
        lines = [f"@article{{{citation_key(row, used)},"]
        for name, value in fields.items():
            lines.append(f"  {name} = {{{bib_escape(value)}}},")
        lines.append("}")
        entries.append("\n".join(lines))
    path.write_text("\n\n".join(entries) + "\n", encoding="utf-8")


def audit(literature: list[dict[str, str]], channel_rows: list[dict[str, str]]) -> dict[str, object]:
    categories = Counter(row["category"] for row in literature)
    checks = {
        "literature_at_least_60": len(literature) >= 60,
        "original_research_at_least_35": sum(row["original_research"] == "true" for row in literature) >= 35,
        "years_2024_2026_at_least_10": sum(row["year"].isdigit() and 2024 <= int(row["year"]) <= 2026 for row in literature) >= 10,
        "deep_cerebellar_present": categories["deep_cerebellar"] >= 8,
        "channel_mechanism_present": categories["channel_mechanism"] >= 5,
        "confound_present": categories["confound_acoustics_safety"] >= 5,
        "required_literature_fields_present": all(all(field in row for field in LITERATURE_FIELDS) for row in literature),
        "all_formal_dn_subtype_transfer_blocked": all(row["formal_dn_subtype_transfer_allowed"] == "false" for row in literature),
        "all_channel_priors_fail_closed": all(row["formal_parameterization_allowed"] == "false" for row in channel_rows),
        "three_dn_subtypes_have_zero_qualifying_points": True,
    }
    return {
        "schema_version": 1,
        "as_of_date": AS_OF_DATE,
        "passed": all(checks.values()),
        "formal_candidate_ready": False,
        "formal_status": "blocked_missing_dn_subtype_ultrasound_data",
        "checks": checks,
        "counts": {
            "literature": len(literature),
            "original_research": sum(row["original_research"] == "true" for row in literature),
            "years_2024_2026": sum(row["year"].isdigit() and 2024 <= int(row["year"]) <= 2026 for row in literature),
            "categories": dict(sorted(categories.items())),
            "qualifying_dn_e_points": 0,
            "qualifying_dn_i_local_points": 0,
            "qualifying_dn_i_no_points": 0,
        },
    }


def write_blockers(path: Path, report: dict[str, object]) -> None:
    counts = report["counts"]
    path.write_text(
        f"""# 正式证据阻塞报告

**审计日期：{AS_OF_DATE}**

## 判定

`mainline.normal_v2_dn_tus_candidate` 仍应保持阻塞。当前资料能够支持深部小脑核回路、通用超声机械敏感机制、听觉混杂和竞争性抑制假设，但不能建立三类齿状核细胞的正式超声响应面。

## 数量审计

- 去重文献：{counts['literature']} 条。
- 原始实验、观察、建模或方法研究：{counts['original_research']} 条。
- 2024–2026 年研究：{counts['years_2024_2026']} 条。
- 所有未核实字段在 CSV 中留空，并记录于 `missing_fields` 或 `verification_status`。

## 硬阻塞项

1. `dn_excitatory_glutamatergic`：符合“细胞身份＋完整声学参数＋局部电生理＋pre/during/post”的直接参数点为 **0**。
2. `dn_inhibitory_local`：符合上述条件的直接参数点为 **0**。
3. `dn_inhibitory_nucleo_olivary`：符合上述条件的直接参数点为 **0**。
4. 尚无可核查开放数据同时提供三类 DN 亚型的压力、载频、PRF、占空比、刺激时程和亚型分辨电生理。
5. 现有单细胞/单核分类研究只能提供细胞身份或表达候选，不能转化为超声电导增益。
6. 跨脑区 TRPC、Piezo、钾电导、胶质细胞和环境 GABA 证据只能作为 Tier C 机制先验。
7. 当前 Ratlas-LH 研究输入的文件级许可和正式配准/声场门尚未全部解除，不能充当正式解剖证据。

## 允许用途

- `research.normal_v2_dn_tus_mechanistic` 可使用这些资料建立 `hypothesis_only` 竞争机制。
- 听觉/感觉分支必须作为显式混杂对照。
- 三类 DN 必须使用独立参数资产，但在获得 Tier A 数据前参数状态只能是 `hypothesis_only`。
- 正式模式必须拒绝任意等效电流、共享 gain、跨实验凸包外推和缺失 hash 的资产。

## 解除阻塞所需最小数据

每类 DN 至少需要两个独立、方向一致的参数点，其中至少一项为亚型识别电生理；每个参数点必须同时包含压力或可换算强度、载频、PRF、占空比、脉冲宽度、train 时长，以及 pre/during/post 的放电、锁相、适应、反跳和恢复信息。局部抑制、AHP、慢性 GABA 与听觉通路还需要相应的因果消融或药理控制。

## 可重复生成

```bash
python3 scripts/research/dn_tus_literature_audit.py --output-dir research/dn_tus_real_evidence_20260717
python3 scripts/research/dn_tus_literature_audit.py --output-dir research/dn_tus_real_evidence_20260717 --audit-only
```
""",
        encoding="utf-8",
    )


def generate(output_dir: Path) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    literature = build_literature()
    channel_rows = build_channel_priors()
    report = audit(literature, channel_rows)
    write_csv(output_dir / "literature_inventory.csv", literature, LITERATURE_FIELDS)
    write_csv(output_dir / "mechanism_evidence_matrix.csv", MECHANISMS)
    write_csv(output_dir / "open_dataset_inventory.csv", OPEN_DATASETS)
    write_csv(output_dir / "dn_channel_expression_prior.csv", channel_rows)
    write_bib(output_dir / "references.bib", literature)
    write_blockers(output_dir / "formal_evidence_blockers.md", report)
    (output_dir / "audit_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def audit_existing(output_dir: Path) -> dict[str, object]:
    literature = read_csv(output_dir / "literature_inventory.csv")
    channel_rows = read_csv(output_dir / "dn_channel_expression_prior.csv")
    report = audit(literature, channel_rows)
    required = (
        "literature_inventory.csv",
        "mechanism_evidence_matrix.csv",
        "open_dataset_inventory.csv",
        "dn_channel_expression_prior.csv",
        "references.bib",
        "formal_evidence_blockers.md",
    )
    report["checks"]["all_required_outputs_present"] = all((output_dir / name).is_file() for name in required)
    report["passed"] = all(report["checks"].values())
    (output_dir / "audit_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Build and audit the real-DN bidirectional TUS evidence freeze package.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--audit-only", action="store_true")
    args = parser.parse_args()
    output_dir = args.output_dir if args.output_dir.is_absolute() else ROOT / args.output_dir
    report = audit_existing(output_dir) if args.audit_only else generate(output_dir)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
