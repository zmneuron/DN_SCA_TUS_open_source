"""Exercise the formerly failing scalar JSON path without executing the network."""
import json
from types import SimpleNamespace
import numpy as np

from scripts.research.audit_network_integrators import isolated_voltage, MID


def test_voltage_diagnostic_serializes_numpy_extrema(monkeypatch):
    class Probe:
        def inject(self, *args):
            return 0

        def advance(self, *args):
            pass

        def state(self, gid):
            return dict(V_mV=np.float64(-70.), g_in_nS=np.float64(0.))

        def numerical_status(self):
            return {}

        def close(self):
            pass

    monkeypatch.setattr("scripts.research.audit_network_integrators.FullNetworkRunner",
                        lambda *a, **kw: SimpleNamespace(_backend=lambda *a, **kw: Probe()))
    row, _ = isolated_voltage(SimpleNamespace(pathways=()), .1, MID)
    assert json.loads(json.dumps(row, allow_nan=False))["bound_pass"] is True
