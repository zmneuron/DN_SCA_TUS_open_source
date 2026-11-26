import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_dcn_code_priors_do_not_open_biological_gates():
    readiness = json.loads((ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text())
    identifiability = json.loads((ROOT / "research/open_data_v5_goal/derived/dn_tus_mechanism_identifiability.json").read_text())
    evidence = readiness["dcn_modeling_code_evidence"]
    assert evidence["gates"]["concrete_dcn_code_parameters_available"] is True
    assert evidence["gates"]["raw_direct_DN_ultrasound_traces_available"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
    assert identifiability["identified_mechanisms"] == []
    assert identifiability["dcn_modeling_code_evidence"]["status"] == evidence["status"]
    for relative, expected in evidence["frozen_project_hashes"].items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected

