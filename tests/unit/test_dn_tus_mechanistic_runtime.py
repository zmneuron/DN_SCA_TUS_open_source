from pathlib import Path

import numpy as np
import pytest

from dn_sca_tus.mechanisms.schema import MechanismOutOfHullError
from dn_sca_tus.stimulation.mechanistic import MechanisticStimulationError
from dn_sca_tus.stimulation.mechanistic_runtime import (
    _first_order_trace,
    build_mechanistic_runtime_plan,
)


PROTOCOL_DIR = Path("assets/protocols/dn_tus/mechanistic")
PROTOCOL_V3_DIR = Path("assets/protocols/dn_tus/mechanistic_v3")


def test_enhancement_uses_fast_conductance_without_current_port():
    plan = build_mechanistic_runtime_plan(PROTOCOL_DIR / "enhancement_direct_gain.json", mode="direct_only")
    assert plan.metadata["status"] == "blocked_hypothesis_only"
    assert plan.metadata["evidence_level"] == "hypothesis_only"
    assert plan.metadata["i_stim_port_used"] is False
    assert plan.metadata["mechanism_state_scope"] == "precomputed_cell_type_waveform"
    assert plan.metadata["per_neuron_state_registry"] == "not_connected"
    assert max(plan.waveforms["dn_excitatory_glutamatergic"].g_fast_ns) > 0.0
    assert np.all(plan.waveforms["dn_excitatory_glutamatergic"].g_k_us_ns == 0.0)
    assert np.all(plan.sensory_rate_hz == 0.0)
    for waveform in plan.waveforms.values():
        assert waveform.times_ms.flags.writeable is False
        assert waveform.g_fast_ns.flags.writeable is False
        assert waveform.g_k_us_ns.flags.writeable is False
        assert waveform.g_gaba_tonic_ns.flags.writeable is False


def test_sensory_only_disables_all_direct_conductances():
    plan = build_mechanistic_runtime_plan(PROTOCOL_DIR / "enhancement_direct_gain.json", mode="sensory_only")
    for waveform in plan.waveforms.values():
        assert np.all(waveform.g_fast_ns == 0.0)
        assert np.all(waveform.g_k_us_ns == 0.0)
        assert np.all(waveform.g_gaba_tonic_ns == 0.0)
    assert max(plan.sensory_rate_hz) > 0.0


def test_competing_suppression_mechanisms_generate_distinct_channels():
    local = build_mechanistic_runtime_plan(
        PROTOCOL_DIR / "suppression_local_inhibitory_recruitment.json", mode="direct_only"
    )
    tonic = build_mechanistic_runtime_plan(
        PROTOCOL_DIR / "suppression_slow_tonic_gaba.json", mode="direct_only"
    )
    biphasic = build_mechanistic_runtime_plan(
        PROTOCOL_DIR / "biphasic_enhancement_post_suppression.json", mode="direct_only"
    )
    assert max(local.waveforms["dn_inhibitory_local"].g_fast_ns) > max(
        local.waveforms["dn_excitatory_glutamatergic"].g_fast_ns
    )
    assert np.all(local.waveforms["dn_excitatory_glutamatergic"].g_fast_ns == 0.0)
    assert np.all(local.waveforms["dn_inhibitory_nucleo_olivary"].g_fast_ns == 0.0)
    assert max(tonic.waveforms["dn_excitatory_glutamatergic"].g_gaba_tonic_ns) > 0.0
    assert max(biphasic.waveforms["dn_excitatory_glutamatergic"].g_k_us_ns) > 0.0


def test_direct_pressure_outside_cell_evidence_hull_is_rejected():
    pressures = {
        "dn_excitatory_glutamatergic": 50.0,
        "dn_inhibitory_local": 50.0,
        "dn_inhibitory_nucleo_olivary": 50.0,
    }
    with pytest.raises(MechanismOutOfHullError):
        build_mechanistic_runtime_plan(
            PROTOCOL_DIR / "enhancement_direct_gain.json",
            mode="direct_only",
            pressure_kpa_by_cell_type=pressures,
        )


def test_first_order_trace_matches_exponential_solution_for_large_step():
    trace = _first_order_trace(
        np.array([1.0, 1.0, 1.0]),
        dt_ms=20.0,
        onset_tau_ms=1.0,
        decay_tau_ms=1.0,
    )
    expected = np.array([1.0, 1.0, 1.0])
    assert np.allclose(trace, expected)
    assert np.all((trace >= 0.0) & (trace <= 1.0))


@pytest.mark.parametrize("invalid_target", [-1.0, 1.000001])
def test_first_order_trace_rejects_out_of_domain_envelope(invalid_target):
    with pytest.raises(MechanisticStimulationError, match="envelope domain"):
        _first_order_trace(
            np.asarray([invalid_target], dtype=float),
            dt_ms=0.1,
            onset_tau_ms=8.0,
            decay_tau_ms=60.0,
        )


def test_same_cell_changes_response_across_acoustic_parameter_points():
    low = build_mechanistic_runtime_plan(
        PROTOCOL_DIR / "enhancement_direct_gain.json", mode="direct_only"
    )
    high = build_mechanistic_runtime_plan(
        PROTOCOL_DIR / "biphasic_enhancement_post_suppression.json", mode="direct_only"
    )
    low_waveform = low.waveforms["dn_excitatory_glutamatergic"]
    high_waveform = high.waveforms["dn_excitatory_glutamatergic"]
    assert max(low_waveform.g_fast_ns) < max(high_waveform.g_fast_ns)
    assert max(low_waveform.g_k_us_ns) == 0.0
    assert max(high_waveform.g_k_us_ns) > 0.0


def test_same_spatial_sample_cannot_assign_pressure_by_cell_type():
    pressures = {
        "dn_excitatory_glutamatergic": 100.0,
        "dn_inhibitory_local": 200.0,
        "dn_inhibitory_nucleo_olivary": 300.0,
    }
    with pytest.raises(MechanisticStimulationError, match="cell-type-independent pressure"):
        build_mechanistic_runtime_plan(
            PROTOCOL_DIR / "enhancement_direct_gain.json",
            mode="direct_only",
            pressure_kpa_by_cell_type=pressures,
        )


def test_v3_sensory_routes_are_independent_and_additive():
    protocol = PROTOCOL_V3_DIR / "enhancement_direct_fast_v3.json"
    auditory = build_mechanistic_runtime_plan(protocol, mode="auditory_only")
    vestibular = build_mechanistic_runtime_plan(protocol, mode="vestibular_only")
    somatosensory = build_mechanistic_runtime_plan(protocol, mode="somatosensory_only")
    combined = build_mechanistic_runtime_plan(protocol, mode="sensory_combined")
    assert set(combined.sensory_rate_hz_by_route) == {
        "auditory",
        "vestibular",
        "somatosensory",
    }
    assert np.allclose(
        combined.sensory_rate_hz,
        auditory.sensory_rate_hz + vestibular.sensory_rate_hz + somatosensory.sensory_rate_hz,
    )
    assert max(auditory.sensory_rate_hz) > max(vestibular.sensory_rate_hz)
    assert max(vestibular.sensory_rate_hz) > max(somatosensory.sensory_rate_hz)


def test_v3_direct_plus_sensory_keeps_direct_and_all_routes():
    plan = build_mechanistic_runtime_plan(
        PROTOCOL_V3_DIR / "enhancement_direct_fast_v3.json",
        mode="direct_plus_sensory",
    )
    assert max(plan.waveforms["dn_excitatory_glutamatergic"].g_fast_ns) > 0.0
    assert set(plan.sensory_rate_hz_by_route) == {
        "auditory",
        "vestibular",
        "somatosensory",
    }
    assert plan.metadata["protocol_schema_version"] == 3


@pytest.mark.parametrize(
    ("protocol", "channel"),
    [
        ("ablation_fast_off.json", "g_fast_ns"),
        ("ablation_tonic_gaba_off.json", "g_gaba_tonic_ns"),
        ("ablation_potassium_ahp_off.json", "g_k_us_ns"),
    ],
)
def test_active_mechanism_ablation_zeros_declared_channel(protocol, channel):
    plan = build_mechanistic_runtime_plan(PROTOCOL_DIR / protocol, mode="direct_only")
    for waveform in plan.waveforms.values():
        assert np.all(getattr(waveform, channel) == 0.0)

