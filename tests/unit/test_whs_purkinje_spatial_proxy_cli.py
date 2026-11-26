import json

from dn_sca_tus.cli import main


def test_whs_purkinje_spatial_proxy_cli(tmp_path, capsys):
    returncode = main(
        ["research", "audit-whs-purkinje-spatial-proxy", "--output-dir", str(tmp_path)]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == "whs_molecular_layer_research_proxy_spatially_separates_transferred_dn_but_is_not_purkinje_layer"
    assert payload["gates"]["research_dn_molecular_layer_spatial_separation_passed"] is True
    assert payload["gates"]["explicit_purkinje_cell_layer_mask_available"] is False
    assert payload["gates"]["direct_DN_parameter_optimization_allowed"] is False
    assert (tmp_path / "whs_purkinje_spatial_proxy_audit.json").is_file()
