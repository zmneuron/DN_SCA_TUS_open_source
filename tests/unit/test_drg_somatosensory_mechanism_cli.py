import json

from dn_sca_tus.cli import main


def test_drg_somatosensory_mechanism_cli(tmp_path, capsys):
    returncode = main(
        [
            "research",
            "audit-drg-somatosensory-mechanism",
            "--output-dir",
            str(tmp_path),
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert returncode == 0
    assert payload["status"] == "open_cell_level_DRG_somatosensory_mechanism_with_corrected_GEO_and_no_DN_transfer"
    assert payload["gates"]["corrected_GSE275643_verified"] is True
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert (tmp_path / "drg_somatosensory_mechanism_evidence.json").is_file()
    assert (tmp_path / "drg_cell_metadata_join.csv").is_file()
    assert (tmp_path / "drg_subtype_response_counts.csv").is_file()
