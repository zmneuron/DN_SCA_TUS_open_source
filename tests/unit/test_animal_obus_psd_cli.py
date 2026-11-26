import json
from pathlib import Path

from dn_sca_tus import cli


def test_animal_obus_psd_cli_reports_trend_without_direct_dn_unlock(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-animal-obus-psd", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    payload = json.loads((tmp_path / "animal_obus_psd_evidence.json").read_text())
    assert exit_code == 0
    assert output["status"] == "animal_local_lfp_psd_trend_verified_without_raw_controls_or_dn_recording"
    assert payload["mechanism_decision"]["animal_cortical_ultrasound_response_trend_supported"] is True
    assert payload["mechanism_decision"]["direct_dn_response_demonstrated"] is False
    assert payload["mechanism_decision"]["formal_candidate_promotion_allowed"] is False
    assert (tmp_path / "animal_obus_psd_recording_metrics.csv").is_file()
