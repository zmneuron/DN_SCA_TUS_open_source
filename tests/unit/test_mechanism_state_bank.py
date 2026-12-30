import numpy as np
import pytest

from dn_sca_tus.stimulation.mechanistic import MechanisticStimulationError
from dn_sca_tus.stimulation.mechanistic_runtime import CellConductanceWaveform
from dn_sca_tus.stimulation.state_bank import (
    MechanismStateBank,
    MechanismStateBankError,
    PerGIDConductanceState,
)


class CounterState:
    def __init__(self, value=0.0):
        self.value = float(value)

    def step(self, increment=1.0):
        self.value += float(increment)
        return self.value

    def reset(self):
        self.value = 0.0


def test_state_bank_keeps_neurons_independent():
    bank = MechanismStateBank()
    first = bank.create("run-1", "neuron-1", "g_fast_exc", CounterState)
    second = bank.create("run-1", "neuron-2", "g_fast_exc", CounterState)

    assert bank.step("run-1", "neuron-1", "g_fast_exc", 2.0) == 2.0
    assert first.value == 2.0
    assert second.value == 0.0
    assert bank.get("run-1", "neuron-2", "g_fast_exc") is second


def test_per_gid_conductance_state_uses_bounded_exact_relaxation():
    state = PerGIDConductanceState(tau_ms=1.0)
    values = [state.step(1.0, 20.0), state.step(1.0, 20.0), state.step(0.0, 20.0)]
    assert values == pytest.approx(
        [1.0 - np.exp(-20.0), 1.0 - np.exp(-40.0), np.exp(-20.0)], abs=1e-12
    )


def test_state_bank_rejects_duplicate_and_empty_keys():
    bank = MechanismStateBank()
    bank.register("run-1", "neuron-1", "g_fast_exc", CounterState())
    with pytest.raises(MechanismStateBankError, match="duplicate"):
        bank.register("run-1", "neuron-1", "g_fast_exc", CounterState())
    with pytest.raises(MechanismStateBankError, match="non-empty"):
        bank.register("", "neuron-2", "g_fast_exc", CounterState())


def test_state_bank_snapshot_restore_isolated_and_exact():
    bank = MechanismStateBank()
    bank.create("run-1", "neuron-1", "g_fast_exc", CounterState, value=3.0)
    bank.create("run-1", "neuron-2", "g_fast_exc", CounterState, value=5.0)
    snapshot = bank.snapshot()
    bank.step("run-1", "neuron-1", "g_fast_exc", 7.0)
    bank.restore(snapshot)
    assert bank.get("run-1", "neuron-1", "g_fast_exc").value == 3.0
    assert bank.get("run-1", "neuron-2", "g_fast_exc").value == 5.0
    snapshot[("run-1", "neuron-1", "g_fast_exc")].value = 99.0
    assert bank.get("run-1", "neuron-1", "g_fast_exc").value == 3.0


def test_state_bank_reset_and_missing_state_fail_closed():
    bank = MechanismStateBank()
    bank.create("run-1", "neuron-1", "g_fast_exc", CounterState, value=4.0)
    bank.reset("run-1", "neuron-1", "g_fast_exc")
    assert bank.get("run-1", "neuron-1", "g_fast_exc").value == 0.0
    with pytest.raises(MechanismStateBankError, match="missing"):
        bank.get("run-1", "neuron-2", "g_fast_exc")


def test_state_bank_taskbook_initialize_and_advance_aliases():
    bank = MechanismStateBank()
    state = bank.initialize("run-1", "neuron-1", "g_fast_exc", CounterState)
    assert state.value == 0.0
    assert bank.advance("run-1", "neuron-1", "g_fast_exc", 4.0) == 4.0
    with pytest.raises(MechanismStateBankError, match="duplicate"):
        bank.initialize("run-1", "neuron-1", "g_fast_exc", CounterState)


def test_state_bank_keeps_all_three_lcn_targets_and_mechanisms_separate():
    bank = MechanismStateBank()
    cells = ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L")
    mechanisms = ("g_fast_exc", "g_K_mech", "g_GABA_tonic")
    for cell in cells:
        for mechanism in mechanisms:
            bank.initialize("run-1", cell, mechanism, CounterState)
    assert len(bank) == 9
    bank.advance("run-1", "Lat_E_L", "g_fast_exc", 2.0)
    assert bank.get("run-1", "Lat_E_L", "g_fast_exc").value == 2.0
    assert bank.get("run-1", "Lat_E_L", "g_K_mech").value == 0.0
    assert bank.get("run-1", "Lat_I_local_L", "g_fast_exc").value == 0.0


def test_state_bank_snapshot_supports_numpy_state_without_aliasing():
    bank = MechanismStateBank()
    state = bank.create("run-1", "neuron-1", "g_fast_exc", lambda: np.zeros(2))
    snapshot = bank.snapshot()
    state[0] = 4.0
    bank.restore(snapshot)
    assert np.array_equal(bank.get("run-1", "neuron-1", "g_fast_exc"), np.zeros(2))


def test_cell_waveform_copies_and_freezes_numpy_buffers():
    source = np.asarray([0.0, 1.0], dtype="<f8")
    waveform = CellConductanceWaveform(source, [0.0, 0.1], [0.0, 0.0], [0.0, 0.2])
    source[1] = 99.0
    assert waveform.times_ms[1] == 1.0
    assert waveform.g_fast_ns.flags.writeable is False
    with pytest.raises(ValueError):
        waveform.g_fast_ns[1] = 3.0


@pytest.mark.parametrize(
    "kwargs",
    [
        {"times_ms": [0.0, 1.0], "g_fast_ns": [0.0, -0.1], "g_k_us_ns": [0.0, 0.0], "g_gaba_tonic_ns": [0.0, 0.0]},
        {"times_ms": [0.0, 1.0], "g_fast_ns": [0.0, 0.1], "g_k_us_ns": [0.0], "g_gaba_tonic_ns": [0.0, 0.0]},
        {"times_ms": [0.0, 0.0], "g_fast_ns": [0.0, 0.1], "g_k_us_ns": [0.0, 0.0], "g_gaba_tonic_ns": [0.0, 0.0]},
    ],
)
def test_cell_waveform_rejects_invalid_values(kwargs):
    with pytest.raises(MechanisticStimulationError):
        CellConductanceWaveform(**kwargs)
