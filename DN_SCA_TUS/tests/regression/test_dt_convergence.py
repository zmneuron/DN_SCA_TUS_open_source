from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))

from dn_sca_tus.circuit import ReferenceNetwork
from dn_sca_tus.config import load_yaml


def test_reference_voltage_converges_with_smaller_dt():
    root = Path(__file__).parents[2]
    healthy = load_yaml(root / "configs" / "healthy.yaml")
    sca = load_yaml(root / "configs" / "sca.yaml")
    tus = load_yaml(root / "configs" / "tus.yaml")
    coarse = ReferenceNetwork(healthy, sca, tus, condition="Healthy_TUS", seed=9, dt_ms=0.1, duration_ms=30, tus_enabled=True).run()
    fine = ReferenceNetwork(healthy, sca, tus, condition="Healthy_TUS", seed=9, dt_ms=0.025, duration_ms=30, tus_enabled=True).run()
    assert max(abs(coarse.mean_voltage_mv[name] - fine.mean_voltage_mv[name]) for name in healthy["populations"]) < 0.05
