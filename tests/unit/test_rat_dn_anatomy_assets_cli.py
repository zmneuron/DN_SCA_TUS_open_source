import json

from dn_sca_tus.cli import main


def test_rat_dn_anatomy_assets_cli(tmp_path, capsys):
    returncode = main(["research", "audit-rat-dn-anatomy-assets", "--output-dir", str(tmp_path)])
    payload = json.loads(capsys.readouterr().out)
    assert returncode == 0
    assert payload["status"] == "open_fischer344_deep_cerebellar_nuclei_prior_verified_without_subject_specific_acoustic_registration"
    assert payload["gates"]["research_dn_atlas_prior_available"] is True
    assert payload["gates"]["formal_registered_dn_pc_masks_available"] is False
    assert (tmp_path / "rat_dn_anatomy_asset_audit.json").is_file()
