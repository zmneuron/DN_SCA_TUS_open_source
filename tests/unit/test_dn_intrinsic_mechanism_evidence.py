from scripts.research.build_dn_intrinsic_mechanism_evidence import build_evidence


def test_cc0_dcn_spike_trains_support_network_inhibition_prior_without_tus_unlock():
    evidence = build_evidence()
    assert evidence["status"] == "dn_cn_direct_recording_network_inhibition_prior_available_without_ultrasound"
    assert evidence["download_audit"]["license"] == "cc-zero"
    assert evidence["download_audit"]["official_md5_manifest_verified"] is True
    assert evidence["aggregate_summary"]["session_count"] == 4
    assert evidence["aggregate_summary"]["all_sessions_negative_synchrony_inhibition_rho"] is True
    assert evidence["mechanism_decision"]["pc_synchrony_dependent_dcn_inhibition_supported"] is True
    assert evidence["mechanism_decision"]["direct_dn_ultrasound_response_identified"] is False
    assert evidence["mechanism_decision"]["direct_dn_optimization_allowed"] is False


def test_dcn_recording_is_not_subtype_or_ionic_current_evidence():
    evidence = build_evidence()
    assert evidence["source"]["cell_type_identity"] == "recorded DCN unit; subtype identity not provided"
    assert evidence["mechanism_decision"]["dcn_intrinsic_ahp_or_tonic_gaba_identified"] is False
    assert evidence["mechanism_decision"]["dn_subtype_specific_mechanism_identified"] is False
