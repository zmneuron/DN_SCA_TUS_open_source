import json

from dn_sca_tus.cli import main


def test_s1_pom_final_access_cli(tmp_path, capsys):
    returncode = main(
        [
            "research",
            "audit-s1-pom-final-access",
            "--output-dir",
            str(tmp_path),
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert returncode == 0
    assert payload["status"] == "final_S1_POm_bidirectional_tactile_study_with_official_supplement_but_invalid_empty_DANDI"
    assert payload["gates"]["DANDI_001877_valid_nonzero_assets_available"] is False
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert (tmp_path / "s1_pom_final_access_evidence.json").is_file()
