import json
from pathlib import Path

from dn_sca_tus import cli


def test_direct_vs_sensory_control_cli_reports_open_human_data_without_dn_unlock(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-direct-vs-sensory-controls", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    payload = json.loads((tmp_path / "direct_vs_sensory_control_evidence.json").read_text())
    assert exit_code == 0
    assert output["status"] == "open_human_auditory_control_data_verified_somatosensory_and_direct_dn_gaps_persist"
    assert payload["download_audit"]["raw_trial_level_data_present"] is True
    assert payload["download_audit"]["direct_dn_recording_present"] is False
    assert payload["evidence_gates"]["auditory_excluded"] is False
    assert (tmp_path / "candidate_studies.csv").is_file()
    assert (tmp_path / "radboud_reproducible_analysis.json").is_file()
