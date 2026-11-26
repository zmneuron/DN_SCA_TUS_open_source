#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "research/open_data_v10_sca_state_hypotheses/derived/sca_state_hypothesis_contract.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_contract() -> dict[str, Any]:
    constraints_path = ROOT / "research/open_data_v9_ataxia_cn_signatures/derived/ataxia_cn_state_constraints.json"
    historical_audit_path = ROOT / "results/sca_state_audit_v1/sca_state_open_data_audit.json"
    frozen_parameters_path = ROOT / "models/mainline/frozen_parameters.json"
    for path in (constraints_path, historical_audit_path, frozen_parameters_path):
        if not path.is_file():
            raise FileNotFoundError(path)
    constraints = json.loads(constraints_path.read_text(encoding="utf-8"))
    historical = json.loads(historical_audit_path.read_text(encoding="utf-8"))
    parameters = json.loads(frozen_parameters_path.read_text(encoding="utf-8"))["params"]
    historical_pc_dn_weight = -1.2
    return {
        "schema_version": 1,
        "generated_date": "2026-07-30",
        "status": "preregistered_hypothesis_only_no_tus_efficacy",
        "selection_policy": {
            "adaptive_parameter_search_allowed": False,
            "outcome_guided_retuning_allowed": False,
            "single_tested_pause_prone_perturbation": True,
            "decision_rule": "Evaluate once with paired seeds; retain only as a trend hypothesis if the preregistered direction checks pass.",
        },
        "states": {
            "regularized_rhythmic_ataxia": {
                "model_id": "research.sca_state_regularized_ataxia_v1",
                "configuration": "models/mainline/sca.yaml",
                "scaffold": "assets/scaffolds/dentate_nucleus_20260108SCA.hdf5",
                "sim_param_overrides": {
                    "w__purkinje_to_dn_excitatory_glutamatergic": historical_pc_dn_weight,
                },
                "provenance": "Frozen historical SCA state; re-labelled hypothesis-only because open data support only a nondegenerative regularized/rhythmic ataxia resemblance.",
                "required_directions_vs_normal": {
                    "cv2": "decrease",
                    "skewness": "decrease",
                    "isi_25_percent": "decrease_or_no_increase",
                },
                "rate_gate": "descriptive_only_not_required",
            },
            "pause_prone_sca1": {
                "model_id": "research.sca_state_pause_prone_sca1_v1",
                "configuration": "models/mainline/normal.yaml",
                "scaffold": "assets/scaffolds/dentate_nucleus_20260107.hdf5",
                "sim_param_overrides": {
                    "w__purkinje_to_dn_excitatory_glutamatergic": historical_pc_dn_weight,
                },
                "provenance": (
                    "Single non-adaptive competitor using the normal scaffold and the already frozen historical PC-to-DN_E pathology strength; "
                    "the open SCA1 table is used only for direction, never for amplitude fitting."
                ),
                "required_directions_vs_normal": {
                    "isi_25_percent": "increase",
                    "cv2": "increase_or_no_decrease",
                },
                "rate_gate": "descriptive_only_not_required",
            },
        },
        "open_data_targets": {
            "nondegenerative_ataxia": constraints["figure1"]["ataxia_signature"],
            "sca1": {
                "direction": constraints["figure2_sca1"]["direction"],
                "animal_level_inference_allowed": constraints["figure2_sca1"]["animal_level_inference_allowed"],
            },
            "historical_sca_classification": historical["classification"],
        },
        "baseline_parameters": {
            "normal_pc_to_dn_e_weight": parameters["w__purkinje_to_dn_excitatory_glutamatergic"],
            "tested_pathology_weight": historical_pc_dn_weight,
        },
        "formal_permissions": {
            "formal_sca_model_use_allowed": False,
            "sca_tus_efficacy_testing_allowed": False,
            "dn_tus_parameter_optimization_allowed": False,
            "candidate_promotion_allowed": False,
        },
        "failure_policy": (
            "A failed direction check rejects the tested state mapping. It must not trigger automated weight search, threshold lowering, "
            "or post hoc relabelling."
        ),
        "source_hashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in (constraints_path, historical_audit_path, frozen_parameters_path)
        },
    }


def main() -> int:
    payload = build_contract()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(OUTPUT), "status": payload["status"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
