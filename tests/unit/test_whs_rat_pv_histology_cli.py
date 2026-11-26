import json

from dn_sca_tus.cli import main


def test_whs_rat_pv_histology_cli(tmp_path, capsys):
    returncode = main(
        ["research", "audit-whs-rat-pv-histology", "--output-dir", str(tmp_path)]
    )
    payload = json.loads(capsys.readouterr().out)

    assert returncode == 0
    assert payload["status"] == "open_rat_pv_histology_and_whs_v4_anchoring_available_but_purkinje_specific_v4_quantification_absent"
    assert payload["gates"]["four_animal_whs_v4_anchoring_available"] is True
    assert payload["gates"]["v2_v4_version_mismatch_detected"] is True
    assert payload["gates"]["purkinje_soma_layer_mask_available"] is False
    assert (tmp_path / "whs_rat_pv_histology_audit.json").is_file()
