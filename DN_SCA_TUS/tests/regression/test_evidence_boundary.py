from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))

from dn_sca_tus.validation import audit_evidence


def test_evidence_boundary_is_fail_closed():
    root = Path(__file__).parents[2]
    report = audit_evidence(root)
    assert report["required_files_present"]
    assert report["real_samples"] == 0
    assert report["animal_count"] == 0
    assert report["biological_validation"] is False
    assert report["status"].startswith("pass")
    assert report["missing_parameter_rows"] >= 1
