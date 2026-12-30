from pathlib import Path

from scripts.research.audit_public_sca1_constraints import build


def test_public_sca1_audit_keeps_active_profile_neutral(tmp_path):
    receipt = build(tmp_path)
    assert receipt["active_disease_profile"] == "SCA_unspecified"
    assert receipt["model_animal_count"] == 0
    assert receipt["network_runs"] == 0
    assert receipt["biological_validation"] is False
    assert receipt["public_datasets"]["dcn_GSE246183"]["age_grid_weeks"] == [5, 12, 18, 24, 30]
    assert len(receipt["source_records"]) == 5
    assert receipt["trend_index"]["row_count"] == 42
    assert receipt["trend_index"]["direction_reversal_genes"] == [
        "Best1", "Gabrb2", "Gabrd", "Hcn4", "Kcnn1", "Trpc6",
    ]
    assert (tmp_path / "receipt.json").is_file()
    assert (tmp_path / "REPORT_zh.md").is_file()


def test_public_sca1_report_is_explicitly_nonfunctional(tmp_path):
    receipt = build(tmp_path)
    blocked = "\n".join(receipt["blocked_use"])
    assert "conductance" in blocked
    assert "ultrasound" in blocked
    assert "projection-defined DN_E" in blocked
    assert "SCA1" in blocked
