import json
from pathlib import Path

from dn_sca_tus import cli


def test_sca_tus_bridge_cli_writes_fail_closed_gate(tmp_path: Path, capsys):
    exit_code = cli.main(
        [
            "research",
            "audit-sca-tus-bridge",
            "--output-dir",
            str(tmp_path),
        ]
    )
    output = json.loads(capsys.readouterr().out)
    gate = json.loads((tmp_path / "sca_dn_tus_state_bridge_gate.json").read_text())
    assert exit_code == 0
    assert output["status"] == "blocked_incompatible_disease_and_dn_tus_scaffolds"
    assert gate["bridge_gates"]["state_dependent_tus_mechanism_matrix_allowed"] is False
    assert (tmp_path / "sca_dn_tus_state_bridge_requirements.md").is_file()
