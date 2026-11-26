import json

from dn_sca_tus.cli import main


def test_clean_mouse_access_recovery_cli_stays_fail_closed(tmp_path, capsys):
    returncode = main(
        [
            "research",
            "audit-clean-mouse-access-recovery",
            "--output-dir",
            str(tmp_path),
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == (
        "paper_declared_public_clean_mouse_data_currently_not_anonymously_retrievable_request_not_sent"
    )
    assert payload["gates"]["paper_declares_public_OSF_data_and_code"] is True
    assert payload["gates"]["published_deaf_control_design_verified"] is True
    assert payload["gates"]["vestibular_coablation_present"] is True
    assert payload["gates"]["pure_auditory_ablation_design"] is False
    assert payload["gates"]["auditory_vs_vestibular_effect_separable"] is False
    assert payload["gates"]["anonymous_OSF_raw_data_downloaded"] is False
    assert payload["gates"]["animal_level_raw_records_available"] is False
    assert payload["gates"]["request_sent"] is False
    assert payload["gates"]["somatosensory_or_non_auditory_route_isolated"] is False
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert payload["gates"]["formal_candidate_promotion_allowed"] is False
    assert (tmp_path / "clean_mouse_access_recovery_evidence.json").is_file()
