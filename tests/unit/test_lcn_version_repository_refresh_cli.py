import json

from dn_sca_tus.cli import main


def test_lcn_version_repository_refresh_cli(tmp_path, capsys):
    returncode = main(
        [
            "research",
            "audit-lcn-version-repository-refresh",
            "--output-dir",
            str(tmp_path),
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert returncode == 0
    assert payload["status"] == "dual_preprint_versions_verified_no_formal_publication_or_open_raw_EEG_repository"
    assert payload["gates"]["verified_open_raw_EEG_repository_count"] == 0
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert (tmp_path / "lcn_version_repository_refresh_evidence.json").is_file()
