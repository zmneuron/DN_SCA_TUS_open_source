#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "research/open_data_v23_dn_ahp_gaba_mechanisms"
METADATA_ROOT = SOURCE_ROOT / "metadata"
CONTRACT_PATH = SOURCE_ROOT / "derived/dn_ahp_gaba_analysis_contract.json"
DEFAULT_OUTPUT = SOURCE_ROOT / "derived"

SOURCE_FILES = {
    "PMC3084242.html": "e94f6aee658017a1d440cf4b3b7c79201d7fa8b5ddc70de3320e6faf9b277c98",
    "PMC3084242_oa.xml": "460de8f99781f8358b3d023a7ba25c818dca875a9e57d9c7d5c42c93a410b962",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_sources() -> dict[str, Any]:
    files = {}
    failures = []
    for name, expected in SOURCE_FILES.items():
        path = METADATA_ROOT / name
        if not path.is_file():
            failures.append({"file": name, "reason": "missing"})
            continue
        actual = sha256(path)
        if actual != expected:
            failures.append({"file": name, "expected_sha256": expected, "actual_sha256": actual})
        files[name] = {"path": str(path.relative_to(ROOT)), "size_bytes": path.stat().st_size, "sha256": actual}
    if failures:
        raise ValueError({"source_hash_failures": failures})
    return {
        "pmc_id": "PMC3084242",
        "doi": "10.1371/journal.pone.0018822",
        "title": "In Vivo Analysis of Inhibitory Synaptic Inputs and Rebounds in Deep Cerebellar Nuclear Neurons",
        "license": "CC BY 4.0",
        "source_kind": "article_aggregate",
        "official_oa_license_verified": True,
        "files": files,
    }


def build_evidence(output_dir: Path | None = None) -> dict[str, Any]:
    output_dir = (output_dir or DEFAULT_OUTPUT).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    source = verify_sources()
    aggregate_observations = [
        {
            "observation_id": "io_saturated_inhibition_rebound",
            "region": "deep cerebellar nuclei",
            "species": "cat",
            "recording": "in vivo whole-cell",
            "intervention": "saturated inferior-olive stimulation",
            "statistical_unit": "cell",
            "n": 14,
            "inhibition_percent_mean": -88.0,
            "inhibition_percent_sem": 7.8,
            "inhibition_duration_ms_mean": 12.5,
            "rebound_percent_mean": 72.0,
            "rebound_percent_sem": 14.0,
            "rebound_duration_ms_min": 10.0,
            "interpretation": "strong inhibition was followed by rebound",
        },
        {
            "observation_id": "extracellular_maximal_inhibition_rebound",
            "region": "deep cerebellar nuclei",
            "species": "cat",
            "recording": "extracellular metal electrode",
            "intervention": "maximal inferior-olive stimulation",
            "statistical_unit": "cell",
            "n": 36,
            "inhibition_percent_mean": -87.0,
            "inhibition_percent_sem": 3.7,
            "inhibition_duration_ms_mean": 13.0,
            "inhibition_duration_ms_sem": 1.5,
            "rebound_percent_mean": 124.0,
            "rebound_percent_sem": 22.0,
            "rebound_duration_ms_mean": 26.0,
            "rebound_duration_ms_sem": 8.2,
            "interpretation": "maximal inhibition was associated with saturated rebound",
        },
        {
            "observation_id": "extracellular_graded_inhibition_no_rebound",
            "region": "deep cerebellar nuclei",
            "species": "cat",
            "recording": "extracellular metal electrode",
            "intervention": "graded submaximal inferior-olive inhibition",
            "statistical_unit": "cell",
            "n": 11,
            "inhibition_percent_mean": -67.0,
            "inhibition_percent_sem": 5.7,
            "rebound_detected": False,
            "rebound_detection_rule": "post-inhibitory excitation exceeding 2 SD of prestimulus baseline",
            "interpretation": "submaximal inhibition did not cross the rebound threshold",
        },
    ]
    evidence = {
        "schema_version": 1,
        "contract_id": contract["contract_id"],
        "status": "cc_by_dcn_inhibition_rebound_threshold_prior_available_without_ultrasound",
        "source": {
            **source,
            "direct_dn_recording": True,
            "ultrasound_recording": False,
            "cell_type_identity": "DCN neurons; DN_E/DN_I_local/DN_I_NO subtype identity unavailable",
            "animal_level_inference_available": False,
        },
        "download_audit": source,
        "aggregate_observations": aggregate_observations,
        "mechanism_observations": {
            "hyperpolarization_increased_rebound": True,
            "depolarization_reduced_rebound": True,
            "low_threshold_calcium_deinactivation_consistent": True,
            "rebound_requires_strong_preceding_inhibition": True,
            "synaptic_gaba_not_tonic_gaba": True,
        },
        "mechanism_decision": {
            "state_dependent_rebound_threshold_supported": True,
            "intrinsic_rebound_competitor_supported": True,
            "ahp_channel_specific_mechanism_identified": False,
            "tonic_gaba_identified": False,
            "dn_subtype_specific_mechanism_identified": False,
            "direct_dn_ultrasound_response_identified": False,
            "ultrasound_dose_fit_allowed": False,
            "direct_dn_optimization_allowed": False,
            "formal_candidate_promotion_allowed": False,
        },
        "limitations": [
            "The retained evidence is article-level aggregate text, not raw spike or voltage traces.",
            "The study used cat DCN neurons and does not resolve the three rat DN model subtypes.",
            "The intervention was inferior-olive electrical stimulation, not ultrasound.",
            "The data constrain rebound threshold and state dependence but cannot set a TUS suppression or enhancement window.",
        ],
        "formal_boundary": contract["formal_boundary"],
    }
    (output_dir / "dn_ahp_gaba_mechanism_evidence.json").write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output_dir / "DN_AHP_GABA_MECHANISM_ASSESSMENT_ZH.md").write_text(
        "# v23 DN/CN AHP, rebound and GABA mechanism assessment\n\n"
        "CC-BY article-level DCN observations support a thresholded, state-dependent rebound competitor: strong synchronized inhibition can produce rebound, whereas graded submaximal inhibition may not. This is direct DCN electrophysiology but not direct ultrasound data, and it does not identify a specific potassium channel, tonic GABA current, or DN subtype.\n",
        encoding="utf-8",
    )
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(json.dumps(build_evidence(args.output_dir), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
