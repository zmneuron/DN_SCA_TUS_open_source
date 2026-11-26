import json
from pathlib import Path

from dn_sca_tus import cli


def test_dn_ahp_gaba_cli_writes_evidence(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-dn-ahp-gaba-mechanisms", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert output["status"] == "cc_by_dcn_inhibition_rebound_threshold_prior_available_without_ultrasound"
    assert (tmp_path / "dn_ahp_gaba_mechanism_evidence.json").is_file()
