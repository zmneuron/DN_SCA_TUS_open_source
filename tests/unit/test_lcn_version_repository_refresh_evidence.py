from scripts.research.build_lcn_version_repository_refresh_evidence import build_evidence


def test_lcn_refresh_verifies_dual_preprints_without_formal_publication():
    payload = build_evidence()
    gates = payload["gates"]
    assert gates["biorxiv_v1_metadata_verified"] is True
    assert gates["research_square_v1_metadata_verified"] is True
    assert gates["same_title_verified"] is True
    assert gates["same_author_order_verified"] is True
    assert gates["dual_preprint_versions_verified"] is True
    assert gates["formal_publication_found"] is False
    assert gates["biorxiv_published_relation_available"] is False
    assert gates["crossref_relation_available"] is False


def test_lcn_refresh_separates_verified_zero_results_from_query_errors():
    payload = build_evidence()
    gates = payload["gates"]
    assert gates["datacite_verified_zero_results"] is True
    assert gates["dandi_verified_zero_results"] is True
    assert gates["dryad_verified_zero_results"] is True
    assert gates["github_repository_verified_zero_results"] is True
    assert gates["github_issue_verified_zero_results"] is True
    assert gates["zenodo_query_completed"] is False
    assert gates["zenodo_error_not_zero"] is True
    assert gates["figshare_query_completed"] is False
    assert gates["figshare_error_not_zero"] is True


def test_lcn_refresh_does_not_open_direct_dn_mechanism_gates():
    payload = build_evidence()
    gates = payload["gates"]
    assert gates["verified_open_raw_EEG_repository_count"] == 0
    assert gates["direct_LCN_or_DN_recording_available"] is False
    assert gates["auditory_route_excluded"] is False
    assert gates["somatosensory_route_excluded"] is False
    assert gates["parameter_transfer_to_DN_protocol_allowed"] is False
    assert gates["direct_DN_optimization_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False
