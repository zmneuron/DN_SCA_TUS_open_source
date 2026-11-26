import json

from dn_sca_tus.cli import main


def test_navigation_shifted_field_cli(tmp_path, capsys):
    returncode = main(
        ["research", "audit-navigation-shifted-fields", "--output-dir", str(tmp_path)]
    )
    payload = json.loads(capsys.readouterr().out)
    assert returncode == 0
    assert payload["status"] == "formal_navigation_shifted_field_file_hash_recompute_and_solver_provenance_gate_enforced"
    assert payload["gates"]["navigation_shifted_field_gate_fail_closed"] is True
    assert payload["gates"]["current_real_rat_DN_shifted_field_manifest_available"] is False
    assert (tmp_path / "navigation_shifted_field_gate_audit.json").is_file()
