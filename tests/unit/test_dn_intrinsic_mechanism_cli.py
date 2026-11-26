import json
from pathlib import Path

from dn_sca_tus import cli


def test_dn_intrinsic_mechanism_cli_writes_audited_evidence(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-dn-intrinsic-mechanisms", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    payload = json.loads((tmp_path / "dn_intrinsic_mechanism_evidence.json").read_text())
    assert exit_code == 0
    assert output["status"] == "dn_cn_direct_recording_network_inhibition_prior_available_without_ultrasound"
    assert payload["source"]["ultrasound_recording"] is False
    assert payload["mechanism_decision"]["formal_candidate_promotion_allowed"] is False
    assert (tmp_path / "dcn_synchrony_event_metrics.csv").is_file()
