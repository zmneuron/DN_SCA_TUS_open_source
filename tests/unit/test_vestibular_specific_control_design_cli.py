import json

from dn_sca_tus.cli import main


def test_vestibular_specific_control_design_cli_stays_fail_closed(tmp_path, capsys):
    returncode = main(
        [
            "research",
            "audit-vestibular-specific-control-design",
            "--output-dir",
            str(tmp_path),
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == (
        "auditory_intact_otoconia_deficient_models_support_future_control_design_without_ultrasound_response_data"
    )
    assert payload["gates"]["auditory_intact_otoconia_deficient_model_supported"] is True
    assert payload["gates"]["otoconia_deficiency_is_complete_vestibular_ablation"] is False
    assert payload["gates"]["protocol_matched_ultrasound_control_available"] is False
    assert payload["gates"]["animal_level_ultrasound_records_available"] is False
    assert payload["gates"]["auditory_vs_vestibular_effect_separable_now"] is False
    assert payload["gates"]["future_vestibular_specific_control_design_supported"] is True
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert payload["gates"]["formal_candidate_promotion_allowed"] is False
    assert (tmp_path / "vestibular_specific_control_design_evidence.json").is_file()
