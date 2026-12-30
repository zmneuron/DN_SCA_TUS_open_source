import numpy as np
import pytest

from dn_sca_tus.final_model import (
    AcousticField,
    AdExParameters,
    CellObservation,
    ConductanceInput,
    MouseRecord,
    SimulationConfig,
    compute_metrics,
    four_cell_exchange,
    simulate_adex,
    summarize_mouse,
    validate_mouse_partitions,
    evaluate_holdout,
    generate_synthetic_records,
    parameter_recovery_error,
    run_synthetic_validation,
    PublicRecordMetadata,
    require_mouse_level_metadata,
    LIFParameters,
    compare_model_hierarchy,
    simulate_lif,
)


def test_adex_is_deterministic_and_emits_spikes():
    parameters = AdExParameters(spike_adaptation_pa=2.0, adaptation_tau_ms=200.0)
    config = SimulationConfig(duration_ms=300.0, dt_ms=0.05, holding_current_pa=350.0, seed=3)
    first = simulate_adex(parameters, config=config)
    second = simulate_adex(parameters, config=config)
    assert np.array_equal(first.spike_times_ms, second.spike_times_ms)
    assert first.spike_times_ms.size > 3
    assert np.all(np.diff(first.time_ms) > 0)


def test_event_input_is_retained_and_metrics_keep_silent_as_nan():
    result = simulate_adex(
        AdExParameters(),
        ConductanceInput(excitatory_times_ms=(10.0, 20.0), excitatory_peak_ns=1.0),
        SimulationConfig(duration_ms=50.0, dt_ms=0.1),
    )
    assert np.max(result.excitatory_conductance_ns) > 0
    assert np.isclose(result.excitatory_conductance_ns[100], 1.0)
    metrics = compute_metrics(result)
    assert np.isnan(metrics["isi_cv"])


def test_four_cell_exchange_has_predefined_contrast_formula():
    healthy = AdExParameters(reset_potential_mv=-60.0, spike_adaptation_pa=3.0)
    diseased = AdExParameters(reset_potential_mv=-55.0, spike_adaptation_pa=20.0)
    h_input = ConductanceInput(excitatory_peak_ns=0.6, excitatory_times_ms=tuple(np.arange(5, 250, 20)))
    d_input = ConductanceInput(excitatory_peak_ns=1.0, excitatory_times_ms=tuple(np.arange(5, 250, 11)))
    result = four_cell_exchange(h_input, d_input, healthy, diseased, SimulationConfig(duration_ms=300.0, dt_ms=0.1), metric="rate_hz")
    values = {name: result.metrics[name]["rate_hz"] for name in ("DD", "UD", "DU", "UU")}
    assert np.isclose(result.delta_input, values["UD"] - values["DD"])
    assert np.isclose(result.delta_intrinsic, values["DU"] - values["DD"])
    assert np.isclose(result.delta_total, values["UU"] - values["DD"])
    assert np.isclose(result.interaction, values["UU"] - values["UD"] - values["DU"] + values["DD"])


def test_invalid_inputs_fail_closed():
    with pytest.raises(ValueError):
        simulate_adex(AdExParameters(capacitance_pf=0))
    with pytest.raises(ValueError):
        simulate_adex(AdExParameters(), ConductanceInput(excitatory_times_ms=(-1.0,)))


def test_mouse_summary_keeps_missing_primary_as_none_and_does_not_fill_zero():
    record = MouseRecord(
        "m1",
        "held_out",
        (
            CellObservation("m1", "c1", "D-sham", "confirmed", "silent", None),
            CellObservation("m1", "c2", "D-sham", "failed", "failed", None),
        ),
        evidence_label="public-neighbor",
    )
    summary = summarize_mouse(record)
    assert summary.status == "missing_primary"
    assert summary.primary_isi_cv_median is None
    assert summary.n_attempted == 2


def test_mouse_partition_rejects_train_holdout_leakage():
    cell = CellObservation("m1", "c1", "H-sham", "confirmed", "active", 0.3)
    with pytest.raises(ValueError, match="multiple partitions"):
        validate_mouse_partitions((MouseRecord("m1", "train", (cell,)), MouseRecord("m1", "held_out", (cell,))))


def test_acoustic_field_blocks_targeting_without_calibration_or_animal_evidence():
    field = AcousticField(
        coordinates_mm=np.zeros((2, 3)),
        pressure_pa=np.array([1.0, 2.0]),
        target_mask=np.array([True, False]),
        registration_matrix=np.eye(4),
        metadata={
            "coordinate_unit": "mm",
            "pressure_unit": "Pa",
            "calibration_id": "cal-1",
            "calibration_sha256": "a" * 64,
            "mouse_geometry_id": "template",
            "calibrated": False,
            "mouse_specific": False,
        },
        evidence_label="public-neighbor",
    )
    decision = field.targeting_decision()
    assert not decision.ready
    assert any("calibrated" in reason for reason in decision.reasons)
    with pytest.raises(RuntimeError):
        field.require_targeting_ready()


def test_acoustic_field_accepts_only_complete_confirmatory_contract():
    field = AcousticField(
        coordinates_mm=np.zeros((2, 3)),
        pressure_pa=np.array([1.0, 2.0]),
        target_mask=np.array([True, False]),
        registration_matrix=np.eye(4),
        metadata={
            "coordinate_unit": "mm",
            "pressure_unit": "Pa",
            "calibration_id": "cal-1",
            "calibration_sha256": "b" * 64,
            "mouse_geometry_id": "mouse-1",
            "calibrated": True,
            "mouse_specific": True,
        },
        evidence_label="animal-confirmatory",
    )
    assert field.targeting_decision().ready


def test_synthetic_validation_is_deterministic_and_explicitly_labelled():
    first = run_synthetic_validation(seed=7)
    second = run_synthetic_validation(seed=7)
    assert first == second
    assert first.evidence_label == "synthetic"
    assert first.n_mice == 12
    assert first.n_estimable > 0


def test_holdout_helper_is_mouse_level_and_parameter_error_is_explicit():
    records = generate_synthetic_records(n_mice_per_group=1, cells_per_mouse=3, seed=8)
    summaries = tuple(summarize_mouse(record) for record in records)
    held_out = [summary for summary in summaries if summary.split == "held_out" and summary.primary_isi_cv_median is not None]
    predictions = {summary.mouse_id: summary.primary_isi_cv_median for summary in held_out}
    result = evaluate_holdout(summaries, predictions)
    assert result.evidence_label == "synthetic"
    assert result.metrics["mae_isi_cv"] == 0.0
    assert parameter_recovery_error({"tau": 10.0}, {"tau": 11.5})["tau"] == 1.5


def test_event_at_duration_and_nonfinite_reversal_are_rejected():
    with pytest.raises(ValueError, match="strictly before"):
        simulate_adex(AdExParameters(), ConductanceInput(excitatory_times_ms=(100.0,)), SimulationConfig(duration_ms=100.0))
    with pytest.raises(ValueError, match="reversal"):
        simulate_adex(AdExParameters(), ConductanceInput(excitatory_reversal_mv=float("nan")))


def test_non_integer_duration_grid_is_rejected():
    with pytest.raises(ValueError, match="integer multiple"):
        simulate_adex(AdExParameters(), config=SimulationConfig(duration_ms=1.0, dt_ms=0.3))


def test_lif_uses_same_event_contract_and_is_deterministic():
    events = ConductanceInput(excitatory_times_ms=(5.0, 15.0), excitatory_peak_ns=1.5)
    config = SimulationConfig(duration_ms=40.0, dt_ms=0.1, holding_current_pa=320.0, seed=11)
    first = simulate_lif(LIFParameters(), events, config)
    second = simulate_lif(LIFParameters(), events, config)
    assert np.array_equal(first.spike_times_ms, second.spike_times_ms)
    assert np.isclose(first.excitatory_conductance_ns[50], 1.5)


def test_model_hierarchy_does_not_select_without_observed_targets():
    inputs = {
        "H-sham": ConductanceInput(excitatory_times_ms=(5.0, 25.0), excitatory_peak_ns=0.8),
        "D-sham": ConductanceInput(excitatory_times_ms=(5.0, 20.0), excitatory_peak_ns=1.0),
    }
    comparison = compare_model_hierarchy(
        inputs,
        config=SimulationConfig(duration_ms=100.0, dt_ms=0.1, holding_current_pa=320.0, seed=2),
        null_reference_metrics={"rate_hz": 10.0},
    )
    assert set(comparison.metrics) == {"M0_null", "M1_LIF", "M2_AdEx"}
    assert comparison.selected_model is None
    assert comparison.selection_status == "descriptive_only_without_observed_targets"
    assert comparison.evidence_label == "engineering"


def test_model_hierarchy_scores_only_supplied_targets():
    inputs = {"H-sham": ConductanceInput()}
    comparison = compare_model_hierarchy(
        inputs,
        config=SimulationConfig(duration_ms=100.0, dt_ms=0.1, holding_current_pa=320.0, seed=2),
        null_reference_metrics={"rate_hz": 0.0},
        observed_targets={"H-sham": {"rate_hz": 0.0}},
    )
    assert comparison.selection_status == "engineering_screen_only"
    assert set(comparison.scores) == {"M0_null", "M1_LIF", "M2_AdEx"}
    assert comparison.selected_model == "M0_null"


@pytest.mark.parametrize("bad", [True, "1", float("nan"), float("inf")])
def test_model_hierarchy_rejects_non_numeric_or_nonfinite_targets(bad):
    inputs = {"H-sham": ConductanceInput()}
    with pytest.raises(ValueError):
        compare_model_hierarchy(
            inputs,
            null_reference_metrics={"rate_hz": 0.0},
            observed_targets={"H-sham": {"rate_hz": bad}},
        )


def test_model_hierarchy_rejects_boolean_null_reference():
    with pytest.raises(ValueError, match="null reference metrics"):
        compare_model_hierarchy({"H-sham": ConductanceInput()}, null_reference_metrics={"rate_hz": True})


def test_default_records_are_not_animal_confirmatory():
    cell = CellObservation("m1", "c1", "H-sham", "confirmed", "active", 0.2)
    record = MouseRecord("m1", "train", (cell,))
    assert cell.evidence_label == "engineering"
    assert record.evidence_label == "engineering"


def test_public_record_gate_requires_mouse_level_provenance():
    incomplete = PublicRecordMetadata(
        source_id="dandi_000007",
        species="mouse",
        age_days=None,
        region="cerebellar nuclei",
        modality="in_vivo",
        animal_id=None,
        cell_id="cell-1",
        sampling_rate_hz=30000.0,
        time_unit="s",
        voltage_unit="mV",
        condition="baseline",
    )
    ready, reasons = incomplete.mouse_level_gate()
    assert not ready
    assert "age_days" in reasons[0]
    with pytest.raises(RuntimeError):
        require_mouse_level_metadata(incomplete)

    complete = PublicRecordMetadata(
        source_id="wu_elifescience_2024",
        species="mouse",
        age_days=30.0,
        region="cerebellar nuclei",
        modality="whole_cell",
        animal_id="mouse-1",
        cell_id="cell-1",
        sampling_rate_hz=20000.0,
        time_unit="s",
        voltage_unit="mV",
        condition="baseline",
    )
    assert complete.mouse_level_gate() == (True, ())
