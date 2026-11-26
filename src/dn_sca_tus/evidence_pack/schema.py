from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date
from pathlib import PurePosixPath
from typing import Any, Mapping
from urllib.parse import urlparse

from ..benchmark.dn_tus_schema import CELL_TYPES


SCHEMA_VERSION = "2.0"
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
STUDY_STAGES = {"ex_vivo", "in_vivo", "sca"}
EVIDENCE_MODES = {"pilot", "formal"}
SPLITS = {"discovery", "validation", "independent"}
NETWORK_STATES = {"normal", "sca"}
CONDITIONS = {
    "all_off",
    "sham",
    "dn_focus_direct",
    "auditory_matched",
    "somatosensory_matched",
    "pc_shifted_off_focus",
    "dn_lateral_off_focus",
    "direct_plus_sensory",
    "high_dose_safety_sentinel",
}
FORMAL_REQUIRED_CONDITIONS = {
    "ex_vivo": {"all_off", "sham", "dn_focus_direct"},
    "in_vivo": {
        "all_off",
        "sham",
        "dn_focus_direct",
        "auditory_matched",
        "somatosensory_matched",
        "pc_shifted_off_focus",
        "dn_lateral_off_focus",
        "direct_plus_sensory",
        "high_dose_safety_sentinel",
    },
    "sca": {
        "sham",
        "dn_focus_direct",
        "auditory_matched",
        "somatosensory_matched",
        "pc_shifted_off_focus",
        "dn_lateral_off_focus",
    },
}
MECHANISM_IDS = {
    "direct_fast_excitation",
    "local_dn_i_recruitment",
    "slow_tonic_gaba",
    "potassium_ahp_adaptation",
    "auditory_pathway",
    "vestibular_pathway",
    "somatosensory_pathway",
    "not_assigned",
}
REQUIRED_METRICS = {
    "pre_rate_hz",
    "during_rate_hz",
    "post_rate_hz",
    "burst_index",
    "rebound_peak_hz",
    "recovery_time_ms",
}
DN54_BLOCK_TARGETS = {
    "acoustic_dose": "templates/acoustic_dose_real_input_template.csv",
    "safety": "templates/safety_real_input_template.csv",
    "mechanosensitive_channel": "templates/channel_fit_parameters_template.csv",
    "cell_type_response": "templates/cell_type_response_template.csv",
    "subtype_ratio": "templates/subtype_ratio_evidence_template.csv",
    "pc_dn_io_loop": "templates/pc_dn_io_loop_evidence_template.csv",
    "confound_healthy_cost": "templates/confound_healthy_cost_controls_template.csv",
}
SYNTHETIC_PROVENANCE_MARKERS = {"synthetic", "proxy", "surrogate", "software_path", "demo"}
FORMAL_PRESSURE_EVIDENCE_METHODS = {
    "hydrophone_measured",
    "validated_skull_aware_field",
}
FORMAL_TEMPERATURE_EVIDENCE_METHODS = {
    "measured_in_situ",
    "validated_bioheat_simulation",
}
FORMAL_CALIBRATION_PRESSURE_ERROR_LIMIT = 0.10
FORMAL_MI_RELATIVE_TOLERANCE = 0.05
FORMAL_MI_ABSOLUTE_TOLERANCE = 0.005
LOCAL_DOSE_ASSET_TYPES = {
    "pressure_calibration",
    "formal_acoustic_field",
    "temperature_measurement",
    "validated_bioheat_simulation",
}


class EvidencePackError(ValueError):
    pass


@dataclass(frozen=True)
class EvidenceLicense:
    identifier: str
    redistribution_allowed: bool
    terms_uri: str | None
    license_file: PurePosixPath | None
    license_sha256: str | None


@dataclass(frozen=True)
class EvidenceRecord:
    record_id: str
    animal_id: str
    session_id: str
    cell_id: str
    cell_type: str
    identity_method: str
    network_state: str
    condition: str
    parameter_set_id: str
    paired_group_id: str
    split: str
    provenance_type: str
    trace_path: PurePosixPath
    trace_sha256: str
    exporter_id: str
    stimulation: Mapping[str, float]
    local_dose: Mapping[str, Any]
    windows_ms: Mapping[str, tuple[float, float]]
    metrics: Mapping[str, float]
    mechanism_ids: tuple[str, ...]
    license: EvidenceLicense


@dataclass(frozen=True)
class DN54BlockAsset:
    block: str
    source_path: PurePosixPath
    sha256: str
    provenance_type: str
    license: EvidenceLicense


@dataclass(frozen=True)
class LocalDoseAsset:
    asset_id: str
    asset_type: str
    source_path: PurePosixPath
    sha256: str
    protocol_id: str
    license: EvidenceLicense
    formal_acoustic_audit_path: PurePosixPath | None
    formal_acoustic_audit_sha256: str | None


@dataclass(frozen=True)
class EvidencePackManifest:
    schema_version: str
    pack_id: str
    preregistration_id: str
    study_stage: str
    evidence_mode: str
    records: tuple[EvidenceRecord, ...]
    local_dose_assets: tuple[LocalDoseAsset, ...]
    dn54_blocks: tuple[DN54BlockAsset, ...]


def _required_string(payload: Mapping[str, Any], key: str, context: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise EvidencePackError(f"{context}.{key} must be a non-empty string")
    return value.strip()


def _choice(payload: Mapping[str, Any], key: str, choices: set[str], context: str) -> str:
    value = _required_string(payload, key, context)
    if value not in choices:
        raise EvidencePackError(
            f"{context}.{key} must be one of: {', '.join(sorted(choices))}"
        )
    return value


def _safe_relative_path(value: str, context: str) -> PurePosixPath:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or not path.parts or value.endswith("/"):
        raise EvidencePackError(f"{context} must be a safe relative file path")
    return path


def _sha256(value: object, context: str) -> str:
    digest = str(value).lower()
    if not SHA256_PATTERN.fullmatch(digest):
        raise EvidencePackError(f"{context} must be 64 lowercase hex characters")
    return digest


def _finite(value: object, context: str, *, minimum: float | None = None) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise EvidencePackError(f"{context} must be numeric") from exc
    if not math.isfinite(number) or (minimum is not None and number < minimum):
        raise EvidencePackError(f"{context} must be finite and >= {minimum}")
    return number


def _explicit_license(value: object, context: str) -> str:
    identifier = str(value).strip() if isinstance(value, str) else ""
    if not identifier or identifier.lower() in {"unknown", "unresolved", "none"}:
        raise EvidencePackError(f"{context} must identify an explicit reusable license")
    return identifier


def _iso_date(value: object, context: str) -> str:
    text = _required_string({"value": value}, "value", context)
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise EvidencePackError(f"{context} must be an ISO-8601 calendar date") from exc
    return text


def _parse_license(payload: object, context: str) -> EvidenceLicense:
    if not isinstance(payload, Mapping):
        raise EvidencePackError(f"{context} must be an object")
    identifier = _required_string(payload, "identifier", context)
    redistribution_allowed = payload.get("redistribution_allowed") is True
    terms_uri = payload.get("terms_uri")
    license_file = payload.get("license_file")
    license_sha256 = payload.get("license_sha256")
    if terms_uri is not None:
        if not isinstance(terms_uri, str):
            raise EvidencePackError(f"{context}.terms_uri must be a string")
        parsed = urlparse(terms_uri)
        if parsed.scheme != "https" or not parsed.netloc:
            raise EvidencePackError(f"{context}.terms_uri must be an absolute HTTPS URL")
    if license_file is not None:
        if not isinstance(license_file, str):
            raise EvidencePackError(f"{context}.license_file must be a string")
        parsed_file = _safe_relative_path(license_file, f"{context}.license_file")
        parsed_sha256 = _sha256(license_sha256, f"{context}.license_sha256")
    else:
        parsed_file = None
        parsed_sha256 = None
    if terms_uri is None and parsed_file is None:
        raise EvidencePackError(
            f"{context} requires terms_uri or a hashed license_file"
        )
    return EvidenceLicense(
        identifier=identifier,
        redistribution_allowed=redistribution_allowed,
        terms_uri=terms_uri,
        license_file=parsed_file,
        license_sha256=parsed_sha256,
    )


def _parse_windows(payload: object, context: str) -> dict[str, tuple[float, float]]:
    if not isinstance(payload, Mapping) or set(payload) != {"pre", "during", "post"}:
        raise EvidencePackError(f"{context} must define exactly pre, during and post")
    windows: dict[str, tuple[float, float]] = {}
    previous_stop = float("-inf")
    for name in ("pre", "during", "post"):
        interval = payload[name]
        if not isinstance(interval, list) or len(interval) != 2:
            raise EvidencePackError(f"{context}.{name} must be [start, stop]")
        start = _finite(interval[0], f"{context}.{name}[0]")
        stop = _finite(interval[1], f"{context}.{name}[1]")
        if start >= stop or start < previous_stop:
            raise EvidencePackError(f"{context} windows must be ordered and non-overlapping")
        windows[name] = (start, stop)
        previous_stop = stop
    return windows


def _parse_record(payload: object, index: int) -> EvidenceRecord:
    context = f"records[{index}]"
    if not isinstance(payload, Mapping):
        raise EvidencePackError(f"{context} must be an object")
    cell_type = _choice(payload, "cell_type", set(CELL_TYPES), context)
    mechanism_payload = payload.get("mechanism_ids")
    if not isinstance(mechanism_payload, list) or not mechanism_payload:
        raise EvidencePackError(f"{context}.mechanism_ids must be a non-empty list")
    mechanism_ids = tuple(str(value) for value in mechanism_payload)
    unknown_mechanisms = sorted(set(mechanism_ids).difference(MECHANISM_IDS))
    if unknown_mechanisms:
        raise EvidencePackError(
            f"{context}.mechanism_ids contains unsupported values: {', '.join(unknown_mechanisms)}"
        )

    stimulation_payload = payload.get("stimulation")
    if not isinstance(stimulation_payload, Mapping):
        raise EvidencePackError(f"{context}.stimulation must be an object")
    stimulation = {
        "pressure_peak_kpa": _finite(
            stimulation_payload.get("pressure_peak_kpa"),
            f"{context}.stimulation.pressure_peak_kpa",
            minimum=0,
        ),
        "carrier_freq_hz": _finite(
            stimulation_payload.get("carrier_freq_hz"),
            f"{context}.stimulation.carrier_freq_hz",
            minimum=0,
        ),
        "prf_hz": _finite(
            stimulation_payload.get("prf_hz"),
            f"{context}.stimulation.prf_hz",
            minimum=0,
        ),
        "duty_cycle": _finite(
            stimulation_payload.get("duty_cycle"),
            f"{context}.stimulation.duty_cycle",
            minimum=0,
        ),
        "pulse_width_ms": _finite(
            stimulation_payload.get("pulse_width_ms"),
            f"{context}.stimulation.pulse_width_ms",
            minimum=0,
        ),
        "train_duration_ms": _finite(
            stimulation_payload.get("train_duration_ms"),
            f"{context}.stimulation.train_duration_ms",
            minimum=0,
        ),
    }
    if stimulation["duty_cycle"] > 1:
        raise EvidencePackError(f"{context}.stimulation.duty_cycle must be <= 1")

    dose_payload = payload.get("local_dose")
    if not isinstance(dose_payload, Mapping):
        raise EvidencePackError(f"{context}.local_dose must be an object")
    local_dose: dict[str, Any] = {
        "pressure_kpa": _finite(
            dose_payload.get("pressure_kpa"),
            f"{context}.local_dose.pressure_kpa",
            minimum=0,
        ),
        "temperature_rise_c": _finite(
            dose_payload.get("temperature_rise_c"),
            f"{context}.local_dose.temperature_rise_c",
            minimum=0,
        ),
        "mechanical_index": _finite(
            dose_payload.get("mechanical_index"),
            f"{context}.local_dose.mechanical_index",
            minimum=0,
        ),
        "provider": _required_string(dose_payload, "provider", f"{context}.local_dose"),
        "evidence_level": _choice(
            dose_payload,
            "evidence_level",
            {"direct_experimental", "validated_high_fidelity_model"},
            f"{context}.local_dose",
        ),
    }
    optional_finite_fields = {
        "pressure_uncertainty_fraction": 0.0,
        "calibration_pressure_error_fraction": 0.0,
    }
    for key, minimum in optional_finite_fields.items():
        if key in dose_payload:
            local_dose[key] = _finite(
                dose_payload.get(key),
                f"{context}.local_dose.{key}",
                minimum=minimum,
            )
            if local_dose[key] > 1:
                raise EvidencePackError(f"{context}.local_dose.{key} must be <= 1")
    for key in (
        "pressure_evidence_sha256",
        "temperature_evidence_sha256",
        "acoustic_field_asset_sha256",
    ):
        if key in dose_payload:
            local_dose[key] = _sha256(
                dose_payload.get(key), f"{context}.local_dose.{key}"
            )
    if "pressure_evidence_method" in dose_payload:
        local_dose["pressure_evidence_method"] = _choice(
            dose_payload,
            "pressure_evidence_method",
            FORMAL_PRESSURE_EVIDENCE_METHODS,
            f"{context}.local_dose",
        )
    if "temperature_evidence_method" in dose_payload:
        local_dose["temperature_evidence_method"] = _choice(
            dose_payload,
            "temperature_evidence_method",
            FORMAL_TEMPERATURE_EVIDENCE_METHODS,
            f"{context}.local_dose",
        )
    for key in (
        "pressure_protocol_matched",
        "calibration_license_reuse_verified",
        "temperature_protocol_matched",
        "temperature_license_reuse_verified",
    ):
        if key in dose_payload:
            value = dose_payload.get(key)
            if not isinstance(value, bool):
                raise EvidencePackError(f"{context}.local_dose.{key} must be boolean")
            local_dose[key] = value
    for key in ("calibration_evidence_license", "temperature_evidence_license"):
        if key in dose_payload:
            local_dose[key] = _explicit_license(
                dose_payload.get(key), f"{context}.local_dose.{key}"
            )
    for key in ("pressure_evidence_asset_id", "temperature_evidence_asset_id"):
        if key in dose_payload:
            local_dose[key] = _required_string(
                dose_payload, key, f"{context}.local_dose"
            )
    if "hydrophone_model" in dose_payload:
        local_dose["hydrophone_model"] = _required_string(
            dose_payload, "hydrophone_model", f"{context}.local_dose"
        )
    if "hydrophone_calibration_date" in dose_payload:
        local_dose["hydrophone_calibration_date"] = _iso_date(
            dose_payload.get("hydrophone_calibration_date"),
            f"{context}.local_dose.hydrophone_calibration_date",
        )

    metrics_payload = payload.get("metrics")
    if not isinstance(metrics_payload, Mapping):
        raise EvidencePackError(f"{context}.metrics must be an object")
    missing_metrics = sorted(REQUIRED_METRICS.difference(metrics_payload))
    if missing_metrics:
        raise EvidencePackError(
            f"{context}.metrics is missing: {', '.join(missing_metrics)}"
        )
    metrics = {
        str(name): _finite(value, f"{context}.metrics.{name}")
        for name, value in metrics_payload.items()
    }
    for name in REQUIRED_METRICS:
        if metrics[name] < 0:
            raise EvidencePackError(f"{context}.metrics.{name} must be non-negative")

    return EvidenceRecord(
        record_id=_required_string(payload, "record_id", context),
        animal_id=_required_string(payload, "animal_id", context),
        session_id=_required_string(payload, "session_id", context),
        cell_id=_required_string(payload, "cell_id", context),
        cell_type=cell_type,
        identity_method=_required_string(payload, "identity_method", context),
        network_state=_choice(payload, "network_state", NETWORK_STATES, context),
        condition=_choice(payload, "condition", CONDITIONS, context),
        parameter_set_id=_required_string(payload, "parameter_set_id", context),
        paired_group_id=_required_string(payload, "paired_group_id", context),
        split=_choice(payload, "split", SPLITS, context),
        provenance_type=_choice(
            payload,
            "provenance_type",
            {"direct_experimental", "validated_high_fidelity_model"},
            context,
        ),
        trace_path=_safe_relative_path(
            _required_string(payload, "trace_path", context),
            f"{context}.trace_path",
        ),
        trace_sha256=_sha256(payload.get("trace_sha256"), f"{context}.trace_sha256"),
        exporter_id=_required_string(payload, "exporter_id", context),
        stimulation=stimulation,
        local_dose=local_dose,
        windows_ms=_parse_windows(payload.get("windows_ms"), f"{context}.windows_ms"),
        metrics=metrics,
        mechanism_ids=mechanism_ids,
        license=_parse_license(payload.get("license"), f"{context}.license"),
    )


def _parse_dn54_block(payload: object, index: int) -> DN54BlockAsset:
    context = f"dn54_blocks[{index}]"
    if not isinstance(payload, Mapping):
        raise EvidencePackError(f"{context} must be an object")
    block = _choice(payload, "block", set(DN54_BLOCK_TARGETS), context)
    provenance_type = _required_string(payload, "provenance_type", context)
    normalized_provenance = provenance_type.lower()
    if any(marker in normalized_provenance for marker in SYNTHETIC_PROVENANCE_MARKERS):
        raise EvidencePackError(f"{context}.provenance_type cannot be synthetic or proxy")
    return DN54BlockAsset(
        block=block,
        source_path=_safe_relative_path(
            _required_string(payload, "source_path", context),
            f"{context}.source_path",
        ),
        sha256=_sha256(payload.get("sha256"), f"{context}.sha256"),
        provenance_type=provenance_type,
        license=_parse_license(payload.get("license"), f"{context}.license"),
    )


def _parse_local_dose_asset(payload: object, index: int) -> LocalDoseAsset:
    context = f"local_dose_assets[{index}]"
    if not isinstance(payload, Mapping):
        raise EvidencePackError(f"{context} must be an object")
    asset_type = _choice(payload, "asset_type", LOCAL_DOSE_ASSET_TYPES, context)
    audit_path = payload.get("formal_acoustic_audit_path")
    audit_sha256 = payload.get("formal_acoustic_audit_sha256")
    if asset_type == "formal_acoustic_field":
        if not isinstance(audit_path, str):
            raise EvidencePackError(
                f"{context}.formal_acoustic_audit_path is required for formal_acoustic_field"
            )
        parsed_audit_path = _safe_relative_path(
            audit_path, f"{context}.formal_acoustic_audit_path"
        )
        parsed_audit_sha256 = _sha256(
            audit_sha256, f"{context}.formal_acoustic_audit_sha256"
        )
    else:
        if audit_path is not None or audit_sha256 is not None:
            raise EvidencePackError(
                f"{context} formal acoustic audit fields are only valid for formal_acoustic_field"
            )
        parsed_audit_path = None
        parsed_audit_sha256 = None
    return LocalDoseAsset(
        asset_id=_required_string(payload, "asset_id", context),
        asset_type=asset_type,
        source_path=_safe_relative_path(
            _required_string(payload, "source_path", context),
            f"{context}.source_path",
        ),
        sha256=_sha256(payload.get("sha256"), f"{context}.sha256"),
        protocol_id=_required_string(payload, "protocol_id", context),
        license=_parse_license(payload.get("license"), f"{context}.license"),
        formal_acoustic_audit_path=parsed_audit_path,
        formal_acoustic_audit_sha256=parsed_audit_sha256,
    )


def _validate_animal_splits(records: tuple[EvidenceRecord, ...]) -> None:
    animal_splits: dict[str, set[str]] = {}
    for record in records:
        animal_splits.setdefault(record.animal_id, set()).add(record.split)
    leaked = sorted(animal for animal, splits in animal_splits.items() if len(splits) > 1)
    if leaked:
        raise EvidencePackError(
            "Animals cannot cross discovery/validation/independent splits: "
            + ", ".join(leaked)
        )


def _validate_formal_pack(manifest: EvidencePackManifest) -> None:
    if any(record.provenance_type != "direct_experimental" for record in manifest.records):
        raise EvidencePackError("Formal evidence packs require direct_experimental provenance")
    required_local_dose_fields = {
        "pressure_uncertainty_fraction",
        "pressure_evidence_method",
        "pressure_evidence_sha256",
        "pressure_protocol_matched",
        "calibration_pressure_error_fraction",
        "calibration_evidence_license",
        "calibration_license_reuse_verified",
        "temperature_evidence_method",
        "temperature_evidence_sha256",
        "temperature_protocol_matched",
        "temperature_evidence_license",
        "temperature_license_reuse_verified",
        "pressure_evidence_asset_id",
        "temperature_evidence_asset_id",
    }
    assets_by_id = {asset.asset_id: asset for asset in manifest.local_dose_assets}
    for record in manifest.records:
        missing_dose_fields = sorted(required_local_dose_fields.difference(record.local_dose))
        if missing_dose_fields:
            raise EvidencePackError(
                f"Formal record {record.record_id} local_dose is missing provenance fields: "
                + ", ".join(missing_dose_fields)
            )
        if record.local_dose["pressure_protocol_matched"] is not True:
            raise EvidencePackError(
                f"Formal record {record.record_id} requires pressure_protocol_matched=true"
            )
        if record.local_dose["temperature_protocol_matched"] is not True:
            raise EvidencePackError(
                f"Formal record {record.record_id} requires temperature_protocol_matched=true"
            )
        if record.local_dose["calibration_license_reuse_verified"] is not True:
            raise EvidencePackError(
                f"Formal record {record.record_id} requires reusable calibration evidence"
            )
        if record.local_dose["temperature_license_reuse_verified"] is not True:
            raise EvidencePackError(
                f"Formal record {record.record_id} requires reusable temperature evidence"
            )
        pressure_asset = assets_by_id.get(
            str(record.local_dose["pressure_evidence_asset_id"])
        )
        temperature_asset = assets_by_id.get(
            str(record.local_dose["temperature_evidence_asset_id"])
        )
        if pressure_asset is None:
            raise EvidencePackError(
                f"Formal record {record.record_id} references unknown pressure evidence asset"
            )
        if temperature_asset is None:
            raise EvidencePackError(
                f"Formal record {record.record_id} references unknown temperature evidence asset"
            )
        if pressure_asset.protocol_id != record.parameter_set_id:
            raise EvidencePackError(
                f"Formal record {record.record_id} pressure asset protocol does not match parameter_set_id"
            )
        if temperature_asset.protocol_id != record.parameter_set_id:
            raise EvidencePackError(
                f"Formal record {record.record_id} temperature asset protocol does not match parameter_set_id"
            )
        if pressure_asset.sha256 != record.local_dose["pressure_evidence_sha256"]:
            raise EvidencePackError(
                f"Formal record {record.record_id} pressure evidence hash does not match registered asset"
            )
        if temperature_asset.sha256 != record.local_dose["temperature_evidence_sha256"]:
            raise EvidencePackError(
                f"Formal record {record.record_id} temperature evidence hash does not match registered asset"
            )
        if not pressure_asset.license.redistribution_allowed:
            raise EvidencePackError(
                f"Formal record {record.record_id} pressure asset license is not reusable"
            )
        if not temperature_asset.license.redistribution_allowed:
            raise EvidencePackError(
                f"Formal record {record.record_id} temperature asset license is not reusable"
            )
        if pressure_asset.license.identifier != record.local_dose["calibration_evidence_license"]:
            raise EvidencePackError(
                f"Formal record {record.record_id} pressure asset license does not match local_dose"
            )
        if temperature_asset.license.identifier != record.local_dose["temperature_evidence_license"]:
            raise EvidencePackError(
                f"Formal record {record.record_id} temperature asset license does not match local_dose"
            )
        calibration_error = float(record.local_dose["calibration_pressure_error_fraction"])
        if calibration_error > FORMAL_CALIBRATION_PRESSURE_ERROR_LIMIT:
            raise EvidencePackError(
                f"Formal record {record.record_id} calibration pressure error must be <=10%"
            )
        pressure_method = str(record.local_dose["pressure_evidence_method"])
        expected_pressure_asset_type = {
            "hydrophone_measured": "pressure_calibration",
            "validated_skull_aware_field": "formal_acoustic_field",
        }[pressure_method]
        if pressure_asset.asset_type != expected_pressure_asset_type:
            raise EvidencePackError(
                f"Formal record {record.record_id} pressure evidence method does not match asset type"
            )
        expected_temperature_asset_type = {
            "measured_in_situ": "temperature_measurement",
            "validated_bioheat_simulation": "validated_bioheat_simulation",
        }[str(record.local_dose["temperature_evidence_method"])]
        if temperature_asset.asset_type != expected_temperature_asset_type:
            raise EvidencePackError(
                f"Formal record {record.record_id} temperature evidence method does not match asset type"
            )
        if pressure_method == "hydrophone_measured":
            missing_hydrophone = sorted(
                {"hydrophone_model", "hydrophone_calibration_date"}.difference(record.local_dose)
            )
            if missing_hydrophone:
                raise EvidencePackError(
                    f"Formal record {record.record_id} hydrophone provenance is missing: "
                    + ", ".join(missing_hydrophone)
                )
        if pressure_method == "validated_skull_aware_field" and (
            "acoustic_field_asset_sha256" not in record.local_dose
        ):
            raise EvidencePackError(
                f"Formal record {record.record_id} requires acoustic_field_asset_sha256"
            )
        frequency_mhz = record.stimulation["carrier_freq_hz"] / 1_000_000.0
        if frequency_mhz <= 0:
            raise EvidencePackError(
                f"Formal record {record.record_id} carrier frequency must be positive"
            )
        expected_mi = (float(record.local_dose["pressure_kpa"]) / 1000.0) / math.sqrt(
            frequency_mhz
        )
        observed_mi = float(record.local_dose["mechanical_index"])
        mi_tolerance = max(
            FORMAL_MI_ABSOLUTE_TOLERANCE,
            expected_mi * FORMAL_MI_RELATIVE_TOLERANCE,
        )
        if abs(observed_mi - expected_mi) > mi_tolerance:
            raise EvidencePackError(
                f"Formal record {record.record_id} mechanical_index is inconsistent with "
                "local pressure and carrier frequency"
            )
    observed_conditions = {record.condition for record in manifest.records}
    missing_conditions = sorted(
        FORMAL_REQUIRED_CONDITIONS[manifest.study_stage].difference(observed_conditions)
    )
    if missing_conditions:
        raise EvidencePackError(
            "Formal evidence pack is missing required controls: "
            + ", ".join(missing_conditions)
        )
    if manifest.study_stage == "ex_vivo":
        observed_cell_types = {record.cell_type for record in manifest.records}
        missing_cell_types = sorted(set(CELL_TYPES).difference(observed_cell_types))
        if missing_cell_types:
            raise EvidencePackError(
                "Formal ex_vivo evidence requires all DN cell types: "
                + ", ".join(missing_cell_types)
            )
        for cell_type in CELL_TYPES:
            cell_records = [record for record in manifest.records if record.cell_type == cell_type]
            animals = {record.animal_id for record in cell_records}
            direct_parameter_sets = {
                record.parameter_set_id
                for record in cell_records
                if record.condition == "dn_focus_direct"
            }
            if len({record.cell_id for record in cell_records}) < 10 or len(animals) < 5:
                raise EvidencePackError(
                    f"Formal ex_vivo {cell_type} requires >=10 cells from >=5 animals"
                )
            if len(direct_parameter_sets) < 2:
                raise EvidencePackError(
                    f"Formal ex_vivo {cell_type} requires >=2 direct parameter sets"
                )
    if manifest.study_stage == "sca":
        states = {record.network_state for record in manifest.records}
        if states != NETWORK_STATES:
            raise EvidencePackError("Formal SCA evidence requires paired normal and sca states")


def parse_evidence_pack_manifest(payload: Mapping[str, Any]) -> EvidencePackManifest:
    schema_version = _required_string(payload, "schema_version", "manifest")
    if schema_version != SCHEMA_VERSION:
        raise EvidencePackError(f"Unsupported evidence-pack schema_version: {schema_version}")
    pack_id = _required_string(payload, "pack_id", "manifest")
    preregistration_id = _required_string(payload, "preregistration_id", "manifest")
    study_stage = _choice(payload, "study_stage", STUDY_STAGES, "manifest")
    evidence_mode = _choice(payload, "evidence_mode", EVIDENCE_MODES, "manifest")
    records_payload = payload.get("records")
    if not isinstance(records_payload, list) or not records_payload:
        raise EvidencePackError("manifest.records must be a non-empty list")
    records = tuple(_parse_record(record, index) for index, record in enumerate(records_payload))
    record_ids = [record.record_id for record in records]
    if len(record_ids) != len(set(record_ids)):
        raise EvidencePackError("manifest.records contains duplicate record_id values")
    _validate_animal_splits(records)
    blocks_payload = payload.get("dn54_blocks", [])
    if not isinstance(blocks_payload, list):
        raise EvidencePackError("manifest.dn54_blocks must be a list")
    dn54_blocks = tuple(
        _parse_dn54_block(block, index) for index, block in enumerate(blocks_payload)
    )
    block_names = [block.block for block in dn54_blocks]
    if len(block_names) != len(set(block_names)):
        raise EvidencePackError("manifest.dn54_blocks contains duplicate block values")
    local_dose_assets_payload = payload.get("local_dose_assets", [])
    if not isinstance(local_dose_assets_payload, list):
        raise EvidencePackError("manifest.local_dose_assets must be a list")
    local_dose_assets = tuple(
        _parse_local_dose_asset(asset, index)
        for index, asset in enumerate(local_dose_assets_payload)
    )
    local_dose_asset_ids = [asset.asset_id for asset in local_dose_assets]
    if len(local_dose_asset_ids) != len(set(local_dose_asset_ids)):
        raise EvidencePackError("manifest.local_dose_assets contains duplicate asset_id values")
    manifest = EvidencePackManifest(
        schema_version=schema_version,
        pack_id=pack_id,
        preregistration_id=preregistration_id,
        study_stage=study_stage,
        evidence_mode=evidence_mode,
        records=records,
        local_dose_assets=local_dose_assets,
        dn54_blocks=dn54_blocks,
    )
    if evidence_mode == "formal":
        _validate_formal_pack(manifest)
    return manifest
