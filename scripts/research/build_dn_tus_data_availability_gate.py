#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
OUTPUT_ROOT = ROOT / "research/open_data_v7_cerebellar_cortex_direct/derived"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_gate() -> dict[str, Any]:
    paths = {
        "web_inventory": ROOT / "research/open_data_v5_goal/derived/web_evidence_inventory.json",
        "direct_sensory": ROOT / "research/open_data_v4_disambiguation/derived/direct_sensory_disambiguation_gate.json",
        "dcn_synchrony": ROOT / "research/open_data_v5_goal/derived/dcn_synchrony_trend_constraint.json",
        "lcn_auditory": ROOT / "research/open_data_v6_lcn_convergent/derived/lcn_auditory_convergent_evidence.json",
        "cerebellar_cortex": ROOT / "research/open_data_v7_cerebellar_cortex_direct/derived/cerebellar_cortex_direct_evidence.json",
        "rat_skull_acoustics": ROOT / "research/open_data_v8_rat_skull_acoustics/derived/rat_skull_acoustic_prior.json",
        "ataxia_cn": ROOT / "research/open_data_v9_ataxia_cn_signatures/derived/ataxia_cn_state_constraints.json",
    }
    for path in paths.values():
        if not path.is_file():
            raise FileNotFoundError(path)
    inventory = load_json(paths["web_inventory"])
    direct_sensory = load_json(paths["direct_sensory"])
    dcn = load_json(paths["dcn_synchrony"])
    lcn = load_json(paths["lcn_auditory"])
    cortex = load_json(paths["cerebellar_cortex"])
    acoustics = load_json(paths["rat_skull_acoustics"])
    ataxia = load_json(paths["ataxia_cn"])

    sources = [
        {
            "source_id": "zenodo-4976718-dcn-synchrony",
            "route": "real_DCN_non_ultrasound_electrophysiology",
            "availability": "public_raw",
            "formal_direct_dn_ultrasound": False,
            "allowed_use": dcn["allowed_use"],
        },
        {
            "source_id": "zenodo-14004997-trpc6",
            "route": "direct_cellular_non_DN_ultrasound_blockade",
            "availability": "public_raw",
            "formal_direct_dn_ultrasound": False,
            "allowed_use": direct_sensory["direct_cellular"]["claim_boundary"],
        },
        {
            "source_id": "radboud-jh6z-yh31",
            "route": "auditory_masking",
            "availability": "public_raw",
            "formal_direct_dn_ultrasound": False,
            "allowed_use": direct_sensory["auditory_masking"]["claim_boundary"],
        },
        {
            "source_id": "harvard-dvn-380AEI",
            "route": "somatosensory_target_auditory_projection",
            "availability": "public_raw",
            "formal_direct_dn_ultrasound": False,
            "allowed_use": direct_sensory["somatosensory_auditory_projection"]["claim_boundary"],
        },
        {
            "source_id": lcn["dataset_id"],
            "route": "LCN_AUD_sham_network_disambiguation",
            "availability": "aggregate_public_raw_upon_request",
            "formal_direct_dn_ultrasound": False,
            "allowed_use": "; ".join(lcn["allowed_uses"]),
        },
        {
            "source_id": cortex["dataset_id"],
            "route": "direct_cerebellar_cortex_GrC_PC_response",
            "availability": "aggregate_public_no_cell_table_located",
            "formal_direct_dn_ultrasound": False,
            "allowed_use": "; ".join(cortex["allowed_uses"]),
        },
        {
            "source_id": acoustics["dataset_id"],
            "route": "real_rat_skull_hydrophone_acoustic_prior",
            "availability": "aggregate_public_raw_upon_request",
            "formal_direct_dn_ultrasound": False,
            "formal_registered_dn_acoustic_field": False,
            "allowed_use": "; ".join(acoustics["allowed_uses"]),
        },
        {
            "source_id": ataxia["dataset_id"],
            "route": "real_awake_cerebellar_nuclei_disease_state_constraints",
            "availability": "public_raw",
            "formal_direct_dn_ultrasound": False,
            "formal_sca_tus_efficacy": False,
            "allowed_use": "; ".join(ataxia["allowed_uses"]),
        },
    ]
    public_raw = sum(row["availability"] == "public_raw" for row in sources)
    aggregate_only = sum(row["availability"].startswith("aggregate_public") for row in sources)
    direct_dn = sum(row["formal_direct_dn_ultrasound"] for row in sources)
    return {
        "schema_version": 1,
        "generated_date": "2026-07-30",
        "status": "blocked_no_public_direct_dn_ultrasound_data",
        "source_count": len(sources),
        "public_raw_source_count": public_raw,
        "aggregate_only_source_count": aggregate_only,
        "verified_direct_dn_ultrasound_source_count": direct_dn,
        "metadata_candidate_count": inventory["candidate_count"],
        "metadata_tier_a_candidate_count": inventory["tier_counts"].get("tier_a_candidate_direct_dn_controlled", 0),
        "direct_dn_optimization_allowed": False,
        "formal_calibration_allowed": False,
        "formal_registered_dn_acoustic_field_available": False,
        "formal_sca_tus_efficacy_data_available": False,
        "sources": sources,
        "evidence_dimensions": {
            "direct_dn_ultrasound": "absent",
            "registered_dn_selective_3d_acoustic_field": "absent",
            "rat_skull_acoustic_propagation_prior": "aggregate_real_data_available_raw_scans_upon_request",
            "cerebellar_nuclei_disease_state": "public_real_source_data_available",
            "disease_animal_tus_efficacy": "absent",
        },
        "stop_rule": (
            "A metadata Tier-A candidate is not formal evidence. Direct-DN optimization remains blocked until public or locally acquired "
            "identity-resolved DN ultrasound traces include matched auditory, somatosensory and off-focus controls."
        ),
        "next_data_request": {
            "priority_source": "10.21203/rs.3.rs-8129088/v1",
            "requested_assets": [
                "trial-level three-channel EEG for baseline, sham, LCN and AUD sessions",
                "animal and session pairing table",
                "stimulation trigger timestamps",
                "hydrophone calibration traces and uncertainty",
                "analysis scripts used for ERP, power and ITPC",
            ],
            "expected_value": "Can test convergent network trends, but still cannot establish direct DN cellular mechanisms without DN recordings.",
            "request_package": [
                "research/open_data_v6_lcn_convergent/data_request/README.md",
                "research/open_data_v6_lcn_convergent/data_request/requested_data_manifest.template.json",
                "research/open_data_v6_lcn_convergent/data_request/author_request_draft.md",
            ],
            "manifest_validator": "scripts/research/validate_lcn_auditory_requested_manifest.py",
        },
        "source_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in paths.values()},
    }


def main() -> int:
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    payload = build_gate()
    output = OUTPUT_ROOT / "dn_tus_data_availability_gate.json"
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "status": payload["status"], "source_count": payload["source_count"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
