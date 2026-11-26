import csv
import json
from pathlib import Path

import pytest

from dn_sca_tus.assets import sha256_file
from dn_sca_tus.benchmark.dn_tus_calibration import (
    AdapterAssetError,
    IStimAdapter,
    calibrate_dn_tus_adapter,
    fit_phenomenological_istim_adapter,
    load_formal_istim_adapter,
)
from dn_sca_tus.benchmark.dn_tus_schema import (
    EXPECTED_UNITS,
    FormalAdapterBlockedError,
    StimulationPoint,
    load_dn_response_surface,
)
from dn_sca_tus.paths import package_root


CELL_TYPE = "dn_excitatory_glutamatergic"


def _write_hypothesis_surface(tmp_path: Path) -> tuple[Path, Path]:
    asset = tmp_path / "dn_e.csv"
    row = {
        "pressure_peak_kpa": 0.0,
        "carrier_freq_hz": 500000.0,
        "prf_hz": 0.0,
        "duty_cycle": 0.0,
        "pulse_width_ms": 0.0,
        "train_duration_ms": 500.0,
        "inter_train_interval_ms": 0.0,
        "phase_rad": 0.0,
        "baseline_state_id": "normal_v2_locked",
        "temperature_delta_c": 0.0,
        "cell_type": CELL_TYPE,
        "sample_id": "proxy-1",
        "source_id": "HYPOTHESIS:1",
        "evidence_level": "hypothesis_only",
        "response_direction": "enhancement",
        "pre_rate_hz": 50.0,
        "during_rate_hz": 60.0,
        "post_rate_hz": 52.0,
        "locking_value": 0.2,
        "isi_cv": 0.3,
        "burst_fraction": 0.05,
        "pause_fraction": 0.0,
        "adaptation_index": 0.1,
        "rebound_peak_hz": 55.0,
        "rebound_latency_ms": 20.0,
        "recovery_time_ms": 100.0,
    }
    with asset.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)
    manifest = tmp_path / "dn_e_manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "asset_type": "dn_tus_response_surface",
                "cell_type": CELL_TYPE,
                "status": "blocked_hypothesis_only",
                "evidence_level": "hypothesis_only",
                "sha256": sha256_file(asset),
                "source_ids": ["HYPOTHESIS:1"],
                "units": EXPECTED_UNITS,
            }
        ),
        encoding="utf-8",
    )
    return asset, manifest


def _simulator(adapter: IStimAdapter) -> dict[str, float]:
    return {
        "pre_rate_hz": 50.0,
        "during_rate_hz": 50.0 + adapter.during_current_pa / 10.0,
        "post_rate_hz": 50.0 + adapter.post_current_pa / 10.0,
        "locking_value": 0.2,
        "isi_cv": 0.3,
        "burst_fraction": 0.05,
        "pause_fraction": 0.0,
        "adaptation_index": 0.1,
        "rebound_peak_hz": 55.0,
        "rebound_latency_ms": 20.0,
        "recovery_time_ms": 100.0,
    }


def test_formal_adapter_is_blocked_for_hypothesis_only_surface(tmp_path: Path):
    asset, manifest = _write_hypothesis_surface(tmp_path)
    surface = load_dn_response_surface(CELL_TYPE, asset, manifest)
    point = StimulationPoint(0.0, 500000.0, 0.0, 0.0, 0.0, 500.0, 0.0, 0.0)
    with pytest.raises(FormalAdapterBlockedError):
        fit_phenomenological_istim_adapter(surface, point, "normal_v2_locked", _simulator, maxiter=1)


def test_hypothesis_fit_is_explicit_and_cell_type_specific(tmp_path: Path):
    asset, manifest = _write_hypothesis_surface(tmp_path)
    surface = load_dn_response_surface(CELL_TYPE, asset, manifest)
    point = StimulationPoint(0.0, 500000.0, 0.0, 0.0, 0.0, 500.0, 0.0, 0.0)
    result = fit_phenomenological_istim_adapter(
        surface,
        point,
        "normal_v2_locked",
        _simulator,
        seed=4,
        maxiter=1,
        allow_hypothesis_only=True,
    )
    assert result.status == "hypothesis_only"
    assert result.adapter.cell_type == CELL_TYPE
    assert result.adapter.response_surface_sha256 == surface.sha256
    assert result.observed_metrics["during_rate_hz"] == pytest.approx(60.0, abs=0.5)


def test_public_calibration_writes_hypothesis_manifest_only_when_opted_in(tmp_path: Path):
    asset, manifest = _write_hypothesis_surface(tmp_path)
    protocol = package_root() / "assets/protocols/dn_tus/enhancement_protocol.json"
    with pytest.raises(FormalAdapterBlockedError):
        calibrate_dn_tus_adapter(
            CELL_TYPE,
            response_asset=asset,
            response_manifest=manifest,
            protocol_asset=protocol,
            output_dir=tmp_path / "formal",
            simulator=_simulator,
            maxiter=1,
        )
    result = calibrate_dn_tus_adapter(
        CELL_TYPE,
        response_asset=asset,
        response_manifest=manifest,
        protocol_asset=protocol,
        output_dir=tmp_path / "hypothesis",
        simulator=_simulator,
        seed=5,
        maxiter=1,
        allow_hypothesis_only=True,
    )
    assert result["status"] == "hypothesis_only"
    payload = json.loads(Path(result["output"]).read_text(encoding="utf-8"))
    assert payload["adapter_type"] == "dn_tus_phenomenological_i_stim"
    assert payload["pressure_points_kpa"] == [0.0]
    assert len(payload["during_current_pA"]) == 1
    assert set(payload["source_hashes"]) == {"response_surface_sha256", "protocol_sha256"}
    assert "cell_type_gain" not in json.dumps(payload)
    with pytest.raises(AdapterAssetError, match="not formal"):
        load_formal_istim_adapter(result["output"])
