import json
from pathlib import Path

from dn_sca_tus import cli


def test_sca1_dcn_animal_pseudobulk_cli(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-sca1-dcn-animal-pseudobulk", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert output["status"] == (
        "animal_level_dcn_raw_count_pseudobulk_available_with_metadata_conflict_without_functional_or_tus_evidence"
    )
    assert (tmp_path / "sca1_dcn_animal_pseudobulk_evidence.json").is_file()
