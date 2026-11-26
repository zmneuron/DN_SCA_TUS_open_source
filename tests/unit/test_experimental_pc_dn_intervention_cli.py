import json
from pathlib import Path

from dn_sca_tus import cli


def test_experimental_pc_dn_intervention_cli_reports_aggregate_only_evidence(tmp_path: Path, capsys):
    exit_code = cli.main(
        ["research", "audit-experimental-pc-dn-intervention", "--output-dir", str(tmp_path)]
    )
    output = json.loads(capsys.readouterr().out)
    payload = json.loads((tmp_path / "experimental_pc_dn_intervention_evidence.json").read_text())
    assert exit_code == 0
    assert output["status"] == "experimental_pc_dn_aggregate_mechanism_available_raw_event_data_absent"
    assert payload["aggregate_evidence_gates"]["open_trial_level_pc_dn_dataset_count"] == 0
    assert payload["model_decision"]["direct_dn_ultrasound_demonstrated"] is False
    assert (tmp_path / "candidate_studies.csv").is_file()
    assert (tmp_path / "download_attempt_audit.json").is_file()
    assert (tmp_path / "minimum_experimental_data_contract.json").is_file()
