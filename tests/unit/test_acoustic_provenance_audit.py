from scripts.research.audit_acoustic_provenance import build


def test_acoustic_prior_remains_metadata_only(tmp_path):
    receipt = build(tmp_path)
    assert receipt["evidence_label"] == "engineering_measured_field_prior"
    assert receipt["biological_validation"] is False
    assert receipt["network_runs"] == 0
    assert receipt["manifest_boundary"]["direct_route_pressure_pa"] is None
    assert receipt["manifest_boundary"]["direct_route_evidence_tier"] == "pending"
    assert receipt["prior"]["center_frequency_mhz"] == 0.48
    assert receipt["prior"]["nominal_frequency_mhz"] == 0.5
    assert (tmp_path / "receipt.json").is_file()
    assert (tmp_path / "REPORT_zh.md").is_file()
