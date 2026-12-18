import numpy as np
import pytest

from dn_sca_tus.final_model import (
    AdExParameters,
    ConductanceInput,
    SimulationConfig,
    compute_metrics,
    four_cell_exchange,
    simulate_adex,
)


def test_adex_is_deterministic_and_emits_spikes():
    parameters = AdExParameters(spike_adaptation_pa=2.0, adaptation_tau_ms=200.0)
    config = SimulationConfig(duration_ms=300.0, dt_ms=0.05, holding_current_pa=350.0, seed=3)
    first = simulate_adex(parameters, config=config)
    second = simulate_adex(parameters, config=config)
    assert np.array_equal(first.spike_times_ms, second.spike_times_ms)
    assert first.spike_times_ms.size > 3
    assert np.all(np.diff(first.time_ms) > 0)


def test_event_input_is_retained_and_metrics_keep_silent_as_nan():
    result = simulate_adex(
        AdExParameters(),
        ConductanceInput(excitatory_times_ms=(10.0, 20.0), excitatory_peak_ns=1.0),
        SimulationConfig(duration_ms=50.0, dt_ms=0.1),
    )
    assert np.max(result.excitatory_conductance_ns) > 0
    metrics = compute_metrics(result)
    assert np.isnan(metrics["isi_cv"])


def test_four_cell_exchange_has_predefined_contrast_formula():
    healthy = AdExParameters(reset_potential_mv=-60.0, spike_adaptation_pa=3.0)
    diseased = AdExParameters(reset_potential_mv=-55.0, spike_adaptation_pa=20.0)
    h_input = ConductanceInput(excitatory_peak_ns=0.6, excitatory_times_ms=tuple(np.arange(5, 250, 20)))
    d_input = ConductanceInput(excitatory_peak_ns=1.0, excitatory_times_ms=tuple(np.arange(5, 250, 11)))
    result = four_cell_exchange(h_input, d_input, healthy, diseased, SimulationConfig(duration_ms=300.0, dt_ms=0.1), metric="rate_hz")
    values = {name: result.metrics[name]["rate_hz"] for name in ("DD", "UD", "DU", "UU")}
    assert np.isclose(result.delta_input, values["UD"] - values["DD"])
    assert np.isclose(result.delta_intrinsic, values["DU"] - values["DD"])
    assert np.isclose(result.delta_total, values["UU"] - values["DD"])
    assert np.isclose(result.interaction, values["UU"] - values["UD"] - values["DU"] + values["DD"])


def test_invalid_inputs_fail_closed():
    with pytest.raises(ValueError):
        simulate_adex(AdExParameters(capacitance_pf=0))
    with pytest.raises(ValueError):
        simulate_adex(AdExParameters(), ConductanceInput(excitatory_times_ms=(-1.0,)))
