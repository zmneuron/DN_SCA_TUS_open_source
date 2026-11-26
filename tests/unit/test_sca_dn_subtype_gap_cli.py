import json
from pathlib import Path

from dn_sca_tus import cli


def test_sca_dn_subtype_gap_cli_rebuilds_fail_closed_evidence(tmp_path: Path, capsys):
    exit_code = cli.main(
        ["research", "audit-sca-dn-subtype-gap", "--output-dir", str(tmp_path)]
    )
    output = json.loads(capsys.readouterr().out)
    payload = json.loads((tmp_path / "sca_dn_subtype_gap_evidence.json").read_text())
    assert exit_code == 0
    assert output["status"] == "normal_pc_dcn_raw_network_constraint_available_disease_subtype_gap_persists"
    assert payload["evidence_gates"]["normal_pc_dcn_time_scale_constraint_available"] is True
    assert payload["evidence_gates"]["normal_v2_sca_bridge_build_allowed"] is False
