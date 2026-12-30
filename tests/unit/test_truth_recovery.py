import numpy as np
import pytest

from dn_sca_tus.full_network import (
    ShortTermDepression,
    TimingFit,
    TimingObservation,
    build_common_synaptic_time_axis,
    effective_event_weights,
    evaluate_timing_fit,
    fit_short_term_depression,
    make_synthetic_waveform,
    waveform_charge_audit,
)


def _observations():
    truth = ShortTermDepression(0.48, 55.0)
    rows = []
    designs = (
        ("train", (0.0, 20.0, 40.0, 60.0, 80.0, 100.0, 120.0), 0.8),
        ("train", (0.0, 5.0, 10.0, 15.0, 20.0, 25.0, 30.0, 35.0, 40.0), 0.9),
        ("train", (0.0, 10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0), 0.7),
        ("train", (0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 100.0, 200.0), 1.0),
        ("held_out", (0.0, 5.0, 10.0, 15.0, 20.0, 25.0, 30.0, 150.0), 0.85),
        ("held_out", (0.0, 25.0, 50.0, 75.0, 100.0, 125.0), 0.65),
    )
    for index, (split, times, baseline) in enumerate(designs):
        rows.append(TimingObservation(
            f"mouse-{index}", split, times, baseline,
            effective_event_weights(times, baseline, truth),
        ))
    return rows


def test_short_term_fit_uses_train_animals_and_recovers_truth():
    fit = fit_short_term_depression(_observations())
    assert fit.train_animal_ids == ("mouse-0", "mouse-1", "mouse-2", "mouse-3")
    assert fit.release_probability == pytest.approx(0.48, abs=1e-8)
    assert fit.recovery_tau_ms == pytest.approx(55.0, abs=1e-6)
    held_out = evaluate_timing_fit(_observations(), fit)
    assert held_out["animal_ids"] == ["mouse-4", "mouse-5"]
    assert held_out["rmse_nS"] < 1e-8


def test_short_term_fit_rejects_train_holdout_identity_overlap():
    rows = _observations()
    fit = TimingFit(0.48, 55.0, ("mouse-4",), 0.0)
    with pytest.raises(ValueError, match="overlap"):
        evaluate_timing_fit(rows, fit)


def test_common_axis_charge_closes_on_component_arrays():
    epsc = make_synthetic_waveform(
        np.array([-2.0, 0.0, 1.0, 3.0], dtype="<f8"), sample_interval_ms=0.1,
        receptor="EPSC", holding_mV=-60.0, animal_id="synthetic", cell_id="cell",
        recording_id="record",
    )
    ipsc = make_synthetic_waveform(
        np.array([1.0, 2.0, 0.0, -1.0], dtype="<f8"), sample_interval_ms=0.1,
        receptor="IPSC", holding_mV=0.0, animal_id="synthetic", cell_id="cell",
        recording_id="record",
    )
    axis = build_common_synaptic_time_axis(epsc, ipsc, dt_ms=0.1, duration_ms=0.4)
    audit = waveform_charge_audit(axis)
    assert audit["pass"] is True
    assert audit["closure_residual_pA_ms"] == pytest.approx(0.0)
    assert audit["superposed_charge_pA_ms"] == pytest.approx(
        audit["epsc_charge_pA_ms"] + audit["ipsc_charge_pA_ms"]
    )


def test_timing_observation_rejects_nonmonotonic_events():
    with pytest.raises(ValueError, match="strictly increasing"):
        TimingObservation("m", "train", (0.0, 0.0), 1.0, (0.1, 0.1)).validate()
