from scripts.research.build_cerebellar_author_data_request_evidence import build_evidence


def test_author_request_resolves_lineage_without_claiming_data_access():
    payload = build_evidence()
    gates = payload["gates"]
    assert gates["same_study_family_supported"] is True
    assert gates["same_animal_or_trial_records_verified"] is False
    assert gates["corresponding_author_email_verified"] is True
    assert gates["author_request_draft_available"] is True
    assert gates["request_sent"] is False
    assert gates["raw_data_received"] is False
    assert gates["reusable_raw_data_license_verified"] is False
    assert gates["direct_DN_subtype_response_available"] is False
    assert gates["parameter_transfer_to_DN_protocol_allowed"] is False
    assert gates["direct_DN_optimization_allowed"] is False


def test_access_errors_are_not_misclassified_as_zero_results():
    audit = build_evidence()["repository_and_access_audit"]
    assert audit["verified_exact_public_raw_repository_count"] == 0
    assert audit["biorxiv_access_status"] == "cloudflare_403_not_interpreted_as_no_supplement"
    assert audit["ieee_access_status"] == "http_418_not_interpreted_as_no_fulltext"
    assert audit["figshare_access_status"] == "http_403_not_interpreted_as_zero_results"
    assert audit["zenodo_author_query_status"] == "http_400_not_interpreted_as_zero_results"
