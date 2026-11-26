import json
from pathlib import Path

from dn_sca_tus import cli


def test_sca1_dcn_access_cli_writes_audit(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-sca1-dcn-cell-resolved-access", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert output["status"] == "sca1_dcn_cell_resolved_matrix_downloaded_raw_counts_verified"
    assert (tmp_path / "sca1_dcn_cell_resolved_access_evidence.json").is_file()
