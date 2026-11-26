import json

from dn_sca_tus.cli import main


def test_deaf_motor_control_cli_stays_fail_closed(tmp_path, capsys):
    returncode = main(
        ["research", "audit-deaf-motor-control", "--output-dir", str(tmp_path)]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == (
        "dual_genetic_deaf_and_smoothed_envelope_motor_trends_available_without_raw_EMG_ABR_or_non_auditory_exclusion"
    )
    assert payload["gates"]["two_independent_genetic_deaf_models_reported"] is True
    assert payload["gates"]["peripheral_auditory_necessity_excluded_for_reported_motor_design"] is True
    assert payload["gates"]["animal_level_raw_records_available"] is False
    assert payload["gates"]["somatosensory_route_excluded"] is False
    assert payload["gates"]["vestibular_route_excluded"] is False
    assert payload["gates"]["direct_neural_target_identified"] is False
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert payload["contact_audit"]["email_conflict_present"] is True
    assert payload["contact_audit"]["request_sent"] is False
    assert (tmp_path / "deaf_motor_control_evidence.json").is_file()
