import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_direct_dn_repository_audit_is_visible_without_opening_readiness():
    readiness = json.loads(
        (
            ROOT
            / "results/open_data_dn_tus_hypothesis_v1/n10_paired/open_data_hypothesis_v1_readiness.json"
        ).read_text()
    )
    evidence = readiness["direct_dn_repository_audit"]
    assert evidence["gates"]["real_mouse_lcn_targeting_reported"] is True
    assert evidence["gates"]["hydrophone_field_measurement_reported"] is True
    assert evidence["gates"]["downstream_mep_time_series_reported"] is True
    assert evidence["gates"]["direct_lcn_neuron_recording_available"] is False
    assert evidence["gates"]["direct_DN_subtype_response_available"] is False
    assert evidence["gates"]["animal_level_raw_mep_available"] is False
    assert evidence["repository_audit"]["verified_direct_dn_cellular_repository_count"] == 0
    assert readiness["direct_dn_optimization_allowed"] is False
    assert readiness["formal_candidate_ready"] is False
