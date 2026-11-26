import json

from dn_sca_tus.cli import main


def test_formal_navigation_provenance_cli(tmp_path, capsys):
    returncode = main(
        [
            "research",
            "audit-formal-navigation-provenance",
            "--output-dir",
            str(tmp_path),
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert returncode == 0
    assert payload["status"] == "formal_navigation_summary_gate_superseded_by_file_backed_v52"
    assert payload["gates"]["formal_navigation_provenance_gate_fail_closed"] is True
    assert payload["gates"]["current_formal_DN_navigation_provenance_available"] is False
    assert (tmp_path / "formal_navigation_provenance_audit.json").is_file()
