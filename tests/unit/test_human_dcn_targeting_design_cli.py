import json

from dn_sca_tus.cli import main


def test_human_dcn_targeting_design_cli(tmp_path, capsys):
    returncode = main(
        [
            "research",
            "audit-human-dcn-targeting-design",
            "--output-dir",
            str(tmp_path),
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert returncode == 0
    assert payload["status"] == "human_template_DCN_targeting_and_EEG_artifact_constraints_without_open_acoustic_fields"
    assert payload["gates"]["navigation_misalignment_sensitivity_declared"] is True
    assert payload["gates"]["formal_rat_DN_acoustic_use_allowed"] is False
    assert (tmp_path / "human_dcn_targeting_design_evidence.json").is_file()
    assert (tmp_path / "human_dcn_transducer_design_constraints.csv").is_file()
    assert (tmp_path / "human_dcn_navigation_constraints.json").is_file()
