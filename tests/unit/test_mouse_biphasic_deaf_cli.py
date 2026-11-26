import json
from pathlib import Path

from dn_sca_tus import cli


def test_mouse_biphasic_deaf_cli_stays_fail_closed(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-mouse-biphasic-deaf-controls", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    written = json.loads((tmp_path / "mouse_biphasic_and_deaf_control_evidence.json").read_text(encoding="utf-8"))
    assert exit_code == 0
    assert output["status"] == "animal_biphasic_and_deaf_auditory_control_trends_available_without_DN_somatosensory_or_formal_raw_fit"
    assert written["evidence_gates"]["direct_DN_optimization_allowed"] is False
    assert written["evidence_gates"]["formal_candidate_promotion_allowed"] is False
