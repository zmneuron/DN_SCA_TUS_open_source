import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_cerebellar_protocol_resolution_is_visible_in_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    audit = readiness["cerebellar_protocol_resolution_audit"]
    assert audit["gates"]["version_history_hash_resolved"] is True
    assert audit["gates"]["candidate_system_publication_found"] is True
    assert audit["gates"]["explicit_dataset_publication_link_verified"] is False
    assert audit["gates"]["candidate_publication_parameter_transfer_allowed"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
