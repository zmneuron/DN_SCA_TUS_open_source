import json
from pathlib import Path

from dn_sca_tus import cli


def test_s1_pom_bidirectional_access_cli_reports_empty_repository(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-s1-pom-bidirectional-access", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    written = json.loads((tmp_path / "s1_pom_bidirectional_access_evidence.json").read_text(encoding="utf-8"))
    assert exit_code == 0
    assert output["formal_study"]["asset_count"] == 0
    assert written["evidence_gates"]["open_animal_S1_POm_bidirectional_raw_data_available"] is False
    assert written["evidence_gates"]["formal_candidate_promotion_allowed"] is False
