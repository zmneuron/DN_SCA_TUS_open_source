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


def _check_resolution(left, step, width, scale):
    """Reject a sliver or gap indistinguishable from a one-ULP endpoint change."""
    if not 0 < width < step:
        return
    gap = min(width, step-width)
    right = left + step
    if (math.nextafter(left/scale,math.inf) >= (left+gap)/scale
            or math.nextafter(right/scale,-math.inf) <= (right-gap)/scale):
        raise ValueError("unresolved gate boundary at the declared time precision")


def pulse_overlap_fraction(start_ms: float, block_ms: float, exposure: AcousticExposure) -> float:
    """Exact overlap of a half-open interval with a periodic envelope, ignoring the carrier."""
    validate_exposure(exposure)
    if not finite(start_ms) or not finite(block_ms) or start_ms < 0 or block_ms <= 0:
        raise ValueError("invalid pulse timing values")
    scale, step, period, on, t, onset, stop = _integer_grid(block_ms, exposure, start_ms)
    width = _cum_on(t+step, period, on, onset, stop) - _cum_on(t, period, on, onset, stop)
    _check_resolution(t,step,width,scale)
    return width/step


class ExposureSchedule:
    """Causal right-edge delivery, separating queued and integrated peaks per targeted cell."""

    def __init__(self, spec: TUSSpec, exposure: AcousticExposure | None, gain: float,
                 dt_ms: float, ticks_per_block: int, blocks: int, *, verify_native: bool = False,
                 event_step_ms: float | None = None):
        if (not finite(dt_ms) or dt_ms<=0 or type(ticks_per_block) is not int or ticks_per_block<=0
                or type(blocks) is not int or blocks<=0 or ticks_per_block*blocks >= 2**31
                or type(verify_native) is not bool):
            raise ValueError("invalid delivery clock or verification setting")
        if not finite(gain) or gain < 0:
            raise ValueError("tus_gain_nS_per_pa must be finite and non-negative")
        if exposure is None and gain != 0:
            raise ValueError("gain requires an acoustic exposure")
        self.exposure = exposure
        self.gain = float(gain)
        self.dt_ms = float(dt_ms)
        self.blocks, self.steps = blocks, ticks_per_block
        self.event_stride = 1
        self.explicit_event_step = event_step_ms is not None
        if self.explicit_event_step:
            if exposure is None or not finite(event_step_ms) or event_step_ms <= 0:
                raise ValueError("a positive synthetic event step requires an exposure")
            ratio = Fraction(str(event_step_ms))/Fraction(str(self.dt_ms))
            if ratio.denominator != 1 or self.steps % ratio.numerator:
                raise ValueError("event step must span whole neural steps and divide the exchange block")
            self.event_stride = ratio.numerator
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
        self._next_block = 0
        self._failed = False
        self._backend = None
        self._settings = self._configuration()

    def _configuration(self):
        return (self.dt_ms,self.blocks,self.steps,self.total_ticks,self.route,self.exposure,
                self.gain,self.peak,self.target,self.scale,self.step,self.period,self.on,
                self.onset,self.stop,self.verify_native,self.event_stride,self.explicit_event_step)

    def _cumulative(self, tick):
        return _cum_on(tick*self.step, self.period, self.on, self.onset, self.stop)

    def deliver(self, backend, block: int):
        if self._failed:
            raise RuntimeError("delivery previously failed")
        self._failed = True
        if (type(block) is not int or block != self._next_block or block >= self.blocks
                or self._settings != self._configuration()):
            raise RuntimeError("changed, repeated or out-of-order exposure block")
        if self._backend is None:
            self._backend = backend
        if (self._backend is not backend or backend._tick != block*self.steps
                or self.verify_native and (backend.dt_ms != self.dt_ms or backend._nstep != self.steps)):
            raise RuntimeError("exposure and neural clocks disagree")
        if self.exposure is not None:
            self._deliver(backend,block*self.steps)
        self._next_block += 1
        self._failed = False

    def _deliver(self,backend,first):
        total = self._cumulative(first)
        end = self._cumulative(first+self.steps)
        if end == total:
            return
        self.on_ticks += end-total
        self.active_blocks += 1
        if self.peak and self.target_gids is None:
            self.target_gids = backend.population_gids(self.target).astype("<i4")
            if self.verify_native:
                declared = [cell["gid"] for cell in backend.cells if cell["population"] == self.target]
                if not declared or self.target_gids.tolist() != declared:
                    raise RuntimeError("scheduled targets differ from the verified cell table")
        count = len(self.target_gids) if self.peak else 0
        for future in range(self.event_stride,self.steps+1,self.event_stride):
            tick = first+future
            current = self._cumulative(tick)
            width = current-total
            total = current
            _check_resolution((tick-self.event_stride)*self.step,self.step*self.event_stride,width,self.scale)
            if width <= 0 or not self.peak:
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

    def _verify_history(self):
        """Reconstruct right-edge arrivals without using the delivery accumulators."""
        if self._failed or self._configuration() != self._settings:
            raise RuntimeError("incomplete or changed exposure schedule")
        complete = self._next_block == self.blocks
        if not complete and (self.verify_native or self.exposure is not None or self._next_block):
            raise RuntimeError("incomplete exposure block sequence")
        expected_hash = sha256()
        count = on_ticks = active = moment = tail = 0
        first = last = None
        pending = 0.
        if self.exposure is not None:
            scale, step, period, width, _, onset, stop = _integer_grid(self.dt_ms,self.exposure)
            stop = stop or self.total_ticks*step
            previous = 0
            block_on = False
            for tick in range(self.event_stride,self.total_ticks+1,self.event_stride):
                elapsed = max(0,min(tick*step,stop)-onset)
                cycles = elapsed//period
                now = cycles*width + min(width,elapsed-cycles*period)
                amount = now-previous
                previous = now
                on_ticks += amount
                block_on |= amount>0
                if tick%self.steps==0:
                    active += int(block_on)
                    block_on = False
                if not amount or not self.peak:
                    continue
                peak = self.peak * (amount/scale) / REFERENCE_MS
                if (count>=len(self.arrival_ticks) or count>=len(self.peaks)
                        or self.arrival_ticks[count]!=tick or self.peaks[count]!=peak):
                    raise RuntimeError("applied arrival differs from the declared gate")
                expected_hash.update(struct.pack("<qd", tick, peak))
                first = first or tick
                last = tick
                moment += tick*amount
                count += 1
                if tick==self.total_ticks:
                    pending,tail = peak,amount
        if ((count,on_ticks,active,moment,first,last,pending,tail) != (
                self.scheduled,self.on_ticks,self.active_blocks,self.weighted_ticks,
                self.first_arrival,self.last_arrival,self.pending,self.pending_width)
                or count!=len(self.arrival_ticks) or count!=len(self.peaks)
                or expected_hash.digest()!=self.hasher.digest()):
            raise RuntimeError("arrival history differs from the declared gate")
        return complete

    def _check_alpha_resolution(self,backend):
        consumed = self.scheduled-int(self.pending>0.)
        if not consumed:
            return
        weight = min(self.peaks[:consumed])
        tau_values = set(backend._fp[self.target_gids,7].tolist())
        for tau in tau_values:
            for scale in ((1.,.5) if backend.membrane_solver=="exponential_midpoint" else (1.,)):
                age = scale*self.dt_ms/tau
                first = (age*math.exp(-age))*(math.e*weight)
                area = first*self.dt_ms
                if not 0.<area<math.inf:
                    raise ValueError("unrepresentable external alpha response on this grid")

    def _event_clock(self, addresses):
        """Compare actual EX arrivals across different neural grids, including pending ones."""
        dt = Fraction(str(self.dt_ms))
        # Fixed EX port, target GIDs in call order, then exact times and binary64 weights.
        identity = sha256(b"physical-ex-events/1\0"+struct.pack("<iQ",0,len(addresses)//4)+addresses)
        for tick,weight in zip(self.arrival_ticks,self.peaks):
            time = tick*dt
            identity.update(f"{time.numerator}/{time.denominator}\n".encode("ascii"))
            identity.update(struct.pack("<d",weight))
        return dict(schema="physical-ex-events/1", mode="explicit" if self.explicit_event_step else "neural_step",
                    step_ms=float(self.event_stride*dt), neural_steps_per_bin=self.event_stride,
                    physical_event_sha256=identity.hexdigest())

    def receipt(self, backend=None):
        complete = self._verify_history()
        expected = self._cumulative(self.total_ticks)
        if self.on_ticks != expected:
            raise RuntimeError("incomplete exposure schedule")
        total = math.fsum(self.peaks)
        addresses = self.target_gids.tobytes() if self.target_gids is not None else b""
        n_targets = len(addresses) // 4
        if self.verify_native and (backend is None or backend is not self._backend
                or backend._tick != self.total_ticks
                or self.native_calls != n_targets*self.scheduled
                or backend.injection_count != self.native_calls):
            raise RuntimeError("native injection count or final clock conflicts with schedule")
        if self.verify_native:
            if self.scheduled and self.target_gids.tolist() != [
                    c["gid"] for c in backend.cells if c["population"] == self.target]:
                raise RuntimeError("exposure targets changed after injection")
            self._check_alpha_resolution(backend)
        periods, openings, centroid = self._gate_geometry(expected)
        integrated_width = expected-self.pending_width
        integrated_moment = self.weighted_ticks-self.pending_width*self.total_ticks
        # Common EX waveform at each listed address. Route and carrier labels
        # intentionally do not distinguish physically identical model inputs.
        delivery_hash = sha256(struct.pack("<dq", self.dt_ms, n_targets) + addresses + self.hasher.digest()).hexdigest()
        fraction = expected/(self.step*self.total_ticks)
        return dict(timing_schema="gate-and-scheduled-drive/3", route=self.route, target_population=self.target,
                    event_clock=self._event_clock(addresses),
                    complete_block_sequence=complete, completed_blocks=self._next_block,
                    declared_bins_verified=complete, gate_boundary_policy="reject_one_ulp_slivers",
                    consumed_alpha_resolution_checked=self.verify_native and self.scheduled>int(self.pending>0.),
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
