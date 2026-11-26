import json
from pathlib import Path

from dn_sca_tus import cli


def test_common_input_control_cli_reports_valid_scientific_failure(tmp_path: Path, capsys):
    exit_code = cli.main(
        ["research", "audit-pc-dn-common-input-controls", "--output-dir", str(tmp_path)]
    )
    output = json.loads(capsys.readouterr().out)
    payload = json.loads((tmp_path / "common_input_control_audit.json").read_text())
    assert exit_code == 0
    assert output["status"] == "invalid_control_duration_mismatch"
    assert payload["model_decision"]["formal_candidate_promotion_allowed"] is False
