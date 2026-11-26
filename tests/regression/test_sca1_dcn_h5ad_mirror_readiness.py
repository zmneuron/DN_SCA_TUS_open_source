import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_v27_official_download_supersedes_mirror_search_and_remains_fail_closed():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    evidence = readiness["sca1_dcn_h5ad_mirror_search_evidence"]
    assert evidence["status"] == "official_gse246183_h5ad_downloaded_no_mirror_required"
    assert evidence["scientific_decision"]["full_expression_matrix_downloaded"] is True
    assert evidence["scientific_decision"]["animal_pseudobulk_replication_available"] is True
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
