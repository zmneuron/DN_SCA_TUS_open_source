#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OPEN_ROOT = ROOT / "research/open_data_v3"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    audit_path = OPEN_ROOT / "audits/dn_tus_open_data_audit.json"
    surface_path = OPEN_ROOT / "derived/open_tfus_parameter_response_surface.json"
    psth_path = OPEN_ROOT / "derived/open_tfus_psth_and_bootstrap.csv"
    artifact_path = OPEN_ROOT / "audits/open_tfus_artifact_audit.md"
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    surface = json.loads(surface_path.read_text(encoding="utf-8"))
    geo = audit["datasets"]["geo-gse184385-counts"]["selected_gene_expression"]

    prior_registry = {
        "schema_version": 1,
        "generated_date": "2026-07-28",
        "registry_id": "dn_nontus_prior_registry_v1",
        "statistical_unit_policy": "animal; cells and spikes are nested observations",
        "priors": [
            {
                "prior_id": "dn_e_channel_expression",
                "target": "DN_E",
                "source": "GEO:GSE184385",
                "evidence_tier": "Tier-B-prior",
                "supported": {
                    gene: values for gene, values in geo.items() if values is not None
                },
                "allowed_use": "candidate mechanism ranking only",
                "formal_parameter_transfer": False,
            },
            {
                "prior_id": "dn_three_subtype_baseline_and_circuit",
                "target": ["DN_E", "DN_I_local", "DN_I_NO"],
                "source": "research/dn_tus_real_evidence_20260717",
                "evidence_tier": "Tier-B-circuit-no-ultrasound",
                "allowed_use": "baseline firing and circuit topology constraints",
                "formal_parameter_transfer": False,
            },
            {
                "prior_id": "cross_region_tfus_timecourse",
                "target": "response shape only",
                "source": [
                    "DANDI:000955",
                    "DANDI:001200",
                    "DANDI:000945",
                    "DANDI:001199",
                ],
                "evidence_tier": "Tier-C-cross-region",
                "allowed_use": "direction, time-window, PRF and pulse-duration sensitivity analysis",
                "forbidden_use": "absolute current, DN subtype gain or formal response-surface calibration",
                "formal_parameter_transfer": False,
            },
        ],
        "formal_dn_subtype_ultrasound_counts": {
            "DN_E": 0,
            "DN_I_local": 0,
            "DN_I_NO": 0,
        },
    }
    prior_path = OPEN_ROOT / "derived/dn_nontus_prior_registry.json"
    prior_path.write_text(
        json.dumps(prior_registry, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    supported_classes = {}
    for row in surface["groups"]:
        if row["pooling_level"] != "cross_viral_context_sensitivity":
            continue
        supported_classes[row["response_class"]] = (
            supported_classes.get(row["response_class"], 0) + 1
        )
    mechanisms = [
        {
            "mechanism_id": "direct_fast_excitation",
            "open_data_support": "weak_cross_region_only",
            "supporting_observation": "Cortical/thalamic datasets contain descriptive enhancement windows, but DN expression prior is sparse for Piezo1/Piezo2/TRPC6.",
            "required_ablation": "fast_mechano_excitation_off",
            "decision": "retain_for_sensitivity_only",
        },
        {
            "mechanism_id": "potassium_ahp_adaptation",
            "open_data_support": "moderate_prior_only",
            "supporting_observation": f"Kcnn2 nonzero fraction={geo['Kcnn2']['nonzero_fraction']:.6f}; Kcnk10={geo['Kcnk10']['nonzero_fraction']:.6f}; biphasic groups remain descriptive.",
            "required_ablation": "potassium_us_off",
            "decision": "retain_as_leading_biphasic_hypothesis",
        },
        {
            "mechanism_id": "slow_tonic_gaba",
            "open_data_support": "moderate_expression_prior_only",
            "supporting_observation": f"Gabra1 nonzero fraction={geo['Gabra1']['nonzero_fraction']:.6f}; Gabra2={geo['Gabra2']['nonzero_fraction']:.6f}; no DN ultrasound blockade data.",
            "required_ablation": "tonic_gaba_off",
            "decision": "retain_as_suppression_competitor",
        },
        {
            "mechanism_id": "sensory_mediated_modulation",
            "open_data_support": "required_confound_branch",
            "supporting_observation": "Auditory-confound literature and low-PRF sensitivity require an explicit parallel route; linked OSF raw data remains inaccessible to automated retrieval.",
            "required_ablation": "sensory_all_off",
            "decision": "retain_as_mandatory_competing_explanation",
        },
    ]
    preflight_paths = sorted(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/preflight").glob(
            "*/dn_tus_benchmark_preflight.json"
        )
    )
    preflights = [
        json.loads(path.read_text(encoding="utf-8")) | {"path": str(path.relative_to(ROOT))}
        for path in preflight_paths
    ]
    selection = {
        "schema_version": 1,
        "generated_date": "2026-07-28",
        "model_id": "research.open_data_dn_tus_hypothesis_v1",
        "status": "hypothesis_only",
        "supported_response_class_counts": supported_classes,
        "mechanisms": mechanisms,
        "preflight_contracts": preflights,
        "all_preflight_contracts_passed": bool(preflights)
        and all(row.get("passed") is True for row in preflights),
        "selection_rule": "Retain only mechanisms with a traceable open-data prior and an executable ablation; no mechanism is accepted as identified.",
        "formal_candidate_ready": False,
        "blockers": [
            "zero direct DN_E ultrasound observations",
            "zero direct DN_I_local ultrasound observations",
            "zero direct DN_I_NO ultrasound observations",
            "no matched DN direct/sensory/off-focus experiment",
            "no DN mechanism-specific blockade",
        ],
    }
    selection_path = OPEN_ROOT / "audits/open_data_mechanism_selection.json"
    selection_path.write_text(
        json.dumps(selection, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    asset_dir = ROOT / "assets/calibration/dn_tus/open_data_hypothesis_v1"
    asset_dir.mkdir(parents=True, exist_ok=True)
    constraint = {
        "schema_version": 1,
        "asset_type": "dn_tus_open_data_constraint_profile",
        "model_id": "research.open_data_dn_tus_hypothesis_v1",
        "status": "blocked_hypothesis_only",
        "evidence_level": "hypothesis_only",
        "source_assets": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in (audit_path, surface_path, psth_path, artifact_path, prior_path, selection_path)
        },
        "permitted_transfers": [
            "dimensionless response direction",
            "relative parameter sensitivity",
            "time-window ordering",
            "candidate-mechanism ranking",
        ],
        "forbidden_transfers": [
            "cortical or thalamic current amplitude into DN",
            "RSU/FSU label into DN_E/DN_I_local/DN_I_NO",
            "formal response-surface calibration",
            "candidate promotion",
        ],
        "mechanism_assets": mechanisms,
        "formal_parameter_transfer": False,
        "candidate_registry_use_allowed": False,
    }
    constraint_path = asset_dir / "constraint_profile.json"
    constraint_path.write_text(
        json.dumps(constraint, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    report_lines = [
        "# Open-data DN-TUS mechanism selection",
        "",
        "Date: 2026-07-28",
        "",
        "| Mechanism | Open-data support | Decision | Required ablation |",
        "|---|---|---|---|",
    ]
    for row in mechanisms:
        report_lines.append(
            f"| `{row['mechanism_id']}` | {row['open_data_support']} | "
            f"{row['decision']} | `{row['required_ablation']}` |"
        )
    report_lines.extend(
        [
            "",
        "No retained mechanism is considered identified. All four remain competing, hypothesis-only explanations.",
            f"Executable mechanism/sensory preflight contracts passed: {sum(row.get('passed') is True for row in preflights)}/{len(preflights)}.",
            "",
            "Formal DN subtype ultrasound counts remain zero and candidate promotion remains blocked.",
            "",
        ]
    )
    (OPEN_ROOT / "audits/open_data_mechanism_selection.md").write_text(
        "\n".join(report_lines), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": "completed",
                "prior_registry": str(prior_path),
                "constraint_profile": str(constraint_path),
                "mechanisms": [row["mechanism_id"] for row in mechanisms],
                "formal_candidate_ready": False,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
