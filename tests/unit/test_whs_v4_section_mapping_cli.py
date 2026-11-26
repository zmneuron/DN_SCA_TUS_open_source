import json

from dn_sca_tus.cli import main


def test_whs_v4_section_mapping_cli(tmp_path, capsys):
    returncode = main(
        ["research", "audit-whs-v4-section-mapping", "--output-dir", str(tmp_path)]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == "cross_animal_v4_section_mapping_and_single_section_pv_trend_pilot_validated_without_purkinje_identity"
    assert payload["gates"]["cross_animal_section_mapping_validated"] is True
    assert payload["gates"]["single_section_v4_pv_spatial_trend_available"] is True
    assert payload["gates"]["direct_DN_parameter_optimization_allowed"] is False
    assert (tmp_path / "whs_v4_section_mapping_audit.json").is_file()
    assert (tmp_path / "rat25205_s026_to_s103_whs_v4_label_counts.csv").is_file()
    assert (tmp_path / "rat25205_s026_to_s103_whs_v4_object_center_label_counts.csv").is_file()
