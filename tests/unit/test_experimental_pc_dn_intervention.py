from pathlib import Path

from scripts.research.build_experimental_pc_dn_intervention_evidence import (
    FORBIDDEN_FULLTEXT_ASSETS,
    SOURCE_ROOT,
    build_evidence,
)


def test_aggregate_experimental_pathway_support_does_not_allow_parameter_fit():
    evidence, download_audit, minimum_contract = build_evidence()
    assert evidence["status"] == "experimental_pc_dn_aggregate_mechanism_available_raw_event_data_absent"
    assert evidence["aggregate_evidence_gates"]["experimental_pc_activation_suppresses_cn_supported"] is True
    assert evidence["aggregate_evidence_gates"]["open_trial_level_pc_dn_dataset_count"] == 0
    assert evidence["v17_model_concordance"]["gross_rate_direction_qualitatively_concordant"] is True
    assert evidence["v17_model_concordance"]["source_silencing_effect_magnitude_calibration_allowed"] is False
    assert evidence["model_decision"]["raw_parameter_fit_allowed"] is False
    assert evidence["model_decision"]["direct_dn_optimization_allowed"] is False
    assert download_audit["open_trial_level_dataset_count"] == 0
    assert "animal_id" in minimum_contract["required_fields"]
    assert "raw_spike_times" in minimum_contract["required_fields"]


def test_non_redistributable_full_text_is_not_retained():
    for relative in FORBIDDEN_FULLTEXT_ASSETS:
        assert not (SOURCE_ROOT / Path(relative)).exists()
