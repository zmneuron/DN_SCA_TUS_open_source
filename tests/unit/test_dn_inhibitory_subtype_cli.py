import json
import stat
from pathlib import Path

from dn_sca_tus import cli


def test_dn_inhibitory_subtype_cli_writes_cell_level_fail_closed_pack(tmp_path: Path, capsys):
    exit_code = cli.main(
        [
            "research",
            "audit-dn-inhibitory-subtypes",
            "--output-dir",
            str(tmp_path),
        ]
    )
    output = json.loads(capsys.readouterr().out)
    evidence_path = tmp_path / "dn_inhibitory_subtype_evidence.json"
    audit_path = tmp_path / "download_attempt_audit.json"
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    assert exit_code == 0
    assert output["status"] == "normal_subtype_cell_level_identity_available_disease_projection_function_and_tus_data_absent"
    assert evidence["evidence_gates"]["normal_subtype_cell_level_matrix_available"] is True
    assert evidence["evidence_gates"]["normal_v2_sca_bridge_build_allowed"] is False
    assert evidence["evidence_gates"]["direct_dn_tus_calibration_allowed"] is False
    assert audit_path.is_file()
    assert stat.S_IMODE(evidence_path.stat().st_mode) == 0o444
    assert stat.S_IMODE(audit_path.stat().st_mode) == 0o444
