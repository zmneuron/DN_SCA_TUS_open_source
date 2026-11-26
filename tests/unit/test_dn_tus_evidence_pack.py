from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from dn_sca_tus.assets import sha256_file
from dn_sca_tus.benchmark.dn_tus_schema import CELL_TYPES
from dn_sca_tus.evidence_pack import (
    EvidencePackError,
    EvidencePackImportError,
    import_evidence_pack,
    parse_evidence_pack_manifest,
)


def _record(
    trace_sha256: str,
    *,
    record_id: str = "record-1",
    animal_id: str = "animal-1",
    cell_id: str = "cell-1",
    cell_type: str = CELL_TYPES[0],
    condition: str = "dn_focus_direct",
    parameter_set_id: str = "enhancement-100",
    split: str = "discovery",
) -> dict:
    return {
        "record_id": record_id,
        "animal_id": animal_id,
        "session_id": f"session-{animal_id}",
        "cell_id": cell_id,
        "cell_type": cell_type,
        "identity_method": "projection_and_histology_confirmed",
        "network_state": "normal",
        "condition": condition,
        "parameter_set_id": parameter_set_id,
        "paired_group_id": f"pair-{animal_id}",
        "split": split,
        "provenance_type": "direct_experimental",
        "trace_path": "trace.csv",
        "trace_sha256": trace_sha256,
        "exporter_id": "ephys-exporter-v1",
        "stimulation": {
            "pressure_peak_kpa": 100.0,
            "carrier_freq_hz": 500000.0,
            "prf_hz": 500.0,
            "duty_cycle": 0.1,
            "pulse_width_ms": 0.2,
            "train_duration_ms": 250.0,
        },
        "local_dose": {
            "pressure_kpa": 95.0,
            "temperature_rise_c": 0.1,
            "mechanical_index": 0.2,
            "provider": "hydrophone_calibrated",
            "evidence_level": "direct_experimental",
        },
        "windows_ms": {
            "pre": [0.0, 500.0],
            "during": [500.0, 750.0],
            "post": [750.0, 1250.0],
        },
        "metrics": {
            "pre_rate_hz": 50.0,
            "during_rate_hz": 55.0,
            "post_rate_hz": 50.5,
            "burst_index": 0.1,
            "rebound_peak_hz": 56.0,
            "recovery_time_ms": 120.0,
        },
        "mechanism_ids": ["direct_fast_excitation"],
        "license": {
            "identifier": "INTERNAL-RESEARCH-NO-REDISTRIBUTION",
            "redistribution_allowed": False,
            "terms_uri": "https://example.org/data-terms",
        },
    }


def _manifest(records: list[dict], *, mode: str = "pilot", stage: str = "ex_vivo") -> dict:
    manifest = {
        "schema_version": "2.0",
        "pack_id": "pack-1",
        "preregistration_id": "dn-tus-real-bidirectional-20260724",
        "study_stage": stage,
        "evidence_mode": mode,
        "records": records,
    }
    if mode == "formal":
        assets = []
        for parameter_set_id in sorted({record["parameter_set_id"] for record in records}):
            assets.extend(
                [
                    {
                        "asset_id": f"pressure-{parameter_set_id}",
                        "asset_type": "pressure_calibration",
                        "source_path": f"assets/pressure-{parameter_set_id}.json",
                        "sha256": "a" * 64,
                        "protocol_id": parameter_set_id,
                        "license": {
                            "identifier": "CC-BY-4.0",
                            "redistribution_allowed": True,
                            "terms_uri": "https://creativecommons.org/licenses/by/4.0/",
                        },
                    },
                    {
                        "asset_id": f"temperature-{parameter_set_id}",
                        "asset_type": "temperature_measurement",
                        "source_path": f"assets/temperature-{parameter_set_id}.json",
                        "sha256": "b" * 64,
                        "protocol_id": parameter_set_id,
                        "license": {
                            "identifier": "CC-BY-4.0",
                            "redistribution_allowed": True,
                            "terms_uri": "https://creativecommons.org/licenses/by/4.0/",
                        },
                    },
                ]
            )
        manifest["local_dose_assets"] = assets
    return manifest


def _with_formal_local_dose(record: dict) -> dict:
    pressure_kpa = record["local_dose"]["pressure_kpa"]
    frequency_mhz = record["stimulation"]["carrier_freq_hz"] / 1_000_000.0
    record["local_dose"].update(
        {
            "pressure_uncertainty_fraction": 0.08,
            "pressure_evidence_method": "hydrophone_measured",
            "pressure_evidence_sha256": "a" * 64,
            "pressure_protocol_matched": True,
            "calibration_pressure_error_fraction": 0.08,
            "calibration_evidence_license": "CC-BY-4.0",
            "calibration_license_reuse_verified": True,
            "hydrophone_model": "ONDA HGL-0085",
            "hydrophone_calibration_date": "2026-07-01",
            "temperature_evidence_method": "measured_in_situ",
            "temperature_evidence_sha256": "b" * 64,
            "temperature_protocol_matched": True,
            "temperature_evidence_license": "CC-BY-4.0",
            "temperature_license_reuse_verified": True,
            "pressure_evidence_asset_id": f"pressure-{record['parameter_set_id']}",
            "temperature_evidence_asset_id": f"temperature-{record['parameter_set_id']}",
            "mechanical_index": (pressure_kpa / 1000.0) / math.sqrt(frequency_mhz),
        }
    )
    return record


def test_pilot_evidence_pack_import_verifies_and_copies_trace(tmp_path: Path):
    trace = tmp_path / "trace.csv"
    trace.write_text("time_ms,voltage_mv\n0,-65\n", encoding="utf-8")
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(_manifest([_record(sha256_file(trace))])),
        encoding="utf-8",
    )
    output = tmp_path / "imported"
    report = import_evidence_pack(manifest_path, output)
    assert report["passed"]
    assert report["formal_dn54_input_allowed"] is False
    assert (output / "raw" / "record-1" / "trace.csv").is_file()
    assert (output / "normalized_manifest.json").is_file()


def test_evidence_pack_rejects_trace_hash_mismatch(tmp_path: Path):
    trace = tmp_path / "trace.csv"
    trace.write_text("changed", encoding="utf-8")
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(_manifest([_record("0" * 64)])),
        encoding="utf-8",
    )
    with pytest.raises(EvidencePackImportError, match="hash mismatch"):
        import_evidence_pack(manifest_path, tmp_path / "imported")


def test_evidence_pack_rejects_animal_split_leakage():
    records = [
        _record("0" * 64, record_id="a", split="discovery"),
        _record("0" * 64, record_id="b", cell_id="cell-2", split="validation"),
    ]
    with pytest.raises(EvidencePackError, match="cannot cross"):
        parse_evidence_pack_manifest(_manifest(records))


def test_formal_in_vivo_pack_requires_full_control_matrix():
    with pytest.raises(EvidencePackError, match="missing required controls"):
        parse_evidence_pack_manifest(
            _manifest(
                [_with_formal_local_dose(_record("0" * 64))],
                mode="formal",
                stage="in_vivo",
            )
        )


def test_formal_ex_vivo_pack_enforces_subtype_sample_and_parameter_minima():
    records = []
    for type_index, cell_type in enumerate(CELL_TYPES):
        for cell_index in range(10):
            animal_id = f"animal-{type_index}-{cell_index % 5}"
            cell_id = f"cell-{type_index}-{cell_index}"
            for condition, parameter in (
                ("all_off", "all-off"),
                ("sham", "sham"),
                ("dn_focus_direct", "direct-low"),
                ("dn_focus_direct", "direct-high"),
            ):
                records.append(
                    _with_formal_local_dose(_record(
                        "0" * 64,
                        record_id=f"{cell_id}-{condition}-{parameter}",
                        animal_id=animal_id,
                        cell_id=cell_id,
                        cell_type=cell_type,
                        condition=condition,
                        parameter_set_id=parameter,
                    ))
                )
    manifest = parse_evidence_pack_manifest(_manifest(records, mode="formal"))
    assert manifest.evidence_mode == "formal"
    assert len(manifest.records) == 120


@pytest.mark.parametrize(
    "missing_field",
    [
        "pressure_evidence_sha256",
        "temperature_evidence_sha256",
        "calibration_evidence_license",
        "temperature_evidence_license",
    ],
)
def test_formal_pack_rejects_missing_local_dose_provenance(missing_field: str):
    record = _with_formal_local_dose(_record("0" * 64))
    del record["local_dose"][missing_field]
    with pytest.raises(EvidencePackError, match="missing provenance fields"):
        parse_evidence_pack_manifest(_manifest([record], mode="formal"))


def test_formal_pack_rejects_unmatched_local_dose_protocol():
    record = _with_formal_local_dose(_record("0" * 64))
    record["local_dose"]["pressure_protocol_matched"] = False
    with pytest.raises(EvidencePackError, match="pressure_protocol_matched=true"):
        parse_evidence_pack_manifest(_manifest([record], mode="formal"))


def test_formal_pack_rejects_calibration_error_above_ten_percent():
    record = _with_formal_local_dose(_record("0" * 64))
    record["local_dose"]["calibration_pressure_error_fraction"] = 0.11
    with pytest.raises(EvidencePackError, match="pressure error must be <=10%"):
        parse_evidence_pack_manifest(_manifest([record], mode="formal"))


def test_formal_pack_rejects_inconsistent_mechanical_index():
    record = _with_formal_local_dose(_record("0" * 64))
    record["local_dose"]["mechanical_index"] = 0.9
    with pytest.raises(EvidencePackError, match="mechanical_index is inconsistent"):
        parse_evidence_pack_manifest(_manifest([record], mode="formal"))


def test_formal_pack_rejects_unknown_local_dose_asset():
    record = _with_formal_local_dose(_record("0" * 64))
    record["local_dose"]["pressure_evidence_asset_id"] = "not-registered"
    with pytest.raises(EvidencePackError, match="unknown pressure evidence asset"):
        parse_evidence_pack_manifest(_manifest([record], mode="formal"))


def test_formal_pack_rejects_local_dose_hash_not_bound_to_asset():
    record = _with_formal_local_dose(_record("0" * 64))
    manifest = _manifest([record], mode="formal")
    manifest["local_dose_assets"][0]["sha256"] = "f" * 64
    with pytest.raises(EvidencePackError, match="hash does not match registered asset"):
        parse_evidence_pack_manifest(manifest)


def test_pilot_pack_keeps_legacy_local_dose_screening_compatible():
    manifest = parse_evidence_pack_manifest(_manifest([_record("0" * 64)]))
    assert manifest.evidence_mode == "pilot"
    assert "pressure_evidence_sha256" not in manifest.records[0].local_dose


def test_formal_record_with_complete_local_dose_provenance_reaches_other_gates():
    record = _with_formal_local_dose(_record("0" * 64))
    with pytest.raises(EvidencePackError, match="missing required controls"):
        parse_evidence_pack_manifest(_manifest([record], mode="formal"))


def test_importer_builds_dn54_bridge_but_keeps_incomplete_pack_blocked(tmp_path: Path):
    trace = tmp_path / "trace.csv"
    trace.write_text("time_ms,voltage_mv\n0,-65\n", encoding="utf-8")
    acoustic = tmp_path / "acoustic.csv"
    acoustic.write_text("pressure_kpa\n100\n", encoding="utf-8")
    payload = _manifest([_record(sha256_file(trace))])
    payload["dn54_blocks"] = [
        {
            "block": "acoustic_dose",
            "source_path": "acoustic.csv",
            "sha256": sha256_file(acoustic),
            "provenance_type": "skull_aware_simulation",
            "license": {
                "identifier": "INTERNAL-RESEARCH-NO-REDISTRIBUTION",
                "redistribution_allowed": False,
                "terms_uri": "https://example.org/data-terms",
            },
        }
    ]
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    output = tmp_path / "imported"
    report = import_evidence_pack(manifest_path, output)
    assert not report["formal_dn54_input_allowed"]
    assert "safety" in report["missing_dn54_blocks"]
    assert (
        output
        / "dn54_data_pack"
        / "templates"
        / "acoustic_dose_real_input_template.csv"
    ).is_file()
