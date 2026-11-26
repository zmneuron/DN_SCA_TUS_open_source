#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "research/open_data_v29_2026_cerebellar_tus_update"
DEFAULT_OUTPUT = SOURCE_ROOT / "derived"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_crossref(name: str) -> dict[str, Any]:
    return json.loads((SOURCE_ROOT / "metadata" / name).read_text(encoding="utf-8"))["message"]


def pubmed_abstract(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    match = re.search(r"AB  - (.*?)(?:\n[A-Z]{2,4}  - )", text, flags=re.DOTALL)
    if not match:
        raise ValueError("PubMed abstract not found")
    return re.sub(r"\s+", " ", match.group(1)).strip()


def build_evidence(output_dir: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    framework = load_crossref("crossref_dn_framework_2026.json")
    rat_article = load_crossref("crossref_cerebellar_hippocampus_2026.json")
    abstract = pubmed_abstract(SOURCE_ROOT / "metadata/pubmed_41962834.txt")
    readme = (SOURCE_ROOT / "metadata/SAFE-FUS_README.md").read_text(encoding="utf-8")
    required_fragments = [
        "fundamental frequency of 500 kHz",
        "duty cycle of 50%",
        "duration of 500 ms",
        "1 kHz vs. 10 kHz",
        "mainly mediated by cerebellum cortex than deep cerebellar nucleus",
    ]
    normalized_abstract = abstract.replace("\xa0", " ")
    if not all(fragment in normalized_abstract for fragment in required_fragments):
        raise ValueError("PubMed abstract no longer matches preregistered extraction")
    evidence = {
        "schema_version": 1,
        "status": "2026_cerebellar_tus_network_competitor_evidence_available_without_direct_dn_recording",
        "generated_date": "2026-07-31",
        "sources": {
            "rat_cerebellar_tus_article": {
                "doi": rat_article["DOI"],
                "pubmed_id": 41962834,
                "publication_date": "2026-04-08",
                "version_of_record_license": "CC BY-NC-ND 4.0",
                "public_raw_data_found": False,
                "public_supplement_found": False,
                "direct_dn_recording_reported_in_public_abstract": False,
                "target": "cerebellum-targeted tFUS",
                "recording_target": "hippocampal electrophysiology",
                "parameters": {
                    "frequency_khz": 500,
                    "duty_cycle_percent": 50,
                    "duration_ms": 500,
                    "prf_hz": [1000, 10000],
                    "interstimulus_interval_seconds": 10,
                },
                "reported_direction": {
                    "ten_khz_cerebellar_activation": True,
                    "ten_khz_remote_hippocampal_inhibition": True,
                    "one_khz_remote_hippocampal_inhibition": False,
                    "remote_effect_mainly_cerebellar_cortex_not_deep_nucleus": True,
                },
            },
            "human_dcn_framework_preprint": {
                "doi": framework["DOI"],
                "publication_date": "2026-05-11",
                "license": "CC BY 4.0",
                "type": "methodological preprint",
                "experimental_direct_dn_response_dataset": False,
                "role": "targeting, experimental-design and EEG-monitoring framework only",
            },
            "safe_fus_repository": {
                "repository": "XavierCorominas/SAFE-FUS",
                "processing_code_available": True,
                "raw_eeg_data_available": False,
                "license_declared": False,
                "scope": "tFUS-EEG pulse-artifact cleaning example",
                "readme_mentions_onset_offset_artifact_interpolation": "Removal and  interpolation" in readme,
            },
        },
        "mechanism_decision": {
            "prf_dependent_cerebellar_network_modulation_supported": True,
            "cerebellar_cortex_route_required_as_competitor": True,
            "deep_cerebellar_nucleus_is_dominant_remote_route_supported": False,
            "direct_dn_ultrasound_response_identified": False,
            "direct_vs_auditory_somatosensory_disambiguated": False,
            "absolute_dn_parameter_fit_allowed": False,
            "direct_dn_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "formal_boundary": [
            "The rat study records hippocampal responses after cerebellar targeting and is not a direct DN electrophysiology dataset.",
            "The reported cortical-versus-deep-nucleus mediation direction is retained as an upstream network competitor, not as a DN effect-size fit.",
            "The human DCN preprint is a methodological framework and does not supply experimental target-engagement data.",
            "The SAFE-FUS repository supplies processing code without a declared repository license or public raw EEG dataset.",
        ],
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in sorted((SOURCE_ROOT / "metadata").iterdir())
            if path.is_file() and path.name != "raw_hash_manifest.sha256"
        },
    }
    (output_dir / "cerebellar_tus_2026_update_evidence.json").write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(evidence, indent=2, ensure_ascii=False))
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    build_evidence(args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
