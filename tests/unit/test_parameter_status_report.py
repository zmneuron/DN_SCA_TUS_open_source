import json

from scripts.research.build_parameter_status_report import build
from scripts.research.verify_parameter_status_report import verify


def test_parameter_status_report_preserves_engineering_boundary(tmp_path):
    folder = tmp_path / "parameter_status"
    build(folder)
    result = verify(folder)
    payload = json.loads((folder / "parameter_status.json").read_text(encoding="utf-8"))
    assert all(result["checks"].values())
    assert payload["decisions"]["SCA"].startswith("Revise")
    assert payload["real_samples"] == 0
    assert payload["biological_validation"] is False
