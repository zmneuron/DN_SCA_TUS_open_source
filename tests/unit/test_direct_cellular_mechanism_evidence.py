from scripts.research.build_direct_cellular_mechanism_evidence import build_evidence


def test_piezo2_blockade_supports_partial_non_dn_fus_mechanism():
    evidence = build_evidence()
    threshold = evidence["source_analysis"]["threshold_analysis"]
    responder = evidence["source_analysis"]["responder_analysis"]
    assert evidence["status"] == "open_peripheral_cellular_piezo2_blockade_supports_partial_direct_mechanism_without_dn_data"
    assert threshold["control_fiber_count"] == 88
    assert threshold["piezo2_perturbed_fiber_count"] == 81
    assert threshold["median_threshold_ratio_perturbed_over_control"] > 2.0
    assert responder["response_fraction_difference"] < 0
    assert evidence["mechanism_decision"]["piezo2_dependent_peripheral_fus_excitation_supported"] is True
    assert evidence["mechanism_decision"]["piezo2_is_sole_fus_mechanism_supported"] is False
    assert evidence["mechanism_decision"]["direct_dn_fast_excitation_identified"] is False
    assert evidence["mechanism_decision"]["direct_dn_optimization_allowed"] is False


def test_source_data_provenance_is_cc_by_and_unlicensed_github_mirror_is_not_retained():
    evidence = build_evidence()
    assert evidence["download_audit"]["license"] == "cc-by-4.0"
    assert evidence["download_audit"]["official_md5_manifest_verified"] is True
    assert evidence["provenance_audit"]["github_license_declared"] is False
    assert evidence["provenance_audit"]["github_archive_retained"] is False
