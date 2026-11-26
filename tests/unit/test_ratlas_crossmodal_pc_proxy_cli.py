import json

from dn_sca_tus.cli import main


def test_ratlas_crossmodal_pc_proxy_cli(tmp_path, capsys):
    returncode = main(["research", "audit-ratlas-crossmodal-pc-proxy", "--output-dir", str(tmp_path)])
    payload = json.loads(capsys.readouterr().out)
    assert returncode == 0
    assert payload["status"] == "licensed_ratlas_mri_microct_geometry_and_cerebellar_pc_region_proxy_verified_without_hu_or_dn_registration"
    assert payload["gates"]["research_pc_offtarget_region_proxy_available"] is True
    assert payload["gates"]["formal_registered_dn_pc_masks_available"] is False
    assert (tmp_path / "ratlas_crossmodal_pc_proxy_audit.json").is_file()
