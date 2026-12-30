import hashlib

import numpy as np
import pytest

from dn_sca_tus.full_network import (
    ClampQuality, CommonSynapticTimeAxis, require_clamp_quality,
    validate_clamp_quality_receipt,
)


def test_clamp_quality_records_correction_and_units():
    quality = ClampQuality(
        holding_potential_mV=-60.0,
        liquid_junction_mV=5.0,
        series_resistance_MOhm=12.0,
        series_resistance_compensation_fraction=0.4,
        temperature_C=34.0,
    )
    receipt = quality.receipt()
    assert receipt["corrected_holding_potential_mV"] == pytest.approx(-65.0)
    validate_clamp_quality_receipt(receipt)
    assert require_clamp_quality(quality, expected_holding_mV=-60.0)["schema"] == "voltage-clamp-quality/1"


@pytest.mark.parametrize(
    "field,value",
    [
        ("series_resistance_MOhm", 0.0),
        ("series_resistance_compensation_fraction", 1.0),
        ("temperature_C", 60.0),
        ("quality_label", "review"),
    ],
)
def test_clamp_quality_fail_closed(field, value):
    kwargs = dict(
        holding_potential_mV=-60.0,
        liquid_junction_mV=5.0,
        series_resistance_MOhm=12.0,
        series_resistance_compensation_fraction=0.4,
        temperature_C=34.0,
    )
    kwargs[field] = value
    quality = ClampQuality(**kwargs)
    with pytest.raises(ValueError):
        require_clamp_quality(quality)


def test_clamp_quality_rejects_holding_mismatch():
    quality = ClampQuality(-60.0, 5.0, 12.0, 0.4, 34.0)
    with pytest.raises(ValueError, match="holding potential"):
        require_clamp_quality(quality, expected_holding_mV=-55.0)


def test_receipt_derived_holding_cannot_be_changed():
    quality = ClampQuality(-60.0, 5.0, 12.0, 0.4, 34.0).receipt()
    quality["corrected_holding_potential_mV"] = -60.0
    with pytest.raises(ValueError, match="stale"):
        validate_clamp_quality_receipt(quality)


def test_non_synthetic_axis_rejects_structurally_valid_review_receipt():
    quality = ClampQuality(-60.0, 5.0, 12.0, 0.4, 34.0).receipt()
    quality["quality_label"] = "review"
    validate_clamp_quality_receipt(quality)
    values = np.zeros(10, dtype="<f8")
    values.setflags(write=False)
    digest = hashlib.sha256(values.tobytes()).hexdigest()
    axis = CommonSynapticTimeAxis(
        animal_id="a", cell_id="c", recording_id="r", condition="D_sham",
        split="train", start_ms=0.0, duration_ms=1.0, dt_ms=0.1,
        epsc_outward_pA=values, ipsc_outward_pA=values,
        epsc_source_sha256="0" * 64, ipsc_source_sha256="1" * 64,
        epsc_array_sha256=digest, ipsc_array_sha256=digest,
        evidence_label="animal", epsc_sample_id="e", ipsc_sample_id="i",
        registry_sha256="2" * 64, epsc_clamp_quality=quality,
        ipsc_clamp_quality=quality,
    ).seal()
    with pytest.raises(ValueError, match="passing clamp quality"):
        axis.validate()
