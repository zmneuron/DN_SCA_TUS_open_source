#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
OUTPUT_ROOT = ROOT / "research/open_data_v5_goal/derived"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def trend_map(constraint: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["metric"]: row for row in constraint["trend_summary"]}


def build_rows(
    dcn: dict[str, Any],
    routes: dict[str, Any],
    prior_registry: dict[str, Any],
    simulation_checks: dict[str, Any],
    lcn_auditory: dict[str, Any] | None = None,
    cerebellar_cortex: dict[str, Any] | None = None,
    rat_skull_acoustics: dict[str, Any] | None = None,
    ataxia_cn: dict[str, Any] | None = None,
    dn_intrinsic_mechanism: dict[str, Any] | None = None,
    dn_ahp_gaba_mechanism: dict[str, Any] | None = None,
    sca1_disease_state: dict[str, Any] | None = None,
    sca1_dcn_cell_resolved_access: dict[str, Any] | None = None,
    sca1_dcn_celltype_trends: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    trends = trend_map(dcn)
    expression = prior_registry["priors"][0]["supported"]
    direct_cellular = routes["direct_cellular"]
    sensory_failed = not all(
        simulation_checks[key]
        for key in (
            "sensory_less_than_direct_enhancement",
            "sensory_less_than_direct_suppression",
            "sensory_less_than_direct_biphasic",
        )
    )
    rows = [
        {
            "mechanism_id": "direct_fast_excitation",
            "real_data_direction_support": "cross_region_only",
            "supporting_real_observations": (
                f"Non-DN TRPC6 knockout attenuation={direct_cellular['ko_attenuation_fraction']:.3f}; "
                f"DN Trpc6 nonzero fraction={expression['Trpc6']['nonzero_fraction']:.3f}."
            ),
            "simulation_ablation_consistent": bool(
                simulation_checks["ablation_enhancement_fast_at_least_50_percent"]
                and simulation_checks["ablation_biphasic_fast_at_least_50_percent"]
            ),
            "identified_from_current_data": False,
            "absolute_dn_parameter_fit_allowed": False,
            "decision": "retain_for_sensitivity_only",
            "blocking_alternative": "sensory pathway and unidentified DN membrane transducers",
        },
        {
            "mechanism_id": "potassium_ahp_adaptation",
            "real_data_direction_support": "dn_prior_plus_non_ultrasound_trend",
            "supporting_real_observations": (
                f"Kcnn2 fraction={expression['Kcnn2']['nonzero_fraction']:.3f}; "
                f"Kcnk10 fraction={expression['Kcnk10']['nonzero_fraction']:.3f}; "
                f"late DN trend rho={trends['late_delta_hz']['median_spearman_rho']:.3f}; "
                f"next-spike latency rho={trends['median_next_spike_latency_ms']['median_spearman_rho']:.3f}."
            ),
            "simulation_ablation_consistent": bool(
                simulation_checks["ablation_biphasic_potassium_ahp_at_least_50_percent"]
            ),
            "identified_from_current_data": False,
            "absolute_dn_parameter_fit_allowed": False,
            "decision": "retain_as_biphasic_competitor",
            "blocking_alternative": "Purkinje synchrony-mediated pause and other adaptation currents",
        },
        {
            "mechanism_id": "slow_tonic_gaba",
            "real_data_direction_support": "dn_expression_plus_inhibitory_trend",
            "supporting_real_observations": (
                f"Gabra1 fraction={expression['Gabra1']['nonzero_fraction']:.3f}; "
                f"Gabra2 fraction={expression['Gabra2']['nonzero_fraction']:.3f}; "
                f"early DN trend rho={trends['early_delta_hz']['median_spearman_rho']:.3f}."
            ),
            "simulation_ablation_consistent": bool(
                simulation_checks["ablation_suppression_tonic_gaba_at_least_50_percent"]
            ),
            "identified_from_current_data": False,
            "absolute_dn_parameter_fit_allowed": False,
            "decision": "retain_as_suppression_competitor",
            "blocking_alternative": "Purkinje synchrony-mediated inhibition and sensory-network inhibition",
        },
        {
            "mechanism_id": "purkinje_synchrony_mediated_dn_inhibition",
            "real_data_direction_support": "direct_dn_non_ultrasound_trend",
            "supporting_real_observations": (
                f"early rho={trends['early_delta_hz']['median_spearman_rho']:.3f}; "
                f"late rho={trends['late_delta_hz']['median_spearman_rho']:.3f}; "
                f"latency rho={trends['median_next_spike_latency_ms']['median_spearman_rho']:.3f}; "
                f"v22 session trend={dn_intrinsic_mechanism['aggregate_summary']['session_deltas_median_percent']:.3f}%; "
                f"v23 rebound threshold={dn_ahp_gaba_mechanism['mechanism_decision']['state_dependent_rebound_threshold_supported']}"
                if dn_intrinsic_mechanism
                else ""
            ),
            "simulation_ablation_consistent": False,
            "identified_from_current_data": False,
            "absolute_dn_parameter_fit_allowed": False,
            "decision": "add_as_required_competing_network_route",
            "blocking_alternative": "ultrasound was absent from the DCN synchrony dataset",
        },
        {
            "mechanism_id": "sensory_mediated_modulation",
            "real_data_direction_support": "required_cross_region_confound",
            "supporting_real_observations": (
                "Auditory masking and somatosensory/AEP decomposition datasets require an explicit sensory route; "
                f"paired simulation sensory dominance observed={sensory_failed}."
            ),
            "simulation_ablation_consistent": sensory_failed,
            "identified_from_current_data": False,
            "absolute_dn_parameter_fit_allowed": False,
            "decision": "retain_as_mandatory_competitor",
            "blocking_alternative": "auditory, somatosensory, vestibular, bone-conduction and distributed network routes are not jointly separated",
        },
    ]
    if cerebellar_cortex is not None:
        for row in rows:
            if row["mechanism_id"] == "purkinje_synchrony_mediated_dn_inhibition":
                row["real_data_direction_support"] = "direct_pc_response_plus_direct_dn_non_ultrasound_trend"
                row["supporting_real_observations"] += (
                    " Awake two-photon evidence reports target-specific, dose-dependent Purkinje-cell activation by ultrasound."
                )
                row["decision"] = "retain_as_strong_required_upstream_competitor"
                row["blocking_alternative"] = (
                    "No simultaneous PC and DN ultrasound recording, no PC-selective blockade and no public cell-level calcium table"
                )
    if lcn_auditory is not None:
        observations = lcn_auditory["aggregate_observations"]
        rows.append(
            {
                "mechanism_id": "convergent_target_bias_plus_sensory_drive",
                "real_data_direction_support": "lcn_targeted_aggregate_network_evidence",
                "supporting_real_observations": (
                    "LCN tFUS produced contralateral M1 lateralization and early gamma while AUD tFUS did not; "
                    f"auditory cortex activation occurred during both targets; raw EEG public={lcn_auditory['data_availability']['public_raw_eeg']}."
                ),
                "simulation_ablation_consistent": sensory_failed,
                "identified_from_current_data": False,
                "absolute_dn_parameter_fit_allowed": False,
                "decision": "retain_as_leading_network_level_competitor",
                "blocking_alternative": (
                    "No DN recording, no cochlear blockade, no public trial-level EEG and no dose-matched somatosensory/off-focus control"
                ),
                "aggregate_direction_checks": {
                    "LCN_early_gamma_lateralization": observations["LCN_early_gamma_lateralization"],
                    "AUD_motor_lateralization_detected": observations["AUD_motor_lateralization_detected"],
                    "auditory_activation_both_targets": bool(
                        observations["auditory_cortex_activation_during_LCN"]
                        and observations["auditory_cortex_activation_during_AUD"]
                    ),
                },
            }
        )
    if rat_skull_acoustics is not None:
        for row in rows:
            row["acoustic_dose_identified"] = False
            row["acoustic_uncertainty_constraint"] = (
                "Real ex vivo rat-skull hydrophone aggregates require skull-dependent attenuation, beam broadening "
                "and millimeter-scale focal-shift uncertainty; raw pressure scans are not public and no registered "
                "DN field is available."
            )
    if ataxia_cn is not None:
        for row in rows:
            row["disease_state_generalization_allowed"] = False
            row["disease_state_constraint"] = (
                "Open awake cerebellar-nuclei data separate a regularized/rhythmic nondegenerative ataxia signature "
                "from a pause-prone SCA1 descriptive signature; one enhancement or suppression window cannot be "
                "assumed to cover both states."
            )
    if sca1_dcn_celltype_trends is not None:
        trend_decision = sca1_dcn_celltype_trends.get("mechanism_decision", {})
        for row in rows:
            row["sca1_age_dependent_direction_reversal_supported"] = bool(
                trend_decision.get("age_dependent_direction_reversal_supported")
            )
            row["single_shared_sca_parameter_direction_supported"] = bool(
                trend_decision.get("single_shared_sca_parameter_direction_supported")
            )
            row["disease_state_generalization_allowed"] = False
    return rows


def main() -> int:
    dcn_path = OUTPUT_ROOT / "dcn_synchrony_trend_constraint.json"
    routes_path = ROOT / "research/open_data_v4_disambiguation/derived/direct_sensory_disambiguation_gate.json"
    prior_path = ROOT / "research/open_data_v3/derived/dn_nontus_prior_registry.json"
    readiness_path = ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
    inventory_path = OUTPUT_ROOT / "web_evidence_inventory.json"
    lcn_auditory_path = ROOT / "research/open_data_v6_lcn_convergent/derived/lcn_auditory_convergent_evidence.json"
    cerebellar_cortex_path = ROOT / "research/open_data_v7_cerebellar_cortex_direct/derived/cerebellar_cortex_direct_evidence.json"
    rat_skull_acoustics_path = ROOT / "research/open_data_v8_rat_skull_acoustics/derived/rat_skull_acoustic_prior.json"
    rat_skull_sonogenetic_path = ROOT / "research/open_data_v35_rat_skull_sonogenetic_acoustics/derived/rat_skull_sonogenetic_acoustic_evidence.json"
    safety_reproduction_path = ROOT / "research/open_data_v36_safety_reproduction/derived/safety_reproduction_audit.json"
    formal_temperature_provenance_path = ROOT / "research/open_data_v37_formal_temperature_provenance/derived/formal_temperature_provenance_audit.json"
    formal_acoustic_provenance_path = ROOT / "research/open_data_v38_formal_acoustic_provenance/derived/formal_acoustic_provenance_audit.json"
    formal_local_dose_provenance_path = ROOT / "research/open_data_v39_evidence_pack_local_dose_provenance/derived/formal_local_dose_provenance_audit.json"
    cerebellar_thermal_behavior_path = ROOT / "research/open_data_v40_cerebellar_thermal_behavior/derived/cerebellar_thermal_behavior_evidence.json"
    local_dose_asset_registry_path = ROOT / "research/open_data_v41_local_dose_asset_registry/derived/local_dose_asset_registry_audit.json"
    cerebellar_protocol_resolution_path = ROOT / "research/open_data_v42_cerebellar_protocol_resolution/derived/cerebellar_protocol_resolution_audit.json"
    cerebellar_cortex_dcn_2026_path = ROOT / "research/open_data_v43_cerebellar_cortex_dcn_2026/derived/cerebellar_cortex_dcn_2026_evidence.json"
    cerebellar_figure_trends_path = ROOT / "research/open_data_v44_cerebellar_figure_trends/derived/cerebellar_figure_trend_evidence.json"
    cerebellar_author_request_path = ROOT / "research/open_data_v45_cerebellar_author_data_request/derived/cerebellar_author_data_request_evidence.json"
    v1_deaf_direct_response_path = ROOT / "research/open_data_v46_v1_deaf_direct_response/derived/v1_deaf_direct_response_evidence.json"
    s1_pom_final_access_path = ROOT / "research/open_data_v47_s1_pom_final_access/derived/s1_pom_final_access_evidence.json"
    lcn_version_repository_refresh_path = ROOT / "research/open_data_v48_lcn_version_repository_refresh/derived/lcn_version_repository_refresh_evidence.json"
    drg_somatosensory_mechanism_path = ROOT / "research/open_data_v49_drg_somatosensory_mechanism/derived/drg_somatosensory_mechanism_evidence.json"
    human_dcn_targeting_design_path = ROOT / "research/open_data_v50_human_dcn_targeting_design/derived/human_dcn_targeting_design_evidence.json"
    formal_navigation_provenance_path = ROOT / "research/open_data_v51_formal_navigation_provenance/derived/formal_navigation_provenance_audit.json"
    navigation_shifted_field_gate_path = ROOT / "research/open_data_v52_navigation_shifted_field_gate/derived/navigation_shifted_field_gate_audit.json"
    rat_dn_anatomy_asset_path = ROOT / "research/open_data_v53_rat_dn_anatomy_assets/derived/rat_dn_anatomy_asset_audit.json"
    ratlas_crossmodal_pc_proxy_path = ROOT / "research/open_data_v54_ratlas_crossmodal_pc_proxy/derived/ratlas_crossmodal_pc_proxy_audit.json"
    fischer_ratlas_registration_path = ROOT / "research/open_data_v55_fischer_ratlas_registration/derived/fischer_ratlas_registration_feasibility_audit.json"
    whs_purkinje_spatial_proxy_path = ROOT / "research/open_data_v56_purkinje_spatial_assets/derived/whs_purkinje_spatial_proxy_audit.json"
    whs_rat_pv_histology_path = ROOT / "research/open_data_v57_whs_purkinje_histology/derived/whs_rat_pv_histology_audit.json"
    whs_v4_coordinate_pilot_path = ROOT / "research/open_data_v58_whs_v4_coordinate_pilot/derived/whs_v4_coordinate_reprocessing_pilot.json"
    whs_v4_section_mapping_path = ROOT / "research/open_data_v59_whs_v4_section_mapping/derived/whs_v4_section_mapping_audit.json"
    whs_v4_multi_animal_pv_path = ROOT / "research/open_data_v60_whs_v4_multi_animal_pv/derived/whs_v4_multi_animal_pv_audit.json"
    purkinje_identity_open_data_path = ROOT / "research/open_data_v61_purkinje_identity_search/derived/purkinje_identity_open_data_audit.json"
    skull_vibration_control_path = ROOT / "research/open_data_v63_skull_vibration_control/derived/skull_vibration_control_evidence.json"
    clean_mouse_access_recovery_path = ROOT / "research/open_data_v64_clean_mouse_access_recovery/derived/clean_mouse_access_recovery_evidence.json"
    deaf_motor_control_path = ROOT / "research/open_data_v65_deaf_motor_control/derived/deaf_motor_control_evidence.json"
    vestibular_coablation_path = ROOT / "research/open_data_v66_vestibular_coablation/derived/vestibular_coablation_evidence.json"
    vestibular_specific_control_design_path = ROOT / "research/open_data_v67_vestibular_specific_control_design/derived/vestibular_specific_control_design_evidence.json"
    nociceptive_fiber_control_path = ROOT / "research/open_data_v68_nociceptive_fiber_control/derived/nociceptive_fiber_control_evidence.json"
    direct_dn_repository_audit_path = ROOT / "research/open_data_v69_direct_dn_repository_audit/derived/direct_dn_repository_audit.json"
    lcn_author_data_request_path = ROOT / "research/open_data_v70_lcn_author_data_request/derived/lcn_author_data_request_evidence.json"
    dcn_modeling_code_path = ROOT / "research/open_data_v71_dcn_modeling_code_audit/derived/dcn_modeling_code_evidence.json"
    ataxia_cn_path = ROOT / "research/open_data_v9_ataxia_cn_signatures/derived/ataxia_cn_state_constraints.json"
    sca_audit_path = ROOT / "results/sca_state_audit_v1/sca_state_open_data_audit.json"
    sca_state_contract_path = ROOT / "research/open_data_v10_sca_state_hypotheses/derived/sca_state_hypothesis_contract.json"
    sca_state_hypothesis_path = ROOT / "results/sca_state_hypothesis_v1/state_hypothesis_audit.json"
    sca_tus_bridge_path = ROOT / "research/open_data_v10_sca_state_hypotheses/derived/sca_dn_tus_state_bridge_gate.json"
    inhibitory_subtype_path = ROOT / "research/open_data_v11_dn_inhibitory_subtypes/derived/dn_inhibitory_subtype_evidence.json"
    sca_dn_subtype_gap_path = ROOT / "research/open_data_v12_sca_dn_subtypes/derived/sca_dn_subtype_gap_evidence.json"
    pc_dcn_timing_audit_path = ROOT / "research/open_data_v13_pc_dcn_timing/derived/pc_dcn_timing_probe_audit.json"
    full_network_timing_audit_path = ROOT / "research/open_data_v14_full_network_timing/derived/full_network_timing_audit.json"
    common_input_control_audit_path = ROOT / "research/open_data_v15_pc_dn_common_input_controls/derived/common_input_control_audit.json"
    corrected_common_input_control_audit_path = ROOT / "research/open_data_v16_pc_dn_common_input_controls_corrected/derived/common_input_control_audit.json"
    pc_dn_source_silencing_audit_path = ROOT / "research/open_data_v17_pc_dn_source_silencing/derived/source_silencing_audit.json"
    experimental_pc_dn_intervention_path = ROOT / "research/open_data_v18_experimental_pc_dn_intervention/derived/experimental_pc_dn_intervention_evidence.json"
    direct_vs_sensory_control_path = ROOT / "research/open_data_v19_direct_vs_sensory_controls/derived/direct_vs_sensory_control_evidence.json"
    animal_obus_psd_path = ROOT / "research/open_data_v20_animal_ultrasound_electrophysiology/derived/animal_obus_psd_evidence.json"
    direct_cellular_mechanism_path = ROOT / "research/open_data_v21_direct_cellular_mechanisms/derived/direct_cellular_mechanism_evidence.json"
    dn_intrinsic_mechanism_path = ROOT / "research/open_data_v22_dn_intrinsic_inhibitory_mechanisms/derived/dn_intrinsic_mechanism_evidence.json"
    dn_ahp_gaba_mechanism_path = ROOT / "research/open_data_v23_dn_ahp_gaba_mechanisms/derived/dn_ahp_gaba_mechanism_evidence.json"
    sca1_disease_state_path = ROOT / "research/open_data_v24_sca1_disease_state/derived/sca1_disease_state_evidence.json"
    sca1_dcn_cell_resolved_access_path = ROOT / "research/open_data_v25_sca1_cell_resolved/derived/sca1_dcn_cell_resolved_access_evidence.json"
    sca1_dcn_celltype_trends_path = ROOT / "research/open_data_v26_sca1_dcn_celltype_trends/derived/sca1_dcn_celltype_trend_evidence.json"
    sca1_dcn_h5ad_mirror_search_path = ROOT / "research/open_data_v27_sca1_dcn_h5ad_mirror_search/derived/sca1_dcn_h5ad_mirror_search_evidence.json"
    sca1_dcn_animal_pseudobulk_path = ROOT / "research/open_data_v28_sca1_dcn_animal_pseudobulk/derived/sca1_dcn_animal_pseudobulk_evidence.json"
    cerebellar_tus_2026_update_path = ROOT / "research/open_data_v29_2026_cerebellar_tus_update/derived/cerebellar_tus_2026_update_evidence.json"
    sca1_metadata_correction_path = ROOT / "research/open_data_v30_sca1_metadata_correction/derived/sca1_metadata_correction_evidence.json"
    sca1_dcn_coarse_identity_path = ROOT / "research/open_data_v31_sca1_dcn_coarse_identity/derived/sca1_dcn_coarse_identity_evidence.json"
    mouse_biphasic_deaf_path = ROOT / "research/open_data_v32_mouse_biphasic_eeg/derived/mouse_biphasic_and_deaf_control_evidence.json"
    s1_pom_bidirectional_path = ROOT / "research/open_data_v33_s1_pom_bidirectional/derived/s1_pom_bidirectional_access_evidence.json"
    s1_pom_live_repository_path = ROOT / "research/open_data_v33_s1_pom_bidirectional/derived/s1_pom_live_repository_audit.json"
    s1_artifact_control_path = ROOT / "research/open_data_v34_s1_artifact_controls/derived/s1_artifact_control_evidence.json"

    dcn = load_json(dcn_path)
    routes = load_json(routes_path)
    priors = load_json(prior_path)
    readiness = load_json(readiness_path)
    inventory = load_json(inventory_path)
    lcn_auditory = load_json(lcn_auditory_path) if lcn_auditory_path.is_file() else None
    cerebellar_cortex = load_json(cerebellar_cortex_path) if cerebellar_cortex_path.is_file() else None
    rat_skull_acoustics = load_json(rat_skull_acoustics_path) if rat_skull_acoustics_path.is_file() else None
    rat_skull_sonogenetic = load_json(rat_skull_sonogenetic_path) if rat_skull_sonogenetic_path.is_file() else None
    safety_reproduction = load_json(safety_reproduction_path) if safety_reproduction_path.is_file() else None
    formal_temperature_provenance = load_json(formal_temperature_provenance_path) if formal_temperature_provenance_path.is_file() else None
    formal_acoustic_provenance = load_json(formal_acoustic_provenance_path) if formal_acoustic_provenance_path.is_file() else None
    formal_local_dose_provenance = load_json(formal_local_dose_provenance_path) if formal_local_dose_provenance_path.is_file() else None
    cerebellar_thermal_behavior = load_json(cerebellar_thermal_behavior_path) if cerebellar_thermal_behavior_path.is_file() else None
    local_dose_asset_registry = load_json(local_dose_asset_registry_path) if local_dose_asset_registry_path.is_file() else None
    cerebellar_protocol_resolution = load_json(cerebellar_protocol_resolution_path) if cerebellar_protocol_resolution_path.is_file() else None
    cerebellar_cortex_dcn_2026 = load_json(cerebellar_cortex_dcn_2026_path) if cerebellar_cortex_dcn_2026_path.is_file() else None
    cerebellar_figure_trends = load_json(cerebellar_figure_trends_path) if cerebellar_figure_trends_path.is_file() else None
    cerebellar_author_request = load_json(cerebellar_author_request_path) if cerebellar_author_request_path.is_file() else None
    v1_deaf_direct_response = load_json(v1_deaf_direct_response_path) if v1_deaf_direct_response_path.is_file() else None
    s1_pom_final_access = load_json(s1_pom_final_access_path) if s1_pom_final_access_path.is_file() else None
    lcn_version_repository_refresh = load_json(lcn_version_repository_refresh_path) if lcn_version_repository_refresh_path.is_file() else None
    drg_somatosensory_mechanism = load_json(drg_somatosensory_mechanism_path) if drg_somatosensory_mechanism_path.is_file() else None
    human_dcn_targeting_design = load_json(human_dcn_targeting_design_path) if human_dcn_targeting_design_path.is_file() else None
    formal_navigation_provenance = load_json(formal_navigation_provenance_path) if formal_navigation_provenance_path.is_file() else None
    navigation_shifted_field_gate = load_json(navigation_shifted_field_gate_path) if navigation_shifted_field_gate_path.is_file() else None
    rat_dn_anatomy_asset = load_json(rat_dn_anatomy_asset_path) if rat_dn_anatomy_asset_path.is_file() else None
    ratlas_crossmodal_pc_proxy = load_json(ratlas_crossmodal_pc_proxy_path) if ratlas_crossmodal_pc_proxy_path.is_file() else None
    fischer_ratlas_registration = load_json(fischer_ratlas_registration_path) if fischer_ratlas_registration_path.is_file() else None
    whs_purkinje_spatial_proxy = load_json(whs_purkinje_spatial_proxy_path) if whs_purkinje_spatial_proxy_path.is_file() else None
    whs_rat_pv_histology = load_json(whs_rat_pv_histology_path) if whs_rat_pv_histology_path.is_file() else None
    whs_v4_coordinate_pilot = load_json(whs_v4_coordinate_pilot_path) if whs_v4_coordinate_pilot_path.is_file() else None
    whs_v4_section_mapping = load_json(whs_v4_section_mapping_path) if whs_v4_section_mapping_path.is_file() else None
    whs_v4_multi_animal_pv = load_json(whs_v4_multi_animal_pv_path) if whs_v4_multi_animal_pv_path.is_file() else None
    purkinje_identity_open_data = load_json(purkinje_identity_open_data_path) if purkinje_identity_open_data_path.is_file() else None
    skull_vibration_control = load_json(skull_vibration_control_path) if skull_vibration_control_path.is_file() else None
    clean_mouse_access_recovery = load_json(clean_mouse_access_recovery_path) if clean_mouse_access_recovery_path.is_file() else None
    deaf_motor_control = load_json(deaf_motor_control_path) if deaf_motor_control_path.is_file() else None
    vestibular_coablation = load_json(vestibular_coablation_path) if vestibular_coablation_path.is_file() else None
    vestibular_specific_control_design = load_json(vestibular_specific_control_design_path) if vestibular_specific_control_design_path.is_file() else None
    nociceptive_fiber_control = load_json(nociceptive_fiber_control_path) if nociceptive_fiber_control_path.is_file() else None
    direct_dn_repository_audit = load_json(direct_dn_repository_audit_path) if direct_dn_repository_audit_path.is_file() else None
    lcn_author_data_request = load_json(lcn_author_data_request_path) if lcn_author_data_request_path.is_file() else None
    dcn_modeling_code = load_json(dcn_modeling_code_path) if dcn_modeling_code_path.is_file() else None
    ataxia_cn = load_json(ataxia_cn_path) if ataxia_cn_path.is_file() else None
    sca_audit = load_json(sca_audit_path) if sca_audit_path.is_file() else None
    sca_state_contract = load_json(sca_state_contract_path) if sca_state_contract_path.is_file() else None
    sca_state_hypothesis = load_json(sca_state_hypothesis_path) if sca_state_hypothesis_path.is_file() else None
    sca_tus_bridge = load_json(sca_tus_bridge_path) if sca_tus_bridge_path.is_file() else None
    inhibitory_subtype = load_json(inhibitory_subtype_path) if inhibitory_subtype_path.is_file() else None
    sca_dn_subtype_gap = load_json(sca_dn_subtype_gap_path) if sca_dn_subtype_gap_path.is_file() else None
    pc_dcn_timing_audit = load_json(pc_dcn_timing_audit_path) if pc_dcn_timing_audit_path.is_file() else None
    full_network_timing_audit = load_json(full_network_timing_audit_path) if full_network_timing_audit_path.is_file() else None
    common_input_control_audit = load_json(common_input_control_audit_path) if common_input_control_audit_path.is_file() else None
    corrected_common_input_control_audit = load_json(corrected_common_input_control_audit_path) if corrected_common_input_control_audit_path.is_file() else None
    pc_dn_source_silencing_audit = load_json(pc_dn_source_silencing_audit_path) if pc_dn_source_silencing_audit_path.is_file() else None
    experimental_pc_dn_intervention = load_json(experimental_pc_dn_intervention_path) if experimental_pc_dn_intervention_path.is_file() else None
    direct_vs_sensory_control = load_json(direct_vs_sensory_control_path) if direct_vs_sensory_control_path.is_file() else None
    animal_obus_psd = load_json(animal_obus_psd_path) if animal_obus_psd_path.is_file() else None
    direct_cellular_mechanism = load_json(direct_cellular_mechanism_path) if direct_cellular_mechanism_path.is_file() else None
    dn_intrinsic_mechanism = load_json(dn_intrinsic_mechanism_path) if dn_intrinsic_mechanism_path.is_file() else None
    dn_ahp_gaba_mechanism = load_json(dn_ahp_gaba_mechanism_path) if dn_ahp_gaba_mechanism_path.is_file() else None
    sca1_disease_state = load_json(sca1_disease_state_path) if sca1_disease_state_path.is_file() else None
    sca1_dcn_cell_resolved_access = load_json(sca1_dcn_cell_resolved_access_path) if sca1_dcn_cell_resolved_access_path.is_file() else None
    sca1_dcn_celltype_trends = load_json(sca1_dcn_celltype_trends_path) if sca1_dcn_celltype_trends_path.is_file() else None
    sca1_dcn_h5ad_mirror_search = load_json(sca1_dcn_h5ad_mirror_search_path) if sca1_dcn_h5ad_mirror_search_path.is_file() else None
    sca1_dcn_animal_pseudobulk = load_json(sca1_dcn_animal_pseudobulk_path) if sca1_dcn_animal_pseudobulk_path.is_file() else None
    cerebellar_tus_2026_update = load_json(cerebellar_tus_2026_update_path) if cerebellar_tus_2026_update_path.is_file() else None
    sca1_metadata_correction = load_json(sca1_metadata_correction_path) if sca1_metadata_correction_path.is_file() else None
    sca1_dcn_coarse_identity = load_json(sca1_dcn_coarse_identity_path) if sca1_dcn_coarse_identity_path.is_file() else None
    mouse_biphasic_deaf = load_json(mouse_biphasic_deaf_path) if mouse_biphasic_deaf_path.is_file() else None
    s1_pom_bidirectional = load_json(s1_pom_bidirectional_path) if s1_pom_bidirectional_path.is_file() else None
    s1_pom_live_repository = load_json(s1_pom_live_repository_path) if s1_pom_live_repository_path.is_file() else None
    s1_artifact_control = load_json(s1_artifact_control_path) if s1_artifact_control_path.is_file() else None
    rows = build_rows(
        dcn,
        routes,
        priors,
        readiness["simulation_checks"],
        lcn_auditory,
        cerebellar_cortex,
        rat_skull_acoustics,
        ataxia_cn,
        dn_intrinsic_mechanism,
        dn_ahp_gaba_mechanism,
        sca1_disease_state,
        sca1_dcn_cell_resolved_access,
        sca1_dcn_celltype_trends,
    )
    frame = pd.DataFrame(rows)
    frame.to_csv(OUTPUT_ROOT / "dn_tus_mechanism_identifiability_matrix.csv", index=False)

    identified = [row["mechanism_id"] for row in rows if row["identified_from_current_data"]]
    payload = {
        "schema_version": 1,
        "generated_date": "2026-07-30",
        "status": "hypothesis_only_mechanism_competition",
        "model_label": "open-data-constrained, mechanism-competing, state-stratified, hypothesis-only DN-TUS model",
        "verified_direct_dn_dataset_count": inventory["verified_direct_dn_dataset_count"],
        "direct_dn_optimization_allowed": False,
        "absolute_dn_parameter_fit_performed": False,
        "absolute_acoustic_dose_fit_allowed": False,
        "single_sca_state_generalization_allowed": False,
        "identified_mechanisms": identified,
        "mechanisms": rows,
        "global_decision": (
            "Current open data constrain directions and competing routes but identify no direct DN ultrasound mechanism. "
            "Rat-skull aggregates do not identify local DN dose, and disease-state heterogeneity prevents one shared SCA window. "
            "Do not optimize a direct-DN parameter window."
        ),
        "acoustic_identifiability": {
            "registered_dn_field_available": False,
            "raw_rat_skull_pressure_scans_public": (
                rat_skull_acoustics["data_availability"]["public_raw_pressure_scans"]
                if rat_skull_acoustics is not None
                else False
            ),
            "decision": "use only as attenuation, broadening and focal-shift uncertainty prior",
        },
        "rat_skull_sonogenetic_acoustic_identifiability": {
            "evidence_status": rat_skull_sonogenetic.get("status") if rat_skull_sonogenetic is not None else "missing",
            "fresh_rat_skull_calibration_declared": bool(
                rat_skull_sonogenetic
                and rat_skull_sonogenetic.get("acoustic_calibration", {}).get("fresh_rat_skull_calibration_declared")
            ),
            "public_raw_pressure_field_available": False,
            "formal_registered_DN_acoustic_field_available": False,
            "native_direct_DN_response_identified": False,
            "effect_on_identifiability": (
                "The open CC-BY rat hippocampal sonogenetic study provides a 1 MHz hydrophone-calibrated protocol, "
                "0.2-mm open-field sampling, MI and temperature sanity checks, plus post-mortem and transducer-off artifact controls. "
                "It reports no numeric skull transmission matrix, no public raw pressure field, no CT or DN/PC registration, "
                "and responses require engineered bacterial channels."
            ),
        },
        "safety_reproduction_identifiability": {
            "evidence_status": safety_reproduction.get("status") if safety_reproduction is not None else "missing",
            "project_MI_formula_validated_against_v35": bool(
                safety_reproduction and safety_reproduction.get("gates", {}).get("project_MI_formula_validated_against_v35")
            ),
            "reported_v35_temperature_trend_reproduced": bool(
                safety_reproduction and safety_reproduction.get("gates", {}).get("reported_v35_temperature_trend_reproduced")
            ),
            "candidate_temperature_identified": False,
            "formal_candidate_safety_gate_passed": False,
            "effect_on_identifiability": (
                "The implementation reproduces the v35 MI exactly and its reported Ispta-temperature trend within the frozen tolerance. "
                "All sentinel protocols remain MI-screening only; local temperature is unidentified, and the suppression protocol has the largest nominal per-train exposure index."
            ),
        },
        "formal_temperature_provenance_identifiability": {
            "evidence_status": (
                formal_temperature_provenance.get("status") if formal_temperature_provenance is not None else "missing"
            ),
            "numeric_temperature_without_provenance_rejected": bool(
                formal_temperature_provenance
                and formal_temperature_provenance.get("gates", {}).get("numeric_temperature_without_provenance_rejected")
            ),
            "complete_temperature_provenance_accepted": bool(
                formal_temperature_provenance
                and formal_temperature_provenance.get("gates", {}).get("complete_temperature_provenance_accepted")
            ),
            "current_formal_DN_field_temperature_provenance_available": False,
            "formal_registered_DN_acoustic_field_available": False,
            "effect_on_identifiability": (
                "Formal acoustic fields now require measured-in-situ or validated-bioheat temperature provenance, a SHA-256, protocol matching and a reusable license. "
                "The current research fields contain only screening assumptions, so formal acoustic and safety gates remain closed."
            ),
        },
        "formal_acoustic_provenance_identifiability": {
            "evidence_status": formal_acoustic_provenance.get("status") if formal_acoustic_provenance is not None else "missing",
            "opaque_hashes_without_licenses_and_calibration_rejected": bool(
                formal_acoustic_provenance
                and formal_acoustic_provenance.get("gates", {}).get(
                    "opaque_hashes_without_licenses_and_calibration_rejected"
                )
            ),
            "complete_formal_acoustic_provenance_structure_accepted": bool(
                formal_acoustic_provenance
                and formal_acoustic_provenance.get("gates", {}).get(
                    "complete_formal_acoustic_provenance_structure_accepted"
                )
            ),
            "current_formal_DN_acoustic_provenance_available": False,
            "formal_registered_DN_acoustic_field_available": False,
            "effect_on_identifiability": (
                "Formal fields now require verified reusable licenses, protocol-matched hydrophone calibration within 10%, a real k-Wave backend and version, "
                "field-generation and convergence hashes, and a raw-field hash matching the condition contract. Current research assets satisfy none of the complete formal package."
            ),
        },
        "formal_local_dose_provenance_identifiability": {
            "evidence_status": formal_local_dose_provenance.get("status") if formal_local_dose_provenance is not None else "missing",
            "missing_or_unmatched_local_dose_provenance_rejected": bool(
                formal_local_dose_provenance
                and formal_local_dose_provenance.get("gates", {}).get(
                    "missing_or_unmatched_local_dose_provenance_rejected"
                )
            ),
            "complete_formal_local_dose_provenance_structure_accepted": bool(
                formal_local_dose_provenance
                and formal_local_dose_provenance.get("gates", {}).get(
                    "complete_formal_local_dose_provenance_structure_accepted"
                )
            ),
            "current_formal_DN_evidence_pack_local_dose_available": False,
            "formal_dn54_input_allowed": False,
            "effect_on_identifiability": (
                "Formal record-level local dose now requires pressure and temperature evidence hashes, protocol matching, reusable licenses, pressure uncertainty, calibration error at most 10%, and MI consistency. "
                "Current DN evidence packs do not satisfy this chain, so direct DN parameter fitting remains prohibited."
            ),
        },
        "cerebellar_thermal_behavior_identifiability": {
            "evidence_status": cerebellar_thermal_behavior.get("status") if cerebellar_thermal_behavior is not None else "missing",
            "real_files_hash_verified": bool(
                cerebellar_thermal_behavior
                and cerebellar_thermal_behavior.get("gates", {}).get(
                    "real_CC_BY_files_downloaded_and_hash_verified"
                )
            ),
            "temperature_time_series_available": bool(
                cerebellar_thermal_behavior
                and cerebellar_thermal_behavior.get("gates", {}).get(
                    "temperature_time_series_available"
                )
            ),
            "direct_DN_electrophysiology_available": False,
            "formal_local_dose_eligible": False,
            "effect_on_identifiability": (
                "The July 23, 2026 CC-BY Mendeley dataset supplies real ex-vivo thermal and animal-level behavior tables, but omits exact carrier frequencies, local pressure, pulse/train parameters, species and group semantics, DN-resolved electrophysiology, and sensory controls. "
                "It is retained only as an engineering/thermal trend and data-integrity case."
            ),
        },
        "local_dose_asset_registry_identifiability": {
            "evidence_status": local_dose_asset_registry.get("status") if local_dose_asset_registry is not None else "missing",
            "unregistered_mismatched_or_nonreusable_assets_rejected": bool(
                local_dose_asset_registry
                and local_dose_asset_registry.get("gates", {}).get(
                    "unregistered_mismatched_or_nonreusable_assets_rejected"
                )
            ),
            "closed_formal_acoustic_audit_rejected_by_importer": bool(
                local_dose_asset_registry
                and local_dose_asset_registry.get("gates", {}).get(
                    "closed_formal_acoustic_audit_rejected_by_importer"
                )
            ),
            "current_verified_formal_local_dose_asset_registry_available": False,
            "effect_on_identifiability": (
                "Formal evidence records now bind pressure and temperature hashes to manifest-level files, protocol IDs and reusable licenses. "
                "Modeled pressure additionally requires a hashed acoustic audit whose formal provenance and registered-field gates are open; the current v38 audit remains closed."
            ),
        },
        "cerebellar_protocol_resolution_identifiability": {
            "evidence_status": cerebellar_protocol_resolution.get("status") if cerebellar_protocol_resolution is not None else "missing",
            "version_history_hash_resolved": bool(
                cerebellar_protocol_resolution
                and cerebellar_protocol_resolution.get("gates", {}).get(
                    "version_history_hash_resolved"
                )
            ),
            "candidate_system_publication_found": bool(
                cerebellar_protocol_resolution
                and cerebellar_protocol_resolution.get("gates", {}).get(
                    "candidate_system_publication_found"
                )
            ),
            "explicit_dataset_publication_link_verified": False,
            "candidate_publication_parameter_transfer_allowed": False,
            "effect_on_identifiability": (
                "Mendeley v2 adds a baseline behavior workbook and a 20-second bovine-heart trace, while all v1 content remains hash-identical or renamed. "
                "A technically matching HIFU/USAE paper was found, but no repository or DOI relation and no author overlap establishes provenance; its parameters cannot resolve the cerebellar protocol."
            ),
        },
        "cerebellar_cortex_dcn_2026_identifiability": {
            "evidence_status": cerebellar_cortex_dcn_2026.get("status") if cerebellar_cortex_dcn_2026 is not None else "missing",
            "official_supplement_downloaded_and_hashed": bool(
                cerebellar_cortex_dcn_2026
                and cerebellar_cortex_dcn_2026.get("gates", {}).get(
                    "official_supplement_downloaded_and_hashed"
                )
            ),
            "cerebellar_cortex_vs_DCN_competition_available": bool(
                cerebellar_cortex_dcn_2026
                and cerebellar_cortex_dcn_2026.get("gates", {}).get(
                    "cerebellar_cortex_vs_DCN_competition_available"
                )
            ),
            "direct_DN_subtype_response_available": False,
            "auditory_somatosensory_confound_excluded": False,
            "effect_on_identifiability": (
                "The official supplement upgrades v29 by adding sham electrode-vibration artifacts, EXC/PIR unit examples, GsMTx4 injection localization in cerebellar cortex and DCN, and cFos atlas figures. "
                "The study still records remote hippocampal effects, lacks open raw trials and sensory-isolation controls, and cannot calibrate DN subtype response surfaces."
            ),
        },
        "cerebellar_figure_trend_identifiability": {
            "evidence_status": cerebellar_figure_trends.get("status") if cerebellar_figure_trends is not None else "missing",
            "official_main_figures_downloaded_and_hashed": bool(
                cerebellar_figure_trends
                and cerebellar_figure_trends.get("gates", {}).get(
                    "official_main_figures_downloaded_and_hashed"
                )
            ),
            "remote_network_and_seizure_trends_available": bool(
                cerebellar_figure_trends
                and cerebellar_figure_trends.get("gates", {}).get(
                    "acute_4_AP_seizure_suppression_trend_available"
                )
            ),
            "direct_DN_subtype_response_available": False,
            "auditory_somatosensory_confound_excluded": False,
            "parameter_transfer_to_DN_protocol_allowed": False,
            "effect_on_identifiability": (
                "Official main figures add aggregate remote hippocampal response-type counts, cortex-versus-DCN GsMTx4 directions, distributed cFos, LFP/PAC and acute 4-AP seizure trends. "
                "They contain no DN-subtype recordings, trial-level raw data, sensory-isolation arms or normal-health-cost measurements and therefore cannot calibrate or optimize a DN protocol."
            ),
        },
        "cerebellar_author_data_request_identifiability": {
            "evidence_status": cerebellar_author_request.get("status") if cerebellar_author_request is not None else "missing",
            "same_study_family_supported": bool(
                cerebellar_author_request
                and cerebellar_author_request.get("gates", {}).get(
                    "same_study_family_supported"
                )
            ),
            "corresponding_author_email_verified": bool(
                cerebellar_author_request
                and cerebellar_author_request.get("gates", {}).get(
                    "corresponding_author_email_verified"
                )
            ),
            "request_sent": False,
            "raw_data_received": False,
            "direct_DN_subtype_response_available": False,
            "effect_on_identifiability": (
                "The preprint, EMBC proceeding and journal article are linked as a study family and a verified corresponding-author contact route plus structured request are now available. "
                "No request has been sent and no raw data or reusable license has been obtained, so identifiability and DN optimization remain unchanged."
            ),
        },
        "v1_deaf_direct_response_identifiability": {
            "evidence_status": v1_deaf_direct_response.get("status") if v1_deaf_direct_response is not None else "missing",
            "auditory_confound_excluded_for_reported_V1_design": bool(
                v1_deaf_direct_response
                and v1_deaf_direct_response.get("gates", {}).get(
                    "auditory_confound_excluded_for_reported_V1_design"
                )
            ),
            "somatosensory_confound_excluded": False,
            "direct_V1_cellular_response_supported": bool(
                v1_deaf_direct_response
                and v1_deaf_direct_response.get("gates", {}).get(
                    "direct_V1_cellular_response_supported"
                )
            ),
            "direct_DN_subtype_response_available": False,
            "parameter_transfer_to_DN_protocol_allowed": False,
            "effect_on_identifiability": (
                "Surgical deafening with ABR and two-photon V1 imaging supports a sparse direct cellular component and shows cell-type-dependent auditory contamination plus bidirectional network modulation. "
                "The study has no DN cells, somatosensory-matched arm, animal-level raw traces or protocol-compatible deep-nucleus dose, so it narrows the auditory competitor without identifying the DN mechanism."
            ),
        },
        "s1_pom_final_access_identifiability": {
            "evidence_status": s1_pom_final_access.get("status") if s1_pom_final_access is not None else "missing",
            "final_publication_metadata_verified": bool(
                s1_pom_final_access
                and s1_pom_final_access.get("gates", {}).get(
                    "final_publication_metadata_verified"
                )
            ),
            "tactile_only_tFUS_only_combined_design_declared": bool(
                s1_pom_final_access
                and s1_pom_final_access.get("gates", {}).get(
                    "tactile_only_tFUS_only_combined_design_declared"
                )
            ),
            "DANDI_001877_valid_nonzero_assets_available": False,
            "tFUS_generated_somatosensory_route_isolated": False,
            "auditory_route_excluded": False,
            "direct_DN_subtype_response_available": False,
            "effect_on_identifiability": (
                "The final S1-POm paper and official supplement replace the prior manuscript-only status and support tactile-pathway bidirectional directions plus a dead-rat recording-artifact control. "
                "DANDI 001877 remains Invalid with zero assets, and neither auditory nor living peripheral somatosensory routes are isolated, so DN identifiability is unchanged."
            ),
        },
        "lcn_version_repository_refresh_identifiability": {
            "evidence_status": (
                lcn_version_repository_refresh.get("status")
                if lcn_version_repository_refresh is not None
                else "missing"
            ),
            "dual_preprint_versions_verified": bool(
                lcn_version_repository_refresh
                and lcn_version_repository_refresh.get("gates", {}).get(
                    "dual_preprint_versions_verified"
                )
            ),
            "formal_publication_found": False,
            "verified_open_raw_EEG_repository_count": 0,
            "direct_LCN_or_DN_recording_available": False,
            "auditory_route_excluded": False,
            "somatosensory_route_excluded": False,
            "effect_on_identifiability": (
                "The matching bioRxiv and Research Square records establish a dual-preprint lineage but no formal publication relation or open raw EEG repository. "
                "The LCN-target experiment remains remote cortical EEG without direct LCN/DN cellular recording, cochlear isolation, somatosensory isolation or dose-matched DN off-focus control; it supports convergent-model competition but does not identify a direct DN mechanism."
            ),
        },
        "dcn_modeling_code_identifiability": {
            "evidence_status": dcn_modeling_code.get("status") if dcn_modeling_code else "missing",
            "baseline_parameter_priors_available": bool(
                dcn_modeling_code and dcn_modeling_code.get("parameters")
            ),
            "direct_DN_subtype_response_available": False,
            "direct_DN_optimization_allowed": False,
            "effect_on_identifiability": (
                "DCN experiments and source-pinned compartmental/E-GLIF models constrain baseline physiology, "
                "but do not identify native DN ultrasound coupling. GAD-positive identity, NO projection, "
                "local inhibition, SK/AHP, mechanical K2P and tonic GABA remain distinct. "
                "Equation, unit and inhibitory-kinetic differences block blind parameter transfer."
            ),
        },
        "lcn_author_data_request_identifiability": {
            "evidence_status": (
                lcn_author_data_request.get("status")
                if lcn_author_data_request is not None
                else "missing"
            ),
            "request_sent": bool(
                lcn_author_data_request
                and lcn_author_data_request.get("gates", {}).get("request_sent")
            ),
            "raw_mep_received": bool(
                lcn_author_data_request
                and lcn_author_data_request.get("gates", {}).get("raw_mep_received")
            ),
            "raw_eeg_received": bool(
                lcn_author_data_request
                and lcn_author_data_request.get("gates", {}).get("raw_eeg_received")
            ),
            "reusable_license_verified": bool(
                lcn_author_data_request
                and lcn_author_data_request.get("gates", {}).get("reusable_license_verified")
            ),
            "direct_DN_subtype_response_available": False,
            "direct_DN_optimization_allowed": False,
            "effect_on_identifiability": (
                "A structured joint request package now links the 2018 LCN-MEP and 2020 LCN-qEEG studies to a verified corresponding author, "
                "but no request has been sent and no raw MEP, EEG, hydrophone scan or reusable license has been received. "
                "The package is an acquisition route, not evidence, and the downstream LCN readouts cannot become direct DN subtype data."
            ),
        },
        "drg_somatosensory_mechanism_identifiability": {
            "evidence_status": (
                drg_somatosensory_mechanism.get("status")
                if drg_somatosensory_mechanism is not None
                else "missing"
            ),
            "corrected_GEO_verified": bool(
                drg_somatosensory_mechanism
                and drg_somatosensory_mechanism.get("gates", {}).get(
                    "corrected_GSE275643_verified"
                )
            ),
            "living_peripheral_somatosensory_competitor_supported": bool(
                drg_somatosensory_mechanism
                and drg_somatosensory_mechanism.get("gates", {}).get(
                    "living_peripheral_somatosensory_route_is_a_supported_competitor"
                )
            ),
            "animal_identifier_per_cell_available": False,
            "raw_calcium_trace_per_cell_available": False,
            "protocol_matches_transcranial_DN_candidate": False,
            "direct_DN_subtype_response_available": False,
            "effect_on_identifiability": (
                "Open cultured-DRG source data establish that living peripheral sensory neurons can respond directly to focused ultrasound without an auditory organ and that response propensity varies across sensory subtypes and calcium-kinetic classes. "
                "This strengthens the somatosensory competitor and makes dead-tissue vibration filtering insufficient, but the 20-MHz, 5-MPa in-vitro protocol, absent animal identifiers and lack of DN recordings prevent parameter transfer or direct-versus-sensory decomposition in vivo."
            ),
        },
        "human_dcn_targeting_design_identifiability": {
            "evidence_status": (
                human_dcn_targeting_design.get("status")
                if human_dcn_targeting_design is not None
                else "missing"
            ),
            "human_MNI152_skull_aware_simulation_declared": bool(
                human_dcn_targeting_design
                and human_dcn_targeting_design.get("gates", {}).get(
                    "human_MNI152_skull_aware_simulation_declared"
                )
            ),
            "navigation_misalignment_sensitivity_declared": bool(
                human_dcn_targeting_design
                and human_dcn_targeting_design.get("gates", {}).get(
                    "navigation_misalignment_sensitivity_declared"
                )
            ),
            "raw_3d_acoustic_field_available": False,
            "individual_subject_anatomy_available": False,
            "rat_anatomy_compatibility_available": False,
            "hydrophone_calibration_available": False,
            "PC_mask_or_DN_PC_selectivity_available": False,
            "effect_on_identifiability": (
                "The human MNI-template study provides a concrete DCN targeting workflow, five-transducer trade-offs and evidence that one-millimetre placement errors can be directionally consequential while three-millimetre errors critically impair overlap. "
                "It therefore adds individualized anatomy and navigation-uncertainty requirements, but figure-only fields, absent masks, calibration, convergence and rat compatibility leave the formal DN acoustic model unidentified."
            ),
        },
        "formal_navigation_provenance_identifiability": {
            "evidence_status": (
                formal_navigation_provenance.get("status")
                if formal_navigation_provenance is not None
                else "missing"
            ),
            "formal_navigation_provenance_gate_fail_closed": bool(
                formal_navigation_provenance
                and formal_navigation_provenance.get("gates", {}).get(
                    "formal_navigation_provenance_gate_fail_closed"
                )
            ),
            "complete_navigation_provenance_structure_accepted": bool(
                formal_navigation_provenance
                and formal_navigation_provenance.get("gates", {}).get(
                    "complete_navigation_provenance_structure_accepted"
                )
            ),
            "current_formal_DN_navigation_provenance_available": False,
            "effect_on_identifiability": (
                "Formal acoustic fields must now prove protocol-matched navigation accuracy no worse than one millimetre, provide hashed plus/minus one- and three-millimetre shifted-field audits, retain DN coverage and PC selectivity in the worst one-millimetre condition, and characterize the three-millimetre failure mode. "
                "No current real DN field supplies these assets, so nominal-field selectivity cannot identify a robust acoustic mechanism."
            ),
        },
        "navigation_shifted_field_file_identifiability": {
            "status": navigation_shifted_field_gate.get("status") if navigation_shifted_field_gate is not None else "missing",
            "file_gate_fail_closed": bool(
                navigation_shifted_field_gate
                and navigation_shifted_field_gate.get("gates", {}).get("navigation_shifted_field_gate_fail_closed")
            ),
            "synthetic_fixture_only": bool(
                navigation_shifted_field_gate
                and not navigation_shifted_field_gate.get("synthetic_validation_fixture", {}).get("formal_evidence", True)
            ),
            "current_real_rat_DN_shifted_field_manifest_available": bool(
                navigation_shifted_field_gate
                and navigation_shifted_field_gate.get("gates", {}).get("current_real_rat_DN_shifted_field_manifest_available")
            ),
            "formal_mechanism_identified": False,
        },
        "rat_dn_anatomy_asset_identifiability": {
            "status": rat_dn_anatomy_asset.get("status") if rat_dn_anatomy_asset is not None else "missing",
            "research_dn_atlas_prior_available": bool(
                rat_dn_anatomy_asset
                and rat_dn_anatomy_asset.get("gates", {}).get("research_dn_atlas_prior_available")
            ),
            "formal_registered_dn_pc_masks_available": bool(
                rat_dn_anatomy_asset
                and rat_dn_anatomy_asset.get("gates", {}).get("formal_registered_dn_pc_masks_available")
            ),
            "formal_mechanism_identified": False,
        },
        "ratlas_crossmodal_pc_proxy_identifiability": {
            "status": ratlas_crossmodal_pc_proxy.get("status") if ratlas_crossmodal_pc_proxy is not None else "missing",
            "research_crossmodal_geometry_available": bool(
                ratlas_crossmodal_pc_proxy
                and ratlas_crossmodal_pc_proxy.get("gates", {}).get("research_crossmodal_mri_microct_geometry_available")
            ),
            "research_pc_offtarget_region_proxy_available": bool(
                ratlas_crossmodal_pc_proxy
                and ratlas_crossmodal_pc_proxy.get("gates", {}).get("research_pc_offtarget_region_proxy_available")
            ),
            "formal_registered_dn_pc_masks_available": bool(
                ratlas_crossmodal_pc_proxy
                and ratlas_crossmodal_pc_proxy.get("gates", {}).get("formal_registered_dn_pc_masks_available")
            ),
            "formal_mechanism_identified": False,
        },
        "fischer_ratlas_registration_identifiability": {
            "status": fischer_ratlas_registration.get("status") if fischer_ratlas_registration is not None else "missing",
            "brain_mask_affine_registration_feasible": bool(
                fischer_ratlas_registration
                and fischer_ratlas_registration.get("gates", {}).get("brain_mask_affine_registration_feasible")
            ),
            "held_out_dn_inside_ratlas_brain": bool(
                fischer_ratlas_registration
                and fischer_ratlas_registration.get("gates", {}).get("held_out_dn_inside_ratlas_brain")
            ),
            "dn_pc_region_spatial_identifiability_passed": bool(
                fischer_ratlas_registration
                and fischer_ratlas_registration.get("gates", {}).get("dn_pc_region_spatial_identifiability_passed")
            ),
            "transform_retuning_to_reduce_dn_pc_overlap_allowed": False,
            "formal_registered_dn_pc_masks_available": False,
            "direct_dn_parameter_optimization_allowed": False,
            "formal_mechanism_identified": False,
        },
        "whs_purkinje_spatial_proxy_identifiability": {
            "status": whs_purkinje_spatial_proxy.get("status") if whs_purkinje_spatial_proxy is not None else "missing",
            "research_dn_molecular_layer_spatial_separation_passed": bool(
                whs_purkinje_spatial_proxy
                and whs_purkinje_spatial_proxy.get("gates", {}).get("research_dn_molecular_layer_spatial_separation_passed")
            ),
            "research_pc_offtarget_region_proxy_available": bool(
                whs_purkinje_spatial_proxy
                and whs_purkinje_spatial_proxy.get("gates", {}).get("research_pc_offtarget_region_proxy_available")
            ),
            "explicit_purkinje_cell_layer_mask_available": False,
            "explicit_whs_dn_mask_available": False,
            "subject_specific_registration_available": False,
            "formal_registered_dn_pc_masks_available": False,
            "direct_dn_parameter_optimization_allowed": False,
            "formal_mechanism_identified": False,
        },
        "whs_rat_pv_histology_identifiability": {
            "status": whs_rat_pv_histology.get("status") if whs_rat_pv_histology is not None else "missing",
            "four_animal_raw_pv_histology_available": bool(
                whs_rat_pv_histology
                and whs_rat_pv_histology.get("gates", {}).get("four_animal_raw_pv_histology_available")
            ),
            "four_animal_whs_v4_anchoring_available": bool(
                whs_rat_pv_histology
                and whs_rat_pv_histology.get("gates", {}).get("four_animal_whs_v4_anchoring_available")
            ),
            "v2_v4_version_mismatch_detected": bool(
                whs_rat_pv_histology
                and whs_rat_pv_histology.get("gates", {}).get("v2_v4_version_mismatch_detected")
            ),
            "purkinje_specific_cell_identity_available": False,
            "purkinje_soma_layer_mask_available": False,
            "direct_dn_parameter_optimization_allowed": False,
            "formal_mechanism_identified": False,
        },
        "whs_v4_coordinate_reprocessing_identifiability": {
            "status": whs_v4_coordinate_pilot.get("status") if whs_v4_coordinate_pilot is not None else "missing",
            "v2_linear_coordinate_formula_reproduced": bool(
                whs_v4_coordinate_pilot
                and whs_v4_coordinate_pilot.get("gates", {}).get("v2_linear_coordinate_formula_reproduced")
            ),
            "v4_nonlinear_transform_implementation_available": bool(
                whs_v4_coordinate_pilot
                and whs_v4_coordinate_pilot.get("gates", {}).get("v4_nonlinear_transform_implementation_available")
            ),
            "v4_nonlinear_transform_independently_validated": False,
            "v4_reprocessing_software_validated": False,
            "purkinje_specific_identity_available": False,
            "direct_dn_parameter_optimization_allowed": False,
            "formal_mechanism_identified": False,
            "interpretation": (
                "Passing the frozen WHS v2 coordinate fixture validates the linear software formula only. "
                "The WHS v4 nonlinear implementation lacks an official point-cloud reference, explicit fixture mapping, matching segmentation and Purkinje-specific identity."
            ),
        },
        "whs_v4_section_mapping_identifiability": {
            "status": whs_v4_section_mapping.get("status") if whs_v4_section_mapping is not None else "missing",
            "cross_animal_section_mapping_validated": bool(
                whs_v4_section_mapping
                and whs_v4_section_mapping.get("gates", {}).get("cross_animal_section_mapping_validated")
            ),
            "single_section_v4_pv_spatial_trend_available": bool(
                whs_v4_section_mapping
                and whs_v4_section_mapping.get("gates", {}).get("single_section_v4_pv_spatial_trend_available")
            ),
            "multi_animal_full_v4_reprocessing_available": False,
            "purkinje_specific_identity_available": False,
            "purkinje_soma_layer_mask_available": False,
            "direct_dn_parameter_optimization_allowed": False,
            "formal_mechanism_identified": False,
            "interpretation": (
                "The legacy-to-v4 section mapping is now validated across four animals and one section has a nonlinear WHS v4 PV trend. "
                "This removes a technical section-identity blocker only; a single PV section is not a Purkinje identity mask or direct DN evidence."
            ),
        },
        "whs_v4_multi_animal_pv_identifiability": {
            "status": whs_v4_multi_animal_pv.get("status") if whs_v4_multi_animal_pv is not None else "missing",
            "four_animal_projection_complete": bool(
                whs_v4_multi_animal_pv
                and whs_v4_multi_animal_pv.get("gates", {}).get("four_animal_projection_complete")
            ),
            "animal_level_variability_available": bool(
                whs_v4_multi_animal_pv
                and whs_v4_multi_animal_pv.get("gates", {}).get("animal_level_variability_available")
            ),
            "multi_animal_whs_v4_pv_spatial_trend_available": bool(
                whs_v4_multi_animal_pv
                and whs_v4_multi_animal_pv.get("gates", {}).get("multi_animal_whs_v4_pv_spatial_trend_available")
            ),
            "purkinje_specific_identity_available": False,
            "purkinje_soma_layer_mask_available": False,
            "direct_dn_parameter_optimization_allowed": False,
            "formal_mechanism_identified": False,
            "interpretation": (
                "All available PV object centers from four animals now have section-specific nonlinear WHS v4 spatial trends with animal-level variability. "
                "The cohort remains PV-not-Purkinje, female-only, n=4 and unrelated to direct DN ultrasound physiology."
            ),
        },
        "purkinje_identity_open_data_identifiability": {
            "status": purkinje_identity_open_data.get("status") if purkinje_identity_open_data is not None else "missing",
            "open_adult_rat_purkinje_morphology_prior_available": bool(
                purkinje_identity_open_data
                and purkinje_identity_open_data.get("gates", {}).get("open_adult_rat_purkinje_morphology_prior_available")
            ),
            "open_adult_rat_multi_soma_annotation_available": False,
            "open_adult_rat_purkinje_soma_layer_truth_available": False,
            "v60_pv_objects_may_be_reclassified_as_purkinje": False,
            "purkinje_specific_identity_available": False,
            "direct_dn_parameter_optimization_allowed": False,
            "formal_mechanism_identified": False,
            "interpretation": (
                "The 2026-08-02 open-data search found one CC BY adult-rat Purkinje SWC and reusable aggregate calbindin evidence, but no open multi-soma or soma-layer truth. "
                "PV remains an incomplete heterogeneous marker and the v60 objects cannot be upgraded to Purkinje identity."
            ),
        },
        "disease_state_identifiability": {
            "state_stratification_required": True,
            "historical_sca_classification": (
                sca_audit.get("classification") if sca_audit is not None else None
            ),
            "historical_sca1_use_allowed": False,
            "disease_animal_tus_efficacy_available": False,
            "preregistered_state_hypotheses": (
                {
                    state_id: result["mapping_status"]
                    for state_id, result in sca_state_hypothesis["state_results"].items()
                }
                if sca_state_hypothesis is not None
                else {}
            ),
            "state_hypothesis_contract_status": (
                sca_state_contract.get("status") if sca_state_contract is not None else None
            ),
            "interpretation": (
                "Passing paired simulation directions retains state mappings only as hypotheses; it does not identify a disease mechanism, "
                "calibrate SCA1 animal-level effect size or permit disease TUS efficacy claims."
            ),
            "normal_v2_tus_bridge_status": (
                sca_tus_bridge.get("status") if sca_tus_bridge is not None else "missing"
            ),
            "state_dependent_tus_mechanism_matrix_allowed": False,
        },
        "inhibitory_subtype_identifiability": {
            "evidence_status": inhibitory_subtype.get("status") if inhibitory_subtype is not None else "missing",
            "normal_dn_i_no_candidate_identity_prior": bool(
                inhibitory_subtype
                and inhibitory_subtype.get("evidence_gates", {}).get("dn_i_no_identity_prior_available")
            ),
            "dn_i_no_projection_identity_formally_verified": False,
            "normal_dn_i_local_unique_identity_prior": False,
            "disease_subtype_parameters_available": False,
            "raw_cell_matrix_analyzed": bool(
                inhibitory_subtype
                and inhibitory_subtype.get("evidence_gates", {}).get("normal_subtype_cell_level_matrix_available")
            ),
            "animal_level_subtype_inference_available": False,
            "functional_or_ultrasound_subtype_parameters_available": False,
            "effect_on_identifiability": (
                "The full normal mouse cell matrix confirms five author-defined inhibitory transcriptomic types and narrows the i1/DN_I_NO identity hypothesis, "
                "but pooled transcriptomics does not verify projection identity, disease perturbation, membrane function or ultrasound response. "
                "i2/i3 cannot be collapsed into DN_I_local, so the three-subtype SCA bridge remains blocked."
            ),
        },
        "animal_biphasic_and_auditory_control_identifiability": {
            "evidence_status": mouse_biphasic_deaf.get("status") if mouse_biphasic_deaf is not None else "missing",
            "animal_biphasic_timing_trend_available": bool(
                mouse_biphasic_deaf
                and mouse_biphasic_deaf.get("evidence_gates", {}).get("animal_biphasic_timing_trend_available")
            ),
            "auditory_abolished_direct_cortical_trend_available": bool(
                mouse_biphasic_deaf
                and mouse_biphasic_deaf.get("evidence_gates", {}).get("auditory_abolished_direct_cortical_trend_available")
            ),
            "auditory_route_globally_excluded": False,
            "somatosensory_route_excluded": False,
            "direct_DN_response_identified": False,
            "formal_raw_parameter_fit_allowed": False,
            "effect_on_identifiability": (
                "Animal cortical evidence supports enhancement during simultaneous ultrasound-plus-input and suppression after prior ultrasound, "
                "while deafened-mouse V1 data show that auditory mediation is not necessary for every cortical response. "
                "Neither source has DN recordings or a somatosensory-isolation arm; the OpenNeuro dataset also has conflicting license statements."
            ),
        },
        "s1_pom_bidirectional_access_identifiability": {
            "evidence_status": s1_pom_bidirectional.get("status") if s1_pom_bidirectional is not None else "missing",
            "tactile_interaction_design_declared": bool(
                s1_pom_bidirectional
                and s1_pom_bidirectional.get("evidence_gates", {}).get("tactile_interaction_design_declared")
            ),
            "open_animal_bidirectional_raw_data_available": False,
            "per_unit_optotag_identity_available": False,
            "auditory_route_excluded": False,
            "somatosensory_route_excluded": False,
            "direct_DN_response_identified": False,
            "live_repository_checked_at_utc": (
                s1_pom_live_repository.get("generated_at_utc") if s1_pom_live_repository is not None else None
            ),
            "live_DANDI_001877_nonempty_validated_assets": bool(
                s1_pom_live_repository
                and s1_pom_live_repository.get("dandi_001877_live_gate", {}).get("nonempty_validated_assets")
            ),
            "live_confirmed_raw_repository_found": bool(
                s1_pom_live_repository and s1_pom_live_repository.get("confirmed_raw_repository_found")
            ),
            "effect_on_identifiability": (
                "The 2026 S1-POm study declares tFUS with and without hindpaw tactile input and CaMKII/PV/SST tagging, "
                "but DANDI 001877 currently contains zero assets and is invalid. Legacy DANDI 001200 has region labels in the purported cell-type column, "
                "so neither cell-type bidirectionality nor sensory-route separation can be fitted from current raw data."
            ),
        },
        "s1_artifact_control_identifiability": {
            "evidence_status": s1_artifact_control.get("status") if s1_artifact_control is not None else "missing",
            "non_specific_vibration_or_auditory_route_supported": bool(
                s1_artifact_control
                and s1_artifact_control.get("mechanism_competition", {}).get(
                    "non_specific_vibration_or_auditory_route_supported"
                )
            ),
            "open_trial_level_raw_data_available": False,
            "auditory_route_excluded": False,
            "somatosensory_route_excluded": False,
            "direct_DN_response_identified": False,
            "effect_on_identifiability": (
                "The FENS 2026 rat S1 study reports a 6-ms potential reproduced by visual-cortex, earbar and sound controls but not tail stimulation, "
                "supporting a non-target vibration or auditory competitor. The controls do not isolate cochlear, bone-conducted and mechanoreceptive routes, "
                "no public trial-level raw data were identified and no DN cells were recorded."
            ),
        },
        "pc_dn_network_identifiability": {
            "evidence_status": sca_dn_subtype_gap.get("status") if sca_dn_subtype_gap is not None else "missing",
            "normal_pc_to_dn_inhibitory_time_scale_identified": bool(
                sca_dn_subtype_gap
                and sca_dn_subtype_gap.get("evidence_gates", {}).get("normal_pc_dcn_time_scale_constraint_available")
            ),
            "pc_to_dn_amplitude_calibration_allowed": False,
            "disease_joint_pc_dn_identified": False,
            "ultrasound_route_identified": False,
            "experimental_pc_activation_suppresses_cn_supported": bool(
                experimental_pc_dn_intervention
                and experimental_pc_dn_intervention.get("aggregate_evidence_gates", {}).get(
                    "experimental_pc_activation_suppresses_cn_supported"
                )
            ),
            "open_trial_level_pc_dn_dataset_count": (
                experimental_pc_dn_intervention.get("aggregate_evidence_gates", {}).get(
                    "open_trial_level_pc_dn_dataset_count", 0
                )
                if experimental_pc_dn_intervention
                else 0
            ),
            "experimental_aggregate_parameter_fit_allowed": False,
            "frozen_model_dynamic_0_5ms_compatibility_demonstrated": bool(
                pc_dcn_timing_audit
                and pc_dcn_timing_audit.get("model_decision", {}).get("dynamic_pc_to_dn_e_0_5ms_compatibility_demonstrated")
            ),
            "frozen_probe_status": pc_dcn_timing_audit.get("status") if pc_dcn_timing_audit else "missing",
            "full_network_event_locked_structure_detected": bool(
                full_network_timing_audit
                and full_network_timing_audit.get("model_decision", {}).get("event_locked_normal_network_structure_detected")
            ),
            "full_network_signed_timing_compatible": bool(
                full_network_timing_audit
                and full_network_timing_audit.get("model_decision", {}).get("signed_normal_pc_to_dn_inhibitory_timing_compatible")
            ),
            "full_network_timing_status": full_network_timing_audit.get("status") if full_network_timing_audit else "missing",
            "connection_specific_pc_dn_effect_demonstrated": bool(
                corrected_common_input_control_audit
                and corrected_common_input_control_audit.get("model_decision", {}).get("connection_specific_pc_dn_effect_demonstrated")
            ),
            "common_network_state_confound_excluded": bool(
                corrected_common_input_control_audit
                and corrected_common_input_control_audit.get("model_decision", {}).get("common_network_state_confound_excluded")
            ),
            "common_input_control_status": common_input_control_audit.get("status") if common_input_control_audit else "missing",
            "corrected_common_input_control_status": corrected_common_input_control_audit.get("status") if corrected_common_input_control_audit else "missing",
            "frozen_model_gross_inhibitory_rate_causality_demonstrated": bool(
                pc_dn_source_silencing_audit
                and pc_dn_source_silencing_audit.get("model_decision", {}).get("frozen_model_pc_to_dn_e_inhibitory_rate_causality_demonstrated")
            ),
            "frozen_model_burst_stabilization_supported": bool(
                pc_dn_source_silencing_audit
                and pc_dn_source_silencing_audit.get("model_decision", {}).get("frozen_model_pc_to_dn_e_burst_stabilization_supported")
            ),
            "source_silencing_status": pc_dn_source_silencing_audit.get("status") if pc_dn_source_silencing_audit else "missing",
            "effect_on_identifiability": (
                "The CC0 spike trains identify a normal PC-to-DCN inhibitory sign and millisecond source time scale. "
                "The frozen isolated-cell implementation probe failed to reproduce the event-locked timing gate, so implementation-level timing remains unidentified. "
                "Neither asset identifies disease coupling, DN inhibitory subtype parameters or an ultrasound mechanism."
            ),
        },
        "direct_vs_sensory_identifiability": {
            "evidence_status": direct_vs_sensory_control.get("status") if direct_vs_sensory_control else "missing",
            "open_human_direct_vs_auditory_dataset_count": (
                direct_vs_sensory_control.get("evidence_gates", {}).get(
                    "open_human_direct_vs_auditory_dataset_count", 0
                )
                if direct_vs_sensory_control
                else 0
            ),
            "open_direct_dn_ultrasound_dataset_count": 0,
            "open_trial_level_somatosensory_only_result_dataset_count": 0,
            "auditory_route_trend_supported": bool(
                direct_vs_sensory_control
                and direct_vs_sensory_control.get("evidence_gates", {}).get("auditory_route_trend_supported")
            ),
            "auditory_excluded_for_dn": False,
            "somatosensory_excluded_for_dn": False,
            "direct_dn_parameter_fit_allowed": False,
            "decision": "Use the open human paired dataset to validate auditory-control analysis only. It does not identify a DN route or isolate animal somatosensory input.",
        },
        "skull_vibration_control_identifiability": {
            "evidence_status": skull_vibration_control.get("status") if skull_vibration_control else "missing",
            "animal_mechanical_vibration_control_available": bool(
                skull_vibration_control
                and skull_vibration_control.get("gates", {}).get(
                    "animal_mechanical_vibration_control_available"
                )
            ),
            "skull_vibration_sufficiency_model_weakened": bool(
                skull_vibration_control
                and skull_vibration_control.get("gates", {}).get(
                    "actuator_motor_response_lower_than_FUS"
                )
            ),
            "auditory_pathway_isolated": False,
            "somatosensory_pathway_isolated": False,
            "direct_neural_route_identified": False,
            "direct_dn_parameter_fit_allowed": False,
            "decision": "Retain the actuator experiment as a group-level competing-mechanism constraint only; it does not provide a protocol-matched auditory or somatosensory arm and cannot identify direct DN action.",
        },
        "clean_mouse_access_identifiability": {
            "evidence_status": clean_mouse_access_recovery.get("status") if clean_mouse_access_recovery else "missing",
            "paper_declares_public_data_and_code": bool(
                clean_mouse_access_recovery
                and clean_mouse_access_recovery.get("gates", {}).get(
                    "paper_declares_public_OSF_data_and_code"
                )
            ),
            "anonymous_raw_data_retrieved": bool(
                clean_mouse_access_recovery
                and clean_mouse_access_recovery.get("gates", {}).get(
                    "anonymous_OSF_raw_data_downloaded"
                )
            ),
            "reported_adult_deaf_control_available": bool(
                clean_mouse_access_recovery
                and clean_mouse_access_recovery.get("gates", {}).get(
                    "published_deaf_control_design_verified"
                )
            ),
            "somatosensory_or_non_auditory_route_isolated": False,
            "animal_level_fit_allowed": False,
            "direct_dn_parameter_fit_allowed": False,
            "decision": "Use the publication only as a design-level auditory and high-pressure non-auditory constraint until the declared OSF raw records are actually retrieved and verified.",
        },
        "deaf_motor_control_identifiability": {
            "evidence_status": deaf_motor_control.get("status") if deaf_motor_control else "missing",
            "two_genetic_deaf_models_reported": bool(
                deaf_motor_control
                and deaf_motor_control.get("gates", {}).get(
                    "two_independent_genetic_deaf_models_reported"
                )
            ),
            "peripheral_auditory_necessity_excluded_for_reported_motor_endpoint": bool(
                deaf_motor_control
                and deaf_motor_control.get("gates", {}).get(
                    "peripheral_auditory_necessity_excluded_for_reported_motor_design"
                )
            ),
            "animal_level_raw_records_available": False,
            "somatosensory_route_excluded": False,
            "vestibular_route_excluded": False,
            "direct_neural_target_identified": False,
            "direct_dn_parameter_fit_allowed": False,
            "decision": "Reject peripheral-auditory necessity for the reported mouse motor endpoint, while retaining somatosensory, vestibular, unidentified central and combined-route explanations. Do not transfer the motor trend into DN parameters.",
        },
        "vestibular_coablation_identifiability": {
            "evidence_status": vestibular_coablation.get("status") if vestibular_coablation else "missing",
            "clean_mouse_utricular_coablation_verified": bool(
                vestibular_coablation
                and vestibular_coablation.get("gates", {}).get(
                    "clean_mouse_utricular_ablation_verified"
                )
            ),
            "pure_auditory_ablation_design": False,
            "auditory_vs_vestibular_effect_separable": False,
            "otolith_ultrasound_responsiveness_supported_as_competitor": bool(
                vestibular_coablation
                and vestibular_coablation.get("gates", {}).get(
                    "ultrasound_can_activate_otolith_organs"
                )
            ),
            "animal_level_ultrasound_vestibular_raw_data_available": False,
            "vestibular_route_excluded": False,
            "direct_dn_parameter_fit_allowed": False,
            "decision": "Treat vestibular otolith activation as a retained competing route. The clean-mouse cochlear-plus-utricular co-ablation cannot estimate an auditory-only causal effect, and the 5 MHz toadfish afferent result cannot transfer to rat DN parameters.",
        },
        "vestibular_specific_control_design_identifiability": {
            "evidence_status": vestibular_specific_control_design.get("status") if vestibular_specific_control_design else "missing",
            "auditory_intact_otoconia_deficient_model_supported": bool(
                vestibular_specific_control_design
                and vestibular_specific_control_design.get("gates", {}).get(
                    "auditory_intact_otoconia_deficient_model_supported"
                )
            ),
            "protocol_matched_ultrasound_control_available": False,
            "animal_level_ultrasound_records_available": False,
            "auditory_vs_vestibular_effect_separable_now": False,
            "future_control_design_supported": bool(
                vestibular_specific_control_design
                and vestibular_specific_control_design.get("gates", {}).get(
                    "future_vestibular_specific_control_design_supported"
                )
            ),
            "direct_dn_parameter_fit_allowed": False,
            "decision": "Use Oc90-null or Otop1-tilted characterization only to preregister a future auditory-intact, otoconia-impaired ultrasound control. No current ultrasound response or DN fit is available.",
        },
        "nociceptive_fiber_control_identifiability": {
            "evidence_status": nociceptive_fiber_control.get("status") if nociceptive_fiber_control else "missing",
            "selective_nociceptive_inhibition_reported_at_abstract_level": bool(
                nociceptive_fiber_control
                and nociceptive_fiber_control.get("gates", {}).get(
                    "abstract_level_selective_nociceptive_inhibition_reported"
                )
            ),
            "parameters_iteratively_adjusted": bool(
                nociceptive_fiber_control
                and nociceptive_fiber_control.get("gates", {}).get(
                    "parameters_iteratively_adjusted"
                )
            ),
            "complete_methods_retrieved": False,
            "animal_level_raw_records_available": False,
            "protocol_matched_somatosensory_only_control_available": False,
            "all_somatosensory_routes_excluded": False,
            "direct_dn_parameter_fit_allowed": False,
            "decision": "Split somatosensory competition into nociceptive A-delta/C, non-nociceptive A-beta and motor A-alpha components. Retain the preprint only as a control-design prior because parameters were iteratively adjusted and no complete methods, raw records or DN-matched experiment were retrieved.",
        },
        "direct_dn_repository_identifiability": {
            "evidence_status": direct_dn_repository_audit.get("status") if direct_dn_repository_audit else "missing",
            "real_mouse_lcn_targeting_reported": bool(
                direct_dn_repository_audit
                and direct_dn_repository_audit.get("gates", {}).get(
                    "real_mouse_lcn_targeting_reported"
                )
            ),
            "hydrophone_field_measurement_reported": bool(
                direct_dn_repository_audit
                and direct_dn_repository_audit.get("gates", {}).get(
                    "hydrophone_field_measurement_reported"
                )
            ),
            "downstream_mep_time_series_reported": bool(
                direct_dn_repository_audit
                and direct_dn_repository_audit.get("gates", {}).get(
                    "downstream_mep_time_series_reported"
                )
            ),
            "direct_lcn_neuron_recording_available": False,
            "direct_dn_subtype_response_available": False,
            "verified_direct_dn_cellular_repository_count": 0,
            "absolute_dn_parameter_fit_allowed": False,
            "decision": "Retain Baek 2018 as near-direct LCN-targeted network evidence with a downstream MEP readout. MEP is not LCN neural activity, raw animal/trial MEP files are unavailable, and no DN subtype parameter can be fitted.",
        },
        "animal_local_ultrasound_identifiability": {
            "evidence_status": animal_obus_psd.get("status") if animal_obus_psd else "missing",
            "animal_cortical_psd_trend_supported": bool(
                animal_obus_psd
                and animal_obus_psd.get("mechanism_decision", {}).get(
                    "animal_cortical_ultrasound_response_trend_supported"
                )
            ),
            "time_domain_lfp_available": False,
            "raw_control_recordings_available": False,
            "stable_animal_identity_available": False,
            "direct_dn_response_demonstrated": False,
            "absolute_dn_parameter_fit_allowed": False,
            "decision": "Retain as a pressure-stratified animal cortical PSD trend and an acoustic/control-design prior only.",
        },
        "direct_cellular_mechanism_identifiability": {
            "evidence_status": direct_cellular_mechanism.get("status") if direct_cellular_mechanism else "missing",
            "piezo2_dependent_peripheral_fus_excitation_supported": bool(
                direct_cellular_mechanism
                and direct_cellular_mechanism.get("mechanism_decision", {}).get(
                    "piezo2_dependent_peripheral_fus_excitation_supported"
                )
            ),
            "piezo2_is_sole_mechanism_supported": False,
            "direct_dn_fast_excitation_identified": False,
            "dn_subtype_data_present": False,
            "absolute_dn_parameter_fit_allowed": False,
            "decision": "Retain Piezo2 as a non-DN mechanosensitive-excitation competitor and do not transfer its parameters to DN.",
        },
        "minimum_disambiguating_experiment": [
            "same-animal DN-focus direct condition",
            "auditory-matched condition",
            "somatosensory-matched condition",
            "PC-shifted off-focus condition",
            "DN-lateral off-focus condition",
            "mechanism-specific blockade or cell-selective perturbation",
            "DN_E, DN_I_local and DN_I_NO identity-resolved recordings",
        ],
        "source_assets": [
            str(path.relative_to(ROOT))
            for path in (
                dcn_path,
                routes_path,
                prior_path,
                readiness_path,
                inventory_path,
                lcn_auditory_path,
                cerebellar_cortex_path,
                rat_skull_acoustics_path,
                rat_skull_sonogenetic_path,
                safety_reproduction_path,
                formal_temperature_provenance_path,
                formal_acoustic_provenance_path,
                formal_local_dose_provenance_path,
                cerebellar_thermal_behavior_path,
                local_dose_asset_registry_path,
                cerebellar_protocol_resolution_path,
                cerebellar_cortex_dcn_2026_path,
                cerebellar_figure_trends_path,
                cerebellar_author_request_path,
                v1_deaf_direct_response_path,
                s1_pom_final_access_path,
                lcn_version_repository_refresh_path,
                drg_somatosensory_mechanism_path,
                human_dcn_targeting_design_path,
                formal_navigation_provenance_path,
                navigation_shifted_field_gate_path,
                rat_dn_anatomy_asset_path,
                ratlas_crossmodal_pc_proxy_path,
                fischer_ratlas_registration_path,
                whs_purkinje_spatial_proxy_path,
                whs_rat_pv_histology_path,
                whs_v4_coordinate_pilot_path,
                whs_v4_section_mapping_path,
                whs_v4_multi_animal_pv_path,
                purkinje_identity_open_data_path,
                skull_vibration_control_path,
                clean_mouse_access_recovery_path,
                deaf_motor_control_path,
                vestibular_coablation_path,
                vestibular_specific_control_design_path,
                nociceptive_fiber_control_path,
                direct_dn_repository_audit_path,
                lcn_author_data_request_path,
                dcn_modeling_code_path,
                ataxia_cn_path,
                sca_audit_path,
                sca_state_contract_path,
                sca_state_hypothesis_path,
                sca_tus_bridge_path,
                inhibitory_subtype_path,
                sca_dn_subtype_gap_path,
                pc_dcn_timing_audit_path,
                full_network_timing_audit_path,
                common_input_control_audit_path,
                corrected_common_input_control_audit_path,
                pc_dn_source_silencing_audit_path,
                experimental_pc_dn_intervention_path,
                direct_vs_sensory_control_path,
                animal_obus_psd_path,
                direct_cellular_mechanism_path,
                dn_intrinsic_mechanism_path,
                dn_ahp_gaba_mechanism_path,
                sca1_disease_state_path,
                sca1_dcn_cell_resolved_access_path,
                sca1_dcn_celltype_trends_path,
                sca1_dcn_h5ad_mirror_search_path,
                sca1_dcn_animal_pseudobulk_path,
                cerebellar_tus_2026_update_path,
                sca1_metadata_correction_path,
                sca1_dcn_coarse_identity_path,
                mouse_biphasic_deaf_path,
                s1_pom_bidirectional_path,
                s1_pom_live_repository_path,
                s1_artifact_control_path,
            )
            if path.is_file()
        ],
        "experimental_pc_dn_intervention_evidence": experimental_pc_dn_intervention,
        "direct_vs_sensory_control_evidence": direct_vs_sensory_control,
        "animal_obus_psd_evidence": animal_obus_psd,
        "direct_cellular_mechanism_evidence": direct_cellular_mechanism,
        "dn_intrinsic_mechanism_evidence": dn_intrinsic_mechanism,
        "dn_ahp_gaba_mechanism_evidence": dn_ahp_gaba_mechanism,
        "sca1_disease_state_evidence": sca1_disease_state,
        "sca1_dcn_cell_resolved_access_evidence": sca1_dcn_cell_resolved_access,
        "sca1_dcn_celltype_trend_evidence": sca1_dcn_celltype_trends,
        "sca1_dcn_h5ad_mirror_search_evidence": sca1_dcn_h5ad_mirror_search,
        "sca1_dcn_animal_pseudobulk_evidence": sca1_dcn_animal_pseudobulk,
        "cerebellar_tus_2026_update_evidence": cerebellar_tus_2026_update,
        "sca1_metadata_correction_evidence": sca1_metadata_correction,
        "sca1_dcn_coarse_identity_evidence": sca1_dcn_coarse_identity,
        "mouse_biphasic_and_deaf_control_evidence": mouse_biphasic_deaf,
        "s1_pom_bidirectional_access_evidence": s1_pom_bidirectional,
        "s1_pom_live_repository_audit": s1_pom_live_repository,
        "s1_artifact_control_evidence": s1_artifact_control,
        "rat_skull_sonogenetic_acoustic_evidence": rat_skull_sonogenetic,
        "safety_reproduction_audit": safety_reproduction,
        "formal_temperature_provenance_audit": formal_temperature_provenance,
        "formal_acoustic_provenance_audit": formal_acoustic_provenance,
        "formal_local_dose_provenance_audit": formal_local_dose_provenance,
        "cerebellar_thermal_behavior_evidence": cerebellar_thermal_behavior,
        "local_dose_asset_registry_audit": local_dose_asset_registry,
        "cerebellar_protocol_resolution_audit": cerebellar_protocol_resolution,
        "cerebellar_cortex_dcn_2026_evidence": cerebellar_cortex_dcn_2026,
        "cerebellar_figure_trend_evidence": cerebellar_figure_trends,
        "cerebellar_author_data_request_evidence": cerebellar_author_request,
        "v1_deaf_direct_response_evidence": v1_deaf_direct_response,
        "s1_pom_final_access_evidence": s1_pom_final_access,
        "lcn_version_repository_refresh_evidence": lcn_version_repository_refresh,
        "lcn_author_data_request_evidence": lcn_author_data_request,
        "dcn_modeling_code_evidence": dcn_modeling_code,
        "drg_somatosensory_mechanism_evidence": drg_somatosensory_mechanism,
        "human_dcn_targeting_design_evidence": human_dcn_targeting_design,
        "formal_navigation_provenance_audit": formal_navigation_provenance,
        "navigation_shifted_field_gate_audit": navigation_shifted_field_gate,
        "rat_dn_anatomy_asset_audit": rat_dn_anatomy_asset,
        "ratlas_crossmodal_pc_proxy_audit": ratlas_crossmodal_pc_proxy,
        "fischer_ratlas_registration_feasibility_audit": fischer_ratlas_registration,
        "whs_purkinje_spatial_proxy_audit": whs_purkinje_spatial_proxy,
        "whs_rat_pv_histology_audit": whs_rat_pv_histology,
        "whs_v4_coordinate_reprocessing_pilot": whs_v4_coordinate_pilot,
        "whs_v4_section_mapping_audit": whs_v4_section_mapping,
        "whs_v4_multi_animal_pv_audit": whs_v4_multi_animal_pv,
        "purkinje_identity_open_data_audit": purkinje_identity_open_data,
        "skull_vibration_control_evidence": skull_vibration_control,
        "clean_mouse_access_recovery_evidence": clean_mouse_access_recovery,
        "deaf_motor_control_evidence": deaf_motor_control,
        "vestibular_coablation_evidence": vestibular_coablation,
        "vestibular_specific_control_design_evidence": vestibular_specific_control_design,
        "nociceptive_fiber_control_evidence": nociceptive_fiber_control,
        "direct_dn_repository_audit": direct_dn_repository_audit,
    }
    (OUTPUT_ROOT / "dn_tus_mechanism_identifiability.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps({"status": payload["status"], "identified_mechanisms": identified, "row_count": len(rows)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
