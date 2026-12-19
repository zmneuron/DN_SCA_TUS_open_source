from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest


def test_canonical_backend_runs_condition_and_reports_manifest_identity(tmp_path):
    runner = FullNetworkRunner(build_default_manifest(), seed=5, strict=False)
    receipt = runner.run("H_sham", duration_ms=5.0, output=tmp_path / "receipt.json")
    assert receipt.condition == "H_sham"
    assert receipt.dynamic_backend_cells == 2576
    assert receipt.manifest_total_cells == 2576
    assert receipt.backend_status == "canonical"
    assert receipt.evidence_label == "engineering"
    assert (tmp_path / "receipt.json").exists()


def test_strict_mode_accepts_matching_dynamic_backend():
    runner = FullNetworkRunner(build_default_manifest(), strict=True)
    receipt = runner.run("D_sham", duration_ms=1.0)
    assert receipt.backend_status == "canonical"
    assert receipt.dynamic_backend_cells == receipt.manifest_total_cells == 2576
