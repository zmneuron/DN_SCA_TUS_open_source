import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_formal_temperature_provenance_gate_is_visible_in_readiness():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    audit = readiness["formal_temperature_provenance_audit"]
    assert audit["gates"]["numeric_temperature_without_provenance_rejected"] is True
    assert audit["gates"]["complete_temperature_provenance_accepted"] is True
    assert audit["gates"]["current_formal_DN_field_temperature_provenance_available"] is False
    assert audit["gates"]["formal_registered_DN_acoustic_field_available"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
