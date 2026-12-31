from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))

from dn_sca_tus.circuit import ReferenceNetwork
from dn_sca_tus.config import load_yaml


def test_channel_ablations_are_explicit():
    root = Path(__file__).parents[2]
    h = load_yaml(root / "configs" / "healthy.yaml")
    s = load_yaml(root / "configs" / "sca.yaml")
    t = load_yaml(root / "configs" / "tus.yaml")
    # Keep this focused channel-ablation test short while still exercising the
    # gate. The production experiment uses the configured 200--260 ms window.
    t["acoustic"] = dict(t["acoustic"], start_ms=0.0, end_ms=30.0, train_duration_ms=30.0)
    runs = {
        mode: ReferenceNetwork(h, s, t, condition="Healthy_TUS", seed=4, dt_ms=0.1, duration_ms=30, tus_enabled=True, channel_mode=mode).run()
        for mode in ("off", "cat-only", "K-only", "both")
    }
    assert all(abs(value) < 1e-12 for value in runs["off"].mean_tus_current_pa.values())
    assert any(abs(runs["cat-only"].mean_tus_current_pa[name]) > 0 for name in ("DN_E", "DN_I_local", "DN_I_NO"))
    assert any(abs(runs["K-only"].mean_tus_current_pa[name]) > 0 for name in ("DN_E", "DN_I_local", "DN_I_NO"))
