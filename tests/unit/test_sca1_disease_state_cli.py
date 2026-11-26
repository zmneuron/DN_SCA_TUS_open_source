import json
from pathlib import Path

from dn_sca_tus import cli


def test_sca1_disease_state_cli_writes_evidence(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-sca1-disease-state", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert output["status"] == "public_sca1_cerebellum_expression_prior_available_without_dn_resolution_or_tus"
    assert (tmp_path / "sca1_disease_state_evidence.json").is_file()
    assert (tmp_path / "sca1_prespecified_gene_effects.csv").is_file()
