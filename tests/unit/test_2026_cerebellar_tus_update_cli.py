import json
from pathlib import Path

from dn_sca_tus import cli


def test_2026_cerebellar_tus_update_cli(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-2026-cerebellar-tus-update", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert output["status"] == "2026_cerebellar_tus_network_competitor_evidence_available_without_direct_dn_recording"
    assert (tmp_path / "cerebellar_tus_2026_update_evidence.json").is_file()
