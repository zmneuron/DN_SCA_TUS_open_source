#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = ROOT / "research/open_data_v44_cerebellar_figure_trends"
RAW_ROOT = PACK_ROOT / "raw"
DERIVED_ROOT = PACK_ROOT / "derived"
CONTRACT_PATH = DERIVED_ROOT / "cerebellar_figure_trend_contract.json"
DEFAULT_OUTPUT = DERIVED_ROOT / "cerebellar_figure_trend_evidence.json"

EXPECTED_HASHES = {
    "gr3_lrg.jpg": "8bcb738c7aedfa0db94e731cdf6d09ba533e20019ca3b5a10927614fd4aa5d36",
    "gr4_lrg.jpg": "4584e092432375c66e939bf6d6b49e9a7ea1a072011c86f535647b5ff0045e21",
    "gr5_lrg.jpg": "f3c49b9cb864634dff6c1c268c9f3ade7cb6b8cb4cc9635c2321eef9085b7a7b",
    "gr6_lrg.jpg": "0c3c483414dc029f0911146f2657bce760d95530f6cd156389cf4edb48d58dda",
    "gr7_lrg.jpg": "8cd725de9c5b1a2364e3d7fdd179837c607ca721beb03bad2d8136ea8f6c948a",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def build_evidence() -> dict[str, Any]:
    if not CONTRACT_PATH.is_file():
        raise FileNotFoundError(CONTRACT_PATH)
    contract = load_json(CONTRACT_PATH)
    verified_assets: dict[str, Any] = {}
    for filename, expected_hash in EXPECTED_HASHES.items():
        path = RAW_ROOT / filename
        if not path.is_file():
            raise FileNotFoundError(path)
        observed_hash = sha256(path)
        if observed_hash != expected_hash:
            raise ValueError(
                f"Official figure hash mismatch for {filename}: "
                f"expected {expected_hash}, observed {observed_hash}"
            )
        verified_assets[filename] = {
            "path": str(path.relative_to(ROOT)),
            "sha256": observed_hash,
            "official_url": (
                "https://ars.els-cdn.com/content/image/"
                f"1-s2.0-S1935861X26000744-{filename}"
            ),
        }

    figures = contract["figure_observations"]
    response_counts = figures[0]["observations"]["response_type_counts"]
    gates = {
        "official_main_figures_downloaded_and_hashed": True,
        "figure_derived_aggregate_trends_available": True,
        "remote_response_type_counts_available": response_counts
        == {"EXC": 47, "INH": 5, "PIR": 10},
        "mechanosensitive_target_competition_direction_available": True,
        "remote_cFos_network_trends_available": True,
        "remote_LFP_and_PAC_trends_available": True,
        "acute_4_AP_seizure_suppression_trend_available": True,
        "open_trial_or_animal_level_raw_data_available": False,
        "direct_DN_subtype_response_available": False,
        "auditory_somatosensory_confound_excluded": False,
        "normal_health_cost_gate_available": False,
        "SCA_efficacy_evidence_available": False,
        "parameter_transfer_to_DN_protocol_allowed": False,
        "direct_DN_optimization_allowed": False,
        "formal_candidate_promotion_allowed": False,
    }
    return {
        "schema_version": 1,
        "evidence_id": "cerebellar_figure_trends_v44",
        "status": "official_figure_level_remote_network_and_seizure_trends_only",
        "source": contract["source"],
        "evidence_class": contract["evidence_class"],
        "extraction_policy": contract["extraction_policy"],
        "verified_assets": verified_assets,
        "figure_observations": figures,
        "gates": gates,
        "mechanism_decision": {
            "supported_competitors": [
                "cerebellar_cortex_mechanosensitive_route",
                "DCN_mechanosensitive_route_for_LFUS_remote_effect",
                "distributed_cerebello_hippocampal_network_response",
                "acute_state_dependent_epileptiform_suppression",
            ],
            "not_identified": [
                "direct_DN_E_enhancement_or_suppression",
                "DN_I_local_response",
                "DN_I_NO_response",
                "auditory_route_contribution",
                "somatosensory_route_contribution",
                "normal_animal_health_cost",
                "SCA_state_dependent_efficacy",
            ],
            "interpretation": (
                "The official main figures support aggregate remote-network, target-competition, "
                "mechanosensitive-blockade and acute 4-AP seizure trends. They do not provide "
                "DN-subtype recordings, sensory-isolation controls, trial-level raw data or a "
                "normal-health-cost arm, so no DN response-surface fitting or protocol transfer is allowed."
            ),
        },
        "prohibited_inferences": contract["prohibited_inferences"],
        "required_next_actions": [
            "Obtain trial-level animal-linked hippocampal, cerebellar and ECoG data with condition labels.",
            "Record DN_E, DN_I_local and DN_I_NO directly under protocol-matched local dose.",
            "Add auditory-matched, somatosensory-matched, deafened or cochlear and off-focus controls.",
            "Measure normal-animal burst, rebound, EMG and behavior costs under the same protocol.",
            "Do not tune the DN enhancement or suppression window from these aggregate figures.",
        ],
        "source_hashes": {
            str(CONTRACT_PATH.relative_to(ROOT)): sha256(CONTRACT_PATH),
            **{item["path"]: item["sha256"] for item in verified_assets.values()},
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
