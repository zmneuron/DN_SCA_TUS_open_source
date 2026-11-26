import pytest

from scripts.research.build_purkinje_identity_open_data_audit import build_audit


@pytest.fixture(scope="module")
def audit():
    return build_audit()


def test_no_candidate_satisfies_adult_rat_soma_layer_upgrade_contract(audit):
    payload, candidates = audit

    assert payload["search_date"] == "2026-08-02"
    assert payload["candidate_count"] == 5
    assert payload["upgrade_eligible_candidate_count"] == 0
    assert all(candidate["upgrade_eligible"] is False for candidate in candidates)
    assert payload["gates"]["open_adult_rat_purkinje_soma_layer_truth_available"] is False


def test_neuromorpho_asset_is_one_valid_morphology_prior_only(audit):
    payload, candidates = audit
    neuromorpho = payload["source_audits"]["neuromorpho_rat_purkinje"]
    swc = neuromorpho["swc_audit"]
    candidate = next(row for row in candidates if row["candidate_id"] == "neuromorpho_861_alxP")

    assert neuromorpho["api_result_count"] == 497
    assert neuromorpho["adult_soma_3d_result_count"] == 1
    assert neuromorpho["adult_soma_3d_neuron_ids"] == [861]
    assert neuromorpho["cc_by_4_license_verified"] is True
    assert swc["node_count"] == 13875
    assert swc["soma_node_count"] == 3
    assert swc["dendrite_node_count"] == 13872
    assert swc["parent_reference_complete"] is True
    assert swc["near_planar_morphology"] is True
    assert candidate["permitted_use"] == "research morphology prior only"
    assert candidate["upgrade_eligible"] is False


def test_pv_subtype_evidence_blocks_identity_relabeling(audit):
    payload, _ = audit
    pv = payload["source_audits"]["pv_subtype_constraint"]

    assert pv["abstract_states_pv_subpopulation"] is True
    assert pv["abstract_states_high_low_expression"] is True
    assert payload["gates"]["v60_pv_objects_may_be_reclassified_as_purkinje"] is False


def test_paper_figures_and_request_only_data_remain_fail_closed(audit):
    payload, _ = audit
    aged = payload["source_audits"]["aged_rat_calbindin"]
    vpa = payload["source_audits"]["vpa_rat_calbindin"]
    gates = payload["gates"]

    assert aged["pmc_open_access_api_error"] is True
    assert aged["open_raw_images"] is False
    assert aged["open_soma_annotations"] is False
    assert vpa["oa_license_cc_by"] is True
    assert vpa["full_dataset_on_reasonable_request"] is True
    assert vpa["open_representative_figure"] is True
    assert vpa["open_raw_images"] is False
    assert gates["purkinje_specific_identity_available"] is False
    assert gates["purkinje_soma_layer_mask_available"] is False
    assert gates["direct_DN_parameter_optimization_allowed"] is False
    assert gates["formal_candidate_promotion_allowed"] is False

