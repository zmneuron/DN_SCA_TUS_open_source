import csv
import json
from pathlib import Path

import pytest

from dn_sca_tus.assets import sha256_file
from dn_sca_tus.benchmark.dn_tus_schema import (
    EXPECTED_UNITS,
    FormalAdapterBlockedError,
    ResponseSurfaceError,
    ResponseSurfaceOutOfHullError,
    StimulationPoint,
    load_dn_response_surface,
    validate_independent_surfaces,
)
from dn_sca_tus.paths import package_root
from dn_sca_tus.stimulation.dn_tus_protocol import (
    ProtocolValidationError,
    load_dn_stimulation_protocol,
)


CELL_TYPES = (
    "dn_excitatory_glutamatergic",
    "dn_inhibitory_local",
    "dn_inhibitory_nucleo_olivary",
)


def _response_row(cell_type: str, pressure: float, source_id: str, evidence: str = "hypothesis_only") -> dict:
    return {
        "pressure_peak_kpa": pressure,
        "carrier_freq_hz": 500000.0,
        "prf_hz": 1000.0,
        "duty_cycle": 0.1,
        "pulse_width_ms": 0.1,
        "train_duration_ms": 500.0,
        "inter_train_interval_ms": 1000.0,
        "phase_rad": 0.0,
        "baseline_state_id": "normal_v2_locked",
        "temperature_delta_c": 0.1,
        "cell_type": cell_type,
        "sample_id": f"sample-{source_id}",
        "source_id": source_id,
        "evidence_level": evidence,
        "response_direction": "enhancement",
        "pre_rate_hz": 50.0,
        "during_rate_hz": 50.0 + pressure / 10.0,
        "post_rate_hz": 50.0,
        "locking_value": 0.2,
        "isi_cv": 0.3,
        "burst_fraction": 0.05,
        "pause_fraction": 0.0,
        "adaptation_index": 0.1,
        "rebound_peak_hz": 55.0,
        "rebound_latency_ms": 20.0,
        "recovery_time_ms": 100.0,
    }


def _write_surface(
    tmp_path: Path,
    cell_type: str,
    *,
    evidence: str = "hypothesis_only",
    status: str = "blocked_hypothesis_only",
) -> tuple[Path, Path]:
    asset = tmp_path / f"{cell_type}.csv"
    rows = [_response_row(cell_type, 100.0, "PMID:1", evidence), _response_row(cell_type, 200.0, "PMID:2", evidence)]
    with asset.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    manifest = tmp_path / f"{cell_type}_manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "asset_type": "dn_tus_response_surface",
                "cell_type": cell_type,
                "status": status,
                "evidence_level": evidence,
                "sha256": sha256_file(asset),
                "source_ids": ["PMID:1", "PMID:2"],
                "units": EXPECTED_UNITS,
            }
        ),
        encoding="utf-8",
    )
    return asset, manifest


def test_response_surface_hash_units_and_convex_hull_fail_closed(tmp_path: Path):
    asset, manifest = _write_surface(tmp_path, CELL_TYPES[0])
    surface = load_dn_response_surface(CELL_TYPES[0], asset, manifest)
    target = surface.lookup(
        StimulationPoint(150.0, 500000.0, 1000.0, 0.1, 0.1, 500.0, 1000.0, 0.0),
        "normal_v2_locked",
    )
    assert target.metrics["during_rate_hz"] == pytest.approx(65.0)
    with pytest.raises(ResponseSurfaceOutOfHullError):
        surface.lookup(
            StimulationPoint(250.0, 500000.0, 1000.0, 0.1, 0.1, 500.0, 1000.0, 0.0),
            "normal_v2_locked",
        )
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["sha256"] = "0" * 64
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ResponseSurfaceError, match="hash"):
        load_dn_response_surface(CELL_TYPES[0], asset, manifest)


def test_three_surfaces_are_independent_and_hypothesis_blocks_formal_adapter(tmp_path: Path):
    surfaces = []
    for cell_type in CELL_TYPES:
        asset, manifest = _write_surface(tmp_path, cell_type)
        surfaces.append(load_dn_response_surface(cell_type, asset, manifest))
    assert set(validate_independent_surfaces(surfaces)) == set(CELL_TYPES)
    with pytest.raises(FormalAdapterBlockedError):
        surfaces[0].require_formal_adapter_ready("enhancement")
    duplicate = [surfaces[0], surfaces[1], surfaces[2].__class__(**{**surfaces[2].__dict__, "path": surfaces[0].path})]
    with pytest.raises(ResponseSurfaceError, match="share"):
        validate_independent_surfaces(duplicate)


def test_repository_lcn_surface_templates_are_empty_and_fail_closed():
    root = package_root() / "assets/calibration/dn_tus"
    surfaces = []
    for cell_type in CELL_TYPES:
        surface = load_dn_response_surface(
            cell_type,
            root / f"{cell_type}_response_surface.csv",
            root / f"{cell_type}_response_surface_manifest.json",
        )
        surfaces.append(surface)
        assert surface.status == "blocked_missing_dn_cell_data"
        assert surface.evidence_level == "template_only"
        assert surface.rows == ()
    assert set(validate_independent_surfaces(surfaces)) == set(CELL_TYPES)


def test_protocol_templates_are_blocked_and_arbitrary_current_is_rejected(tmp_path: Path):
    template = package_root() / "assets/protocols/dn_tus/enhancement_protocol.json"
    protocol = load_dn_stimulation_protocol(template, verify_assets=False)
    assert protocol.status == "blocked_missing_dn_cell_data"
    assert not protocol.formal_network_allowed
    payload = json.loads(template.read_text(encoding="utf-8"))
    payload["I_stim"] = -100.0
    bad = tmp_path / "bad_protocol.json"
    bad.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ProtocolValidationError, match="forbidden"):
        load_dn_stimulation_protocol(bad, verify_assets=False)


def test_discrete_schema_v2_supports_biphasic_formal_contract(tmp_path: Path):
    template = package_root() / "assets/protocols/dn_tus/enhancement_protocol.json"
    payload = json.loads(template.read_text(encoding="utf-8"))
    payload.update(
        {
            "schema_version": 2,
            "expected_direction": "biphasic_enhancement_then_suppression",
            "formal_evidence_pack": {
                "path": None,
                "sha256": None,
                "evidence_level": "direct_experimental",
            },
            "mechanism_identity": {
                "primary_mechanism": "potassium_ahp_adaptation",
                "minimum_ablation_reduction_fraction": 0.5,
            },
            "local_dose_contract": {
                "minimum_dn_coverage_fraction": 0.9,
                "maximum_pc_p95_to_dn_p50_ratio": 0.25,
                "maximum_temperature_rise_c": 1.0,
                "maximum_mechanical_index": 1.9,
            },
        }
    )
    payload["controls"] = sorted(
        set(payload["controls"])
        | {
            "all_off",
            "auditory_matched",
            "somatosensory_matched",
            "pc_shifted_off_focus",
            "dn_lateral_off_focus",
            "direct_plus_sensory",
        }
    )
    path = tmp_path / "biphasic_v2.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    protocol = load_dn_stimulation_protocol(path, verify_assets=False)
    assert protocol.schema_version == 2
    assert protocol.expected_direction == "biphasic_enhancement_then_suppression"
    assert protocol.mechanism_identity["primary_mechanism"] == "potassium_ahp_adaptation"


def test_shared_cell_type_gain_column_is_rejected(tmp_path: Path):
    asset, manifest = _write_surface(tmp_path, CELL_TYPES[0])
    rows = list(csv.DictReader(asset.open(encoding="utf-8")))
    with asset.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[*rows[0], "cell_type_gain"])
        writer.writeheader()
        writer.writerows([{**row, "cell_type_gain": 1.0} for row in rows])
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["sha256"] = sha256_file(asset)
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ResponseSurfaceError, match="cell_type_gain"):
        load_dn_response_surface(CELL_TYPES[0], asset, manifest)
