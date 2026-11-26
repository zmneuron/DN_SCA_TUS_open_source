import json
from pathlib import Path

import h5py


ROOT = Path(__file__).resolve().parents[2]


def test_v54_fixture_fields_use_atlas_pc_region_and_preserve_failed_convergence():
    runtime = ROOT / "research/kwave_runtime/ratlas_lh_3d"
    convergence = json.loads((runtime / "ratlas_lh_3d_convergence_report.json").read_text())
    assert convergence["passed"] is False
    assert set(convergence["failures"]) == {
        "dn_p50_not_converged",
        "focal_volume_not_converged",
        "focus_centroid_not_converged",
    }
    for factor in (12, 10, 8):
        with h5py.File(runtime / f"ratlas_lh_3d_factor{factor}_fixture.h5", "r") as handle:
            metadata = json.loads(handle.attrs["anatomy_metadata_json"])
            assert metadata["pc_proxy_evidence"] == "atlas_region_proxy_not_purkinje_cell_layer"
            assert metadata["pc_region_label_ids"] == [4, 5]
            assert handle["masks/pc_proxy"][:].any()
            assert bool(handle.attrs["formal_use_allowed"]) is False


def test_pre_v54_kwave_fields_are_explicitly_stale_for_pc_analysis():
    manifest = json.loads(
        (ROOT / "research/kwave_runtime/ratlas_lh_3d/implementation_manifest.json").read_text()
    )
    assert manifest["scientific_result"]["kwave_v54_pc_proxy_run_available"] is False
    assert manifest["scientific_result"]["fixture_convergence_passed"] is False
    for name in ("ratlas_lh_3d_kwave_factor12.h5", "ratlas_lh_3d_kwave_factor12_v2.h5"):
        assert manifest["artifacts"][name]["status"] == "legacy_pre_v54_pc_shell_not_valid_for_current_pc_proxy"
