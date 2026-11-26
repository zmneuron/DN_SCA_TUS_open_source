import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_readiness_embeds_partial_subtype_evidence_but_stays_fail_closed():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text(
            encoding="utf-8"
        )
    )
    subtype = readiness["dn_inhibitory_subtype_evidence"]
    assert subtype["status"] == "normal_subtype_cell_level_identity_available_disease_projection_function_and_tus_data_absent"
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert readiness["sca_tus_efficacy_testing_allowed"] is False
    blockers = " ".join(readiness["blockers"])
    assert "candidate i1/DN_I_NO identity prior" in blockers
    assert "GSE215336" in blockers


def test_identifiability_does_not_upgrade_partial_subtype_prior():
    payload = json.loads(
        (ROOT / "research/open_data_v5_goal/derived/dn_tus_mechanism_identifiability.json").read_text(
            encoding="utf-8"
        )
    )
    subtype = payload["inhibitory_subtype_identifiability"]
    assert subtype["normal_dn_i_no_candidate_identity_prior"] is True
    assert subtype["dn_i_no_projection_identity_formally_verified"] is False
    assert subtype["normal_dn_i_local_unique_identity_prior"] is False
    assert subtype["disease_subtype_parameters_available"] is False
    assert payload["direct_dn_optimization_allowed"] is False
