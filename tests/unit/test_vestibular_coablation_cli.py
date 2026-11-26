import json

from dn_sca_tus.cli import main


def test_vestibular_coablation_cli_stays_fail_closed(tmp_path, capsys):
    returncode = main(
        ["research", "audit-vestibular-coablation", "--output-dir", str(tmp_path)]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == (
        "vestibular_coablation_invalidates_pure_auditory_interpretation_and_otolith_ultrasound_remains_unisolated_competitor"
    )
    assert payload["gates"]["clean_mouse_cochlear_ablation_verified"] is True
    assert payload["gates"]["clean_mouse_utricular_ablation_verified"] is True
    assert payload["gates"]["vestibulomotor_phenotype_supported"] is True
    assert payload["gates"]["pure_auditory_ablation_design"] is False
    assert payload["gates"]["auditory_vs_vestibular_effect_separable"] is False
    assert payload["gates"]["ultrasound_can_activate_otolith_organs"] is True
    assert payload["gates"]["animal_level_ultrasound_vestibular_raw_data_available"] is False
    assert payload["gates"]["vestibular_route_excluded"] is False
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert payload["gates"]["formal_candidate_promotion_allowed"] is False
    assert (tmp_path / "vestibular_coablation_evidence.json").is_file()
