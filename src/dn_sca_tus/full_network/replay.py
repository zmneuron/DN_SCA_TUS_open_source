"""Single-recording voltage-clamp current replay, in signed outward-positive pA.

Each sample is a left-endpoint value held for exactly one sample interval.
A returned bin is available at its *right* edge. It is the integrated current
over that completed step divided by its duration, never a point estimate at
the left edge. No filter, baseline subtraction, sign flip, route assignment,
conductance conversion or alignment of independent clocks is performed here.
"""
from __future__ import annotations

import csv
import io
from dataclasses import asdict, dataclass, field, fields, replace
import hashlib
import json
import math
from numbers import Real
from pathlib import Path
from typing import Mapping

import numpy as np

from .spec import CONDITIONS
from .origin import RegisteredSource, bind
from .cohort import Registry, _key
from .synaptic import RECEPTORS, SynapticEventTable, _DEVELOPMENT, _authorize_replay, _identifier


WAVEFORM_COLUMNS = (
    "animal_id", "cell_id", "recording_id", "receptor", "condition",
    "split", "evidence_label", "preparation", "identity_status",
    "clamp_mode", "holding_mV", "sign_convention",
    "record_start_ms", "record_stop_ms", "sample_interval_ms",
    "time_ms", "current_pA",
)
_PS_PER_MS = 1_000_000_000
_FLOAT = np.dtype("<f8")


def _number(value, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


def _ps(value, name: str) -> int:
    """Resolve declared grid boundaries to integer picoseconds, avoiding tick drift."""
    value = _number(value, name)
    if abs(value) > np.iinfo(np.int64).max / _PS_PER_MS:
        raise ValueError(f"{name} exceeds the clock range")
    ticks = round(value * _PS_PER_MS)
    if abs(ticks) > np.iinfo(np.int64).max or not math.isclose(
        ticks / _PS_PER_MS, value, rel_tol=1e-15, abs_tol=1e-15
    ):
        raise ValueError(f"{name} must be resolvable to a picosecond")
    return ticks


def _steps(duration: int, interval: int) -> int:
    if duration <= 0 or interval <= 0 or duration % interval:
        raise ValueError("positive duration must be an integer multiple of the positive step")
    return duration // interval


def _freeze(values) -> np.ndarray:
    from .backend.neural import _check_observed
    _check_observed(values)
    array = np.asarray(values)
    if (array.ndim != 1 or not array.size or array.dtype.kind not in "iuf"
            or not np.isfinite(array).all()):
        raise ValueError("expected a nonempty finite one-dimensional current in pA")
    # A bytes base prevents undoing read-only protection with setflags(write=True).
    converted = array.astype(_FLOAT, copy=False)
    if not np.isfinite(converted).all():
        raise ValueError("current exceeds float64 range")
    return np.frombuffer(converted.tobytes(), dtype=_FLOAT)


def _sha(array):
    return hashlib.sha256(array).hexdigest()


def _recipe_sha(data):
    return hashlib.sha256(json.dumps(
        data, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()).hexdigest()


@dataclass(frozen=True)
class _Recording:
    animal_id: str
    cell_id: str
    recording_id: str
    receptor: str
    condition: str
    split: str
    evidence_label: str
    preparation: str
    identity_status: str
    clamp_mode: str
    holding_mV: float
    sign_convention: str
    record_start_ms: float
    record_stop_ms: float
    sample_interval_ms: float
    source_kind: str
    source_sha256: str
    waveform_sha256: str
    event_polarity: int | None
    event_count: int | None

    reported_cell_id: str | None = field(default=None, kw_only=True)
    _source: RegisteredSource | None = field(default=None, kw_only=True, repr=False, compare=False)
    _created_sha256: str | None = field(default=None, kw_only=True, repr=False, compare=False)

    def _metadata(self):
        return {f.name: getattr(self, f.name) for f in fields(_Recording) if not f.name.startswith("_")}

    def _creation_digest(self):
        """Detect stale copies, including equal-valued windows. This is not source authentication."""
        registration = None
        if self._source is not None:
            if type(self._source) is not RegisteredSource or type(self._source.registry) is not Registry:
                raise ValueError("invalid recording registration")
            registration = (str(self._source.path), self._source.registry.sha256, self._source.sample_id)
        window = None
        if isinstance(self, CurrentReplay):
            window = (self.start_ms, self.duration_ms, self.dt_ms, self.replay_sha256)
        try:
            return _recipe_sha({"record": self._metadata(), "window": window, "registration": registration})
        except (TypeError, OverflowError) as error:
            raise ValueError("invalid recording metadata") from error

    def _validate_recording(self):
        if self.split not in _DEVELOPMENT or self.condition == "D_TUS":
            raise ValueError("replay forbidden for this split or condition")
        if self.evidence_label not in {"synthetic", "engineering", "public-neighbor", "animal"}:
            raise ValueError("unsupported evidence label for replay")
        if self.source_kind not in {"raw_csv", "synthetic_samples", "synthetic_events"}:
            raise ValueError("unknown current source")
        if self.evidence_label != "synthetic" and type(self._source) is not RegisteredSource:
            raise ValueError("registry and original source are required for non-synthetic replay")
        if self.source_kind == "synthetic_events":
            if (type(self.event_polarity) is not int or self.event_polarity not in (-1, 1)
                    or type(self.event_count) is not int or self.event_count < 1):
                raise ValueError("synthetic event provenance missing")
        elif self.event_polarity is not None or self.event_count is not None:
            raise ValueError("event metadata on a non-event waveform")
        if self.evidence_label == "synthetic":
            if self.preparation != "synthetic" or self.condition not in CONDITIONS | {"synthetic"}:
                raise ValueError("inconsistent synthetic preparation or condition")
        elif (self.source_kind != "raw_csv" or self.preparation not in {"terminal_slice", "in_vivo", "ex_vivo"}
              or self.condition not in CONDITIONS):
            raise ValueError("unsupported preparation, condition or evidence upgrade")
        if self.identity_status != "confirmed":
            raise ValueError("unconfirmed identity cannot enter current replay")
        for name in ("animal_id", "cell_id", "recording_id"):
            _identifier(getattr(self, name), name)
        if self.reported_cell_id is not None:
            _identifier(self.reported_cell_id, "reported_cell_id")
        if self.receptor not in RECEPTORS:
            raise ValueError("expected one EPSC or IPSC recording")
        if self.clamp_mode != "voltage_clamp" or self.sign_convention != "outward_positive":
            raise ValueError("require voltage_clamp and outward_positive signed pA")
        _number(self.holding_mV, "holding_mV")
        for digest in (self.source_sha256, self.waveform_sha256):
            if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
                raise ValueError("invalid SHA-256 digest")
        start = _ps(self.record_start_ms, "record_start_ms")
        stop = _ps(self.record_stop_ms, "record_stop_ms")
        interval = _ps(self.sample_interval_ms, "sample_interval_ms")
        if type(self._created_sha256) is not str or self._created_sha256 != self._creation_digest():
            raise ValueError("recording, window or current identity changed since creation")
        return _steps(stop - start, interval)


def _validate_array(array, size, digest):
    if (type(array) is not np.ndarray or array.shape != (size,) or array.dtype != _FLOAT
            or not array.flags.c_contiguous or array.flags.writeable
            or not np.isfinite(array).all() or _sha(array) != digest):
        raise ValueError("current array or its SHA-256 digest is invalid")


@dataclass(frozen=True)
class CurrentWaveform(_Recording):
    current_pA: np.ndarray

    def validate(self):
        _validate_array(self.current_pA, self._validate_recording(), self.waveform_sha256)

    @property
    def charge_pA_ms(self):
        return math.fsum(self.current_pA) * self.sample_interval_ms


@dataclass(frozen=True)
class CurrentReplay(_Recording):
    start_ms: float
    duration_ms: float
    dt_ms: float
    mean_current_pA: np.ndarray
    replay_sha256: str

    @property
    def charge_pA_ms(self):
        return math.fsum(self.mean_current_pA) * self.dt_ms

    def validate(self):
        self._validate_recording()
        _, _, _, n = _window(self, self.dt_ms, self.duration_ms, self.start_ms)
        _validate_array(self.mean_current_pA, n, self.replay_sha256)
        if not math.isfinite(self.charge_pA_ms):
            raise ValueError("non-finite replay charge")
        if self._source is not None:
            source = self._source
            raw = load_current_waveform(source.path, registry=source.registry, sample_id=source.sample_id)
            if raw._metadata() != self._metadata():
                raise ValueError("replay metadata differs from the registered original")
            expected = _bin_means(raw, self.dt_ms, self.duration_ms, self.start_ms)
            if not np.array_equal(expected, self.mean_current_pA) or _sha(expected) != self.replay_sha256:
                raise ValueError("replay differs from rebinning the registered original")

    def receipt(self) -> dict:
        self.validate()
        return {
            "schema": "single-recording-current-replay/1",
            **self._metadata(),
            "start_ms": self.start_ms, "duration_ms": self.duration_ms,
            "dt_ms": self.dt_ms, "steps": len(self.mean_current_pA),
            "charge_pA_ms": self.charge_pA_ms, "charge_pC": self.charge_pA_ms / 1000,
            "replay_sha256": self.replay_sha256,
            "array_encoding": "little-endian float64 signed pA in time order",
            "sample_rule": "left_hold_one_interval_including_last",
            "bin_rule": "right_edge_available_half_open_interval_mean",
            "original_rebinned": self._source is not None,
            "creation_binding_checked": True,
            "baseline_subtracted": False, "pathway_assignment": None,
            "conductance_conversion": False, "biological_validation": False,
        }


def _waveform(values, metadata):
    current = _freeze(values)
    metadata.setdefault("event_polarity", None)
    metadata.setdefault("event_count", None)
    waveform = CurrentWaveform(**metadata, current_pA=current, waveform_sha256=_sha(current))
    waveform = replace(waveform, _created_sha256=waveform._creation_digest())
    waveform.validate()
    return waveform


def load_current_waveform(path: str | Path, *, animal_splits: Mapping[str, str] | None = None,
                          registry: Registry | None = None, sample_id: str | None = None) -> CurrentWaveform:
    """Load one original. Biological files require a registered, independently hashed cell."""
    source = bind(path, registry, sample_id, animal_splits)
    if source is not None:
        animal_splits = source.registry.cohort
        payload = source.read("synaptic_current")
    else:
        payload = Path(path).read_bytes()
    reader = csv.reader(io.StringIO(payload.decode("utf-8"), newline=""), strict=True)
    try:
        header = next(reader, ())
        if len(header) != len(WAVEFORM_COLUMNS) or set(header) != set(WAVEFORM_COLUMNS):
            raise ValueError("missing, duplicate or unexpected waveform columns")
        tokens = []
        metadata = None
        for i, row in enumerate(reader, 2):
            if len(row) != len(header):
                raise ValueError(f"invalid waveform CSV width at row {i}")
            info = dict(zip(header, row))
            sample = (info.pop("time_ms"), info.pop("current_pA"))
            if metadata is None:
                if info["evidence_label"] != "synthetic" and source is None:
                    raise ValueError("non-synthetic waveforms require a sample and registry")
                owner = _authorize_replay(animal_splits, info["animal_id"], info["split"],
                                           info["condition"], info["evidence_label"])
                cell = info["cell_id"]
                if source is not None:
                    cell = source.check_cell("synaptic_current", owner, cell, info["receptor"],
                                             info["evidence_label"], info["preparation"])
                metadata = info
            elif metadata != info:
                raise ValueError(f"multiple recordings or changing metadata at row {i}")
            tokens.append(sample)
    except csv.Error as exc:
        raise ValueError(f"invalid waveform CSV: {exc}") from exc
    if not tokens:
        raise ValueError("empty waveform")
    metadata["animal_id"] = owner
    metadata["reported_cell_id"] = metadata["cell_id"]
    metadata["cell_id"] = cell
    for key in ("holding_mV", "record_start_ms", "record_stop_ms", "sample_interval_ms"):
        metadata[key] = _number(float(metadata[key]), key)
    start = _ps(metadata["record_start_ms"], "record_start_ms")
    stop = _ps(metadata["record_stop_ms"], "record_stop_ms")
    step = _ps(metadata["sample_interval_ms"], "sample_interval_ms")
    if len(tokens) != _steps(stop - start, step):
        raise ValueError("missing samples or inconsistent record boundaries")
    values = np.empty(len(tokens))
    previous = -math.inf
    for i, (time, value) in enumerate(tokens):
        stamp = _number(float(time), "time_ms")
        expected = (start + i * step) / _PS_PER_MS
        if stamp <= previous or abs(stamp - expected) > 1e-9:
            raise ValueError(f"gap, duplicate or irregular time at row {i + 2}")
        values[i] = _number(float(value), "current_pA")
        previous = stamp
    metadata.update(source_kind="raw_csv", source_sha256=hashlib.sha256(payload).hexdigest(), _source=source)
    return _waveform(values, metadata)


def make_synthetic_waveform(
    current_pA, *, sample_interval_ms, receptor, holding_mV,
    animal_id="synthetic_mouse", cell_id="synthetic_cell",
    recording_id="synthetic_recording", start_ms=0.0,
) -> CurrentWaveform:
    """Create an engineering fixture. Never use this to reclassify raw recordings."""
    values = _freeze(current_pA)
    t0 = _ps(start_ms, "start_ms")
    interval = _ps(sample_interval_ms, "sample_interval_ms")
    metadata = dict(
        animal_id=animal_id, cell_id=cell_id, recording_id=recording_id,
        receptor=receptor, condition="synthetic", split="train", evidence_label="synthetic",
        preparation="synthetic", identity_status="confirmed", clamp_mode="voltage_clamp",
        holding_mV=_number(holding_mV, "holding_mV"), sign_convention="outward_positive",
        record_start_ms=t0 / _PS_PER_MS, record_stop_ms=(t0 + interval * len(values)) / _PS_PER_MS,
        sample_interval_ms=interval / _PS_PER_MS, source_kind="synthetic_samples",
    )
    metadata["source_sha256"] = _recipe_sha(dict(**metadata, waveform_sha256=_sha(values)))
    return _waveform(values, metadata)


def _window(record, dt_ms, duration_ms, start_ms):
    offset = _ps(start_ms, "start_ms") - _ps(record.record_start_ms, "record_start_ms")
    dt = _ps(dt_ms, "dt_ms")
    duration = _ps(duration_ms, "duration_ms")
    count = _steps(duration, dt)
    end = offset + duration
    if offset < 0 or end > _ps(record.record_stop_ms, "record_stop_ms") - _ps(record.record_start_ms, "record_start_ms"):
        raise ValueError("requested replay extends beyond recording")
    return offset, end, dt, count


def _bin_means(waveform, dt_ms, duration_ms, start_ms):
    offset, end, dt, count = _window(waveform, dt_ms, duration_ms, start_ms)
    sample = _ps(waveform.sample_interval_ms, "sample_interval_ms")
    # Relative integer ticks also avoid cancellation when replaying late segments.
    bins = offset + np.arange(count + 1, dtype=np.int64) * dt
    interior = np.arange((offset // sample + 1) * sample, end, sample, dtype=np.int64)
    edges = np.union1d(bins, interior)
    weights = np.diff(edges) / dt
    currents = waveform.current_pA[edges[:-1] // sample]
    means = _freeze(np.add.reduceat(currents * weights, np.searchsorted(edges, bins[:-1])))
    return means


def replay_current(
    waveform: CurrentWaveform, *, dt_ms: float, duration_ms: float, start_ms: float = 0.0,
) -> CurrentReplay:
    """Conserve signed charge by splitting each bin only at measured sample edges."""
    if not isinstance(waveform, CurrentWaveform):
        raise ValueError("exactly one independent recording is required")
    waveform.validate()
    means = _bin_means(waveform, dt_ms, duration_ms, start_ms)
    replay = CurrentReplay(**waveform._metadata(), start_ms=float(start_ms),
                           duration_ms=float(duration_ms), dt_ms=float(dt_ms),
                           mean_current_pA=means, replay_sha256=_sha(means), _source=waveform._source)
    replay = replace(replay, _created_sha256=replay._creation_digest())
    replay.validate()
    return replay


def synthesize_events(
    table: SynapticEventTable, *, animal_splits: Mapping[str, str],
    sample_interval_ms: float, duration_ms: float, holding_mV: float,
    polarity: int, start_ms: float = 0.0,
) -> CurrentWaveform:
    """Sample peak-normalized difference-of-exponentials with explicit polarity.

    Only labelled synthetic events from a single known recording are accepted.
    The two kinetics are exponential time constants, not 10–90% rise times.
    The analytic peak may fall between samples. No prehistory or infinite tail
    is silently added outside the supplied window.
    """
    if table.source_kind != "synthetic" or table.evidence_label != "synthetic" or not table.events:
        raise ValueError("synthetic event table required")
    first = table.events[0]
    identity = (first.animal_id, first.cell_id, first.recording_id, first.receptor)
    if first.recording_id is None or first.condition is None:
        raise ValueError("explicit recording_id and condition required")
    owner = _authorize_replay(animal_splits, first.animal_id, first.split, first.condition,
                              first.evidence_label)
    for event in table.events:
        if (identity != (event.animal_id, event.cell_id, event.recording_id, event.receptor)
                or event.split != first.split or event.condition != first.condition
                or event.evidence_label != "synthetic"):
            raise ValueError("one synthetic recording, receptor and split required")
    table.validate()
    if (isinstance(polarity, bool) or not isinstance(polarity, Real)
            or polarity not in (-1, 1)):
        raise ValueError("explicit polarity must be -1 or +1 in outward-positive convention")
    start = _ps(start_ms, "start_ms")
    step = _ps(sample_interval_ms, "sample_interval_ms")
    duration = _ps(duration_ms, "duration_ms")
    count = _steps(duration, step)
    if first.record_start_ms is not None and (
            start < _ps(first.record_start_ms, "record_start_ms")
            or start + duration > _ps(first.record_stop_ms, "record_stop_ms")):
        raise ValueError("synthetic command extends beyond declared recording")
    grid = np.arange(count, dtype=np.int64) * step
    current = np.zeros(count)
    previous = -1
    for event in table.events:
        onset = _ps(event.event_time_ms, "event_time_ms") - start
        if onset <= previous or not 0 <= onset < duration:
            raise ValueError("event time outside recording, duplicate or unordered")
        previous = onset
        rise, decay = event.rise_ms, event.decay_ms
        if rise >= decay:
            raise ValueError("synthetic kernel requires 0 < rise < decay")
        # Stable near equal time constants. The kernel is zero at onset.
        ratio = (decay - rise) / rise
        rate = ratio / decay
        if not math.isfinite(rate) or not math.isfinite(ratio) or rate <= 0:
            raise ValueError("unresolvable event kinetics")
        peak_time = decay * (math.log1p(ratio) / ratio)
        scale = math.exp(-peak_time / decay) * -math.expm1(-peak_time * rate)
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError("unresolvable kernel peak")
        index = np.searchsorted(grid, onset, side="right")
        lag = (grid[index:] - onset) / _PS_PER_MS
        kernel = np.exp(-lag / decay) * -np.expm1(-lag * rate) / scale
        current[index:] += int(polarity) * event.peak_pA * kernel
    metadata = dict(
        animal_id=owner, cell_id=first.cell_id, recording_id=first.recording_id,
        receptor=first.receptor, split=first.split, condition=first.condition,
        evidence_label="synthetic", preparation="synthetic", identity_status="confirmed",
        clamp_mode="voltage_clamp", holding_mV=_number(holding_mV, "holding_mV"),
        sign_convention="outward_positive", record_start_ms=start / _PS_PER_MS,
        record_stop_ms=(start + duration) / _PS_PER_MS, sample_interval_ms=step / _PS_PER_MS,
        source_kind="synthetic_events", event_polarity=int(polarity), event_count=len(table.events),
    )
    metadata["source_sha256"] = _recipe_sha({
        "kernel": "peak_normalized_biexponential/1", **metadata,
        "events": [asdict(event) for event in table.events],
    })
    return _waveform(current, metadata)


@dataclass(frozen=True)
class CurrentDrive:
    """One explicitly addressed current command and one verified recording clock.

    A measurement must be present in the common sample registry. Each replay
    is a conditional engineering input, never a measured treatment response.
    """
    replay: CurrentReplay
    population: str
    local_id: int
    onset_ms: float = 0.
    registry: object | None = None
    sample_id: str | None = None

    def declaration(self):
        """Identical checks on both exchange arms and the later scheduled command."""
        from .backend.neural import _integer
        if not isinstance(self.replay,CurrentReplay):
            raise ValueError("one current recording required")
        r=self.replay
        record=r.receipt()
        _identifier(self.population,"population")
        if self.population in {"Ia","Skin"}:
            raise ValueError("phase encoders cannot receive current")
        local=_integer(self.local_id,"local_id",0,2**31)
        onset=_ps(self.onset_ms,"onset_ms")
        if onset<0 or onset%_ps(r.dt_ms,"dt_ms"):
            raise ValueError("onset must be a nonnegative neural tick")
        registry_sha=sample_id=None
        if (r._source is not None or r.evidence_label!="synthetic"
                or self.registry is not None or self.sample_id is not None):
            if type(self.registry) is not Registry or not self.sample_id:
                raise ValueError("a registered measurement requires sample and registry")
            sample,=self.registry.authorize(_DEVELOPMENT[r.split],[self.sample_id])
            owner=self.registry.cohort.require(r.animal_id,split=r.split,condition=r.condition)
            if (sample.animal_id!=owner or sample.modality!="synaptic_current"
                    or _key(sample.unit_id)!=_key(r.cell_id) or sample.component!=r.receptor
                    or sample.source_sha256!=r.source_sha256 or sample.preparation!=r.preparation
                    or sample.evidence_label!=r.evidence_label):
                raise ValueError("replay provenance conflicts with registered sample")
            if r._source is not None and (r._source.registry.sha256!=self.registry.sha256
                    or r._source.registry.resolve(r._source.sample_id)!=sample):
                raise ValueError("registered original binding changed")
            registry_sha=self.registry.sha256
            sample_id=sample.sample_id
        return dict(population=self.population,local_id=local,onset_ms=float(self.onset_ms),
                    registry_sha256=registry_sha,sample_id=sample_id,recording=record)

    def plan(self,backend,condition,duration_ms):
        from .backend.neural import _integer
        declaration=self.declaration()
        r=self.replay
        if _ps(r.dt_ms,"dt_ms")!=_ps(backend.dt_ms,"backend.dt_ms"):
            raise ValueError("current and neural step differ")
        if r.condition not in {"synthetic",condition}:
            raise ValueError("current source condition differs from model condition")
        dt=_ps(backend.dt_ms,"dt_ms")
        onset=_ps(self.onset_ms,"onset_ms")
        n=_steps(_ps(duration_ms,"duration_ms"),dt)
        count=len(r.mean_current_pA)
        if onset//dt+count>n:
            raise ValueError("replay window cannot be truncated")
        gids=backend.population_gids(self.population)
        gid=int(gids[_integer(self.local_id,"local_id",0,len(gids))])
        # Bin k is not known until the start of step k+1. Outward positive to inward positive.
        first=onset//dt+1
        stop=min(n,first+count)
        commanded=stop-first
        trace=np.zeros(n,dtype="<f8")
        trace[first:stop]=-r.mean_current_pA[:commanded]
        info=dict(**declaration,gid=gid,
                  delay_ticks=1,sign="inward_pA = -outward_pA",source_ticks=count,
                  scheduled_ticks=commanded,pending_ticks=count-commanded,
                  pending_outward_pA_ms=math.fsum(r.mean_current_pA[commanded:])*r.dt_ms,
                  scheduled_inward_pA_ms=math.fsum(trace)*r.dt_ms,
                  command_sha256=_sha(trace),biological_validation=False)
        return gid,trace,info


def verify_delivery(drive: CurrentDrive, backend, events, trace, info):
    """Rebuild the scheduled command from bins, then split by the exported spike raster.

    A spike dated t at the right edge leaves step t-1 applied. The following
    refractory steps start at t. Samples outside the command must still arrive
    as padding, but those steps are not part of either reported denominator.
    """
    r = drive.replay
    declaration = drive.declaration()
    dt = backend.dt_ms
    n = backend._tick
    gid = int(backend.population_gids(drive.population)[drive.local_id])
    first = _ps(drive.onset_ms, "onset_ms") // _ps(dt, "dt_ms") + 1
    count = len(r.mean_current_pA)
    stop = min(n, first + count)
    scheduled = stop - first
    pending = count - scheduled
    if (any(info.get(k) != v or k not in info for k,v in declaration.items())
            or info["gid"] != gid or _ps(dt,"dt_ms") != _ps(r.dt_ms,"replay.dt_ms")
            or info["delay_ticks"] != 1 or info["source_ticks"] != count
            or info["scheduled_ticks"] != scheduled or info["pending_ticks"] != pending
            or pending not in (0, 1) or info.get("sign") != "inward_pA = -outward_pA"
            or info.get("biological_validation") is not False):
        raise RuntimeError("current command identity or recording clock changed")
    expected = np.zeros(n, dtype=_FLOAT)
    expected[first:stop] = -r.mean_current_pA[:scheduled]
    received, removed = backend.waveform_samples()
    digest = _sha(expected)
    if (info["command_sha256"] != digest or _sha(trace) != digest or _sha(received) != digest
            or not np.array_equal(received, expected) or not np.array_equal(trace, expected)):
        raise RuntimeError("native command differs from delayed, signed recording")
    refractory = np.zeros(n, dtype=np.uint8)
    ref_ticks = math.floor(backend._fp[gid, 5] / dt + .5)
    for tick in events[events[:, 1] == gid, 0]:
        tick = int(tick)
        if refractory[tick - 1]:
            raise RuntimeError("target fired during a refractory step")
        refractory[tick:tick + ref_ticks] = 1
    if removed.dtype != np.uint8 or not np.array_equal(removed, refractory):
        raise RuntimeError("waveform refractory split disagrees with target events")
    excluded = int(refractory[first:stop].sum())
    charges = backend.waveform_charge()

    def checked(observed, reference):
        if (not math.isfinite(observed) or not math.isfinite(reference)
                or abs(observed - reference) > 1e-9):
            raise ArithmeticError("waveform charge accounting failed")
        return float(observed - reference)

    checked(info["pending_outward_pA_ms"], math.fsum(r.mean_current_pA[scheduled:]) * dt)
    signed = math.fsum(expected) * dt
    absolute = math.fsum(abs(expected)) * dt
    checked(info["scheduled_inward_pA_ms"], signed)
    for mask, name in enumerate(("applied", "refractory_excluded")):
        samples = expected[refractory == mask]
        checked(charges[name + "_inward_pA_ms"], math.fsum(samples) * dt)
        if charges[name + "_absolute_pA_ms"] < 0:
            raise ArithmeticError("negative absolute waveform charge")
        checked(charges[name + "_absolute_pA_ms"], math.fsum(abs(samples)) * dt)
    balance = checked(signed, math.fsum((charges["applied_inward_pA_ms"],
                                        charges["refractory_excluded_inward_pA_ms"])))
    abs_balance = checked(absolute, math.fsum((charges["applied_absolute_pA_ms"],
                                              charges["refractory_excluded_absolute_pA_ms"])))
    info.update(charges, scheduled_absolute_pA_ms=absolute, charge_balance_residual_pA_ms=balance,
                absolute_charge_residual_pA_ms=abs_balance, native_waveform_sha256=digest,
                native_drive_verified=True, refractory_raster_verified=True,
                refractory_mask_sha256=_sha(removed), refractory_duration_ticks=ref_ticks,
                refractory_excluded_ticks=excluded, applied_ticks=scheduled - excluded,
                command_step_range_half_open=[first, stop], native_steps_including_padding=n)
    return received, removed
