from dataclasses import replace
import csv
import json
from pathlib import Path

import h5py
import numpy as np
import pytest

from dn_sca_tus.analysis import analyze_run
from dn_sca_tus.benchmark.metrics import population_metrics, spike_train_metrics
from dn_sca_tus.benchmark.protocols import validate_rebound_windows
from dn_sca_tus.stimulation.mechanistic import load_mechanistic_protocol, MechanisticStimulationError
from dn_sca_tus.stimulation.mechanistic_runtime import build_mechanistic_runtime_plan
from dn_sca_tus.validation.physiology import physiology_checks
from dn_sca_tus.registry import get_model
from dn_sca_tus.simulation.runner import _uses_normal_v2_contract
from dn_sca_tus.stimulation.exposure import resolve_exposure
from dn_sca_tus.acoustics import load_acoustic_field
from dn_sca_tus.simulation.contracts import validate_candidate_contract


PROTOCOL = Path("assets/protocols/dn_tus/mechanistic_v3/biphasic_enhancement_then_post_suppression_v3.json")


def protocol():
    return load_mechanistic_protocol(PROTOCOL, evidence_mode="hypothesis-only")


@pytest.mark.parametrize("events,expected_rate,expected_silent", [([0., 200.], 2/112, 111/112), ([], 0., 1.)])
def test_complete_io_recording_includes_silent_cells_and_boundaries(tmp_path, events, expected_rate, expected_silent):
    (tmp_path / "data").mkdir()
    with h5py.File(tmp_path / "data/result.h5", "w") as h:
        h.create_group("metadata").attrs["duration_ms"] = 1000.
        g = h.create_group("recorders/IO_spike_recorder")
        ids = np.arange(112) * 3 + 11
        g.attrs["recorded_neuron_ids"] = ids
        g.create_dataset("times", data=events + [1000.])
        g.create_dataset("senders", data=[ids[0]] * (len(events)+1))
    analyze_run(tmp_path)
    with (tmp_path / "metrics/normal_population_metrics.csv").open() as f:
        row = next(csv.DictReader(f))
    assert float(row["population_mean_rate_hz"]) == pytest.approx(expected_rate)
    assert float(row["silent_fraction"]) == pytest.approx(expected_silent)
    assert (tmp_path / "metrics/normal_pc_pause_transfer.csv").read_text().strip().endswith("not_available")


def test_unrecorded_neurons_are_not_silent_neurons():
    summary, _ = population_metrics([1., 2.], [15,15], neuron_ids=[15,31], start_ms=0., stop_ms=1000.)
    assert summary["neuron_count"] == 2
    assert summary["population_mean_rate_hz"] == 1.
    with pytest.raises(ValueError, match="outside"):
        population_metrics([1.], [45], neuron_ids=[15], start_ms=0., stop_ms=1000.)


def test_missing_scope_never_guesses_population_from_senders(tmp_path):
    (tmp_path / "data").mkdir()
    with h5py.File(tmp_path / "data/result.h5", "w") as h:
        h.create_group("metadata").attrs["duration_ms"] = 1000.
        g = h.create_group("recorders/IO_spike_recorder")
        g.create_dataset("times", data=[50.]); g.create_dataset("senders", data=[1])
    result = analyze_run(tmp_path)
    assert result["extended_metrics"]["status"] == "incomplete"
    assert "denominator" in result["extended_metrics"]["diagnostics"][0]["reason"]


def test_single_spike_has_no_estimable_isi_metrics():
    result = spike_train_metrics([1.], start_ms=0., stop_ms=2.)
    assert np.isnan(result["isi_cv"]) and np.isnan(result["burst_fraction"])
    assert result["isi_count"] == 0
    with pytest.raises(ValueError):
        spike_train_metrics([], start_ms=1., stop_ms=1.)


@pytest.mark.parametrize("flag,channel", [("fast_mechano_excitation_off","g_fast_ns"), ("potassium_ahp_off","g_k_us_ns")])
def test_biphasic_ablation_after_final_composition(flag, channel):
    base = build_mechanistic_runtime_plan(protocol(), mode="direct_only")
    off = build_mechanistic_runtime_plan(replace(protocol(), active_ablations=(flag,)), mode="direct_only")
    for cell in base.waveforms:
        assert np.any(getattr(base.waveforms[cell], channel))
        assert not np.any(getattr(off.waveforms[cell], channel))
    if flag == "fast_mechano_excitation_off":
        # This named intervention blocks the final fast effector, not its upstream state.
        assert np.array_equal(base.waveforms[cell].g_k_us_ns, off.waveforms[cell].g_k_us_ns)


@pytest.mark.parametrize("flags", [("direct_all_off",),("sensory_all_off",),("direct_all_off","sensory_all_off")])
def test_total_route_flags_override_combined_mode(flags):
    p = replace(protocol(), active_ablations=flags)
    plan = build_mechanistic_runtime_plan(p, mode="direct_plus_sensory")
    direct = any(np.any(getattr(w,c)) for w in plan.waveforms.values() for c in ("g_fast_ns","g_k_us_ns","g_gaba_tonic_ns"))
    assert direct == ("direct_all_off" not in flags)
    assert bool(np.any(plan.sensory_rate_hz)) == ("sensory_all_off" not in flags)


def test_biphasic_asset_reversal_reaches_effective_parameters():
    plan = build_mechanistic_runtime_plan(protocol(), mode="direct_only")
    assert all(values["E_K_US"] == -90. for values in plan.metadata["effective_reversals_by_cell_type"].values())


def test_local_dose_without_source_reference_is_rejected():
    p = protocol()
    with pytest.raises(MechanisticStimulationError, match="exposure_record"):
        build_mechanistic_runtime_plan(p, mode="direct_plus_sensory", pressure_kpa_by_cell_type={cell:200. for cell in p.channel_assets})


def test_csv_existence_is_not_physiology_validation(tmp_path):
    for name in ("intrinsic","rebound","pc_pause_transfer","synaptic_dynamics"):
        (tmp_path / f"normal_{name}_metrics.csv").write_text("status\nnot_available\n")
    assert all(not row["passed"] for row in physiology_checks(tmp_path))


def test_rebound_recovery_cannot_overlap_inhibition():
    p = {"baseline_ms":[0,1000],"inhibition_ms":[1000,1500],"early_recovery_ms":[1300,1500],"late_recovery_ms":[1500,2000]}
    with pytest.raises(ValueError, match="early_recovery"):
        validate_rebound_windows(p)
    p["early_recovery_ms"]=[1500,1700]; p["late_recovery_ms"]=[1700,2000]
    validate_rebound_windows(p)


def test_capabilities_survive_candidate_renaming():
    entry = get_model("mainline.normal_v2_candidate")
    renamed = replace(entry, configuration="models/candidates/renamed.yaml",
                      raw={**entry.raw,"configuration":"models/candidates/renamed.yaml","parameters":"renamed.json"})
    assert _uses_normal_v2_contract(renamed)


def test_missing_and_mismatched_source_pressure_rejected():
    p = protocol()
    field = load_acoustic_field(p.path.parent / p.acoustic_field_asset.path)
    with pytest.raises(MechanisticStimulationError, match="exposure_reference"):
        resolve_exposure(p, field)
    referenced = replace(field, metadata={**field.metadata, "exposure_reference":{
        "pressure_role":"source_peak_pressure_kpa", "source_pressure_kpa":300.,
        "source_definition":"engineering test reference, not biological validation"}})
    exposure = resolve_exposure(p, referenced)
    assert exposure["spatial_pressure_scale"] == 1.
    assert exposure["thermal_validation_status"] == "not_established_by_this_contract"
    with pytest.raises(MechanisticStimulationError, match="mismatch"):
        resolve_exposure(replace(p, stimulation=replace(p.stimulation, pressure_peak_kpa=100.)), referenced)


def test_local_response_flag_and_unknown_flag():
    p = protocol()
    plan = build_mechanistic_runtime_plan(replace(p, active_ablations=("dn_i_local_response_off",)), mode="direct_only")
    assert not np.any(plan.waveforms["dn_inhibitory_local"].g_fast_ns)
    assert not np.any(plan.waveforms["dn_inhibitory_local"].g_k_us_ns)
    assert np.any(plan.waveforms["dn_excitatory_glutamatergic"].g_fast_ns)
    with pytest.raises(MechanisticStimulationError, match="Unimplemented"):
        build_mechanistic_runtime_plan(replace(p, active_ablations=("unimplemented",)), mode="direct_only")


def test_candidate_stale_configuration_and_parent_rejected(tmp_path):
    import yaml
    entry = get_model("mainline.normal_v2_candidate")
    scaffold = Path(entry.raw["scaffold"])
    validate_candidate_contract(entry, scaffold)
    payload = yaml.safe_load(Path(entry.configuration).read_text())
    payload["simulations"]["nest_basal_activity"]["connection_models"]["purkinje_to_dn_excitatory_glutamatergic"]["synapses"][0]["weight"] = 99.
    candidate = tmp_path / "different_name.yaml"
    candidate.write_text(yaml.safe_dump(payload))
    with pytest.raises(ValueError, match="Stale embedded"):
        validate_candidate_contract(replace(entry, configuration=str(candidate)), scaffold)
    with pytest.raises(ValueError, match="parent hash"):
        validate_candidate_contract(replace(entry, raw={**entry.raw,"parent_hashes":{entry.configuration:"0"*64}}), scaffold)


def test_analysis_refuses_partial_recorder_time_coverage(tmp_path):
    (tmp_path / "data").mkdir()
    with h5py.File(tmp_path / "data/result.h5", "w") as h:
        h.create_group("metadata").attrs["duration_ms"] = 1000.
        g = h.create_group("recorders/IO_spike_recorder")
        g.attrs["recorded_neuron_ids"] = [1,2]
        g.attrs["recording_start_ms"] = 500.
        g.create_dataset("times",data=[600.]);g.create_dataset("senders",data=[1])
    with pytest.raises(ValueError, match="coverage"):
        analyze_run(tmp_path)
