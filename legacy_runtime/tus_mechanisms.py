from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable


VALID_TUS_MODELS = (
    "sonic_surrogate",
    "sonic_biophysical_lookup",
    "dn_response_surface",
    "dn_mechanistic_conductance",
)
VALID_TUS_SURROGATE_MODES = (
    "pc_dominant",
    "pc_bidirectional",
    "pc_bidirectional_lookup",
    "direct_dentate",
    "combined",
    "dn_cell_type_lookup",
    "direct_only",
    "sensory_only",
    "auditory_only",
    "vestibular_only",
    "somatosensory_only",
    "sensory_combined",
    "direct_plus_sensory",
    "all_off",
)


@dataclass(frozen=True)
class TUSModelSpec:
    tus_model: str
    mode: str
    receptor_name: str
    connect_all_above_cutoff: bool
    tus_mode_label: str
    tus_semantics: str


SURROGATE_SEMANTICS = (
    "I_stim carries a single-cell-calibrated SONIC/NICE surrogate current "
    "mapped from pressure bins; the BSB/NEST network does not solve "
    "sonophore or mechanosensitive channel dynamics"
)

PC_BIDIRECTIONAL_SEMANTICS = (
    "PC-targeted bidirectional surrogate v2 maps pressure/PRF/duty/duration "
    "to Purkinje facilitatory, entrainment, or suppressive-candidate current "
    "windows using local PySONIC PurkinjeNew recruitment constraints. This is "
    "an exploratory parameter-response surrogate, not a real-time sonophore "
    "solver and not a DN direct ultrasound model"
)

PC_BIOPHYSICAL_LOOKUP_SEMANTICS = (
    "PC-targeted bidirectional biophysical lookup maps pressure/PRF/duty/"
    "duration through an offline PySONIC/NICE PurkinjeNew lookup table and "
    "then translates the validated PC response into a NEST adapter waveform. "
    "It is more biophysical than a hand-set current window, but it is not a "
    "real-time whole-network sonophore solver. DN_E/DN_I direct ultrasound "
    "gain remains zero."
)

DN_RESPONSE_SURFACE_SEMANTICS = (
    "DN-targeted phenomenological lookup maps one externally simulated acoustic "
    "field through three independent DN_E, DN_I_local and DN_I_NO response assets "
    "into NEST I_stim adapter waveforms. I_stim is a fitted numerical actuator, "
    "not a claim that ultrasound is an electrical current or a solved membrane mechanism."
)

DN_MECHANISTIC_CONDUCTANCE_SEMANTICS = (
    "DN-targeted mechanistic research runtime transports precomputed fast, "
    "ultrasound-sensitive potassium, and tonic-GABA conductances through "
    "continuous ports 1/2/3 of eglif_cond_alpha_multisyn_ca_dn_tus. Port 0 "
    "(I_stim) is never used. The optional sensory branch drives existing "
    "mossy-fiber nodes through a Poisson source and remains separable from "
    "the direct DN conductance pathway."
)


def normalize_tus_model(tus_model: str | None) -> str:
    raw = str(tus_model or "sonic_surrogate").strip().lower()
    aliases = {
        "nice": "sonic_surrogate",
        "sonic": "sonic_surrogate",
        "intramembrane_cavitation": "sonic_surrogate",
        "cavitation": "sonic_surrogate",
        "sonic_surrogate": "sonic_surrogate",
        "sonic_lookup": "sonic_biophysical_lookup",
        "biophysical_lookup": "sonic_biophysical_lookup",
        "sonic_biophysical_lookup": "sonic_biophysical_lookup",
        "dn_response_surface": "dn_response_surface",
        "dn_mechanistic_conductance": "dn_mechanistic_conductance",
        "mechanistic_conductance": "dn_mechanistic_conductance",
    }
    model = aliases.get(raw, raw)
    if model not in VALID_TUS_MODELS:
        raise ValueError(
            f"Unsupported tus_model={tus_model!r}. "
            f"Valid TUS model abstractions are {VALID_TUS_MODELS}."
        )
    return model


def normalize_tus_mode(tus_model: str, mode: str | None) -> str:
    model = normalize_tus_model(tus_model)
    raw = str(mode or "").strip().lower()
    legacy_aliases = {
        "a": "pc_dominant",
        "b": "combined",
        "synaptic_only": "pc_dominant",
        "direct_inhibition_only": "direct_dentate",
        "pc_only": "pc_dominant",
        "bidirectional": "pc_bidirectional",
        "pc_bidir": "pc_bidirectional",
        "pc_biophysical": "pc_bidirectional_lookup",
    }
    if raw in legacy_aliases:
        raise ValueError(
            f"Legacy TUS mode alias {mode!r} was removed in cleanup phase-4; "
            f"use {legacy_aliases[raw]!r} instead."
        )
    default_mode = "combined" if model == "dn_mechanistic_conductance" else "pc_dominant"
    resolved = raw or default_mode
    if resolved not in VALID_TUS_SURROGATE_MODES:
        raise ValueError(
            f"Invalid mode={mode!r} for tus_model={tus_model}; "
            f"valid={VALID_TUS_SURROGATE_MODES}."
        )
    if model == "sonic_biophysical_lookup" and resolved != "pc_bidirectional_lookup":
        raise ValueError(
            "sonic_biophysical_lookup requires "
            "tus_surrogate_mode='pc_bidirectional_lookup'."
        )
    if model == "sonic_surrogate" and resolved == "pc_bidirectional_lookup":
        raise ValueError(
            "pc_bidirectional_lookup requires tus_model='sonic_biophysical_lookup'."
        )
    if model == "dn_response_surface" and resolved != "dn_cell_type_lookup":
        raise ValueError(
            "dn_response_surface requires tus_surrogate_mode='dn_cell_type_lookup'."
        )
    if model != "dn_response_surface" and resolved == "dn_cell_type_lookup":
        raise ValueError(
            "dn_cell_type_lookup requires tus_model='dn_response_surface'."
        )
    mechanistic_modes = {
        "direct_only",
        "sensory_only",
        "combined",
        "auditory_only",
        "vestibular_only",
        "somatosensory_only",
        "sensory_combined",
        "direct_plus_sensory",
        "all_off",
    }
    if model == "dn_mechanistic_conductance" and resolved not in mechanistic_modes:
        raise ValueError(
            "dn_mechanistic_conductance requires tus_surrogate_mode in "
            f"{sorted(mechanistic_modes)}."
        )
    if model != "dn_mechanistic_conductance" and resolved in {
        "direct_only",
        "sensory_only",
        "auditory_only",
        "vestibular_only",
        "somatosensory_only",
        "sensory_combined",
        "direct_plus_sensory",
        "all_off",
    }:
        raise ValueError(
            f"{resolved} requires tus_model='dn_mechanistic_conductance'."
        )
    return resolved


def _expand_target_aliases(target_types: Iterable[str]) -> set[str]:
    expanded = set()
    for raw in target_types:
        token = str(raw).strip().lower()
        if not token:
            continue
        if "purkinje" in token:
            expanded.add("purkinje_cell")
        if token.startswith("dn") or "dentate" in token:
            expanded.add("dn_excitatory_glutamatergic")
            expanded.add("dn_inhibitory_gabaergic")
        if "dn_excitatory" in token:
            expanded.add("dn_excitatory_glutamatergic")
        if "dn_inhibitory" in token:
            expanded.add("dn_inhibitory_gabaergic")
            expanded.add("dn_inhibitory_local")
            expanded.add("dn_inhibitory_nucleo_olivary")
        if "dn_inhibitory_local" in token:
            expanded.add("dn_inhibitory_local")
        if "nucleo_olivary" in token or token in {"dn_i_no", "dn_no"}:
            expanded.add("dn_inhibitory_nucleo_olivary")
        if token in {"io", "inferior_olive"}:
            expanded.add("io")
    return expanded


def resolve_effective_targets(tus_model: str, mode: str, focus_target_types) -> list[str]:
    model = normalize_tus_model(tus_model)
    resolved_mode = normalize_tus_mode(model, mode)
    if model == "dn_mechanistic_conductance":
        if resolved_mode in {
            "sensory_only",
            "auditory_only",
            "vestibular_only",
            "somatosensory_only",
            "sensory_combined",
            "all_off",
        }:
            return []
        required = {
            "dn_excitatory_glutamatergic",
            "dn_inhibitory_local",
            "dn_inhibitory_nucleo_olivary",
        }
        if isinstance(focus_target_types, (list, tuple, set)):
            hinted = {
                target
                for target in _expand_target_aliases(focus_target_types)
                if target.startswith("dn_")
            }
            if hinted:
                required = required.intersection(hinted) or required
        return sorted(required)

    required_by_mode = {
        "pc_dominant": {"purkinje_cell"},
        "pc_bidirectional": {"purkinje_cell"},
        "pc_bidirectional_lookup": {"purkinje_cell"},
        "direct_dentate": {"dn_excitatory_glutamatergic", "dn_inhibitory_gabaergic"},
        "combined": {"purkinje_cell", "dn_excitatory_glutamatergic", "dn_inhibitory_gabaergic"},
        "dn_cell_type_lookup": {
            "dn_excitatory_glutamatergic",
            "dn_inhibitory_local",
            "dn_inhibitory_nucleo_olivary",
        },
    }
    required = set(required_by_mode[resolved_mode])

    if isinstance(focus_target_types, (list, tuple, set)):
        hinted = _expand_target_aliases(focus_target_types)
        if resolved_mode in {"pc_dominant", "pc_bidirectional", "pc_bidirectional_lookup"}:
            hinted = {t for t in hinted if "purkinje" in t}
        elif resolved_mode in {"direct_dentate", "dn_cell_type_lookup"}:
            hinted = {t for t in hinted if t.startswith("dn_")}
        else:
            hinted = {t for t in hinted if "purkinje" in t or t.startswith("dn_")}
        if hinted:
            required = required.intersection(hinted) or required
    return sorted(required)


def assert_target_consistency(tus_model: str, mode: str, stimulated_gids_by_type: dict) -> dict[str, int]:
    model = normalize_tus_model(tus_model)
    resolved_mode = normalize_tus_mode(model, mode)
    family_counts = {"pc": 0, "dn": 0}
    for type_name, gids in (stimulated_gids_by_type or {}).items():
        n = len(gids)
        token = str(type_name).lower()
        if "purkinje" in token:
            family_counts["pc"] += n
        if token.startswith("dn_") or "dn_" in token or token == "dn":
            family_counts["dn"] += n

    if model == "dn_mechanistic_conductance":
        required_families = (
            {"dn"}
            if resolved_mode in {"direct_only", "combined", "direct_plus_sensory"}
            else set()
        )
    else:
        required_families = {
        "pc_dominant": {"pc"},
        "pc_bidirectional": {"pc"},
        "pc_bidirectional_lookup": {"pc"},
        "direct_dentate": {"dn"},
        "combined": {"pc", "dn"},
        "dn_cell_type_lookup": {"dn"},
        }[resolved_mode]
    present_families = {f for f, n in family_counts.items() if n > 0}
    missing = sorted(required_families - present_families)
    unexpected = sorted(present_families - required_families)
    if missing or unexpected:
        raise RuntimeError(
            "TUS target inconsistency: "
            f"mode={resolved_mode}, missing_families={missing}, "
            f"unexpected_families={unexpected}, family_counts={family_counts}, "
            f"stimulated_types={sorted((stimulated_gids_by_type or {}).keys())}"
        )
    return family_counts


def build_sonic_surrogate_profiles(mode: str, config: dict | None = None):
    config = config or {}
    raw_mode = str(mode or "").strip().lower()
    profile_model = {
        "pc_bidirectional_lookup": "sonic_biophysical_lookup",
        "dn_cell_type_lookup": "dn_response_surface",
    }.get(raw_mode, str(config.get("tus_model", "sonic_surrogate")))
    resolved_mode = normalize_tus_mode(profile_model, mode)

    pc_gain = float(config.get("sonic_pc_gain_pA_per_kpa", 1.40))
    dn_gain = float(config.get("sonic_dn_gain_pA_per_kpa", 0.0))
    pc_bias = float(config.get("sonic_pc_bias_pA", 0.0))
    dn_bias = float(config.get("sonic_dn_bias_pA", 0.0))
    sonophore_radius_nm = float(config.get("sonic_sonophore_radius_nm", 32.0))
    carrier_freq_hz = float(config.get("carrier_freq_hz", 500000.0))
    calibration_source = str(
        config.get(
            "sonic_calibration_source",
            "PySONIC sensitivity tables + duty-scaled whole-cell back-fit",
        )
    )

    zero = {
        "gain_pA_per_kpa": 0.0,
        "bias_pA": 0.0,
        "polarity": "none",
        "pysonic_neuron": None,
        "sonophore_radius_nm": sonophore_radius_nm,
        "reference_carrier_hz": carrier_freq_hz,
        "calibration_source": calibration_source,
        "calibration_note": (
            "no direct single-cell-calibrated SONIC/NICE surrogate drive for "
            "this cell family in the selected mode"
        ),
    }

    pc_drive = {
        "gain_pA_per_kpa": pc_gain,
        "bias_pA": pc_bias,
        "polarity": "depolarizing",
        "pysonic_neuron": "PurkinjePC/PurkinjeNew",
        "sonophore_radius_nm": sonophore_radius_nm,
        "reference_carrier_hz": carrier_freq_hz,
        "calibration_source": calibration_source,
        "calibration_note": (
            "pressure bins are mapped to I_stim using a Purkinje-dominant "
            "single-cell-calibrated SONIC/NICE surrogate coefficient"
        ),
    }
    pc_lookup_drive = {
        "gain_pA_per_kpa": 0.0,
        "bias_pA": 0.0,
        "polarity": "lookup_determined",
        "pysonic_neuron": "PurkinjeNew",
        "sonophore_radius_nm": sonophore_radius_nm,
        "reference_carrier_hz": carrier_freq_hz,
        "calibration_source": "offline PySONIC/NICE Purkinje lookup table",
        "calibration_note": (
            "PC current is determined by a biophysical lookup response and "
            "NEST transfer adapter, not by a linear pA/kPa gain"
        ),
    }
    dn_drive = {
        "gain_pA_per_kpa": -abs(dn_gain),
        "bias_pA": dn_bias,
        "polarity": "hyperpolarizing",
        "pysonic_neuron": "DCN_Proj/DCN_Int",
        "sonophore_radius_nm": sonophore_radius_nm,
        "reference_carrier_hz": carrier_freq_hz,
        "calibration_source": calibration_source,
        "calibration_note": (
            "dentate families receive an inhibitory I_stim term only in "
            "direct_dentate/combined modes; this term is a single-cell-calibrated "
            "SONIC/NICE surrogate, not an explicit network sonophore model"
        ),
    }
    dn_lookup_drive = {
        "gain_pA_per_kpa": 0.0,
        "bias_pA": 0.0,
        "polarity": "lookup_determined",
        "pysonic_neuron": None,
        "sonophore_radius_nm": sonophore_radius_nm,
        "reference_carrier_hz": carrier_freq_hz,
        "calibration_source": "independent DN cell response surface and fitted NEST adapter",
        "calibration_note": (
            "current is loaded from a cell-type-specific, hash-locked adapter; "
            "no shared DN gain or runtime sign override is permitted"
        ),
    }

    if resolved_mode in {"pc_dominant", "pc_bidirectional"}:
        pc = pc_drive
        dn_common = zero
    elif resolved_mode == "pc_bidirectional_lookup":
        pc = pc_lookup_drive
        dn_common = zero
    elif resolved_mode == "direct_dentate":
        pc = zero
        dn_common = dn_drive
    elif resolved_mode == "dn_cell_type_lookup":
        pc = zero
        dn_common = dn_lookup_drive
    else:
        pc = pc_drive
        dn_common = dn_drive

    return {
        "purkinje_cell": pc,
        "dn_excitatory_glutamatergic": dict(dn_common),
        "dn_inhibitory_gabaergic": dict(dn_common),
        "dn_inhibitory_local": dict(dn_common),
        "dn_inhibitory_nucleo_olivary": dict(dn_common),
        "io": dict(zero),
    }


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value)
    except Exception:
        return float(default)
    if not math.isfinite(out):
        return float(default)
    return out


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _nominal_pulse_count(stim_start_ms: float, stim_stop_ms: float, prf_hz: float) -> int:
    if prf_hz <= 0.0 or stim_stop_ms <= stim_start_ms:
        return 0
    period_ms = 1000.0 / prf_hz
    count = 0
    t_ms = float(stim_start_ms)
    while t_ms < float(stim_stop_ms) - 1.0e-9:
        count += 1
        t_ms += period_ms
    return count


def _scheduled_pulse_metadata(
    *,
    stim_start_ms: float,
    stim_stop_ms: float,
    prf_hz: float,
    duty_cycle: float,
    resolution_ms: float | None,
) -> dict[str, float | int | bool]:
    period_ms = 1000.0 / prf_hz if prf_hz > 0.0 else 0.0
    on_duration_ms = period_ms * duty_cycle if period_ms > 0.0 else 0.0
    nominal_count = _nominal_pulse_count(stim_start_ms, stim_stop_ms, prf_hz)

    payload: dict[str, float | int | bool] = {
        "stim_start_ms": float(stim_start_ms),
        "stim_stop_ms": float(stim_stop_ms),
        "stim_duration_ms": max(0.0, float(stim_stop_ms) - float(stim_start_ms)),
        "prf_hz": float(prf_hz),
        "duty_cycle": float(duty_cycle),
        "nominal_period_ms": float(period_ms),
        "nominal_on_duration_ms": float(on_duration_ms),
        "nominal_pulse_count": int(nominal_count),
        "uses_step_current_generator": True,
    }
    if resolution_ms is None or resolution_ms <= 0.0 or prf_hz <= 0.0:
        payload.update(
            {
                "nest_resolution_ms": float(resolution_ms or 0.0),
                "scheduled_period_ms": float(period_ms),
                "scheduled_on_duration_ms": float(on_duration_ms),
                "scheduled_pulse_count": int(nominal_count),
                "quantized_to_nest_resolution": False,
            }
        )
        return payload

    def to_step(t_ms: float) -> int:
        return int(round(float(t_ms) / float(resolution_ms)))

    start_step = to_step(stim_start_ms)
    stop_step = to_step(stim_stop_ms)
    period_steps = max(1, to_step(period_ms))
    on_steps = max(1, to_step(on_duration_ms))
    scheduled_count = 0
    t_step = start_step
    while t_step < stop_step:
        scheduled_count += 1
        t_step += period_steps

    payload.update(
        {
            "nest_resolution_ms": float(resolution_ms),
            "scheduled_period_ms": float(period_steps) * float(resolution_ms),
            "scheduled_on_duration_ms": float(on_steps) * float(resolution_ms),
            "scheduled_pulse_count": int(scheduled_count),
            "scheduled_effective_prf_hz": (
                1000.0 / (float(period_steps) * float(resolution_ms))
                if period_steps > 0 and resolution_ms > 0.0
                else 0.0
            ),
            "quantized_to_nest_resolution": True,
        }
    )
    return payload


def _pressure_to_current_amplitude(
    *,
    pressure_kpa: float,
    pressure_step_kpa: float,
    amplitude_mode: str,
    gain_pA_per_kpa: float,
    bias_pA: float,
) -> tuple[float, float, float]:
    pressure_step_kpa = max(float(pressure_step_kpa), 1.0e-9)
    p_start = math.floor(max(0.0, float(pressure_kpa)) / pressure_step_kpa) * pressure_step_kpa
    p_end = p_start + pressure_step_kpa
    if amplitude_mode == "actual_mean":
        evaluated_pressure = float(pressure_kpa)
    else:
        evaluated_pressure = (p_start + p_end) / 2.0
    current = float(bias_pA) + float(gain_pA_per_kpa) * evaluated_pressure
    return float(current), float(evaluated_pressure), float(p_start)


def build_tus_metadata_audit(
    *,
    pressure_summary_by_type: dict[str, Any],
    surrogate_profiles: dict[str, Any],
    effective_targets: Iterable[str],
    config: dict[str, Any],
    stimulated_gids_by_type: dict[str, Iterable[int]] | None = None,
    resolution_ms: float | None = None,
) -> dict[str, Any]:
    """Build machine-readable TUS audit metadata without changing model state."""
    pressure_summary_by_type = pressure_summary_by_type or {}
    surrogate_profiles = surrogate_profiles or {}
    stimulated_gids_by_type = stimulated_gids_by_type or {}
    effective_target_set = {str(item) for item in (effective_targets or [])}

    stim_start = _as_float(config.get("stim_start"), 0.0)
    stim_stop = _as_float(config.get("stim_stop"), stim_start)
    prf_hz = _as_float(config.get("prf_hz"), 0.0)
    duty_cycle = _as_float(config.get("duty_cycle"), 0.0)
    pressure_step = _as_float(config.get("pressure_bin_step_kpa"), 5.0)
    amplitude_mode = str(config.get("pressure_bin_amplitude_mode", "bin_midpoint")).strip().lower()
    if amplitude_mode not in {"bin_midpoint", "actual_mean"}:
        amplitude_mode = "bin_midpoint"

    timing = _scheduled_pulse_metadata(
        stim_start_ms=stim_start,
        stim_stop_ms=stim_stop,
        prf_hz=prf_hz,
        duty_cycle=duty_cycle,
        resolution_ms=resolution_ms,
    )

    cell_types = sorted(
        {
            key
            for key in set(pressure_summary_by_type) | set(surrogate_profiles) | set(stimulated_gids_by_type)
            if not str(key).startswith("_")
        }
    )
    direct_drive_by_type: dict[str, Any] = {}
    pressure_range_by_type: dict[str, Any] = {}
    current_amplitude_range_by_type: dict[str, Any] = {}
    pc_bidirectional_by_type: dict[str, Any] = {}

    pc_direct_cells = 0
    dn_direct_cells = 0
    for cell_type in cell_types:
        summary = pressure_summary_by_type.get(cell_type, {}) or {}
        profile = surrogate_profiles.get(cell_type, {}) or {}
        gain = _as_float(profile.get("gain_pA_per_kpa"), 0.0)
        bias = _as_float(profile.get("bias_pA"), 0.0)
        n_total = _as_int(summary.get("n_total_cells"), 0)
        n_above = _as_int(summary.get("n_above_cutoff"), 0)
        n_stimulated = len(list(stimulated_gids_by_type.get(cell_type, []) or []))
        if n_stimulated == 0 and bool(cell_type in effective_target_set) and n_above > 0:
            n_stimulated = n_above

        bins = list(summary.get("pressure_bins", []) or [])
        current_values = [
            _as_float(item.get("current_amplitude_pA"), 0.0)
            for item in bins
            if abs(_as_float(item.get("current_amplitude_pA"), 0.0)) > 1.0e-12
        ]
        bidirectional_bins = []
        for item in bins:
            legacy_response = item.get("pc_bidirectional_response")
            lookup_response = item.get("pc_biophysical_lookup_response")
            if isinstance(lookup_response, dict):
                bidirectional_bins.append(lookup_response)
            elif isinstance(legacy_response, dict):
                bidirectional_bins.append(legacy_response)
        if bidirectional_bins:
            window_counts: dict[str, int] = {}
            polarity_counts: dict[str, int] = {}
            evidence_counts: dict[str, int] = {}
            has_negative = False
            has_positive = False
            phase_locking = False
            adaptation = False
            extrapolation = False
            lookup_table_sha256 = ""
            response_model = ""
            has_validated_suppression = False
            has_candidate_suppression = False
            adapter_scales: list[float] = []
            unscaled_current_values: list[float] = []
            max_mi = 0.0
            max_isppa = 0.0
            max_ispta = 0.0
            for item in bins:
                response = item.get("pc_biophysical_lookup_response")
                if not isinstance(response, dict):
                    response = item.get("pc_bidirectional_response")
                if not isinstance(response, dict):
                    continue
                n_cells = _as_int(item.get("n_cells"), 0)
                window = str(response.get("response_window", "unknown"))
                polarity = str(response.get("polarity", "unknown"))
                evidence = str(response.get("evidence_class", "unknown"))
                window_counts[window] = int(window_counts.get(window, 0)) + n_cells
                polarity_counts[polarity] = int(polarity_counts.get(polarity, 0)) + n_cells
                evidence_counts[evidence] = int(evidence_counts.get(evidence, 0)) + n_cells
                amp = _as_float(response.get("current_amplitude_pA"), 0.0)
                unscaled_current_values.append(
                    _as_float(response.get("unscaled_current_amplitude_pA"), amp)
                )
                adapter_scales.append(_as_float(response.get("adapter_current_scale"), 1.0))
                has_positive = has_positive or amp > 1.0e-12
                has_negative = has_negative or amp < -1.0e-12
                phase_locking = phase_locking or bool(response.get("phase_locking_expected"))
                adaptation = adaptation or bool(response.get("post_stim_adaptation_expected"))
                extrapolation = extrapolation or bool(response.get("lookup_extrapolation_used"))
                lookup_table_sha256 = str(response.get("lookup_table_sha256", lookup_table_sha256))
                response_model = str(response.get("response_model", response_model))
                has_validated_suppression = has_validated_suppression or window == "suppressive_validated"
                has_candidate_suppression = has_candidate_suppression or window == "suppressive_candidate"
                max_mi = max(max_mi, _as_float(response.get("mi_estimate"), 0.0))
                max_isppa = max(max_isppa, _as_float(response.get("i_sppa_water_est_w_cm2"), 0.0))
                max_ispta = max(max_ispta, _as_float(response.get("i_spta_water_est_w_cm2"), 0.0))
            if not response_model:
                response_model = str(bidirectional_bins[0].get("response_model", ""))
            pc_bidirectional_by_type[cell_type] = {
                "enabled": True,
                "response_model": response_model,
                "window_counts": window_counts,
                "polarity_counts": polarity_counts,
                "evidence_counts": evidence_counts,
                "has_positive_current": bool(has_positive),
                "has_negative_current": bool(has_negative),
                "phase_locking_expected": bool(phase_locking),
                "post_stim_adaptation_expected": bool(adaptation),
                "lookup_extrapolation_used": bool(extrapolation),
                "lookup_table_sha256": lookup_table_sha256,
                "has_suppressive_validated": bool(has_validated_suppression),
                "has_suppressive_candidate": bool(has_candidate_suppression),
                "adapter_current_scale_min": float(min(adapter_scales)) if adapter_scales else 1.0,
                "adapter_current_scale_max": float(max(adapter_scales)) if adapter_scales else 1.0,
                "unscaled_current_min_pA": (
                    float(min(unscaled_current_values)) if unscaled_current_values else 0.0
                ),
                "unscaled_current_max_pA": (
                    float(max(unscaled_current_values)) if unscaled_current_values else 0.0
                ),
                "max_mi_estimate": float(max_mi),
                "max_i_sppa_water_est_w_cm2": float(max_isppa),
                "max_i_spta_water_est_w_cm2": float(max_ispta),
                "claim_boundary": (
                    "PC-only bidirectional response path; DN_E/DN_I direct gain remains zero. "
                    "Suppressive claims require suppressive_validated rows."
                ),
            }
        inferred_bin_count = 0
        if not current_values and cell_type in effective_target_set and n_above > 0 and abs(gain) > 1.0e-12:
            p_min = _as_float(summary.get("p_min_above_cutoff_kpa", summary.get("p_max_kpa")), 0.0)
            p_max = _as_float(summary.get("p_max_above_cutoff_kpa", summary.get("p_max_kpa")), p_min)
            for pressure in sorted({p_min, p_max}):
                current, _evaluated_pressure, _p_start = _pressure_to_current_amplitude(
                    pressure_kpa=pressure,
                    pressure_step_kpa=pressure_step,
                    amplitude_mode=amplitude_mode,
                    gain_pA_per_kpa=gain,
                    bias_pA=bias,
                )
                if abs(current) > 1.0e-12:
                    current_values.append(float(current))
                    inferred_bin_count += 1

        nonzero_direct = bool(cell_type in effective_target_set and n_stimulated > 0 and current_values)
        if nonzero_direct and "purkinje" in cell_type:
            pc_direct_cells += n_stimulated
        if nonzero_direct and cell_type.startswith("dn_"):
            dn_direct_cells += n_stimulated

        pressure_range_by_type[cell_type] = {
            "n_total_cells": n_total,
            "n_above_cutoff": n_above,
            "p_cutoff_kpa": _as_float(summary.get("p_cutoff_kpa"), 0.0),
            "p_min_above_cutoff_kpa": _as_float(
                summary.get("p_min_above_cutoff_kpa", summary.get("p_max_kpa")),
                0.0,
            ),
            "p_max_above_cutoff_kpa": _as_float(
                summary.get("p_max_above_cutoff_kpa", summary.get("p_max_kpa")),
                0.0,
            ),
            "p_mean_above_cutoff_kpa": _as_float(
                summary.get("p_mean_above_cutoff_kpa", summary.get("p_max_kpa")),
                0.0,
            ),
            "p_max_kpa": _as_float(summary.get("p_max_kpa"), 0.0),
            "p_p99_kpa": _as_float(summary.get("p_p99_kpa"), 0.0),
        }
        current_amplitude_range_by_type[cell_type] = {
            "min_pA": float(min(current_values)) if current_values else 0.0,
            "max_pA": float(max(current_values)) if current_values else 0.0,
            "n_nonzero_pressure_bins": len(current_values),
            "n_inferred_pressure_bins": inferred_bin_count,
            "pressure_bin_amplitude_mode": amplitude_mode,
            "pressure_bin_step_kpa": float(pressure_step),
        }
        direct_drive_by_type[cell_type] = {
            "targeted_by_mode": bool(cell_type in effective_target_set),
            "responsive_under_model": bool(summary.get("responsive_under_model", cell_type in effective_target_set)),
            "nonzero_direct_surrogate_current": bool(nonzero_direct),
            "stimulated_cell_count": int(n_stimulated if nonzero_direct else 0),
            "gain_pA_per_kpa": float(gain),
            "bias_pA": float(bias),
            "polarity": str(profile.get("polarity", "none")),
            "pysonic_neuron": profile.get("pysonic_neuron"),
            "interpretation": (
                "direct TUS surrogate drive"
                if nonzero_direct
                else "no direct TUS current; any firing change is network-mediated or absent"
            ),
        }
        if cell_type not in pc_bidirectional_by_type:
            pc_bidirectional_by_type[cell_type] = {
                "enabled": False,
                "claim_boundary": "not using PC bidirectional response table for this cell type",
            }

    family_counts = pressure_summary_by_type.get("_family_counts", {}) or {}
    target_summary = {
        "effective_targets": sorted(effective_target_set),
        "pc_direct_drive_cells": int(pc_direct_cells or _as_int(family_counts.get("pc"), 0)),
        "dn_direct_drive_cells": int(dn_direct_cells or _as_int(family_counts.get("dn"), 0)),
        "model": str(pressure_summary_by_type.get("_tus_model", config.get("tus_model", "sonic_surrogate"))),
        "mode": str(pressure_summary_by_type.get("_tus_mode", config.get("tus_surrogate_mode", "pc_dominant"))),
        "direct_dentate_gain_policy": (
            "zero in pc_dominant/pc_bidirectional/pc_bidirectional_lookup mainline until pressure-dependent DCN calibration exists"
        ),
    }
    sim_param_overrides = config.get("sim_param_overrides") or {}
    if not isinstance(sim_param_overrides, dict):
        sim_param_overrides = {}
    construction = {
        "position_source": str(pressure_summary_by_type.get("_position_source", "")),
        "gid_position_alignment": str(pressure_summary_by_type.get("_gid_position_alignment", "")),
        "position_summary_by_type": pressure_summary_by_type.get("_position_summary_by_type", {}) or {},
        "placement_gid_alignment_by_type": pressure_summary_by_type.get(
            "_placement_gid_alignment_by_type", {}
        )
        or {},
        "tus_intervention_label": str(config.get("tus_intervention_label", "") or ""),
        "network_calibration_overlay_enabled": bool(sim_param_overrides),
        "sim_param_override_keys": sorted(str(key) for key in sim_param_overrides.keys()),
    }
    return {
        "direct_drive_by_type": direct_drive_by_type,
        "pressure_range_by_type": pressure_range_by_type,
        "current_amplitude_range_by_type": current_amplitude_range_by_type,
        "pc_bidirectional_response_by_type": pc_bidirectional_by_type,
        "stimulus_timing": timing,
        "targeting_summary": target_summary,
        "construction": construction,
    }


def build_tus_model_spec(tus_model: str, mode: str) -> TUSModelSpec:
    model = normalize_tus_model(tus_model)
    resolved_mode = normalize_tus_mode(model, mode)
    if model == "dn_mechanistic_conductance":
        semantics = DN_MECHANISTIC_CONDUCTANCE_SEMANTICS
        mode_label = "dn_mechanistic_conductance_transport"
        receptor_name = "G_FAST/G_K_US/G_GABA_TONIC"
        connect_all_above_cutoff = True
    elif resolved_mode == "dn_cell_type_lookup":
        semantics = DN_RESPONSE_SURFACE_SEMANTICS
        mode_label = "dn_cell_type_response_surface_adapter"
        receptor_name = "I_stim"
        connect_all_above_cutoff = False
    elif resolved_mode == "pc_bidirectional_lookup":
        semantics = PC_BIOPHYSICAL_LOOKUP_SEMANTICS
        mode_label = "pc_bidirectional_biophysical_lookup_adapter"
        receptor_name = "I_stim"
        connect_all_above_cutoff = False
    elif resolved_mode == "pc_bidirectional":
        semantics = PC_BIDIRECTIONAL_SEMANTICS
        mode_label = "pc_bidirectional_parameter_response_surrogate"
        receptor_name = "I_stim"
        connect_all_above_cutoff = False
    else:
        semantics = SURROGATE_SEMANTICS
        mode_label = "sonic_surrogate_current_injection"
        receptor_name = "I_stim"
        connect_all_above_cutoff = False
    return TUSModelSpec(
        tus_model=model,
        mode=resolved_mode,
        receptor_name=receptor_name,
        connect_all_above_cutoff=connect_all_above_cutoff,
        tus_mode_label=mode_label,
        tus_semantics=semantics,
    )
