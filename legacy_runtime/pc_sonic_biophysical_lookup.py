from __future__ import annotations

import csv
import hashlib
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_PC_SONIC_LOOKUP_CSV = PROJECT_ROOT / "PySONIC" / "pc_sonic_biophysical_lookup_v2.csv"
DEFAULT_PC_SONIC_LOOKUP_MANIFEST = (
    PROJECT_ROOT / "PySONIC" / "pc_sonic_biophysical_lookup_v2_manifest.json"
)


@dataclass(frozen=True)
class PCBiophysicalLookupRow:
    row_id: str
    response_model: str
    pysonic_method: str
    purkinje_model: str
    pressure_kpa: float
    carrier_freq_hz: float
    prf_hz: float
    duty_cycle: float
    duration_ms: float
    sonophore_radius_nm: float
    baseline_firing_hz: float
    during_firing_hz: float
    post_firing_hz: float
    spike_count: float
    phase_locking_value: float
    latency_ms: float
    vm_peak_mv: float
    qm_peak_c_m2: float
    cai_peak_uM: float
    kca_adaptation_index: float
    response_window: str
    polarity: str
    equivalent_current_pA: float
    evidence_class: str
    suppression_evidence_level: str
    mechanistic_extension: str
    mi_estimate: float
    i_sppa_water_est_w_cm2: float
    i_spta_water_est_w_cm2: float
    lookup_extrapolation_used: bool
    source_note: str


@dataclass(frozen=True)
class PCBiophysicalResponse:
    response_model: str
    response_window: str
    polarity: str
    unscaled_current_amplitude_pA: float
    current_amplitude_pA: float
    adapter_current_scale: float
    adapter_mode: str
    recovery_current_amplitude_pA: float
    negative_phase_fraction: float
    waveform_kind: str
    evaluated_pressure_kpa: float
    matched_pressure_kpa: float
    carrier_freq_hz: float
    matched_carrier_freq_hz: float
    prf_hz: float
    matched_prf_hz: float
    duty_cycle: float
    matched_duty_cycle: float
    sonication_duration_ms: float
    matched_duration_ms: float
    sonophore_radius_nm: float
    matched_sonophore_radius_nm: float
    pysonic_method: str
    purkinje_model: str
    evidence_class: str
    suppression_evidence_level: str
    mechanistic_extension: str
    baseline_firing_hz: float
    during_firing_hz: float
    post_firing_hz: float
    spike_count: float
    phase_locking_value: float
    latency_ms: float
    vm_peak_mv: float
    qm_peak_c_m2: float
    cai_peak_uM: float
    kca_adaptation_index: float
    mi_estimate: float
    i_sppa_water_est_w_cm2: float
    i_spta_water_est_w_cm2: float
    lookup_table_sha256: str
    lookup_row_id: str
    lookup_interpolation_used: bool
    lookup_extrapolation_used: bool
    phase_locking_expected: bool
    post_stim_adaptation_expected: bool
    direct_dn_gain_policy: str
    interpretation: str


@dataclass(frozen=True)
class PCNESTTransferWaveform:
    waveform_kind: str
    amplitude_times_ms: list[float]
    amplitude_values_pA: list[float]
    response_window: str
    source_response_model: str
    source_lookup_row_id: str
    interpretation: str


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value)
    except Exception:
        return float(default)
    if not math.isfinite(out):
        return float(default)
    return out


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _row_from_dict(row: dict[str, Any]) -> PCBiophysicalLookupRow:
    return PCBiophysicalLookupRow(
        row_id=str(row.get("row_id", "")).strip(),
        response_model=str(row.get("response_model", "pc_sonic_biophysical_lookup_v2")).strip(),
        pysonic_method=str(row.get("pysonic_method", "")).strip(),
        purkinje_model=str(row.get("purkinje_model", "PurkinjeNew")).strip(),
        pressure_kpa=_as_float(row.get("pressure_kpa")),
        carrier_freq_hz=_as_float(row.get("carrier_freq_hz")),
        prf_hz=_as_float(row.get("prf_hz")),
        duty_cycle=_as_float(row.get("duty_cycle")),
        duration_ms=_as_float(row.get("duration_ms")),
        sonophore_radius_nm=_as_float(row.get("sonophore_radius_nm"), 32.0),
        baseline_firing_hz=_as_float(row.get("baseline_firing_hz")),
        during_firing_hz=_as_float(row.get("during_firing_hz")),
        post_firing_hz=_as_float(row.get("post_firing_hz")),
        spike_count=_as_float(row.get("spike_count")),
        phase_locking_value=_as_float(row.get("phase_locking_value")),
        latency_ms=_as_float(row.get("latency_ms")),
        vm_peak_mv=_as_float(row.get("vm_peak_mv")),
        qm_peak_c_m2=_as_float(row.get("qm_peak_c_m2")),
        cai_peak_uM=_as_float(row.get("cai_peak_uM")),
        kca_adaptation_index=_as_float(row.get("kca_adaptation_index")),
        response_window=str(row.get("response_window", "subthreshold_or_unsupported")).strip(),
        polarity=str(row.get("polarity", "none")).strip(),
        equivalent_current_pA=_as_float(row.get("equivalent_current_pA")),
        evidence_class=str(row.get("evidence_class", "")).strip(),
        suppression_evidence_level=str(row.get("suppression_evidence_level", "")).strip(),
        mechanistic_extension=str(row.get("mechanistic_extension", "none")).strip(),
        mi_estimate=_as_float(row.get("mi_estimate")),
        i_sppa_water_est_w_cm2=_as_float(row.get("i_sppa_water_est_w_cm2")),
        i_spta_water_est_w_cm2=_as_float(row.get("i_spta_water_est_w_cm2")),
        lookup_extrapolation_used=_as_bool(row.get("lookup_extrapolation_used", False)),
        source_note=str(row.get("source_note", "")).strip(),
    )


def load_pc_sonic_lookup_table(
    path: str | Path = DEFAULT_PC_SONIC_LOOKUP_CSV,
) -> tuple[list[PCBiophysicalLookupRow], str, str]:
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Missing PC SONIC lookup table: {csv_path}")
    with csv_path.open(newline="", encoding="utf-8") as handle:
        rows = [_row_from_dict(row) for row in csv.DictReader(handle)]
    rows = [row for row in rows if row.row_id]
    if not rows:
        raise ValueError(f"PC SONIC lookup table has no usable rows: {csv_path}")
    return rows, str(csv_path), _sha256_file(csv_path)


def pc_sonic_lookup_ranges(rows: Iterable[PCBiophysicalLookupRow]) -> dict[str, dict[str, float]]:
    values = {
        "pressure_kpa": [],
        "carrier_freq_hz": [],
        "prf_hz": [],
        "duty_cycle": [],
        "duration_ms": [],
        "sonophore_radius_nm": [],
    }
    for row in rows:
        for key in values:
            values[key].append(float(getattr(row, key)))
    return {
        key: {"min": float(min(vals)), "max": float(max(vals))}
        for key, vals in values.items()
        if vals
    }


def _assert_inside_lookup_ranges(
    rows: list[PCBiophysicalLookupRow],
    *,
    pressure_kpa: float,
    carrier_freq_hz: float,
    prf_hz: float,
    duty_cycle: float,
    sonication_duration_ms: float,
    sonophore_radius_nm: float,
) -> None:
    ranges = pc_sonic_lookup_ranges(rows)
    requested = {
        "pressure_kpa": float(pressure_kpa),
        "carrier_freq_hz": float(carrier_freq_hz),
        "prf_hz": float(prf_hz),
        "duty_cycle": float(duty_cycle),
        "duration_ms": float(sonication_duration_ms),
        "sonophore_radius_nm": float(sonophore_radius_nm),
    }
    for key, value in requested.items():
        bounds = ranges[key]
        if value < bounds["min"] or value > bounds["max"]:
            raise ValueError(
                f"{key}={value:.6g} outside PC SONIC lookup table range "
                f"{bounds['min']:.6g}-{bounds['max']:.6g}"
            )


def _nearest_lookup_row(
    rows: list[PCBiophysicalLookupRow],
    *,
    pressure_kpa: float,
    carrier_freq_hz: float,
    prf_hz: float,
    duty_cycle: float,
    sonication_duration_ms: float,
    sonophore_radius_nm: float,
) -> tuple[PCBiophysicalLookupRow, bool]:
    ranges = pc_sonic_lookup_ranges(rows)
    requested = {
        "pressure_kpa": float(pressure_kpa),
        "carrier_freq_hz": float(carrier_freq_hz),
        "prf_hz": float(prf_hz),
        "duty_cycle": float(duty_cycle),
        "duration_ms": float(sonication_duration_ms),
        "sonophore_radius_nm": float(sonophore_radius_nm),
    }

    def distance(row: PCBiophysicalLookupRow) -> float:
        total = 0.0
        for key, value in requested.items():
            bounds = ranges[key]
            width = max(bounds["max"] - bounds["min"], 1.0)
            total += ((float(getattr(row, key)) - value) / width) ** 2
        return total

    matched = min(rows, key=distance)
    exact = all(
        abs(float(getattr(matched, key)) - value) <= 1.0e-9
        for key, value in requested.items()
    )
    return matched, not exact


def _validated_window(row: PCBiophysicalLookupRow) -> str:
    window = str(row.response_window).strip()
    if window == "low_duty_suppressive_proxy":
        return window
    if window != "suppressive_validated":
        return window
    evidence = row.suppression_evidence_level.lower()
    has_valid_label = evidence in {
        "pysonic_validated",
        "ca_kca_validated",
        "pysonic_or_ca_kca_validated",
    }
    has_response_drop = (
        row.during_firing_hz < row.baseline_firing_hz
        or row.post_firing_hz <= 0.8 * max(row.baseline_firing_hz, 1.0)
        or row.kca_adaptation_index >= 0.5
    )
    if has_valid_label and has_response_drop:
        return "suppressive_validated"
    return "suppressive_candidate"


def lookup_pc_sonic_response(
    *,
    pressure_kpa: float,
    carrier_freq_hz: float,
    prf_hz: float,
    duty_cycle: float,
    sonication_duration_ms: float,
    sonophore_radius_nm: float = 32.0,
    lookup_rows: list[PCBiophysicalLookupRow] | None = None,
    lookup_path: str | Path = DEFAULT_PC_SONIC_LOOKUP_CSV,
    forbid_extrapolation: bool = True,
    allow_suppressive_candidate_injection: bool = False,
    validated_suppression_current_scale: float = 1.0,
    validated_suppression_adapter_mode: str = "adaptive_hyperpolarizing",
    validated_suppression_recovery_current_pA: float = 0.0,
    validated_suppression_negative_phase_fraction: float = 1.0,
) -> PCBiophysicalResponse:
    if lookup_rows is None:
        rows, _, table_sha = load_pc_sonic_lookup_table(lookup_path)
    else:
        rows = list(lookup_rows)
        table_sha = "inline_lookup_rows"
    if not rows:
        raise ValueError("PC SONIC lookup rows are empty.")

    if forbid_extrapolation:
        _assert_inside_lookup_ranges(
            rows,
            pressure_kpa=pressure_kpa,
            carrier_freq_hz=carrier_freq_hz,
            prf_hz=prf_hz,
            duty_cycle=duty_cycle,
            sonication_duration_ms=sonication_duration_ms,
            sonophore_radius_nm=sonophore_radius_nm,
        )

    row, interpolation_used = _nearest_lookup_row(
        rows,
        pressure_kpa=pressure_kpa,
        carrier_freq_hz=carrier_freq_hz,
        prf_hz=prf_hz,
        duty_cycle=duty_cycle,
        sonication_duration_ms=sonication_duration_ms,
        sonophore_radius_nm=sonophore_radius_nm,
    )
    window = _validated_window(row)
    extrapolation_used = bool(row.lookup_extrapolation_used)
    suppression_scale = float(validated_suppression_current_scale)
    if not math.isfinite(suppression_scale) or suppression_scale < 0.0 or suppression_scale > 1.0:
        raise ValueError(
            "validated_suppression_current_scale must be within [0, 1], "
            f"got {validated_suppression_current_scale!r}"
        )
    adapter_scale = 1.0
    adapter_mode = str(validated_suppression_adapter_mode or "adaptive_hyperpolarizing").strip()
    recovery_current = 0.0
    negative_phase_fraction = 1.0
    if adapter_mode not in {"adaptive_hyperpolarizing", "adaptive_recovery_biphasic"}:
        raise ValueError(
            "validated_suppression_adapter_mode must be 'adaptive_hyperpolarizing' "
            f"or 'adaptive_recovery_biphasic', got {validated_suppression_adapter_mode!r}"
        )
    recovery_candidate = float(validated_suppression_recovery_current_pA)
    if not math.isfinite(recovery_candidate) or recovery_candidate < 0.0:
        raise ValueError(
            "validated_suppression_recovery_current_pA must be a finite non-negative value, "
            f"got {validated_suppression_recovery_current_pA!r}"
        )
    phase_candidate = float(validated_suppression_negative_phase_fraction)
    if not math.isfinite(phase_candidate) or phase_candidate <= 0.0 or phase_candidate > 1.0:
        raise ValueError(
            "validated_suppression_negative_phase_fraction must be within (0, 1], "
            f"got {validated_suppression_negative_phase_fraction!r}"
        )

    if window == "facilitatory":
        polarity = "depolarizing"
        current = max(0.0, float(row.equivalent_current_pA))
        unscaled_current = current
        waveform_kind = "pulsed_depolarizing"
        phase_locking = False
        adaptation = False
        interpretation = "PySONIC/NICE lookup supports PC facilitation; DN effects remain network-mediated."
    elif window == "entrainment":
        polarity = "phase_locked_depolarizing"
        current = max(0.0, float(row.equivalent_current_pA))
        unscaled_current = current
        waveform_kind = "phase_locked_pulsed_depolarizing"
        phase_locking = True
        adaptation = False
        interpretation = "PySONIC/NICE lookup supports PC timing modulation; mean-rate recovery is not assumed."
    elif window == "suppressive_validated":
        polarity = "hyperpolarizing_validated"
        unscaled_current = -abs(float(row.equivalent_current_pA))
        adapter_scale = suppression_scale
        current = unscaled_current * adapter_scale
        recovery_current = recovery_candidate if adapter_mode == "adaptive_recovery_biphasic" else 0.0
        negative_phase_fraction = phase_candidate if adapter_mode == "adaptive_recovery_biphasic" else 1.0
        waveform_kind = adapter_mode
        phase_locking = False
        adaptation = True
        interpretation = (
            "Validated PC suppressive/adaptive lookup response; translated into NEST as an "
            f"adapter waveform with current scale={adapter_scale:.3g}, mode={adapter_mode}."
        )
    elif window == "suppressive_candidate" and allow_suppressive_candidate_injection:
        polarity = "hyperpolarizing_candidate"
        current = -abs(float(row.equivalent_current_pA))
        unscaled_current = current
        waveform_kind = "candidate_hyperpolarizing"
        phase_locking = False
        adaptation = True
        interpretation = "Exploratory PC suppressive candidate injection enabled by explicit override."
    elif window == "low_duty_suppressive_proxy" and allow_suppressive_candidate_injection:
        polarity = "network_inhibitory_proxy"
        current = -abs(float(row.equivalent_current_pA))
        unscaled_current = current
        waveform_kind = "proxy_hyperpolarizing"
        phase_locking = False
        adaptation = False
        interpretation = (
            "Low-duty suppressive proxy injection enabled by explicit override; "
            "this is not validated PC direct acoustic-membrane suppression."
        )
    elif window == "low_duty_suppressive_proxy":
        polarity = "network_inhibitory_proxy"
        current = 0.0
        unscaled_current = -abs(float(row.equivalent_current_pA))
        waveform_kind = "proxy_no_injection"
        phase_locking = False
        adaptation = False
        interpretation = (
            "Low-duty suppression is represented as a literature-aligned network/T-type-Ca proxy; "
            "not validated PC direct suppression; no arbitrary PC negative current is injected by default."
        )
    elif window == "suppressive_candidate":
        polarity = "none"
        current = 0.0
        unscaled_current = -abs(float(row.equivalent_current_pA))
        waveform_kind = "candidate_no_injection"
        phase_locking = False
        adaptation = True
        interpretation = "PC suppressive window is candidate-only; no arbitrary negative current is injected."
    else:
        polarity = "none"
        current = 0.0
        unscaled_current = 0.0
        waveform_kind = "no_injection"
        phase_locking = False
        adaptation = False
        interpretation = "Unsupported PC lookup window; no direct surrogate current is injected."

    return PCBiophysicalResponse(
        response_model=row.response_model,
        response_window=window,
        polarity=polarity,
        unscaled_current_amplitude_pA=float(unscaled_current),
        current_amplitude_pA=float(current),
        adapter_current_scale=float(adapter_scale),
        adapter_mode=adapter_mode,
        recovery_current_amplitude_pA=float(recovery_current),
        negative_phase_fraction=float(negative_phase_fraction),
        waveform_kind=waveform_kind,
        evaluated_pressure_kpa=float(pressure_kpa),
        matched_pressure_kpa=float(row.pressure_kpa),
        carrier_freq_hz=float(carrier_freq_hz),
        matched_carrier_freq_hz=float(row.carrier_freq_hz),
        prf_hz=float(prf_hz),
        matched_prf_hz=float(row.prf_hz),
        duty_cycle=float(duty_cycle),
        matched_duty_cycle=float(row.duty_cycle),
        sonication_duration_ms=float(sonication_duration_ms),
        matched_duration_ms=float(row.duration_ms),
        sonophore_radius_nm=float(sonophore_radius_nm),
        matched_sonophore_radius_nm=float(row.sonophore_radius_nm),
        pysonic_method=row.pysonic_method,
        purkinje_model=row.purkinje_model,
        evidence_class=row.evidence_class,
        suppression_evidence_level=row.suppression_evidence_level,
        mechanistic_extension=row.mechanistic_extension,
        baseline_firing_hz=float(row.baseline_firing_hz),
        during_firing_hz=float(row.during_firing_hz),
        post_firing_hz=float(row.post_firing_hz),
        spike_count=float(row.spike_count),
        phase_locking_value=float(row.phase_locking_value),
        latency_ms=float(row.latency_ms),
        vm_peak_mv=float(row.vm_peak_mv),
        qm_peak_c_m2=float(row.qm_peak_c_m2),
        cai_peak_uM=float(row.cai_peak_uM),
        kca_adaptation_index=float(row.kca_adaptation_index),
        mi_estimate=float(row.mi_estimate),
        i_sppa_water_est_w_cm2=float(row.i_sppa_water_est_w_cm2),
        i_spta_water_est_w_cm2=float(row.i_spta_water_est_w_cm2),
        lookup_table_sha256=table_sha,
        lookup_row_id=row.row_id,
        lookup_interpolation_used=bool(interpolation_used),
        lookup_extrapolation_used=bool(extrapolation_used),
        phase_locking_expected=bool(phase_locking),
        post_stim_adaptation_expected=bool(adaptation),
        direct_dn_gain_policy="DN_E/DN_I direct ultrasound gain remains zero.",
        interpretation=interpretation,
    )


def _to_step(t_ms: float, resolution_ms: float) -> int:
    return int(round(float(t_ms) / float(resolution_ms)))


def _from_step(step: int, resolution_ms: float) -> float:
    return float(step) * float(resolution_ms)


def build_pc_nest_transfer_waveform(
    response: PCBiophysicalResponse,
    *,
    stim_start_ms: float,
    stim_stop_ms: float,
    resolution_ms: float,
) -> PCNESTTransferWaveform:
    amp = float(response.current_amplitude_pA)
    recovery_amp = float(response.recovery_current_amplitude_pA)
    if abs(amp) < 1.0e-12 and abs(recovery_amp) < 1.0e-12:
        return PCNESTTransferWaveform(
            waveform_kind=response.waveform_kind,
            amplitude_times_ms=[],
            amplitude_values_pA=[],
            response_window=response.response_window,
            source_response_model=response.response_model,
            source_lookup_row_id=response.lookup_row_id,
            interpretation="No NEST waveform emitted because lookup response has zero current.",
        )

    start_step = _to_step(stim_start_ms, resolution_ms)
    stop_step = _to_step(stim_stop_ms, resolution_ms)
    prf_hz = float(response.prf_hz)
    duty = max(0.0, min(1.0, float(response.duty_cycle)))
    times: list[float] = []
    values: list[float] = []

    if response.waveform_kind == "adaptive_recovery_biphasic":
        split_fraction = max(0.0, min(1.0, float(response.negative_phase_fraction)))
        split_step = min(stop_step, max(start_step + 1, int(round(start_step + (stop_step - start_step) * split_fraction))))
        segments = [
            (start_step, split_step, amp),
            (split_step, stop_step, recovery_amp),
        ]
    else:
        segments = [(start_step, stop_step, amp)]

    if prf_hz > 0.0:
        period_ms = 1000.0 / prf_hz
        on_dur_ms = period_ms * duty
        period_steps = max(1, _to_step(period_ms, resolution_ms))
        on_steps = max(1, _to_step(on_dur_ms, resolution_ms))
        last_step: int | None = None
        for segment_start, segment_stop, segment_amp in segments:
            if segment_stop <= segment_start or abs(segment_amp) < 1.0e-12:
                continue
            t_step = segment_start
            while t_step < segment_stop:
                if last_step is None or t_step > last_step:
                    times.append(_from_step(t_step, resolution_ms))
                    values.append(segment_amp)
                    last_step = t_step
                off_step = min(t_step + on_steps, segment_stop)
                if off_step > last_step:
                    times.append(_from_step(off_step, resolution_ms))
                    values.append(0.0)
                    last_step = off_step
                t_step += period_steps
        if last_step is None or last_step < stop_step:
            times.append(_from_step(stop_step, resolution_ms))
            values.append(0.0)
    else:
        times = [_from_step(start_step, resolution_ms), _from_step(stop_step, resolution_ms)]
        values = [amp, 0.0]

    return PCNESTTransferWaveform(
        waveform_kind=response.waveform_kind,
        amplitude_times_ms=times,
        amplitude_values_pA=values,
        response_window=response.response_window,
        source_response_model=response.response_model,
        source_lookup_row_id=response.lookup_row_id,
        interpretation="NEST waveform is an adapter for an offline PySONIC/NICE PC lookup response.",
    )


def response_to_metadata(response: PCBiophysicalResponse) -> dict[str, Any]:
    return asdict(response)


def waveform_to_metadata(waveform: PCNESTTransferWaveform) -> dict[str, Any]:
    return asdict(waveform)
