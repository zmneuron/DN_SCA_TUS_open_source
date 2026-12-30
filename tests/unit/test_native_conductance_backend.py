import numpy as np
import pytest

from dn_sca_tus.full_network.backend.neural import NeuralCircuit
from dn_sca_tus.mechanisms.reference_integrator import (
    LIFConductanceParameters,
    LIFConductances,
    exact_lif_step,
    integrate_conductance_trace,
)


def _command():
    return dict(
        phase_rad=np.zeros(4),
        engagement=0.0,
        spindle=np.zeros((4, 4)),
        load=np.zeros(4),
    )


def _packet(gids, fast):
    channels = len(gids)
    return dict(
        target_gids=np.asarray(gids, dtype=np.int32),
        g_fast_ns=np.asarray(fast, dtype=np.float64).reshape(channels, 1),
        g_k_us_ns=np.zeros((channels, 1), dtype=np.float64),
        g_gaba_tonic_ns=np.zeros((channels, 1), dtype=np.float64),
        e_fast_mv=np.zeros(channels, dtype=np.float64),
        e_k_us_mv=np.full(channels, -90.0),
        e_gaba_tonic_mv=np.full(channels, -70.0),
    )


def test_two_gids_receive_distinct_conductance_waveforms():
    baseline = NeuralCircuit(seed=31, dt_ms=0.1, exchange_ms=0.1)
    left = NeuralCircuit(seed=31, dt_ms=0.1, exchange_ms=0.1)
    try:
        gids = left.population_gids("Lat_E_L")[:2]
        baseline.advance(**_command())
        left.advance_conductance(**_command(), **_packet(gids, [0.0, 3.0]))
        assert left.state(int(gids[0])) == baseline.state(int(gids[0]))
        assert left.state(int(gids[1])) != baseline.state(int(gids[1]))
    finally:
        baseline.close()
        left.close()


def test_zero_conductance_is_identical_to_legacy_path():
    legacy = NeuralCircuit(seed=32, dt_ms=0.1, exchange_ms=0.1)
    native = NeuralCircuit(seed=32, dt_ms=0.1, exchange_ms=0.1)
    try:
        gids = legacy.population_gids("Lat_E_L")[:2]
        command = _command()
        legacy.advance(**command)
        native.advance_conductance(**command, **_packet(gids, [0.0, 0.0]))
        assert np.array_equal(legacy.spikes()[0], native.spikes()[0])
        assert np.array_equal(legacy.spikes()[1], native.spikes()[1])
        for gid in gids:
            assert legacy.state(int(gid)) == native.state(int(gid))
    finally:
        legacy.close()
        native.close()


def test_invalid_packet_is_rejected_before_clock_or_state_change():
    circuit = NeuralCircuit(seed=33, dt_ms=0.1, exchange_ms=0.1)
    try:
        gids = circuit.population_gids("Lat_E_L")[:2]
        packet = _packet([int(gids[1]), int(gids[1])], [0.0, 1.0])
        before = circuit.state(int(gids[0]))
        with pytest.raises(ValueError, match="sorted, unique"):
            circuit.advance_conductance(**_command(), **packet)
        assert circuit.time_ms == 0.0
        assert circuit.state(int(gids[0])) == before
    finally:
        circuit.close()


def test_refractory_audit_has_one_row_per_target_and_step():
    circuit = NeuralCircuit(seed=34, dt_ms=0.1, exchange_ms=0.2)
    try:
        gids = circuit.population_gids("Lat_E_L")[:2]
        packet = _packet(gids, [0.0, 0.0])
        packet["g_fast_ns"] = np.zeros((2, 2), dtype=np.float64)
        packet["g_k_us_ns"] = np.zeros((2, 2), dtype=np.float64)
        packet["g_gaba_tonic_ns"] = np.zeros((2, 2), dtype=np.float64)
        _, audit = circuit.advance_conductance(**_command(), neural_steps=2, **packet)
        assert audit.shape == (2, 2)
        assert audit.dtype == np.uint8
        assert np.all(audit == 0)
    finally:
        circuit.close()


def test_exponential_backend_matches_single_step_reference_equation():
    circuit = NeuralCircuit(
        seed=35, dt_ms=0.1, exchange_ms=0.1, membrane_solver="exponential_midpoint"
    )
    try:
        gid = int(circuit.population_gids("Lat_E_L")[0])
        p = circuit._fp[gid]
        initial = float(p[10])
        fast = 0.7
        e_fast = 5.0
        packet = _packet([gid], [fast])
        packet["e_fast_mv"] = np.asarray([e_fast])
        circuit.advance_conductance(
            **_command(),
            **packet,
        )
        expected = exact_lif_step(
            initial,
            LIFConductanceParameters(
                capacitance_pf=float(p[0]),
                leak_conductance_ns=float(p[1]),
                leak_reversal_mv=float(p[2]),
                fast_reversal_mv=e_fast,
                potassium_reversal_mv=-90.0,
                gaba_tonic_reversal_mv=-70.0,
            ),
            LIFConductances(fast_ns=fast),
            dt_ms=0.1,
            external_current_pa=float(p[6]),
        )
        assert circuit.state(gid)["V_mV"] == pytest.approx(expected, rel=0.0, abs=1e-12)
    finally:
        circuit.close()


def test_exponential_backend_matches_multistep_reference_with_all_tus_conductances():
    circuit = NeuralCircuit(
        seed=36, dt_ms=0.1, exchange_ms=0.3, membrane_solver="exponential_midpoint"
    )
    try:
        gid = min(
            (int(value) for value in circuit.population_gids("Lat_E_L")),
            key=lambda value: float(circuit._fp[value][10]),
        )
        p = circuit._fp[gid]
        conductances = LIFConductances(fast_ns=0.25, potassium_ns=0.15, gaba_tonic_ns=0.10)
        parameters = LIFConductanceParameters(
            capacitance_pf=float(p[0]),
            leak_conductance_ns=float(p[1]),
            leak_reversal_mv=float(p[2]),
            fast_reversal_mv=-80.0,
            potassium_reversal_mv=-90.0,
            gaba_tonic_reversal_mv=-70.0,
        )
        initial = float(p[10])
        expected = integrate_conductance_trace(
            initial,
            parameters,
            [conductances.fast_ns] * 3,
            [conductances.potassium_ns] * 3,
            [conductances.gaba_tonic_ns] * 3,
            dt_ms=0.1,
            external_current_pa=[float(p[6])] * 3,
        )
        packet = _packet([gid], [conductances.fast_ns])
        packet["g_fast_ns"] = np.full((1, 3), conductances.fast_ns, dtype=np.float64)
        packet["g_k_us_ns"] = np.full((1, 3), conductances.potassium_ns, dtype=np.float64)
        packet["g_gaba_tonic_ns"] = np.full((1, 3), conductances.gaba_tonic_ns, dtype=np.float64)
        packet["e_fast_mv"] = np.asarray([parameters.fast_reversal_mv])
        packet["e_k_us_mv"] = np.asarray([parameters.potassium_reversal_mv])
        packet["e_gaba_tonic_mv"] = np.asarray([parameters.gaba_tonic_reversal_mv])
        circuit.advance_conductance(**_command(), neural_steps=3, **packet)
        assert circuit.state(gid)["V_mV"] == pytest.approx(expected[-1], rel=0.0, abs=1e-12)
    finally:
        circuit.close()


def test_euler_backend_matches_multistep_reference_with_all_tus_conductances():
    circuit = NeuralCircuit(seed=37, dt_ms=0.1, exchange_ms=0.3, membrane_solver="euler")
    try:
        gid = min(
            (int(value) for value in circuit.population_gids("Lat_E_L")),
            key=lambda value: float(circuit._fp[value][10]),
        )
        p = circuit._fp[gid]
        conductances = LIFConductances(fast_ns=0.25, potassium_ns=0.15, gaba_tonic_ns=0.10)
        parameters = LIFConductanceParameters(
            capacitance_pf=float(p[0]),
            leak_conductance_ns=float(p[1]),
            leak_reversal_mv=float(p[2]),
            fast_reversal_mv=-80.0,
            potassium_reversal_mv=-90.0,
            gaba_tonic_reversal_mv=-70.0,
        )
        expected = integrate_conductance_trace(
            float(p[10]),
            parameters,
            [conductances.fast_ns] * 3,
            [conductances.potassium_ns] * 3,
            [conductances.gaba_tonic_ns] * 3,
            dt_ms=0.1,
            external_current_pa=[float(p[6])] * 3,
            solver="euler",
        )
        packet = _packet([gid], [conductances.fast_ns])
        packet["g_fast_ns"] = np.full((1, 3), conductances.fast_ns, dtype=np.float64)
        packet["g_k_us_ns"] = np.full((1, 3), conductances.potassium_ns, dtype=np.float64)
        packet["g_gaba_tonic_ns"] = np.full((1, 3), conductances.gaba_tonic_ns, dtype=np.float64)
        packet["e_fast_mv"] = np.asarray([parameters.fast_reversal_mv])
        packet["e_k_us_mv"] = np.asarray([parameters.potassium_reversal_mv])
        packet["e_gaba_tonic_mv"] = np.asarray([parameters.gaba_tonic_reversal_mv])
        circuit.advance_conductance(**_command(), neural_steps=3, **packet)
        assert circuit.state(gid)["V_mV"] == pytest.approx(expected[-1], rel=0.0, abs=1e-12)
    finally:
        circuit.close()
