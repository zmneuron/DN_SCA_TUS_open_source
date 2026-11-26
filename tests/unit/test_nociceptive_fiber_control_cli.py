import json

from dn_sca_tus.cli import main


def test_nociceptive_fiber_control_cli_stays_fail_closed(tmp_path, capsys):
    returncode = main(
        [
            "research",
            "audit-nociceptive-fiber-control",
            "--output-dir",
            str(tmp_path),
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == (
        "abstract_level_nociceptive_fiber_selectivity_reported_without_full_methods_raw_data_or_dn_transfer"
    )
    assert payload["gates"]["abstract_level_selective_nociceptive_inhibition_reported"] is True
    assert payload["gates"]["motor_and_nonpain_behavior_sparing_reported"] is True
    assert payload["gates"]["parameters_iteratively_adjusted"] is True
    assert payload["gates"]["preregistered_parameter_window_verified"] is False
    assert payload["gates"]["complete_methods_retrieved"] is False
    assert payload["gates"]["animal_level_raw_records_available"] is False
    assert payload["gates"]["protocol_matched_somatosensory_only_control_available"] is False
    assert payload["gates"]["all_somatosensory_routes_excluded"] is False
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert payload["gates"]["formal_candidate_promotion_allowed"] is False
    assert payload["access_audit"]["complete_full_text_retrieved"] is False
    assert (tmp_path / "nociceptive_fiber_control_evidence.json").is_file()
