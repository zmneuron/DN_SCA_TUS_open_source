import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_formal_acoustic_provenance_gate_is_visible_in_readiness():
    readiness = json.loads(
        (ROOT / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json").read_text()
    )
    audit = readiness["formal_acoustic_provenance_audit"]
    assert audit["gates"]["opaque_hashes_without_licenses_and_calibration_rejected"] is True
    assert audit["gates"]["complete_formal_acoustic_provenance_structure_accepted"] is True
    assert audit["gates"]["current_formal_DN_acoustic_provenance_available"] is False
    assert audit["gates"]["formal_registered_DN_acoustic_field_available"] is False
    assert readiness["formal_candidate_ready"] is False
    assert readiness["direct_dn_optimization_allowed"] is False
