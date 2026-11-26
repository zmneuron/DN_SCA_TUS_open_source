import json
from pathlib import Path

from dn_sca_tus import cli


def test_corrected_common_input_cli_reports_valid_failure(tmp_path: Path, capsys):
    exit_code = cli.main(
        ["research", "audit-pc-dn-common-input-controls-corrected", "--output-dir", str(tmp_path)]
    )
    output = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert output["status"] == "failed_signed_specificity_time_and_topology_indistinguishable"
    payload = json.loads((tmp_path / "common_input_control_audit.json").read_text())
    assert payload["input_validity"]["duration_matches"] is True
