from scripts.research.build_dn_tus_data_availability_gate import build_gate


def test_data_availability_gate_rejects_metadata_tier_a_as_formal_evidence():
    payload = build_gate()
    assert payload["metadata_tier_a_candidate_count"] >= 1
    assert payload["verified_direct_dn_ultrasound_source_count"] == 0
    assert payload["direct_dn_optimization_allowed"] is False
    assert payload["formal_calibration_allowed"] is False


def test_data_availability_gate_tracks_public_raw_and_aggregate_sources():
    payload = build_gate()
    assert payload["source_count"] >= 8
    assert payload["public_raw_source_count"] >= 5
    assert payload["aggregate_only_source_count"] >= 3
    assert payload["next_data_request"]["priority_source"] == "10.21203/rs.3.rs-8129088/v1"


def test_data_availability_gate_separates_acoustic_and_disease_data_from_direct_dn_evidence():
    payload = build_gate()
    dimensions = payload["evidence_dimensions"]
    assert dimensions["rat_skull_acoustic_propagation_prior"].startswith("aggregate_real_data")
    assert dimensions["cerebellar_nuclei_disease_state"] == "public_real_source_data_available"
    assert dimensions["direct_dn_ultrasound"] == "absent"
    assert dimensions["registered_dn_selective_3d_acoustic_field"] == "absent"
    assert dimensions["disease_animal_tus_efficacy"] == "absent"
    assert payload["formal_registered_dn_acoustic_field_available"] is False
    assert payload["formal_sca_tus_efficacy_data_available"] is False
