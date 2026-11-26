import json
from pathlib import Path

from dn_sca_tus import cli


def test_sca1_metadata_correction_cli(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-sca1-metadata-correction", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert output["status"] == "author_corrected_h5ad_genotype_mapping_supported_table_s1_count_columns_unreliable"
    assert (tmp_path / "sca1_metadata_correction_evidence.json").is_file()
