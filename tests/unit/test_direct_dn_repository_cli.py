import json

from dn_sca_tus.cli import main


def test_direct_dn_repository_cli_stays_fail_closed(tmp_path, capsys):
    returncode = main(
        ["research", "audit-direct-dn-repositories", "--output-dir", str(tmp_path)]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == (
        "real_mouse_lcn_targeted_lifu_with_downstream_mep_but_no_direct_dn_cellular_repository_data"
    )
    assert payload["gates"]["real_mouse_lcn_targeting_reported"] is True
    assert payload["gates"]["hydrophone_field_measurement_reported"] is True
    assert payload["gates"]["downstream_mep_time_series_reported"] is True
    assert payload["gates"]["direct_lcn_neuron_recording_available"] is False
    assert payload["gates"]["direct_DN_subtype_response_available"] is False
    assert payload["gates"]["animal_level_raw_mep_available"] is False
    assert payload["gates"]["trial_level_raw_mep_available"] is False
    assert payload["gates"]["figshare_member_files_verified"] is False
    assert payload["repository_audit"]["verified_direct_dn_cellular_repository_count"] == 0
    assert payload["repository_audit"]["openneuro_error_not_zero"] is True
    assert payload["repository_audit"]["zenodo_error_not_zero"] is True
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert payload["gates"]["formal_candidate_promotion_allowed"] is False
    assert (tmp_path / "direct_dn_repository_audit.json").is_file()
