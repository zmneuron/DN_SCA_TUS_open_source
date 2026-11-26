import json

from dn_sca_tus.cli import main


def test_skull_vibration_control_cli_stays_fail_closed(tmp_path, capsys):
    returncode = main(
        ["research", "audit-skull-vibration-control", "--output-dir", str(tmp_path)]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == (
        "animal_mechanical_vibration_competitor_weakened_without_direct_or_sensory_pathway_identification"
    )
    assert payload["gates"]["animal_mechanical_vibration_control_available"] is True
    assert payload["gates"]["actuator_motor_response_lower_than_FUS"] is True
    assert payload["gates"]["auditory_pathway_isolated"] is False
    assert payload["gates"]["somatosensory_pathway_isolated"] is False
    assert payload["gates"]["direct_neural_route_identified"] is False
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert payload["gates"]["formal_candidate_promotion_allowed"] is False
    assert (tmp_path / "skull_vibration_control_evidence.json").is_file()
