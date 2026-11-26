#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / "research/open_data_v10_sca_state_hypotheses/derived/sca_dn_tus_state_bridge_gate.json"
REQUIRED_DN_CLASSES = {
    "dn_excitatory_glutamatergic",
    "dn_inhibitory_local",
    "dn_inhibitory_nucleo_olivary",
}
STATE_MODELS = {
    "regularized_rhythmic_ataxia": "research.sca_state_regularized_ataxia_v1",
    "pause_prone_sca1": "research.sca_state_pause_prone_sca1_v1",
}
PROTOCOLS = (
    ROOT / "assets/protocols/dn_tus/mechanistic_v3/enhancement_direct_fast_v3.json",
    ROOT / "assets/protocols/dn_tus/mechanistic_v3/suppression_local_or_tonic_v3.json",
    ROOT / "assets/protocols/dn_tus/mechanistic_v3/biphasic_enhancement_then_post_suppression_v3.json",
)
SUBTYPE_EVIDENCE_PATH = ROOT / "research/open_data_v11_dn_inhibitory_subtypes/derived/dn_inhibitory_subtype_evidence.json"
SUBTYPE_DOWNLOAD_AUDIT_PATH = ROOT / "research/open_data_v11_dn_inhibitory_subtypes/metadata/download_attempt_audit.json"
DISEASE_GAP_EVIDENCE_PATH = ROOT / "research/open_data_v12_sca_dn_subtypes/derived/sca_dn_subtype_gap_evidence.json"
PC_DCN_TIMING_AUDIT_PATH = ROOT / "research/open_data_v13_pc_dcn_timing/derived/pc_dcn_timing_probe_audit.json"
FULL_NETWORK_TIMING_AUDIT_PATH = ROOT / "research/open_data_v14_full_network_timing/derived/full_network_timing_audit.json"
COMMON_INPUT_CONTROL_AUDIT_PATH = ROOT / "research/open_data_v15_pc_dn_common_input_controls/derived/common_input_control_audit.json"
CORRECTED_COMMON_INPUT_CONTROL_AUDIT_PATH = ROOT / "research/open_data_v16_pc_dn_common_input_controls_corrected/derived/common_input_control_audit.json"
PC_DN_SOURCE_SILENCING_AUDIT_PATH = ROOT / "research/open_data_v17_pc_dn_source_silencing/derived/source_silencing_audit.json"
EXPERIMENTAL_PC_DN_INTERVENTION_PATH = ROOT / "research/open_data_v18_experimental_pc_dn_intervention/derived/experimental_pc_dn_intervention_evidence.json"
DIRECT_VS_SENSORY_CONTROL_PATH = ROOT / "research/open_data_v19_direct_vs_sensory_controls/derived/direct_vs_sensory_control_evidence.json"
ANIMAL_OBUS_PSD_PATH = ROOT / "research/open_data_v20_animal_ultrasound_electrophysiology/derived/animal_obus_psd_evidence.json"
DIRECT_CELLULAR_MECHANISM_PATH = ROOT / "research/open_data_v21_direct_cellular_mechanisms/derived/direct_cellular_mechanism_evidence.json"
DN_INTRINSIC_MECHANISM_PATH = ROOT / "research/open_data_v22_dn_intrinsic_inhibitory_mechanisms/derived/dn_intrinsic_mechanism_evidence.json"
DN_AHP_GABA_MECHANISM_PATH = ROOT / "research/open_data_v23_dn_ahp_gaba_mechanisms/derived/dn_ahp_gaba_mechanism_evidence.json"
SCA1_DISEASE_STATE_PATH = ROOT / "research/open_data_v24_sca1_disease_state/derived/sca1_disease_state_evidence.json"
SCA1_DCN_CELL_RESOLVED_ACCESS_PATH = ROOT / "research/open_data_v25_sca1_cell_resolved/derived/sca1_dcn_cell_resolved_access_evidence.json"
SCA1_DCN_CELLTYPE_TRENDS_PATH = ROOT / "research/open_data_v26_sca1_dcn_celltype_trends/derived/sca1_dcn_celltype_trend_evidence.json"
SCA1_DCN_H5AD_MIRROR_SEARCH_PATH = ROOT / "research/open_data_v27_sca1_dcn_h5ad_mirror_search/derived/sca1_dcn_h5ad_mirror_search_evidence.json"
SCA1_DCN_ANIMAL_PSEUDOBULK_PATH = ROOT / "research/open_data_v28_sca1_dcn_animal_pseudobulk/derived/sca1_dcn_animal_pseudobulk_evidence.json"
CEREBELLAR_TUS_2026_UPDATE_PATH = ROOT / "research/open_data_v29_2026_cerebellar_tus_update/derived/cerebellar_tus_2026_update_evidence.json"
SCA1_METADATA_CORRECTION_PATH = ROOT / "research/open_data_v30_sca1_metadata_correction/derived/sca1_metadata_correction_evidence.json"
SCA1_DCN_COARSE_IDENTITY_PATH = ROOT / "research/open_data_v31_sca1_dcn_coarse_identity/derived/sca1_dcn_coarse_identity_evidence.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_yaml(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def parameter_keys(path: Path) -> set[str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return set(payload.get("params", payload.get("parameters", {})))


def load_json(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def build_gate() -> dict[str, Any]:
    registry_path = ROOT / "model_registry.yaml"
    registry = load_yaml(registry_path)["models"]
    normal_v2 = registry["research.open_data_dn_tus_hypothesis_v1"]
    normal_v2_config_path = ROOT / normal_v2["configuration"]
    normal_v2_parameter_path = ROOT / normal_v2["parameters"]
    normal_v2_config = load_yaml(normal_v2_config_path)
    subtype_evidence = load_json(SUBTYPE_EVIDENCE_PATH)
    subtype_download_audit = load_json(SUBTYPE_DOWNLOAD_AUDIT_PATH)
    disease_gap_evidence = load_json(DISEASE_GAP_EVIDENCE_PATH)
    pc_dcn_timing_audit = load_json(PC_DCN_TIMING_AUDIT_PATH)
    full_network_timing_audit = load_json(FULL_NETWORK_TIMING_AUDIT_PATH)
    common_input_control_audit = load_json(COMMON_INPUT_CONTROL_AUDIT_PATH)
    corrected_common_input_control_audit = load_json(CORRECTED_COMMON_INPUT_CONTROL_AUDIT_PATH)
    pc_dn_source_silencing_audit = load_json(PC_DN_SOURCE_SILENCING_AUDIT_PATH)
    experimental_pc_dn_intervention = load_json(EXPERIMENTAL_PC_DN_INTERVENTION_PATH)
    direct_vs_sensory_control = load_json(DIRECT_VS_SENSORY_CONTROL_PATH)
    animal_obus_psd = load_json(ANIMAL_OBUS_PSD_PATH)
    direct_cellular_mechanism = load_json(DIRECT_CELLULAR_MECHANISM_PATH)
    dn_intrinsic_mechanism = load_json(DN_INTRINSIC_MECHANISM_PATH)
    dn_ahp_gaba_mechanism = load_json(DN_AHP_GABA_MECHANISM_PATH)
    sca1_disease_state = load_json(SCA1_DISEASE_STATE_PATH)
    sca1_dcn_cell_resolved_access = load_json(SCA1_DCN_CELL_RESOLVED_ACCESS_PATH)
    sca1_dcn_celltype_trends = load_json(SCA1_DCN_CELLTYPE_TRENDS_PATH)
    sca1_dcn_h5ad_mirror_search = load_json(SCA1_DCN_H5AD_MIRROR_SEARCH_PATH)
    sca1_dcn_animal_pseudobulk = load_json(SCA1_DCN_ANIMAL_PSEUDOBULK_PATH)
    cerebellar_tus_2026_update = load_json(CEREBELLAR_TUS_2026_UPDATE_PATH)
    sca1_metadata_correction = load_json(SCA1_METADATA_CORRECTION_PATH)
    sca1_dcn_coarse_identity = load_json(SCA1_DCN_COARSE_IDENTITY_PATH)
    protocol_cell_types = set()
    for protocol_path in PROTOCOLS:
        protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
        protocol_cell_types.update(protocol.get("channel_assets", {}))
    state_rows = []
    for state_id, model_id in STATE_MODELS.items():
        entry = registry[model_id]
        config_path = ROOT / entry["configuration"]
        parameter_path = ROOT / entry["parameters"]
        config = load_yaml(config_path)
        cell_types = set(config.get("cell_types", {}))
        missing_classes = sorted(REQUIRED_DN_CLASSES - cell_types)
        legacy_classes = sorted(cell_types - set(normal_v2_config.get("cell_types", {})))
        missing_parameter_keys = sorted(
            key
            for key in parameter_keys(normal_v2_parameter_path) - parameter_keys(parameter_path)
            if any(token in key for token in ("dn_inhibitory_local", "dn_inhibitory_nucleo_olivary"))
        )
        protocol_compatible = not missing_classes and protocol_cell_types <= cell_types
        state_rows.append(
            {
                "state_id": state_id,
                "model_id": model_id,
                "configuration": entry["configuration"],
                "scaffold": entry["scaffold"],
                "parameters": entry["parameters"],
                "dn_cell_classes": sorted(cell_types & ({"dn_excitatory_glutamatergic", "dn_inhibitory_gabaergic"} | REQUIRED_DN_CLASSES)),
                "missing_required_dn_classes": missing_classes,
                "legacy_unmapped_dn_classes": [name for name in legacy_classes if name.startswith("dn_inhibitory")],
                "missing_subtype_parameter_keys": missing_parameter_keys,
                "protocol_cell_assets_supported": protocol_compatible,
                "zero_ultrasound_normal_v2_equivalence_demonstrated": False,
                "state_dependent_tus_run_allowed": False,
            }
        )
    source_paths = [registry_path, normal_v2_config_path, normal_v2_parameter_path, *PROTOCOLS]
    if SUBTYPE_EVIDENCE_PATH.is_file():
        source_paths.append(SUBTYPE_EVIDENCE_PATH)
    if SUBTYPE_DOWNLOAD_AUDIT_PATH.is_file():
        source_paths.append(SUBTYPE_DOWNLOAD_AUDIT_PATH)
    if DISEASE_GAP_EVIDENCE_PATH.is_file():
        source_paths.append(DISEASE_GAP_EVIDENCE_PATH)
    if PC_DCN_TIMING_AUDIT_PATH.is_file():
        source_paths.append(PC_DCN_TIMING_AUDIT_PATH)
    if FULL_NETWORK_TIMING_AUDIT_PATH.is_file():
        source_paths.append(FULL_NETWORK_TIMING_AUDIT_PATH)
    if COMMON_INPUT_CONTROL_AUDIT_PATH.is_file():
        source_paths.append(COMMON_INPUT_CONTROL_AUDIT_PATH)
    if CORRECTED_COMMON_INPUT_CONTROL_AUDIT_PATH.is_file():
        source_paths.append(CORRECTED_COMMON_INPUT_CONTROL_AUDIT_PATH)
    if PC_DN_SOURCE_SILENCING_AUDIT_PATH.is_file():
        source_paths.append(PC_DN_SOURCE_SILENCING_AUDIT_PATH)
    for row in state_rows:
        source_paths.extend((ROOT / row["configuration"], ROOT / row["parameters"]))
    unique_paths = list(dict.fromkeys(source_paths))
    return {
        "schema_version": 1,
        "generated_date": "2026-07-31",
        "status": "blocked_incompatible_disease_and_dn_tus_scaffolds",
        "target_tus_model": "research.open_data_dn_tus_hypothesis_v1",
        "required_dn_classes": sorted(REQUIRED_DN_CLASSES),
        "protocol_cell_types": sorted(protocol_cell_types),
        "subtype_evidence": {
            "asset": str(SUBTYPE_EVIDENCE_PATH.relative_to(ROOT)),
            "status": subtype_evidence.get("status") if subtype_evidence else "missing",
            "dn_i_no_identity_prior_available": bool(
                subtype_evidence and subtype_evidence.get("evidence_gates", {}).get("dn_i_no_identity_prior_available")
            ),
            "dn_i_no_projection_identity_formally_verified": bool(
                subtype_evidence and subtype_evidence.get("evidence_gates", {}).get("dn_i_no_projection_identity_formally_verified")
            ),
            "dn_i_local_unique_identity_prior_available": bool(
                subtype_evidence and subtype_evidence.get("evidence_gates", {}).get("dn_i_local_unique_identity_prior_available")
            ),
            "disease_subtype_parameter_fit_allowed": bool(
                subtype_evidence and subtype_evidence.get("evidence_gates", {}).get("disease_subtype_parameter_fit_allowed")
            ),
            "raw_matrix_analysis_performed": bool(
                subtype_evidence and subtype_evidence.get("raw_data_availability", {}).get("raw_matrix_analyzed")
            ),
            "normal_subtype_cell_level_matrix_available": bool(
                subtype_evidence
                and subtype_evidence.get("evidence_gates", {}).get("normal_subtype_cell_level_matrix_available")
            ),
            "animal_level_subtype_inference_available": False,
            "functional_or_ultrasound_subtype_parameters_available": False,
            "download_audit": str(SUBTYPE_DOWNLOAD_AUDIT_PATH.relative_to(ROOT)),
            "download_audit_status": subtype_download_audit.get("status") if subtype_download_audit else "missing",
        },
        "disease_gap_evidence": {
            "asset": str(DISEASE_GAP_EVIDENCE_PATH.relative_to(ROOT)),
            "status": disease_gap_evidence.get("status") if disease_gap_evidence else "missing",
            "normal_pc_dcn_time_scale_constraint_available": bool(
                disease_gap_evidence
                and disease_gap_evidence.get("evidence_gates", {}).get("normal_pc_dcn_time_scale_constraint_available")
            ),
            "normal_pc_dcn_amplitude_calibration_allowed": bool(
                disease_gap_evidence
                and disease_gap_evidence.get("evidence_gates", {}).get("normal_pc_dcn_amplitude_calibration_allowed")
            ),
            "disease_joint_pc_dn_constraint_available": bool(
                disease_gap_evidence
                and disease_gap_evidence.get("evidence_gates", {}).get("disease_joint_pc_dn_constraint_available")
            ),
            "verified_identity_resolved_sca_dn_inhibitory_subtype_dataset_count": (
                disease_gap_evidence.get("search_audit", {}).get(
                    "verified_identity_resolved_sca_dn_inhibitory_subtype_dataset_count", 0
                )
                if disease_gap_evidence
                else 0
            ),
        },
        "pc_dcn_timing_implementation_audit": {
            "asset": str(PC_DCN_TIMING_AUDIT_PATH.relative_to(ROOT)),
            "status": pc_dcn_timing_audit.get("status") if pc_dcn_timing_audit else "missing",
            "static_sign_and_delay_compatible": bool(
                pc_dcn_timing_audit
                and pc_dcn_timing_audit.get("model_decision", {}).get("static_pc_to_dn_e_sign_and_delay_compatible")
            ),
            "dynamic_0_5ms_compatibility_demonstrated": bool(
                pc_dcn_timing_audit
                and pc_dcn_timing_audit.get("model_decision", {}).get("dynamic_pc_to_dn_e_0_5ms_compatibility_demonstrated")
            ),
            "parameter_retuning_allowed": False,
        },
        "full_network_timing_audit": {
            "asset": str(FULL_NETWORK_TIMING_AUDIT_PATH.relative_to(ROOT)),
            "status": full_network_timing_audit.get("status") if full_network_timing_audit else "missing",
            "event_locked_structure_detected": bool(
                full_network_timing_audit
                and full_network_timing_audit.get("model_decision", {}).get("event_locked_normal_network_structure_detected")
            ),
            "signed_pc_dn_inhibitory_timing_compatible": bool(
                full_network_timing_audit
                and full_network_timing_audit.get("model_decision", {}).get("signed_normal_pc_to_dn_inhibitory_timing_compatible")
            ),
            "direct_dn_ultrasound_demonstrated": False,
            "state_dependent_tus_allowed": False,
        },
        "pc_dn_common_input_control_audit": {
            "asset": str(COMMON_INPUT_CONTROL_AUDIT_PATH.relative_to(ROOT)),
            "status": common_input_control_audit.get("status") if common_input_control_audit else "missing",
            "connection_specific_effect_demonstrated": bool(
                common_input_control_audit
                and common_input_control_audit.get("model_decision", {}).get("connection_specific_pc_dn_effect_demonstrated")
            ),
            "common_network_state_confound_excluded": bool(
                common_input_control_audit
                and common_input_control_audit.get("model_decision", {}).get("common_network_state_confound_excluded")
            ),
            "parameter_retuning_allowed": False,
        },
        "corrected_pc_dn_common_input_control_audit": {
            "asset": str(CORRECTED_COMMON_INPUT_CONTROL_AUDIT_PATH.relative_to(ROOT)),
            "status": corrected_common_input_control_audit.get("status") if corrected_common_input_control_audit else "missing",
            "input_valid": bool(
                corrected_common_input_control_audit
                and corrected_common_input_control_audit.get("input_validity", {}).get("valid_for_scientific_inference")
            ),
            "connection_specific_effect_demonstrated": bool(
                corrected_common_input_control_audit
                and corrected_common_input_control_audit.get("model_decision", {}).get("connection_specific_pc_dn_effect_demonstrated")
            ),
            "common_network_state_confound_excluded": bool(
                corrected_common_input_control_audit
                and corrected_common_input_control_audit.get("model_decision", {}).get("common_network_state_confound_excluded")
            ),
        },
        "pc_dn_source_silencing_audit": {
            "asset": str(PC_DN_SOURCE_SILENCING_AUDIT_PATH.relative_to(ROOT)),
            "status": pc_dn_source_silencing_audit.get("status") if pc_dn_source_silencing_audit else "missing",
            "model_rate_causality_demonstrated": bool(
                pc_dn_source_silencing_audit
                and pc_dn_source_silencing_audit.get("model_decision", {}).get("frozen_model_pc_to_dn_e_inhibitory_rate_causality_demonstrated")
            ),
            "model_burst_stabilization_supported": bool(
                pc_dn_source_silencing_audit
                and pc_dn_source_silencing_audit.get("model_decision", {}).get("frozen_model_pc_to_dn_e_burst_stabilization_supported")
            ),
            "millisecond_signed_timing_identified": False,
            "experimental_causality_demonstrated": False,
        },
        "experimental_pc_dn_intervention_evidence": {
            "source": str(EXPERIMENTAL_PC_DN_INTERVENTION_PATH),
            "status": experimental_pc_dn_intervention.get("status"),
            "aggregate_pc_to_cn_inhibitory_mechanism_supported": bool(
                experimental_pc_dn_intervention.get("model_decision", {}).get(
                    "aggregate_pc_to_cn_inhibitory_mechanism_supported"
                )
            ),
            "open_trial_level_pc_dn_dataset_count": experimental_pc_dn_intervention.get(
                "aggregate_evidence_gates", {}
            ).get("open_trial_level_pc_dn_dataset_count", 0),
            "raw_parameter_fit_allowed": False,
            "effect_on_bridge": "Qualitative experimental pathway direction is supported, but no open trial-level data identify subtype, disease-state or ultrasound-response parameters.",
        },
        "direct_vs_sensory_control_evidence": {
            "source": str(DIRECT_VS_SENSORY_CONTROL_PATH),
            "status": direct_vs_sensory_control.get("status"),
            "open_human_auditory_control_data": bool(
                direct_vs_sensory_control.get("evidence_gates", {}).get(
                    "open_human_direct_vs_auditory_dataset_count"
                )
            ),
            "auditory_excluded_for_dn": False,
            "somatosensory_excluded_for_dn": False,
            "effect_on_bridge": "The human control dataset strengthens confound requirements but supplies no disease, DN-subtype or animal pathway parameter.",
        },
        "animal_obus_psd_evidence": {
            "source": str(ANIMAL_OBUS_PSD_PATH),
            "status": animal_obus_psd.get("status"),
            "animal_cortical_psd_trend_supported": bool(
                animal_obus_psd.get("mechanism_decision", {}).get(
                    "animal_cortical_ultrasound_response_trend_supported"
                )
            ),
            "direct_dn_response_demonstrated": False,
            "effect_on_bridge": "Animal cortical PSD trends do not identify SCA state, DN subtype, direct DN response or sensory-pathway separation.",
        },
        "direct_cellular_mechanism_evidence": {
            "source": str(DIRECT_CELLULAR_MECHANISM_PATH),
            "status": direct_cellular_mechanism.get("status"),
            "piezo2_dependent_peripheral_fus_excitation_supported": bool(
                direct_cellular_mechanism.get("mechanism_decision", {}).get(
                    "piezo2_dependent_peripheral_fus_excitation_supported"
                )
            ),
            "direct_dn_response_demonstrated": False,
            "effect_on_bridge": "Non-DN Piezo2 blockade strengthens a generic mechanosensitive-excitation competitor but cannot bridge disease state or DN subtype response.",
        },
        "dn_intrinsic_mechanism_evidence": {
            "source": str(DN_INTRINSIC_MECHANISM_PATH),
            "status": dn_intrinsic_mechanism.get("status"),
            "pc_synchrony_dependent_dcn_inhibition_supported": bool(
                dn_intrinsic_mechanism.get("mechanism_decision", {}).get(
                    "pc_synchrony_dependent_dcn_inhibition_supported"
                )
            ),
            "direct_dn_ultrasound_response_identified": False,
            "dn_subtype_specific_mechanism_identified": False,
            "effect_on_bridge": "CC0 rat DCN spike trains constrain a normal network-inhibition prior but do not bridge SCA state, DN subtype identity or direct ultrasound response.",
        },
        "dn_ahp_gaba_mechanism_evidence": {
            "source": str(DN_AHP_GABA_MECHANISM_PATH),
            "status": dn_ahp_gaba_mechanism.get("status"),
            "state_dependent_rebound_threshold_supported": bool(
                dn_ahp_gaba_mechanism.get("mechanism_decision", {}).get(
                    "state_dependent_rebound_threshold_supported"
                )
            ),
            "direct_dn_ultrasound_response_identified": False,
            "tonic_gaba_identified": False,
            "effect_on_bridge": "CC-BY aggregate DCN data constrain rebound threshold and state dependence but do not bridge SCA state, DN subtype identity or direct ultrasound response.",
        },
        "sca1_disease_state_evidence": {
            "source": str(SCA1_DISEASE_STATE_PATH),
            "status": sca1_disease_state.get("status"),
            "sca1_cerebellum_disease_state_direction_available": bool(
                sca1_disease_state.get("mechanism_decision", {}).get(
                    "sca1_cerebellum_disease_state_direction_available"
                )
            ),
            "dn_subtype_specific_disease_state_identified": False,
            "functional_current_change_identified": False,
            "effect_on_bridge": "Whole-cerebellum SCA1 expression constrains disease direction but cannot validate a DN subtype state or an SCA TUS response matrix.",
        },
        "sca1_dcn_cell_resolved_access_evidence": {
            "source": str(SCA1_DCN_CELL_RESOLVED_ACCESS_PATH),
            "status": sca1_dcn_cell_resolved_access.get("status"),
            "dcn_dataset_confirmed": bool(
                sca1_dcn_cell_resolved_access.get("mechanism_decision", {}).get(
                    "dcn_disease_state_dataset_confirmed"
                )
            ),
            "dcn_expression_direction_available": False,
            "dn_subtype_specific_disease_state_identified": False,
            "effect_on_bridge": "GSE246183 confirms age-resolved SCA1 and WT DCN nuclei exist, but the full expression matrix is not yet available for analysis; no disease-state DN mechanism is inferred.",
        },
        "sca1_dcn_celltype_trend_evidence": {
            "source": str(SCA1_DCN_CELLTYPE_TRENDS_PATH),
            "status": sca1_dcn_celltype_trends.get("status"),
            "age_dependent_direction_reversal_supported": bool(
                sca1_dcn_celltype_trends.get("mechanism_decision", {}).get(
                    "age_dependent_direction_reversal_supported"
                )
            ),
            "single_shared_sca_parameter_direction_supported": bool(
                sca1_dcn_celltype_trends.get("mechanism_decision", {}).get(
                    "single_shared_sca_parameter_direction_supported"
                )
            ),
            "animal_pseudobulk_replication_available": bool(
                sca1_dcn_celltype_trends.get("mechanism_decision", {}).get(
                    "animal_pseudobulk_replication_available"
                )
            ),
            "formal_unrestricted_evidence_pack_allowed": bool(
                sca1_dcn_celltype_trends.get("source", {}).get(
                    "formal_unrestricted_evidence_pack_allowed"
                )
            ),
            "effect_on_bridge": "Published DCN cell-distribution trends support age-dependent direction reversal, so one shared SCA parameter direction is not supported; they do not provide animal-pseudobulk, functional-current, subtype-resolved or TUS-response evidence.",
        },
        "sca1_dcn_h5ad_mirror_search_evidence": {
            "source": str(SCA1_DCN_H5AD_MIRROR_SEARCH_PATH),
            "status": sca1_dcn_h5ad_mirror_search.get("status"),
            "full_expression_matrix_downloaded": bool(
                sca1_dcn_h5ad_mirror_search.get("scientific_decision", {}).get(
                    "full_expression_matrix_downloaded"
                )
            ),
            "animal_pseudobulk_replication_available": bool(
                sca1_dcn_h5ad_mirror_search.get("scientific_decision", {}).get(
                    "animal_pseudobulk_replication_available"
                )
            ),
            "effect_on_bridge": "The official matrix is now downloaded and hash verified; its availability alone does not establish a functional or subtype-resolved SCA bridge.",
        },
        "sca1_dcn_animal_pseudobulk_evidence": {
            "source": str(SCA1_DCN_ANIMAL_PSEUDOBULK_PATH),
            "status": sca1_dcn_animal_pseudobulk.get("status"),
            "animal_pseudobulk_replication_available": bool(
                sca1_dcn_animal_pseudobulk.get("mechanism_decision", {}).get(
                    "animal_pseudobulk_replication_available"
                )
            ),
            "metadata_conflict_present": bool(
                sca1_dcn_animal_pseudobulk.get("mechanism_decision", {}).get("metadata_conflict_present")
            ),
            "functional_current_change_identified": False,
            "effect_on_bridge": "Animal-level DCN pseudobulk supports age-dependent trend analysis, but metadata conflicts, absent subtype identity and absent functional/TUS measurements keep the bridge closed.",
        },
        "cerebellar_tus_2026_update_evidence": {
            "source": str(CEREBELLAR_TUS_2026_UPDATE_PATH),
            "status": cerebellar_tus_2026_update.get("status"),
            "cerebellar_cortex_route_required_as_competitor": bool(
                cerebellar_tus_2026_update.get("mechanism_decision", {}).get(
                    "cerebellar_cortex_route_required_as_competitor"
                )
            ),
            "direct_dn_ultrasound_response_identified": False,
            "effect_on_bridge": "A 2026 rat study supports PRF-dependent cerebellar network modulation and reports remote hippocampal effects mainly mediated by cerebellar cortex rather than deep nuclei; this strengthens the upstream competitor and does not validate the DN bridge.",
        },
        "sca1_metadata_correction_evidence": {
            "source": str(SCA1_METADATA_CORRECTION_PATH),
            "status": sca1_metadata_correction.get("status"),
            "animal_pseudobulk_primary_mapping_resolved": bool(
                sca1_metadata_correction.get("mechanism_decision", {}).get(
                    "animal_pseudobulk_primary_mapping_resolved"
                )
            ),
            "table_s1_count_composition_claim_allowed": bool(
                sca1_metadata_correction.get("mechanism_decision", {}).get(
                    "table_s1_count_composition_claim_allowed"
                )
            ),
            "effect_on_bridge": "The author correction notebook resolves the two exchanged 30-week labels for animal pseudobulk, while Table S1 cluster counts are excluded from genotype-composition claims. Functional and subtype bridge gates remain unmet.",
        },
        "sca1_dcn_coarse_identity_evidence": {
            "source": str(SCA1_DCN_COARSE_IDENTITY_PATH),
            "status": sca1_dcn_coarse_identity.get("status"),
            "coarse_glutamatergic_group_available": bool(
                sca1_dcn_coarse_identity.get("identifiability", {}).get(
                    "coarse_glutamatergic_compatible_group_available"
                )
            ),
            "coarse_gabaergic_group_available": bool(
                sca1_dcn_coarse_identity.get("identifiability", {}).get(
                    "coarse_gabaergic_compatible_group_available"
                )
            ),
            "three_model_subtype_mapping_identified": bool(
                sca1_dcn_coarse_identity.get("identifiability", {}).get(
                    "three_model_subtype_mapping_identified"
                )
            ),
            "effect_on_bridge": "Disease-state coarse excitatory and inhibitory marker groups are available, but no projection-verified DN_E, DN_I_local or DN_I_NO mapping exists and no animal-level marker outcome passes BH q<=0.05.",
        },
        "state_models": state_rows,
        "bridge_gates": {
            "all_states_have_three_dn_classes": all(not row["missing_required_dn_classes"] for row in state_rows),
            "all_states_have_subtype_parameter_contract": all(not row["missing_subtype_parameter_keys"] for row in state_rows),
            "all_states_support_protocol_cell_assets": all(row["protocol_cell_assets_supported"] for row in state_rows),
            "normal_dn_i_no_identity_prior_sufficient_for_bridge": bool(
                subtype_evidence
                and subtype_evidence.get("evidence_gates", {}).get("dn_i_no_identity_prior_available")
                and not subtype_evidence.get("evidence_gates", {}).get("dn_i_no_projection_identity_formally_verified")
            ) is False,
            "normal_dn_i_local_identity_sufficient_for_bridge": bool(
                subtype_evidence
                and subtype_evidence.get("evidence_gates", {}).get("dn_i_local_unique_identity_prior_available")
            ),
            "disease_subtype_priors_available": bool(
                subtype_evidence
                and subtype_evidence.get("evidence_gates", {}).get("disease_subtype_parameter_fit_allowed")
            ),
            "disease_joint_pc_dn_constraint_available": bool(
                disease_gap_evidence
                and disease_gap_evidence.get("evidence_gates", {}).get("disease_joint_pc_dn_constraint_available")
            ),
            "normal_pc_dcn_dynamic_timing_compatibility": bool(
                pc_dcn_timing_audit
                and pc_dcn_timing_audit.get("model_decision", {}).get("dynamic_pc_to_dn_e_0_5ms_compatibility_demonstrated")
            ),
            "normal_pc_dcn_signed_full_network_timing_compatibility": bool(
                full_network_timing_audit
                and full_network_timing_audit.get("model_decision", {}).get("signed_normal_pc_to_dn_inhibitory_timing_compatible")
            ),
            "normal_pc_dcn_connection_specificity": bool(
                corrected_common_input_control_audit
                and corrected_common_input_control_audit.get("model_decision", {}).get("connection_specific_pc_dn_effect_demonstrated")
            ),
            "zero_ultrasound_equivalence_all_states": False,
            "state_dependent_tus_mechanism_matrix_allowed": False,
            "state_dependent_tus_efficacy_testing_allowed": False,
        },
        "required_bridge_build": [
            "Create separate normal_v2-derived three-class disease scaffolds for regularized/rhythmic ataxia and pause-prone SCA1.",
            "Define DN_E, DN_I_local and DN_I_NO disease perturbations independently; do not split the legacy DN_I population by copying one parameter set.",
            "Pre-register disease perturbations from identity-resolved or cell-type-supported evidence before simulation.",
            "Demonstrate zero-ultrasound spike and state-metric equivalence to each intended disease hypothesis under paired seeds.",
            "Re-run state signature gates for rate, CV2, skewness, long-ISI/pause, burst and NO-to-IO feedback.",
            "Only after bridge gates pass, run non-optimizing enhancement/suppression/biphasic mechanism-direction matrices with direct, sensory and off-focus conditions.",
        ],
        "minimum_new_evidence": [
            "Identity-resolved disease data for the i1/ DN_I_NO candidate, including projection or physiology confirmation rather than a transcriptomic 'likely' annotation.",
            "A local inhibitory identity and disease response for DN_I_local; i2/i3 normal markers alone are not a unique anatomical mapping.",
            "Projection- or physiology-resolved SCA1 cerebellar-nuclei data that separates DN_E, DN_I_local and DN_I_NO; coarse animal-level transcript groups are insufficient.",
            "Disease-state PC, DN_E and inhibitory-subtype joint recordings or equivalent constraints on their coupling.",
            "Functional validation of the animal-level Gabrb2, Kcnn2 and Cacna1g trends before any channel or conductance parameter is fitted.",
        ],
        "forbidden_actions": [
            "Apply normal-v2 DN-TUS protocols directly to legacy single-DN_I disease scaffolds.",
            "Copy legacy DN_I parameters into both DN_I_local and DN_I_NO and call the bridge validated.",
            "Tune disease or ultrasound parameters against desired treatment direction.",
            "Interpret a mechanism-direction simulation as disease efficacy.",
            "Promote a formal DN-TUS candidate.",
        ],
        "evidence_boundary": (
            "GSE160471 supplies a normal inhibitory identity prior only. It does not supply disease-state subtype parameters, "
            "direct DN ultrasound responses, or a validated three-subtype SCA bridge. GSE215336 is rejected as deep-nuclei "
            "inhibitory subtype disease evidence because its reported scope is whole-cerebellum Purkinje/glial nuclei. "
            "The restricted v26 publisher tables support age-dependent DCN expression reversals but cannot be used as unrestricted "
            "formal evidence or as functional animal-level disease parameters."
        ),
        "source_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in unique_paths},
    }


def render_requirements(payload: dict[str, Any]) -> str:
    lines = [
        "# SCA state to DN-TUS normal V2 bridge requirements",
        "",
        f"Generated: {payload['generated_date']}",
        "",
        "## Current decision",
        "",
        "State-dependent DN-TUS mechanism simulation is blocked. Existing disease-state hypotheses use one legacy DN inhibitory population, while the DN-TUS model requires independent DN_I_local and DN_I_NO populations.",
        "",
        "## Failed bridge gates",
        "",
    ]
    lines.extend(f"- {name}: `{passed}`" for name, passed in payload["bridge_gates"].items())
    lines.extend(["", "## Required model construction", ""])
    lines.extend(f"- {item}" for item in payload["required_bridge_build"])
    lines.extend(["", "## Minimum new evidence", ""])
    lines.extend(f"- {item}" for item in payload["minimum_new_evidence"])
    lines.extend(["", "## Forbidden shortcuts", ""])
    lines.extend(f"- {item}" for item in payload["forbidden_actions"])
    lines.extend(
        [
            "",
            "## Promotion boundary",
            "",
            "Passing this bridge would allow only a non-optimizing, hypothesis-only state-dependent mechanism-direction matrix. It would not establish SCA efficacy, direct DN ultrasound causality, acoustic targeting, safety or candidate readiness.",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    payload = build_gate()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    requirements_output = output.with_name("sca_dn_tus_state_bridge_requirements.md")
    requirements_output.write_text(render_requirements(payload), encoding="utf-8")
    print(json.dumps({"output": str(output), "requirements_output": str(requirements_output), "status": payload["status"], "bridge_gates": payload["bridge_gates"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
