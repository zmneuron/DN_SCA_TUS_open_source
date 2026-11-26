"""Join protocol timing and local field samples without inventing a dose reference."""
from __future__ import annotations

import math

from .mechanistic import MechanisticStimulationError


def resolve_exposure(protocol, field) -> dict:
    reference = field.metadata.get("exposure_reference")
    if not isinstance(reference, dict):
        raise MechanisticStimulationError("Acoustic field has no exposure_reference; source/local dose cannot be inferred")
    if field.source_sha256 != protocol.acoustic_field_asset.sha256:
        raise MechanisticStimulationError("Runtime field differs from protocol field asset")
    if reference.get("pressure_role") != "source_peak_pressure_kpa":
        raise MechanisticStimulationError("Explicit source peak pressure semantics are required")
    source = float(reference.get("source_pressure_kpa", math.nan))
    if not math.isfinite(source) or source <= 0:
        raise MechanisticStimulationError("Positive finite source reference pressure required")
    if not math.isclose(source, protocol.stimulation.pressure_peak_kpa, rel_tol=1e-9, abs_tol=1e-9):
        raise MechanisticStimulationError("Protocol/source reference pressure mismatch; unvalidated rescaling is prohibited")
    if not math.isclose(field.carrier_freq_hz, protocol.stimulation.carrier_freq_hz, rel_tol=1e-9):
        raise MechanisticStimulationError("Protocol/field carrier frequency mismatch")
    if not reference.get("source_definition"):
        raise MechanisticStimulationError("Source reference location/definition is required")
    return {
        "schema_version": 1, "field_sha256": field.source_sha256,
        "simulation_kind": field.metadata.get("simulation_kind", "unverified"),
        "protocol_source_pressure_kpa": source, "reference_source_pressure_kpa": source,
        "pressure_role": reference["pressure_role"], "source_definition": reference["source_definition"],
        "spatial_pressure_scale": 1.0, "scaling_policy": "exact_reference_only",
        "carrier_freq_hz": protocol.stimulation.carrier_freq_hz,
        "prf_hz": protocol.stimulation.prf_hz, "pulse_width_ms": protocol.stimulation.pulse_width_ms,
        "duty_cycle": protocol.stimulation.duty_cycle,
        "train_duration_ms": protocol.stimulation.train_duration_ms,
        "windows_ms": dict(protocol.windows_ms),
        "sensory_dose_status": "same_source_protocol_unvalidated_sensory_transfer",
        "thermal_validation_status": "not_established_by_this_contract",
    }
