import pytest

from dn_sca_tus.full_network import AcousticExposure
from dn_sca_tus.full_network.mechanistic_orchestrator import (
    MechanisticOrchestrationError,
    build_canonical_mechanistic_binding,
)


PROTOCOL = "assets/protocols/dn_tus/mechanistic/enhancement_direct_gain.json"


def _exposure(*, pressure_pa=100_000.0):
    return AcousticExposure(
        "direct_lcn",
        pressure_pa,
        500.0,
        500.0,
        0.1,
        "Lat_E_L",
        onset_ms=2000.0,
        stop_ms=2250.0,
    )


def test_protocol_orchestrator_aligns_closed_plan_to_left_edge_runner_clock():
    plan, binding, receipt = build_canonical_mechanistic_binding(
        PROTOCOL,
        mode="direct_only",
        duration_ms=4250.0,
        runner_dt_ms=1.0,
        exposure=_exposure(),
    )
    assert binding.ready
    assert plan.waveforms["dn_excitatory_glutamatergic"].times_ms.size == 4250
    assert plan.waveforms["dn_excitatory_glutamatergic"].times_ms[-1] == 4249.0
    assert receipt["terminal_sample_trimmed"] is True
    assert receipt["clock_identity_verified"] is True
    assert receipt["protocol_status"] == "blocked_hypothesis_only"
    assert receipt["biological_validation"] is False


def test_protocol_orchestrator_rejects_pressure_unit_or_value_mismatch():
    with pytest.raises(MechanisticOrchestrationError, match="pressure_pa"):
        build_canonical_mechanistic_binding(
            PROTOCOL,
            mode="direct_only",
            duration_ms=4250.0,
            runner_dt_ms=1.0,
            exposure=_exposure(pressure_pa=100.0),
        )


def test_protocol_orchestrator_rejects_non_exact_runner_duration():
    with pytest.raises(MechanisticOrchestrationError, match="exact multiple"):
        build_canonical_mechanistic_binding(
            PROTOCOL,
            mode="direct_only",
            duration_ms=4250.25,
            runner_dt_ms=1.0,
            exposure=_exposure(),
        )


def test_protocol_orchestrator_rejects_direct_mode_on_non_direct_route():
    exposure = AcousticExposure(
        "sensory_auditory", 100_000.0, 500.0, 500.0, 0.1, "Lat_E_L",
        onset_ms=2000.0, stop_ms=2250.0,
    )
    with pytest.raises(MechanisticOrchestrationError, match="direct_lcn"):
        build_canonical_mechanistic_binding(
            PROTOCOL,
            mode="direct_only",
            duration_ms=4250.0,
            runner_dt_ms=1.0,
            exposure=exposure,
        )
