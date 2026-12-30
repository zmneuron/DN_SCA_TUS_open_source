from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))

from dn_sca_tus.acoustics import AcousticField
from dn_sca_tus.cells import CellParameters
from dn_sca_tus.tus import GateParameters, HillGate


def test_passive_identity_and_units():
    cell = CellParameters("DN_E", cm_pf=150.0, rin_mohm=120.0)
    assert np.isclose(cell.g_leak_ns, 1000.0 / 120.0)
    assert np.isclose(cell.tau_m_ms, 18.0)
    cell.validate_passive_identity()


def test_hill_gate_opens_and_recovers():
    gate = HillGate(GateParameters(0.1, 0.0, 0.3, 1.0, 0.23, 0.28))
    opened = [gate.update(1.0, 0.1) for _ in range(50)]
    assert 0.0 < opened[-1] <= 1.0
    recovered = [gate.update(0.0, 0.1) for _ in range(100)]
    assert recovered[-1] < opened[-1]
    assert recovered[-1] >= 0.0


def test_acoustic_duty_and_intensity():
    field = AcousticField(100_000, 100_000, 5e6, 1_000, 0.5, 60, 20, 80)
    assert np.isclose(field.duty_cycle, 0.5)
    assert field.intensity_sppa_w_m2 > field.intensity_spta_w_m2
    assert field.q(20.0) == 1.0
    assert field.q(20.75) == 0.0
