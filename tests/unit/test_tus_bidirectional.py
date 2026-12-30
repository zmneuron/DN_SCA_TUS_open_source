import hashlib
import json
from pathlib import Path

import pytest

from dn_sca_tus.full_network import (
    AcousticCalibration,
    BidirectionalTUSRequest,
    CellTypeTransfer,
    evaluate_bidirectional_tus,
    network_correction_targets,
)


def _registry(tmp_path: Path, digest: str, *, use: str = "tus_transfer") -> Path:
    source = tmp_path / "cell_response.csv"
    source.write_text("target,cell\nLat_E_L,1\n", encoding="utf-8")
    payload = {
        "schema": "source-hash-registry/1",
        "records": [{
            "source_id": "cell-response-1",
            "path": source.name,
            "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "evidence_label": "measured_cell_response",
            "allowed_uses": [use],
        }],
    }
    path = tmp_path / "source_registry.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _row(target, polarity=1, label="synthetic"):
    return CellTypeTransfer(target, 0.01, polarity, 100., 1000., .1, .8, label)


def test_missing_cell_transfer_fails_closed():
    req = BidirectionalTUSRequest("direct_lcn", "inhibit", 500., 480., 500., .5, 100., ("Lat_E_L",))
    result = evaluate_bidirectional_tus(req)
    assert result.status == "unparameterized_missing_cell_transfer"
    assert result.signed_current_pa == {"Lat_E_L": 0.0}
    assert result.biological_validation is False


def test_pending_cell_transfer_cannot_be_used_as_parameterized_response():
    req = BidirectionalTUSRequest(
        "direct_lcn", "inhibit", 500., 480., 500., .5, 100., ("Lat_E_L",),
    )
    result = evaluate_bidirectional_tus(req, {"Lat_E_L": _row("Lat_E_L", label="pending")})
    assert result.status == "unparameterized_pending_cell_transfer"
    assert result.signed_current_pa == {"Lat_E_L": 0.0}
    assert result.evidence_label == "pending"
    assert result.biological_validation is False


def test_non_synthetic_transfer_requires_source_and_preserves_label():
    req = BidirectionalTUSRequest(
        "direct_lcn", "inhibit", 500., 480., 500., .5, 100., ("Lat_E_L",),
    )
    with pytest.raises(ValueError, match="source_sha256"):
        evaluate_bidirectional_tus(req, {"Lat_E_L": _row("Lat_E_L", label="cell_response")})
    row = CellTypeTransfer(
        "Lat_E_L", .01, 1, 100., 1000., .1, .8, "animal", "a" * 64,
    )
    missing_calibration = evaluate_bidirectional_tus(req, {"Lat_E_L": row})
    assert missing_calibration.status == "unparameterized_missing_acoustic_calibration"
    assert missing_calibration.signed_current_pa == {"Lat_E_L": 0.0}
    calibration = AcousticCalibration(
        route="direct_lcn",
        pressure_min_pa=400.0,
        pressure_max_pa=600.0,
        carrier_frequency_min_khz=400.0,
        carrier_frequency_max_khz=600.0,
        prf_min_hz=100.0,
        prf_max_hz=1000.0,
        duty_min=0.1,
        duty_max=0.8,
        target_populations=("Lat_E_L",),
        pressure_evidence_sha256="b" * 64,
        field_evidence_sha256="c" * 64,
        temperature_evidence_sha256="d" * 64,
        calibration_protocol_sha256="e" * 64,
        temperature_evidence_method="measured_in_situ",
        temperature_rise_C=0.2,
    )
    result = evaluate_bidirectional_tus(req, {"Lat_E_L": row}, calibration)
    assert result.evidence_label == "animal"


def test_non_synthetic_transfer_rejects_request_outside_acoustic_calibration():
    req = BidirectionalTUSRequest(
        "direct_lcn", "inhibit", 700., 480., 500., .5, 100., ("Lat_E_L",),
    )
    row = CellTypeTransfer("Lat_E_L", .01, 1, 100., 1000., .1, .8, "animal", "a" * 64)
    calibration = AcousticCalibration(
        route="direct_lcn",
        pressure_min_pa=400.0,
        pressure_max_pa=600.0,
        carrier_frequency_min_khz=400.0,
        carrier_frequency_max_khz=600.0,
        prf_min_hz=100.0,
        prf_max_hz=1000.0,
        duty_min=0.1,
        duty_max=0.8,
        target_populations=("Lat_E_L",),
        pressure_evidence_sha256="b" * 64,
        field_evidence_sha256="c" * 64,
        temperature_evidence_sha256="d" * 64,
        calibration_protocol_sha256="e" * 64,
        temperature_evidence_method="measured_in_situ",
        temperature_rise_C=0.2,
    )
    with pytest.raises(ValueError, match="outside acoustic calibration"):
        evaluate_bidirectional_tus(req, {"Lat_E_L": row}, calibration)


def test_mixed_transfer_evidence_labels_are_rejected():
    req = BidirectionalTUSRequest(
        "direct_lcn", "inhibit", 500., 480., 500., .5, 100., ("Lat_E_L", "Lat_I_local_L"), True,
    )
    rows = {
        "Lat_E_L": _row("Lat_E_L"),
        "Lat_I_local_L": CellTypeTransfer(
            "Lat_I_local_L", .01, 1, 100., 1000., .1, .8, "animal", "b" * 64,
        ),
    }
    with pytest.raises(ValueError, match="one evidence label"):
        evaluate_bidirectional_tus(req, rows)


@pytest.mark.parametrize("field", ["pressure_pa", "carrier_frequency_khz", "pulse_repetition_hz", "duty_cycle", "duration_ms"])
def test_bidirectional_request_rejects_boolean_numeric_fields(field):
    kwargs = dict(route="direct_lcn", mode="inhibit", pressure_pa=500., carrier_frequency_khz=480.,
                  pulse_repetition_hz=500., duty_cycle=.5, duration_ms=100., targets=("Lat_E_L",))
    kwargs[field] = True
    with pytest.raises(ValueError, match="invalid acoustic request"):
        evaluate_bidirectional_tus(BidirectionalTUSRequest(**kwargs))


def test_signed_direction_is_explicit_and_synthetic_opt_in_is_required():
    req = BidirectionalTUSRequest("direct_lcn", "inhibit", 500., 480., 500., .5, 100., ("Lat_E_L",), True)
    result = evaluate_bidirectional_tus(req, {"Lat_E_L": _row("Lat_E_L")})
    assert result.status == "parameterized_signed_transfer"
    assert result.signed_current_pa["Lat_E_L"] == pytest.approx(-5.)
    assert result.evidence_label == "synthetic"


def test_same_row_can_be_evaluated_in_both_directions_without_sign_flip_in_code():
    base = {"Lat_I_local_L": _row("Lat_I_local_L", polarity=1)}
    exc = evaluate_bidirectional_tus(
        BidirectionalTUSRequest("direct_lcn", "excite", 500., 480., 500., .5, 100., ("Lat_I_local_L",), True), base
    )
    inh = evaluate_bidirectional_tus(
        BidirectionalTUSRequest("direct_lcn", "inhibit", 500., 480., 500., .5, 100., ("Lat_I_local_L",), True), base
    )
    assert exc.signed_current_pa["Lat_I_local_L"] == pytest.approx(-inh.signed_current_pa["Lat_I_local_L"])


def test_biphasic_mode_requires_waveform_stage():
    req = BidirectionalTUSRequest("direct_lcn", "biphasic", 500., 480., 500., .5, 100., ("Lat_I_NO_L",), True)
    result = evaluate_bidirectional_tus(req, {"Lat_I_NO_L": _row("Lat_I_NO_L")})
    assert result.status == "biphasic_waveform_required"
    assert result.signed_current_pa["Lat_I_NO_L"] == 0.


def test_network_correction_targets_are_cell_type_specific():
    targets = network_correction_targets()
    assert targets["pc_facilitation"]["target"] == "PC_L"
    assert targets["dn_local_i_facilitation"]["target"] == "Lat_I_local_L"
    assert targets["dn_no_i_facilitation"]["target"] == "Lat_I_NO_L"


def test_off_focus_cortical_proxy_is_a_declared_transfer_target():
    req = BidirectionalTUSRequest(
        "off_focus", "inhibit", 500., 480., 500., .5, 100., ("CFA_L23E_R",), True
    )
    result = evaluate_bidirectional_tus(req, {"CFA_L23E_R": _row("CFA_L23E_R")})
    assert result.status == "parameterized_signed_transfer"
    assert result.signed_current_pa["CFA_L23E_R"] == pytest.approx(-5.)


@pytest.mark.parametrize(
    ("route", "target"),
    [("sensory_auditory", "Lat_E_L"), ("off_focus", "Lat_E_L")],
)
def test_bidirectional_request_rejects_target_from_another_route(route, target):
    req = BidirectionalTUSRequest(
        route, "excite", 500., 480., 500., .5, 100., (target,), True
    )
    with pytest.raises(ValueError, match="declared route populations"):
        evaluate_bidirectional_tus(req, {target: _row(target)})


def test_carrier_frequency_outside_transfer_range_has_no_response():
    row = CellTypeTransfer("Lat_E_L", .01, 1, 100., 1000., .1, .8,
                           "synthetic", None, 500., 600.)
    req = BidirectionalTUSRequest(
        "direct_lcn", "excite", 500., 480., 500., .5, 100., ("Lat_E_L",), True
    )
    result = evaluate_bidirectional_tus(req, {"Lat_E_L": row})
    assert result.signed_current_pa["Lat_E_L"] == 0.0


def test_non_synthetic_transfer_can_be_bound_to_a_real_source_registry(tmp_path: Path):
    source = tmp_path / "cell_response.csv"
    source.write_text("target,cell\nLat_E_L,1\n", encoding="utf-8")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    registry = _registry(tmp_path, digest)
    row = CellTypeTransfer("Lat_E_L", .01, 1, 100., 1000., .1, .8, "animal", digest)
    row.validate_against_registry(registry)


def test_non_synthetic_transfer_registry_rejects_digest_without_file_binding(tmp_path: Path):
    req = BidirectionalTUSRequest(
        "direct_lcn", "inhibit", 500., 480., 500., .5, 100., ("Lat_E_L",),
    )
    row = CellTypeTransfer("Lat_E_L", .01, 1, 100., 1000., .1, .8, "animal", "a" * 64)
    with pytest.raises(ValueError, match="not registered"):
        evaluate_bidirectional_tus(req, {"Lat_E_L": row}, source_registry=_registry(tmp_path, "b" * 64))

