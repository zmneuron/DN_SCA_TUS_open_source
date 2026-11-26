import json
from pathlib import Path

from dn_sca_tus import cli


def test_sca1_dcn_coarse_identity_cli(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-sca1-dcn-coarse-identity", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert output["status"] == "disease_dcn_coarse_transcript_identity_available_without_projection_defined_subtypes"
    assert (tmp_path / "sca1_dcn_coarse_identity_evidence.json").is_file()
