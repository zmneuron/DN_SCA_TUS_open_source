from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest


def test_engineering_backbone_runs_condition_and_reports_manifest_mismatch(tmp_path):
    runner = FullNetworkRunner(build_default_manifest(), seed=5, strict=False)
    receipt = runner.run("H_sham", duration_ms=5.0, output=tmp_path / "receipt.json")
    assert receipt.condition == "H_sham"
    assert receipt.dynamic_backend_cells == 1454
    assert receipt.manifest_total_cells == 2576
    assert receipt.backend_status.startswith("engineering_backbone")
    assert receipt.evidence_label == "engineering"
    assert (tmp_path / "receipt.json").exists()


def test_strict_mode_blocks_until_dynamic_backend_matches_manifest():
    runner = FullNetworkRunner(build_default_manifest(), strict=True)
    try:
        runner.run("D_sham", duration_ms=1.0)
    except RuntimeError as exc:
        assert "dynamic backend" in str(exc)
    else:
        raise AssertionError("strict mode unexpectedly accepted the 1454-cell backend")
