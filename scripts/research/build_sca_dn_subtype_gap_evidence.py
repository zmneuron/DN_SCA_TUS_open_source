#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import statistics
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v12_sca_dn_subtypes"
METADATA_ROOT = PACK_ROOT / "metadata"
RAW_ROOT = PACK_ROOT / "raw/zenodo_4976718"
DERIVED_ROOT = PACK_ROOT / "derived"
DEFAULT_OUTPUT = DERIVED_ROOT / "sca_dn_subtype_gap_evidence.json"
PAIR_OUTPUT = DERIVED_ROOT / "pc_dcn_short_latency_pair_metrics.csv"
SESSION_OUTPUT = DERIVED_ROOT / "pc_dcn_short_latency_session_metrics.csv"

SESSION_FILES = {
    "experiment_A": "Ex050725bO.txt",
    "experiment_B": "Ex060705b.txt",
    "experiment_C": "Ex050913f1.txt",
    "experiment_D": "Ex050913g.txt",
}
DCN_IDS = {-31, -32, -27}
SOURCE_PATHS = (
    METADATA_ROOT / "zenodo_4976718.json",
    METADATA_ROOT / "zenodo_4976718_download_validation.json",
    METADATA_ROOT / "openalex_elife_40101.json",
    METADATA_ROOT / "pubmed_30624204.xml",
    METADATA_ROOT / "elife_40101.xml",
    METADATA_ROOT / "pubmed_19082682.xml",
    METADATA_ROOT / "pubmed_29523816.xml",
    METADATA_ROOT / "pubmed_32332769.xml",
    METADATA_ROOT / "PMC5845018_fulltext.xml",
    METADATA_ROOT / "PMC7181752_fulltext.xml",
    METADATA_ROOT / "GSE246183_family.soft.gz",
    METADATA_ROOT / "GSE246183_family_full.soft",
    METADATA_ROOT / "PMC10922326_fulltext.xml",
    *(METADATA_ROOT / f"openalex_q{index}.json" for index in range(1, 5)),
    *(METADATA_ROOT / f"ncbi_pubmed_q{index}_esearch.json" for index in range(1, 4)),
    *(METADATA_ROOT / f"ncbi_gds_q{index}_esearch.json" for index in range(1, 4)),
    *(RAW_ROOT / filename for filename in SESSION_FILES.values()),
    RAW_ROOT / "README_for_Ex050725bO.docx",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pubmed_record(path: Path) -> dict[str, Any]:
    root = ET.parse(path).getroot()
    article = root.find("./PubmedArticle/MedlineCitation/Article")
    if article is None:
        raise ValueError(f"missing PubMed article in {path}")
    title_node = article.find("ArticleTitle")
    title = "" if title_node is None else "".join(title_node.itertext())
    abstract = " ".join("".join(node.itertext()) for node in article.findall("./Abstract/AbstractText"))
    identifiers = {
        node.attrib.get("IdType", "unknown"): node.text
        for node in root.findall("./PubmedArticle/PubmedData/ArticleIdList/ArticleId")
    }
    return {"title": title, "abstract": abstract, "identifiers": identifiers}


def parse_spike_file(path: Path) -> tuple[float, list[tuple[int, int, list[float]]]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if lines[:2] != ["e6", "0"]:
        raise ValueError(f"unexpected spike file header in {path}")
    duration_ms = float(lines[2])
    blocks: list[tuple[int, int, list[float]]] = []
    index = 3
    while index < len(lines):
        if float(lines[index]) != -10_000_000:
            raise ValueError(f"missing block delimiter in {path} at line {index + 1}")
        index += 1
        if index >= len(lines):
            break
        cell_id_1 = int(float(lines[index]))
        cell_id_2 = int(float(lines[index + 1]))
        index += 2
        spikes: list[float] = []
        while index < len(lines) and float(lines[index]) != -10_000_000:
            spikes.append(float(lines[index]))
            index += 1
        blocks.append((cell_id_1, cell_id_2, spikes))
    return duration_ms, blocks


def count_in_window(sorted_spikes: list[float], start: float, stop: float) -> int:
    import bisect

    return bisect.bisect_left(sorted_spikes, stop) - bisect.bisect_left(sorted_spikes, start)


def build_pair_metrics() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pairs: list[dict[str, Any]] = []
    sessions: list[dict[str, Any]] = []
    for session_id, filename in SESSION_FILES.items():
        duration_ms, blocks = parse_spike_file(RAW_ROOT / filename)
        dcn_blocks = [spikes for cell_id_1, cell_id_2, spikes in blocks if cell_id_1 in DCN_IDS and cell_id_1 == cell_id_2]
        if len(dcn_blocks) != 1:
            raise ValueError(f"expected exactly one DCN spike train in {filename}")
        dcn_spikes = dcn_blocks[0]
        presynaptic = [
            (cell_id_1, spikes)
            for cell_id_1, _cell_id_2, spikes in blocks
            if cell_id_1 <= -1000 and cell_id_1 % 1000 == 0
        ]
        session_deltas: list[float] = []
        for cell_id, events in presynaptic:
            eligible_events = [event for event in events if 50 <= event <= duration_ms - 5]
            if not eligible_events:
                continue
            baseline_count = sum(count_in_window(dcn_spikes, event - 50, event - 10) for event in eligible_events)
            post_count = sum(count_in_window(dcn_spikes, event, event + 5) for event in eligible_events)
            baseline_rate = baseline_count / (len(eligible_events) * 0.040)
            post_rate = post_count / (len(eligible_events) * 0.005)
            delta = post_rate - baseline_rate
            session_deltas.append(delta)
            pairs.append(
                {
                    "session_id": session_id,
                    "source_file": filename,
                    "derived_pc_id": cell_id,
                    "eligible_complex_spike_count": len(eligible_events),
                    "baseline_window_ms": "-50:-10",
                    "post_window_ms": "0:5",
                    "baseline_dcn_rate_hz": baseline_rate,
                    "post_dcn_rate_hz": post_rate,
                    "post_minus_baseline_hz": delta,
                    "short_latency_inhibition_direction": delta < 0,
                }
            )
        sessions.append(
            {
                "session_id": session_id,
                "source_file": filename,
                "recording_duration_ms": duration_ms,
                "dcn_spike_count": len(dcn_spikes),
                "presynaptic_pc_pair_count": len(session_deltas),
                "negative_pair_count": sum(delta < 0 for delta in session_deltas),
                "median_post_minus_baseline_hz": statistics.median(session_deltas),
                "session_direction_short_latency_inhibition": statistics.median(session_deltas) < 0,
            }
        )
    return pairs, sessions


def query_counts() -> dict[str, Any]:
    counts: dict[str, Any] = {"openalex": {}, "pubmed": {}, "geo_datasets": {}}
    for index in range(1, 5):
        payload = json.loads((METADATA_ROOT / f"openalex_q{index}.json").read_text(encoding="utf-8"))
        counts["openalex"][f"q{index}"] = len(payload)
    for source, key in (("pubmed", "pubmed"), ("gds", "geo_datasets")):
        for index in range(1, 4):
            payload = json.loads((METADATA_ROOT / f"ncbi_{source}_q{index}_esearch.json").read_text(encoding="utf-8"))
            counts[key][f"q{index}"] = int(payload["esearchresult"]["count"])
    return counts


def build_evidence() -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    missing = [path for path in SOURCE_PATHS if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing v12 evidence assets: {missing}")
    download = json.loads((METADATA_ROOT / "zenodo_4976718_download_validation.json").read_text(encoding="utf-8"))
    if not download.get("all_passed"):
        raise ValueError("Zenodo 4976718 download validation did not pass")

    pc_dcn = pubmed_record(METADATA_ROOT / "pubmed_30624204.xml")
    tottering = pubmed_record(METADATA_ROOT / "pubmed_19082682.xml")
    bk = pubmed_record(METADATA_ROOT / "pubmed_29523816.xml")
    kv1 = pubmed_record(METADATA_ROOT / "pubmed_32332769.xml")
    if pc_dcn["identifiers"].get("doi") != "10.7554/eLife.40101":
        raise ValueError("unexpected PC-DCN source DOI")
    if tottering["identifiers"].get("doi") != "10.1007/s12311-008-0086-0":
        raise ValueError("unexpected tottering source DOI")
    if bk["identifiers"].get("doi") != "10.1038/s41598-018-22654-6":
        raise ValueError("unexpected BK source DOI")
    if kv1["identifiers"].get("doi") != "10.1038/s41598-020-63583-7":
        raise ValueError("unexpected Kv1 source DOI")

    gse = (METADATA_ROOT / "GSE246183_family_full.soft").read_text(encoding="utf-8")
    if "!Sample_source_name_ch1 = Cerebellar cortex" not in gse or "Atxn1 154Q/2Q knock-in" not in gse:
        raise ValueError("GSE246183 scope validation failed")
    pairs, sessions = build_pair_metrics()
    source_hashes = {str(path.relative_to(ROOT)): sha256(path) for path in SOURCE_PATHS}
    negative_pairs = sum(row["short_latency_inhibition_direction"] for row in pairs)
    return (
        {
            "schema_version": 1,
            "generated_date": "2026-07-31",
            "status": "normal_pc_dcn_raw_network_constraint_available_disease_subtype_gap_persists",
            "search_audit": {
                "workflow": "multi-source-search",
                "sources": ["OpenAlex", "PubMed", "NCBI GEO"],
                "query_family_count": 4,
                "result_counts": query_counts(),
                "verified_identity_resolved_sca_dn_inhibitory_subtype_dataset_count": 0,
                "verified_joint_pc_dn_disease_raw_dataset_count": 0,
                "verified_normal_pc_dcn_raw_dataset_count": 1,
            },
            "normal_pc_dcn_raw_evidence": {
                "dataset_doi": "10.5061/dryad.61pt552",
                "article_doi": "10.7554/eLife.40101",
                "pmid": "30624204",
                "license": "CC0-1.0 data; CC-BY-4.0 article",
                "species": "Rattus norvegicus",
                "state": "anesthetized",
                "ultrasound_exposure": False,
                "session_count": len(sessions),
                "presynaptic_pc_dcn_pair_count": len(pairs),
                "negative_short_latency_pair_count": negative_pairs,
                "negative_short_latency_pair_fraction": negative_pairs / len(pairs),
                "all_session_median_directions_negative": all(
                    row["session_direction_short_latency_inhibition"] for row in sessions
                ),
                "source_defined_reanalysis": {
                    "connection_window_ms": [0, 5],
                    "baseline_window_ms": [-50, -10],
                    "article_histogram_bin_ms": 1,
                    "selection_basis": "The article defines a negative DCN deflection within 5 ms as the PC-DCN connection criterion; the baseline window is fixed in this script and is not optimized against outcomes.",
                    "preregistered_before_original_data_collection": False,
                    "used_for_model_parameter_tuning": False,
                    "result_scope": "direction_and_time_scale_only",
                },
                "article_constraints": [
                    "A negative DCN deflection within 5 ms after a PC complex spike is consistent with the PC-DCN inhibitory pathway.",
                    "PC synchrony within a 10 ms-wide window is a control parameter for DCN modulation.",
                    "Longer-latency DCN excitation occurs approximately 200-500 ms before and after complex spikes.",
                ],
            },
            "disease_and_subtype_candidates": [
                {
                    "doi": "10.1007/s12311-008-0086-0",
                    "model": "tottering spontaneous ataxia mouse",
                    "evidence": "PC stimulation inhibits cerebellar-nuclei targets at normal latency, while target firing frequency and irregularity are increased.",
                    "data_level": "article_aggregate_no_located_trial_level_open_data",
                    "allowed_use": "disease network direction competitor",
                    "subtype_resolved": False,
                },
                {
                    "doi": "10.1038/s41598-018-22654-6",
                    "model": "Purkinje-cell BK conditional knockout ataxia",
                    "evidence": "Abnormal beta-range PC rhythm is transmitted to DCN without a mean-rate change.",
                    "data_level": "open_article_aggregate_no_located_trial_level_repository",
                    "allowed_use": "timing-versus-rate disease mechanism competitor",
                    "subtype_resolved": False,
                },
                {
                    "doi": "10.1038/s41598-020-63583-7",
                    "model": "normal mature GAD67-GFP mouse slices",
                    "evidence": "Kv1 blockade changes threshold, spontaneous firing and high-frequency responses in putative GABAergic DCN neurons.",
                    "data_level": "open_article_aggregate_no_located_cell_table",
                    "allowed_use": "normal inhibitory excitability mechanism prior",
                    "subtype_resolved": False,
                },
            ],
            "rejected_datasets": [
                {
                    "accession": "GSE246183",
                    "reason": "Every audited sample source is cerebellar cortex; the SCA1 atlas does not provide anatomical deep-cerebellar-nucleus inhibitory subtypes.",
                    "dn_subtype_parameter_fit_allowed": False,
                }
            ],
            "evidence_gates": {
                "normal_pc_dcn_time_scale_constraint_available": True,
                "normal_pc_dcn_amplitude_calibration_allowed": False,
                "disease_joint_pc_dn_constraint_available": False,
                "disease_dn_i_no_parameter_prior_available": False,
                "disease_dn_i_local_parameter_prior_available": False,
                "direct_dn_ultrasound_evidence_available": False,
                "normal_v2_sca_bridge_build_allowed": False,
                "state_dependent_tus_mechanism_matrix_allowed": False,
                "direct_dn_tus_optimization_allowed": False,
                "sca_tus_efficacy_testing_allowed": False,
                "formal_candidate_promotion_allowed": False,
            },
            "allowed_model_uses": [
                "Constrain the sign and millisecond time scale of the normal PC-to-DCN inhibitory route.",
                "Require disease models to preserve timing and irregularity endpoints rather than rate alone.",
                "Retain Kv1, PC rhythm and altered PC-to-CN transmission as competing trend mechanisms.",
            ],
            "forbidden_model_uses": [
                "Fit ultrasound response amplitudes from the non-ultrasound PC-DCN recordings.",
                "Treat anesthetized normal rat sessions as SCA animal replicates.",
                "Map GAD67-GFP neurons uniquely to DN_I_NO or DN_I_local.",
                "Use cerebellar-cortex GSE246183 cells as deep-nuclei disease subtypes.",
                "Run outcome-guided disease or ultrasound parameter searches.",
                "Promote a formal DN-TUS candidate.",
            ],
            "minimum_next_experiments": [
                "Identity-resolved SCA recordings from retrogradely confirmed DN_I_NO/i1-like cells.",
                "Projection-excluded local DN inhibitory recordings with stable animal IDs in the same SCA model.",
                "Same-animal PC, DN_E, DN_I_NO and DN_I_local measurements with rate, burst, pause and synchrony endpoints.",
                "DN-focus ultrasound versus auditory, somatosensory and off-focus controls after the disease bridge passes.",
            ],
            "derived_tables": [
                str(PAIR_OUTPUT.relative_to(ROOT)),
                str(SESSION_OUTPUT.relative_to(ROOT)),
            ],
            "source_hashes": source_hashes,
            "analysis_code": {
                "path": str(Path(__file__).resolve().relative_to(ROOT)),
                "sha256": sha256(Path(__file__).resolve()),
            },
        },
        pairs,
        sessions,
    )


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.chmod(0o644)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    path.chmod(0o444)


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.chmod(0o644)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o444)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload, pairs, sessions = build_evidence()
    write_csv(PAIR_OUTPUT, pairs)
    write_csv(SESSION_OUTPUT, sessions)
    write_json(args.output, payload)
    for path in SOURCE_PATHS:
        os.chmod(path, 0o444)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
