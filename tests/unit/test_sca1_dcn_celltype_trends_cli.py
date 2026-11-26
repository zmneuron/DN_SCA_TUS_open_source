import json
from pathlib import Path

from dn_sca_tus import cli


def test_v26_trend_cli_writes_evidence_pack(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-sca1-dcn-celltype-trends", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert output["status"] == (
        "restricted_publisher_sca1_dcn_age_dependent_expression_trends_available_without_animal_pseudobulk_or_tus"
    )
    assert (tmp_path / "sca1_dcn_celltype_trend_evidence.json").is_file()
