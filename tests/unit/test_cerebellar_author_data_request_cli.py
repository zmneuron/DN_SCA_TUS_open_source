import json

from dn_sca_tus.cli import main


def test_cerebellar_author_data_request_cli(tmp_path, capsys):
    returncode = main(
        [
            "research",
            "audit-cerebellar-author-data-request",
            "--output-dir",
            str(tmp_path),
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert returncode == 0
    assert payload["status"] == "author_contact_and_version_lineage_resolved_but_raw_data_not_obtained"
    assert payload["gates"]["request_sent"] is False
    assert payload["gates"]["direct_DN_optimization_allowed"] is False
    assert (tmp_path / "cerebellar_author_data_request_evidence.json").is_file()
