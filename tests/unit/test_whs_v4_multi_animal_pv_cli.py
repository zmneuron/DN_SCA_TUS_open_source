import json

from dn_sca_tus.cli import main


def test_whs_v4_multi_animal_pv_cli(tmp_path, capsys):
    returncode = main(
        ["research", "audit-whs-v4-multi-animal-pv", "--output-dir", str(tmp_path)]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == "four_animal_whs_v4_pv_object_center_trends_available_without_purkinje_identity"
    assert payload["gates"]["four_animal_projection_complete"] is True
    assert payload["gates"]["direct_DN_parameter_optimization_allowed"] is False
    assert (tmp_path / "whs_v4_multi_animal_pv_audit.json").is_file()
    assert (tmp_path / "whs_v4_pv_animal_summary.csv").is_file()
    assert (tmp_path / "whs_v4_pv_label_counts_by_animal.csv").is_file()
    assert (tmp_path / "whs_v2_to_v4_label_transitions_by_animal.csv").is_file()
    assert (tmp_path / "whs_v4_pv_section_qc.csv").is_file()
    assert (tmp_path / "whs_v4_pv_leave_one_animal_out.csv").is_file()
