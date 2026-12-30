from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))

from dn_sca_tus.experiments.runner import run_four_conditions


def test_four_condition_reference_run(tmp_path):
    root = Path(__file__).parents[2]
    output = tmp_path / "run.json"
    payload = run_four_conditions(root / "configs" / "experiments.yaml", output)
    assert output.is_file()
    assert payload["biological_validation"] is False
    assert payload["real_samples"] == 0
    assert list(payload["conditions"]) == ["Healthy_sham", "Healthy_TUS", "SCA_sham", "SCA_TUS"]
    for record in payload["conditions"].values():
        assert set(record["mean_rate_hz"]) == {"MF", "PC", "DN_E", "DN_I_local", "DN_I_NO", "IO"}


def test_sham_has_zero_tus_current():
    root = Path(__file__).parents[2]
    payload = run_four_conditions(root / "configs" / "experiments.yaml")
    for condition in ("Healthy_sham", "SCA_sham"):
        assert all(abs(v) < 1e-12 for v in payload["conditions"][condition]["mean_tus_current_pa"].values())
