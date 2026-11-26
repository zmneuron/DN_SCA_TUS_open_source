import json
from pathlib import Path

from dn_sca_tus import cli


def test_direct_cellular_mechanism_cli_reports_partial_piezo2_support(tmp_path: Path, capsys):
    exit_code = cli.main(["research", "audit-direct-cellular-mechanism", "--output-dir", str(tmp_path)])
    output = json.loads(capsys.readouterr().out)
    payload = json.loads((tmp_path / "direct_cellular_mechanism_evidence.json").read_text())
    assert exit_code == 0
    assert output["status"] == "open_peripheral_cellular_piezo2_blockade_supports_partial_direct_mechanism_without_dn_data"
    assert payload["source"]["direct_dn_recording"] is False
    assert payload["mechanism_decision"]["piezo2_independent_residual_excitation_supported"] is True
    assert payload["mechanism_decision"]["formal_candidate_promotion_allowed"] is False
