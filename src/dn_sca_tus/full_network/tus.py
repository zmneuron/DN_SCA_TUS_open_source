from __future__ import annotations

"""Route-separated ultrasound transfer functions.

The transfer is intentionally a declaration-level engineering interface until
individual acoustic fields and cellular response data are available.  It never
changes synaptic weights or disease parameters.
"""

from dataclasses import dataclass, asdict
from fractions import Fraction
from hashlib import sha256
import math
import struct
import json
from pathlib import Path
from typing import Mapping

from .spec import TUS_ROUTES, TUSSpec, finite


@dataclass(frozen=True)
class AcousticExposure:
    route: str
    pressure_pa: float
    carrier_frequency_khz: float
    pulse_repetition_hz: float
    duty_cycle: float
    target_population: str
    onset_ms: float = 0.
    stop_ms: float | None = None


@dataclass(frozen=True)
class TransferOutput:
    route: str
    population_currents_pa: Mapping[str, float]
    population_conductances_ns: Mapping[str, float]
    evidence_tier: str


@dataclass(frozen=True)
class MeasuredFieldPrior:
    """Probe and voltage metadata. The skull ratio belongs to the 3 mm row alone."""

    center_frequency_mhz: float
    nominal_frequency_mhz: float
    xy_output_range_mv: tuple[float, float]
    xz_output_range_mv: tuple[float, float]
    skull_attenuation_factor: float
    evidence_label: str = "engineering_measured_field_prior"

    def validate(self) -> None:
        if self.evidence_label != "engineering_measured_field_prior":
            raise ValueError("a measured field prior cannot upgrade evidence")
        if not all(finite(v) for v in (self.center_frequency_mhz, self.nominal_frequency_mhz,
                                      *self.xy_output_range_mv, *self.xz_output_range_mv,
                                      self.skull_attenuation_factor)):
            raise ValueError("field values must be finite numbers")
        if self.center_frequency_mhz <= 0 or self.nominal_frequency_mhz <= 0:
            raise ValueError("measured frequencies must be positive")
        if len(self.xy_output_range_mv) != 2 or len(self.xz_output_range_mv) != 2:
            raise ValueError("field ranges must have two endpoints")
        if min(self.xy_output_range_mv + self.xz_output_range_mv) < 0:
            raise ValueError("field output ranges cannot be negative")
        if any(lo > hi for lo, hi in (self.xy_output_range_mv, self.xz_output_range_mv)):
            raise ValueError("reversed field range")
        if not 0 < self.skull_attenuation_factor <= 1:
            raise ValueError("skull attenuation factor must be in (0, 1]")


# The pinned object here is the original engineering metadata, not a
# calibration. New revisions require separate raw-material review before use.
FIELD_RECEIPT_SHA256 = "f4babb581739df999e2a6fbab6d5c2526ae44defc9261cfe42ff9d63b09ef07b"


def load_measured_field_prior(receipt_path: str | Path) -> MeasuredFieldPrior:
    """Only accept the archived voltage-prior revision. No pressure conversion."""
    encoded = Path(receipt_path).read_bytes()
    if sha256(encoded).hexdigest() != FIELD_RECEIPT_SHA256:
        raise ValueError("unreviewed or modified measured-field receipt")
    data = json.loads(encoded)
    transducer = data["transducer"]
    field = data["measured_field_tables"]
    if (data["schema"] != "ultrasound_parameter_audit/1"
            or data["source_kind"] != "user_attached_measured_parameter_archive"
            or field["table_unit_as_reported"] != "mV output"):
        raise ValueError("unsupported ultrasound provenance or unit")
    prior = MeasuredFieldPrior(
        center_frequency_mhz=transducer["measured_center_frequency_mhz"],
        nominal_frequency_mhz=transducer["nominal_frequency_mhz"],
        xy_output_range_mv=(field["xy_numeric_min_mV"], field["xy_numeric_max_mV"]),
        xz_output_range_mv=(field["xz_numeric_min_mV"], field["xz_numeric_max_mV"]),
        skull_attenuation_factor=field["skull_sheet_reported_attenuation_factor"],
        evidence_label=data["evidence_label"],
    )
    prior.validate()
    return prior


# A compatibility convention for a synthetic peak gain, never an acoustic calibration.
REFERENCE_MS = 0.5


def validate_exposure(exposure: AcousticExposure) -> None:
    values = (exposure.pressure_pa, exposure.carrier_frequency_khz,
              exposure.pulse_repetition_hz, exposure.duty_cycle)
    if (not all(finite(v) for v in values) or exposure.pressure_pa < 0
            or exposure.carrier_frequency_khz <= 0 or exposure.pulse_repetition_hz <= 0
            or not 0 < exposure.duty_cycle <= 1 or exposure.route not in TUS_ROUTES - {"sham"}
            or not finite(exposure.onset_ms) or exposure.onset_ms < 0
            or (exposure.stop_ms is not None and (not finite(exposure.stop_ms)
                                                   or exposure.stop_ms <= exposure.onset_ms))
            or not exposure.target_population):
        raise ValueError("invalid acoustic exposure")


def _integer_grid(dt_ms, exposure, offset=0):
    """Integer arithmetic avoids spurious near-zero pulses at exact boundaries."""
    period = Fraction(1000) / Fraction(str(exposure.pulse_repetition_hz))
    width = period * Fraction(str(exposure.duty_cycle))
    intervals = (Fraction(str(dt_ms)), period, width, Fraction(str(offset)),
                 Fraction(str(exposure.onset_ms)), Fraction(str(exposure.stop_ms or 0)))
    scale = math.lcm(*(q.denominator for q in intervals))
    return (scale, *(int(q*scale) for q in intervals))


def _cum_on(t, period, on, onset, stop):
    relative = max(0, (min(t,stop) if stop else t) - onset)
    cycles, remainder = divmod(relative, period)
    return cycles*on + min(remainder, on)


def pulse_overlap_fraction(start_ms: float, block_ms: float, exposure: AcousticExposure) -> float:
    """Exact overlap of a half-open interval with a periodic envelope, ignoring the carrier."""
    validate_exposure(exposure)
    if not finite(start_ms) or not finite(block_ms) or start_ms < 0 or block_ms <= 0:
        raise ValueError("invalid pulse timing values")
    _, step, period, on, t, onset, stop = _integer_grid(block_ms, exposure, start_ms)
    return (_cum_on(t+step, period, on, onset, stop) - _cum_on(t, period, on, onset, stop))/step


class ExposureSchedule:
    """Causal right-edge delivery, separating queued and integrated peaks per targeted cell."""

    def __init__(self, spec: TUSSpec, exposure: AcousticExposure | None, gain: float,
                 dt_ms: float, ticks_per_block: int, blocks: int, *, verify_native: bool = False):
        if not finite(gain) or gain < 0:
            raise ValueError("tus_gain_nS_per_pa must be finite and non-negative")
        if exposure is None and gain != 0:
            raise ValueError("gain requires an acoustic exposure")
        self.exposure = exposure
        self.gain = float(gain)
        self.dt_ms = float(dt_ms)
        self.blocks, self.steps = blocks, ticks_per_block
        self.total_ticks = blocks*ticks_per_block
        self.route = spec.route
        self.peak = 0.
        self.target = None
        self.scale, self.step, self.period, self.on, self.onset, self.stop = 1, 1, 1, 0, 0, 0
        if exposure is not None:
            validate_exposure(exposure)
            if spec.route != exposure.route or spec.route == "sham":
                raise ValueError("acoustic exposure route does not match selected TUS route")
            if exposure.target_population not in spec.target_populations:
                raise ValueError("acoustic exposure target is not in the selected TUS route")
            self.target = exposure.target_population
            self.peak = float(exposure.pressure_pa)*self.gain
            if not finite(self.peak) or (exposure.pressure_pa>0 and gain>0 and self.peak==0):
                raise ValueError("unrepresentable synthetic drive")
            self.scale, self.step, self.period, self.on, _, self.onset, self.stop = _integer_grid(dt_ms, exposure)
            if self.onset >= self.total_ticks*self.step or self.stop > self.total_ticks*self.step:
                raise ValueError("exposure gate lies outside simulation window")
        self.first_arrival = self.last_arrival = None
        self.active_blocks = 0
        self.scheduled = 0
        self.on_ticks = 0
        self.pending = 0.
        self.peaks = []
        self.arrival_ticks = []
        self.hasher = sha256()
        self.target_gids = None
        self.verify_native = verify_native
        self.native_calls = 0
        self.weighted_ticks = 0
        self.pending_width = 0

    def _cumulative(self, tick):
        return _cum_on(tick*self.step, self.period, self.on, self.onset, self.stop)

    def deliver(self, backend, block: int):
        if self.exposure is None:
            return
        first = block*self.steps
        if backend._tick != first:
            raise RuntimeError("exposure and neural clocks disagree")
        total = self._cumulative(first)
        end = self._cumulative(first+self.steps)
        if end == total:
            return
        self.on_ticks += end-total
        self.active_blocks += 1
        if not self.peak:
            return
        if self.target_gids is None:
            self.target_gids = backend.population_gids(self.target).astype("<i4")
            if self.verify_native:
                declared = [cell["gid"] for cell in backend.cells if cell["population"] == self.target]
                if not declared or self.target_gids.tolist() != declared:
                    raise RuntimeError("scheduled targets differ from the verified cell table")
        count = len(self.target_gids)
        for future in range(1,self.steps+1):
            tick = first+future
            current = self._cumulative(tick)
            width = current-total
            total = current
            if width <= 0:
                continue
            weight = self.peak*(width/self.scale)/REFERENCE_MS
            if not finite(weight) or weight <= 0:
                raise ValueError("unrepresentable per-step gain")
            for local_id in range(count):
                gid = backend.inject(self.target, local_id, future, 0, weight)
                if self.verify_native:
                    expected_gid = int(self.target_gids[local_id])
                    if gid != expected_gid:
                        raise RuntimeError("injection returned an unexpected target")
                    self.native_calls += 1
                    backend.check_injection(self.native_calls, expected_gid, tick, 0, weight)
            self.hasher.update(struct.pack("<qd", tick, weight))
            if self.first_arrival is None:
                self.first_arrival = tick
            self.last_arrival = tick
            self.scheduled += 1
            self.weighted_ticks += tick * width
            self.peaks.append(weight)
            self.arrival_ticks.append(tick)
            if tick == self.total_ticks:
                self.pending = weight
                self.pending_width = width

    def _gate_geometry(self, width):
        """First moment of all occupied intervals on the exact integer time grid."""
        if not width:
            return 0, 0, None
        end = self.stop or self.total_ticks*self.step
        whole, rem = divmod(end-self.onset, self.period)
        part = min(rem,self.on)
        cycles = whole + int(part > 0)
        moment2 = (whole*self.on*(2*self.onset+self.on+(whole-1)*self.period)
                   + part*(2*(self.onset+whole*self.period)+part))
        return cycles, (1 if self.on == self.period else cycles), moment2/(2*width*self.scale)

    def receipt(self, backend=None):
        expected = self._cumulative(self.total_ticks)
        if self.on_ticks != expected:
            raise RuntimeError("incomplete exposure schedule")
        total = math.fsum(self.peaks)
        addresses = self.target_gids.tobytes() if self.target_gids is not None else b""
        n_targets = len(addresses) // 4
        if self.verify_native and (backend is None or backend._tick != self.total_ticks
                or self.native_calls != n_targets*self.scheduled
                or backend.injection_count != self.native_calls):
            raise RuntimeError("native injection count or final clock conflicts with schedule")
        periods, openings, centroid = self._gate_geometry(expected)
        integrated_width = expected-self.pending_width
        integrated_moment = self.weighted_ticks-self.pending_width*self.total_ticks
        # Common EX waveform at each listed address. Route and carrier labels
        # intentionally do not distinguish physically identical model inputs.
        delivery_hash = sha256(struct.pack("<dq", self.dt_ms, n_targets) + addresses + self.hasher.digest()).hexdigest()
        fraction = expected/(self.step*self.total_ticks)
        return dict(timing_schema="gate-and-scheduled-drive/2", route=self.route, target_population=self.target,
                    native_queue_verified=self.verify_native,
                    native_injection_count=self.native_calls if self.verify_native else None,
                    cycle_starts=periods,gate_onsets=openings,continuous_time_centroid_ms=centroid,
                    scheduled_peak_centroid_ms=(self.weighted_ticks*self.step/(expected*self.scale)
                                                if self.scheduled else None),
                    integrated_peak_centroid_ms=(integrated_moment*self.step/(integrated_width*self.scale)
                                                 if self.scheduled and integrated_width else None),
                    integrated_events_per_cell=self.scheduled-int(self.pending>0),
                    positive_drive_blocks=self.active_blocks if self.peak else 0,
                    positive_drive_time_fraction=fraction if self.peak else 0.,
                    scheduled_target_count=n_targets, scheduled_gids_sha256=sha256(addresses).hexdigest(),
                    scheduled_spatial_tick_peak_sha256=delivery_hash,
                    exposure=asdict(self.exposure) if self.exposure else None,
                    status=("sham" if self.route == "sham" else "missing_no_drive" if self.exposure is None
                            else "synthetic_zero_drive" if not self.peak else "synthetic_excitatory_conductance"),
                    pressure_calibrated=False, carrier_resolved=False, biological_validation=False,
                    reference_ms=REFERENCE_MS, gain_nS_per_pa=self.gain, on_ms=expected/self.scale,
                    active_blocks=self.active_blocks, effective_blocks=expected/(self.step*self.steps),
                    active_time_fraction=fraction,
                    arrival_convention="right_edge_first_response_next_step", scheduled_events_per_cell=self.scheduled,
                    first_arrival_tick=self.first_arrival, last_arrival_tick=self.last_arrival,
                    pending_events_per_cell=int(self.pending>0), pending_peak_nS_per_cell=self.pending,
                    scheduled_peak_sum_nS_per_cell=total, integrated_peak_sum_nS_per_cell=math.fsum(
                        self.peaks[:-1]) if self.pending else total,
                    tick_peak_sha256=self.hasher.hexdigest())


def apply_transfer(spec: TUSSpec, exposure: AcousticExposure | None, populations: Mapping[str, int]) -> TransferOutput:
    if spec.route not in TUS_ROUTES:
        raise ValueError(f"unknown TUS route: {spec.route}")
    if spec.route == "sham":
        if exposure is not None:
            raise ValueError("sham cannot carry an exposure")
        return TransferOutput(spec.route, {}, {}, spec.evidence_tier)
    if exposure is None:
        raise ValueError(f"route {spec.route} requires an acoustic exposure")
    validate_exposure(exposure)
    if (exposure.route != spec.route or exposure.target_population not in populations
            or exposure.target_population not in spec.target_populations):
        raise ValueError("exposure route or target population does not match the TUS specification")
    # Declaration only. Exposures have no calibrated transfer into a conductance.
    return TransferOutput(
        spec.route,
        {exposure.target_population: 0.0},
        {exposure.target_population: 0.0},
        spec.evidence_tier,
    )
