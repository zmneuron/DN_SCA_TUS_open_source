import json

from scripts.research.audit_pc_dn_source_silencing import build_audit
from scripts.research.run_pc_dn_source_silencing import CONTRACT, load_and_verify_contract


def test_source_silencing_contract_hashes_and_only_expected_override():
    contract = load_and_verify_contract()
    condition = contract["paired_conditions"]["source_silenced"]
    assert condition["pc_to_dn_e_weight"] == 0.0
    assert condition["only_allowed_sim_param_override"] == "w__purkinje_to_dn_excitatory_glutamatergic"
    assert json.loads(CONTRACT.read_text())["status"] == "frozen_before_intervention_execution"


def test_source_silencing_passes_model_rate_gate_without_unlocking_tus():
    audit = build_audit()
    assert audit["status"] == "passed_model_rate_causality_with_burst_destabilization_and_unidentified_timing"
    assert audit["primary_causal_result"]["passed"] is True
    assert audit["primary_causal_result"]["positive_seed_count"] == 10
    assert audit["mechanistic_interpretation"]["burst_destabilization_detected"] is True
    assert audit["mechanistic_interpretation"]["pc_pause_timing_modulation_identified"] is False
    assert audit["model_decision"]["direct_dn_optimization_allowed"] is False
    assert audit["model_decision"]["formal_candidate_promotion_allowed"] is False
