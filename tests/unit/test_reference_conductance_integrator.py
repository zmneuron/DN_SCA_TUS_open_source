from __future__ import annotations

import numpy as np
import pytest

from dn_sca_tus.mechanisms.reference_integrator import (
    LIFConductanceParameters,
    LIFConductances,
    ReferenceIntegratorError,
    euler_lif_step,
    exact_lif_step,
    integrate_conductance_trace,
)


PARAMETERS = LIFConductanceParameters(
    capacitance_pf=100.0,
    leak_conductance_ns=10.0,
    leak_reversal_mv=-65.0,
    fast_reversal_mv=0.0,
    potassium_reversal_mv=-80.0,
    gaba_tonic_reversal_mv=-75.0,
)


def test_zero_tus_conductance_matches_legacy_lif_solution():
    state = LIFConductances()
    expected = exact_lif_step(-50.0, PARAMETERS, state, dt_ms=0.1, external_current_pa=20.0)
    tau = PARAMETERS.capacitance_pf / PARAMETERS.leak_conductance_ns
    equilibrium = PARAMETERS.leak_reversal_mv + 20.0 / PARAMETERS.leak_conductance_ns
    analytic = equilibrium + (-50.0 - equilibrium) * np.exp(-0.1 / tau)
    assert np.isclose(expected, analytic, rtol=0.0, atol=1e-12)


def test_reversal_sign_and_steady_state_are_voltage_dependent():
    conductance = LIFConductances(fast_ns=1.0, potassium_ns=2.0, gaba_tonic_ns=3.0)
    current_step = exact_lif_step(-60.0, PARAMETERS, conductance, dt_ms=0.01)
    # The conductance-weighted equilibrium is below -60 mV for this
    # deliberately inhibitory test configuration, so the first step must
    # hyperpolarize rather than depolarize.
    assert current_step < -60.0
    long_trace = integrate_conductance_trace(
        -60.0, PARAMETERS, [1.0] * 2000, [2.0] * 2000, [3.0] * 2000,
        dt_ms=0.1,
    )
    total = 10.0 + 1.0 + 2.0 + 3.0
    equilibrium = (10.0 * -65.0 + 1.0 * 0.0 + 2.0 * -80.0 + 3.0 * -75.0) / total
    assert np.isclose(long_trace[-1], equilibrium, atol=1e-8)


def test_exponential_step_is_second_order_relative_to_euler_in_small_dt_limit():
    conductance = LIFConductances(fast_ns=0.4, potassium_ns=0.2, gaba_tonic_ns=0.1)
    exact = exact_lif_step(-55.0, PARAMETERS, conductance, dt_ms=0.001, external_current_pa=3.0)
    euler = euler_lif_step(-55.0, PARAMETERS, conductance, dt_ms=0.001, external_current_pa=3.0)
    exact_half = exact_lif_step(-55.0, PARAMETERS, conductance, dt_ms=0.0005, external_current_pa=3.0)
    euler_half = euler_lif_step(-55.0, PARAMETERS, conductance, dt_ms=0.0005, external_current_pa=3.0)
    error = abs(exact - euler)
    half_error = abs(exact_half - euler_half)
    assert error < 1e-7
    # For a constant-conductance interval, exact minus explicit Euler scales
    # quadratically with dt.  The ratio is checked instead of relying on an
    # absolute tolerance tied to floating-point precision.
    assert 3.5 < error / half_error < 4.5


def test_independent_traces_and_length_contract():
    first = integrate_conductance_trace(-65.0, PARAMETERS, [0.0, 1.0], [0.0, 0.0], [0.0, 0.0], dt_ms=0.1)
    second = integrate_conductance_trace(-65.0, PARAMETERS, [0.0, 0.0], [0.0, 1.0], [0.0, 0.0], dt_ms=0.1)
    assert not np.array_equal(first, second)
    with pytest.raises(ReferenceIntegratorError, match="equal length"):
        integrate_conductance_trace(-65.0, PARAMETERS, [0.0], [0.0, 1.0], [0.0], dt_ms=0.1)


def test_invalid_conductance_and_solver_fail_closed():
    with pytest.raises(ReferenceIntegratorError, match="non-negative"):
        exact_lif_step(-60.0, PARAMETERS, LIFConductances(fast_ns=-1.0), dt_ms=0.1)
    with pytest.raises(ReferenceIntegratorError, match="solver"):
        integrate_conductance_trace(-65.0, PARAMETERS, [0.0], [0.0], [0.0], dt_ms=0.1, solver="rk4")
