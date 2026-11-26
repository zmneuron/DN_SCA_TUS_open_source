import json

from dn_sca_tus.cli import main


def test_whs_v4_coordinate_pilot_cli(tmp_path, capsys):
    returncode = main(
        ["research", "audit-whs-v4-coordinate-pilot", "--output-dir", str(tmp_path)]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == "v2_nutil_coordinate_formula_reproduced_but_v4_nonlinear_reprocessing_and_purkinje_identity_unvalidated"
    assert payload["gates"]["v2_linear_coordinate_formula_reproduced"] is True
    assert payload["gates"]["v4_full_reprocessing_allowed"] is False
    assert payload["gates"]["direct_DN_parameter_optimization_allowed"] is False
    assert (tmp_path / "whs_v4_coordinate_reprocessing_pilot.json").is_file()
