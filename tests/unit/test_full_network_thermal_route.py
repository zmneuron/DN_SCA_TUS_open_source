from __future__ import annotations

import pytest

from dn_sca_tus.full_network.thermal_route import (
    ThermalExposure,
    ThermalRouteBlockedError,
    evaluate_thermal_route,
)


def _exposure(**overrides):
    values = {
        "delta_t_trace_id": None,
        "calibration_id": None,
        "target_populations": ("Lat_E_L", "Lat_I_local_L", "Lat_I_NO_L"),
        "evidence_sha256": None,
        "protocol_sha256": None,
        "method": None,
        "evidence_label": None,
        "max_delta_t_c": None,
        "synthetic": False,
    }
    values.update(overrides)
    return ThermalExposure(**values)


def test_missing_thermal_trace_is_blocked_without_neural_drive():
    result = evaluate_thermal_route(_exposure())
    assert result.route == "thermal"
    assert result.status == "blocked"
    assert "NO_THERMAL_TRACE" in result.blocked_reasons
    assert result.signed_current_pa == {}
    assert result.conductances_nS == {}
    assert result.biological_validation is False


def test_synthetic_temperature_never_enters_formal_route():
    result = evaluate_thermal_route(
        _exposure(
            delta_t_trace_id="trace",
            calibration_id="cal",
            evidence_sha256="a" * 64,
            protocol_sha256="b" * 64,
            method="validated_bioheat_simulation",
            evidence_label="validated_simulation",
            max_delta_t_c=0.2,
            synthetic=True,
        )
    )
    assert result.status == "blocked"
    assert "SYNTHETIC_THERMAL_INPUT" in result.blocked_reasons
    assert "NO_CELL_THERMAL_RESPONSE_SURFACE" in result.blocked_reasons


def test_invalid_hash_and_target_fail_closed():
    with pytest.raises(ThermalRouteBlockedError, match="evidence_sha256"):
        evaluate_thermal_route(_exposure(evidence_sha256="not-a-hash"))
    with pytest.raises(ThermalRouteBlockedError, match="target"):
        evaluate_thermal_route(_exposure(target_populations=("unknown",)))
    with pytest.raises(ThermalRouteBlockedError, match="delta_t_trace_id"):
        evaluate_thermal_route(_exposure(delta_t_trace_id="  "))
    with pytest.raises(ThermalRouteBlockedError, match="max_delta_t_c"):
        evaluate_thermal_route(_exposure(max_delta_t_c="0.2"))


def test_structurally_valid_measured_trace_stays_blocked_without_response_surface():
    result = evaluate_thermal_route(
        _exposure(
            delta_t_trace_id="trace-1",
            calibration_id="cal-1",
            evidence_sha256="a" * 64,
            protocol_sha256="b" * 64,
            method="measured_in_situ",
            evidence_label="measured",
            max_delta_t_c=0.15,
        )
    )
    assert result.status == "blocked"
    assert result.blocked_reasons == (
        "NO_CELL_THERMAL_RESPONSE_SURFACE",
        "BACKEND_THERMAL_ADAPTER_BLOCKED",
    )
    assert result.receipt()["route"] == "thermal"
