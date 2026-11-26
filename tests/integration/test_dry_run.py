from pathlib import Path

import pytest

from dn_sca_tus.config import RunSpec
from dn_sca_tus.simulation import run_model


@pytest.mark.parametrize(
    "model_id",
    ["mainline.normal", "mainline.normal_v2_candidate", "mainline.sca", "mainline.healthy_tus", "mainline.sca_tus_overlay"],
)
def test_mainline_dry_run_is_independent(tmp_path: Path, model_id: str):
    payload = run_model(RunSpec(model_id=model_id, output_dir=tmp_path, dry_run=True))
    run_dir = Path(payload["run_dir"])
    assert payload["status"] == "dry-run"
    assert (run_dir / "resolved_config.yaml").is_file()
    assert (run_dir / "provenance.json").is_file()
    assert str(run_dir).startswith(str(tmp_path))
