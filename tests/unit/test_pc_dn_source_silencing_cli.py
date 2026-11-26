import json
from pathlib import Path

from dn_sca_tus import cli


def test_source_silencing_cli_reports_model_only_causal_pass(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-pc-dn-source-silencing", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    payload = json.loads((tmp_path / "source_silencing_audit.json").read_text())
    assert exit_code == 0
    assert output["primary_causal_result"]["passed"] is True
    assert payload["model_decision"]["experimental_pc_dn_causality_demonstrated"] is False
