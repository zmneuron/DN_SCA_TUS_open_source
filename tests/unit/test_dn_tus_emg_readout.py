from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path

import pytest

from dn_sca_tus.assets import sha256_file
from dn_sca_tus.readout import (
    DnMotorFeatures,
    EmgModelAssetError,
    EmgPrediction,
    FeatureOutOfDomainError,
    OutputOutOfRangeError,
    compare_sham_off_focus,
    default_hypothesis_model,
    fit_open_emg_dataset,
    load_emg_readout_model,
    save_emg_readout_model,
)


def test_hypothesis_default_is_nonfeedback_and_fail_closed():
    model = default_hypothesis_model()
    features = DnMotorFeatures(60.0, 0.15, 0.3, 75.0)
    prediction = model.predict(features)
    assert model.evidence_level == "hypothesis_only"
    assert model.metadata["feedback_to_network"] is False
    assert 0.0 < prediction.event_probability < 1.0
    assert prediction.amplitude > 0.0
    assert prediction.latency_ms > 0.0
    assert features == DnMotorFeatures(60.0, 0.15, 0.3, 75.0)
    with pytest.raises(FeatureOutOfDomainError, match="extrapolation"):
        model.predict(DnMotorFeatures(101.0, 0.15, 0.3, 75.0))


def test_model_asset_hash_and_evidence_are_verified(tmp_path: Path):
    model = default_hypothesis_model()
    model_path, manifest_path = save_emg_readout_model(
        model,
        tmp_path / "model.json",
        tmp_path / "manifest.json",
    )
    loaded = load_emg_readout_model(model_path, manifest_path)
    assert loaded.model_id == model.model_id
    payload = json.loads(model_path.read_text(encoding="utf-8"))
    payload["heads"]["amplitude"]["intercept"] += 1.0
    model_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(EmgModelAssetError, match="SHA-256"):
        load_emg_readout_model(model_path, manifest_path)


def test_repository_hypothesis_asset_matches_manifest():
    root = Path(__file__).resolve().parents[2]
    model = load_emg_readout_model(
        root / "research/dn_tus_emg/hypothesis_only_default_model.json",
        root / "research/dn_tus_emg/hypothesis_only_default_model_manifest.json",
    )
    assert model.to_dict() == default_hypothesis_model().to_dict()
    assert model.evidence_level == "hypothesis_only"
    assert model.metadata["formal_candidate_eligible"] is False


def test_output_range_is_rejected_instead_of_clipped():
    model = default_hypothesis_model()
    strict = replace(
        model,
        amplitude_head=replace(model.amplitude_head, output_range=(0.05, 0.06)),
    )
    with pytest.raises(OutputOutOfRangeError, match="outside"):
        strict.predict(DnMotorFeatures(60.0, 0.15, 0.3, 75.0))


def test_open_data_fit_uses_convex_hull_and_preserves_provenance(tmp_path: Path):
    dataset = tmp_path / "open_emg.csv"
    rows = []
    feature_rows = [
        (20.0, 0.02, 0.05, 25.0),
        (80.0, 0.02, 0.05, 25.0),
        (20.0, 0.40, 0.05, 25.0),
        (20.0, 0.02, 0.70, 25.0),
        (20.0, 0.02, 0.05, 120.0),
        (75.0, 0.30, 0.55, 100.0),
        (50.0, 0.20, 0.35, 70.0),
        (35.0, 0.10, 0.20, 50.0),
    ]
    for index, (rate, burst, locking, rebound) in enumerate(feature_rows):
        event = int(index in {1, 3, 4, 5, 6})
        rows.append(
            {
                "sample_id": f"sample-{index}",
                "source_id": "DOI:10.example/open",
                "source_url": "https://example.org/open-data",
                "license_id": "CC-BY-4.0",
                "species": "Rattus norvegicus",
                "anatomical_region": "deep cerebellar nuclei",
                "evidence_level": "regional_open_data",
                "dn_e_rate_hz": rate,
                "dn_e_burst_fraction": burst,
                "dn_e_locking_value": locking,
                "dn_e_rebound_peak_hz": rebound,
                "emg_event": event,
                "emg_amplitude": 0.5 + rate / 100.0 if event else 0.0,
                "emg_latency_ms": 80.0 - rate / 2.0 if event else 0.0,
            }
        )
    with dataset.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    model = fit_open_emg_dataset(dataset, model_id="research.test_open_emg")
    assert model.status == "research_only"
    assert model.evidence_level == "regional_open_data"
    assert model.source_data_sha256 == sha256_file(dataset)
    assert model.metadata["formal_candidate_eligible"] is False
    inside = DnMotorFeatures(*feature_rows[6])
    assert model.predict(inside).event_probability > 0.0
    with pytest.raises(FeatureOutOfDomainError):
        model.predict(DnMotorFeatures(80.0, 0.40, 0.70, 120.0))


def test_sham_off_focus_comparison_requires_paired_specific_effect():
    def prediction(probability: float) -> EmgPrediction:
        return EmgPrediction(probability, 1.0, 30.0, "hypothesis_only", "test")

    focus = [prediction(value) for value in (0.7, 0.8, 0.75, 0.72, 0.78, 0.74, 0.76, 0.71, 0.79, 0.77)]
    sham = [prediction(0.30)] * 10
    off_focus = [prediction(0.34)] * 10
    result = compare_sham_off_focus(focus, sham, off_focus)
    assert result.direction_consistency == 1.0
    assert result.focus_minus_sham > result.off_focus_minus_sham
    assert result.specificity_passed is True
