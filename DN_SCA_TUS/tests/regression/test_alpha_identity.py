from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))

from dn_sca_tus.circuit import ReferenceNetwork
from dn_sca_tus.config import load_yaml


def test_alpha_one_is_healthy_identity():
    root = Path(__file__).parents[2]
    healthy = load_yaml(root / "configs" / "healthy.yaml")
    sca = load_yaml(root / "configs" / "sca.yaml")
    sca["pc_inhibition_retention_alpha"] = 1.0
    tus = load_yaml(root / "configs" / "tus.yaml")
    healthy_run = ReferenceNetwork(healthy, sca, tus, condition="Healthy_sham", seed=7, dt_ms=0.1, duration_ms=20, tus_enabled=False).run()
    alpha_one_run = ReferenceNetwork(healthy, sca, tus, condition="SCA_sham", seed=7, dt_ms=0.1, duration_ms=20, tus_enabled=False).run()
    assert healthy_run.spike_counts == alpha_one_run.spike_counts
    assert healthy_run.mean_rate_hz == alpha_one_run.mean_rate_hz
    assert healthy_run.mean_voltage_mv == alpha_one_run.mean_voltage_mv
