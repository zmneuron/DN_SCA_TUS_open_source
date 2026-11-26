from scripts.research.build_direct_vs_sensory_control_evidence import build_evidence


def test_open_human_control_data_reproduces_auditory_ambiguity_without_unlocking_dn():
    evidence = build_evidence()
    trend = evidence["radboud_reproducible_analysis"]["trend_interpretation"]
    assert evidence["status"] == "open_human_auditory_control_data_verified_somatosensory_and_direct_dn_gaps_persist"
    assert trend["tus_suppressed_against_baseline_in_experiment_i"] is True
    assert trend["active_control_also_suppressed_against_baseline"] is True
    assert trend["sound_sham_also_suppressed_against_baseline"] is True
    assert trend["tus_separable_from_active_control"] is False
    assert trend["tus_separable_from_sound_sham"] is False
    assert evidence["evidence_gates"]["open_direct_dn_ultrasound_dataset_count"] == 0
    assert evidence["evidence_gates"]["direct_dn_optimization_allowed"] is False


def test_somatosensory_repository_reference_contains_software_not_result_tables():
    evidence = build_evidence()
    audit = evidence["zenodo_repository_audit"]
    assert audit["license"] == "cc-by-4.0"
    assert audit["resource_type"] == "software"
    assert audit["contains_experiment_result_tables"] is False
    assert evidence["evidence_gates"]["open_trial_level_somatosensory_only_result_dataset_count"] == 0
