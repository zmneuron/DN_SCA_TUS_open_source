import json
from pathlib import Path

from dn_sca_tus import cli


def test_full_network_timing_cli_preserves_scientific_block(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-full-network-timing", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    payload = json.loads((tmp_path / "full_network_timing_audit.json").read_text())
    assert exit_code == 0
    assert output["status"] == "passed_event_locked_timing_but_signed_pc_dn_incompatible"
    assert payload["model_decision"]["signed_normal_pc_to_dn_inhibitory_timing_compatible"] is False
    assert payload["model_decision"]["formal_candidate_promotion_allowed"] is False
