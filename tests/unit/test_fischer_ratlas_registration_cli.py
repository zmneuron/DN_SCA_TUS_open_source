import json

from dn_sca_tus.cli import main


def test_fischer_ratlas_registration_cli_reports_retained_negative_result(tmp_path, capsys):
    returncode = main(
        ["research", "audit-fischer-ratlas-registration", "--output-dir", str(tmp_path)]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == "fischer_to_ratlas_mask_affine_feasible_but_dn_pc_spatial_identifiability_failed"
    assert payload["gates"]["brain_mask_affine_registration_feasible"] is True
    assert payload["gates"]["dn_pc_region_spatial_identifiability_passed"] is False
    assert payload["gates"]["direct_DN_parameter_optimization_allowed"] is False
    assert (tmp_path / "fischer_ratlas_registration_feasibility_audit.json").is_file()
