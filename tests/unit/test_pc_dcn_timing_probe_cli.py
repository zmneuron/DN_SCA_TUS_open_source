import json
from pathlib import Path

from dn_sca_tus import cli


def test_pc_dcn_timing_probe_cli_reports_scientific_failure_as_valid_audit(tmp_path: Path, capsys):
    exit_code = cli.main(
        ["research", "audit-pc-dcn-timing-probe", "--output-dir", str(tmp_path)]
    )
    output = json.loads(capsys.readouterr().out)
    payload = json.loads((tmp_path / "pc_dcn_timing_probe_audit.json").read_text())
    assert exit_code == 0
    assert output["status"] == "failed_primary_event_locked_gate_gross_rate_suppression_only"
    assert payload["primary_gate_passed"] is False
    assert payload["model_decision"]["parameter_retuning_allowed"] is False
    assert payload["model_decision"]["formal_candidate_promotion_allowed"] is False
