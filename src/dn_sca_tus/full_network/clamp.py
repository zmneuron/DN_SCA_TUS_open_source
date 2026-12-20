"""Custodian-side verification of sampled voltage-clamp exports.

A visible event is a run of consecutive suprathreshold samples. The signed
area is limited to that run. It does not estimate hidden tails, recover fused
events or imply an anatomical projection. No outcome samples are used here.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median, stdev

from .cohort import _digest, _encode, _number, _sha
from .file_access import read_pinned
from .measurements import _check_row, acquisition_samples

AUDIT = "inputs.clamp.json"
VISIBLE = frozenset({"event_rate", "mean_abs_peak", "mean_abs_charge", "iei_cv"})
RAW_KEYS = frozenset((
    "schema", "sample_id", "animal_id", "unit_id", "split", "condition", "evidence_label",
    "preparation", "identity_status", "nucleus", "laterality", "cell_class", "temperature_C",
    "recording_mode", "component", "duration_ms", "sampling_rate_hz", "sample_index", "current_pA",
    "current_unit", "time_unit", "sign_convention", "command_mV", "junction_mV", "reversal_mV",
    "series_before_MOhm", "series_after_MOhm", "compensated", "space_clamp_review",
    "acquisition_filter_sha256", "offline_filter",
))


@dataclass(frozen=True)
class ClampRule:
    component: str
    polarity: int
    reversal_mV: float
    threshold_pA: float
    baseline_samples: int
    min_width_samples: int
    min_gap_samples: int
    max_series_MOhm: float
    max_series_change_fraction: float
    max_uncompensated_error_mV: float
    acquisition_filter_sha256: str

    def __post_init__(self):
        _digest(self.acquisition_filter_sha256)
        _number(self.reversal_mV)
        if (self.component not in {"EPSC", "IPSC"} or type(self.polarity) is not int
                or self.polarity not in (-1,1)
                or any(type(x) is not int or x < 1 for x in (
                    self.min_width_samples, self.min_gap_samples, self.baseline_samples))
                or any(_number(x) <= 0 for x in (self.threshold_pA, self.max_series_MOhm,
                                                   self.max_uncompensated_error_mV))
                or _number(self.max_series_change_fraction) < 0):
            raise ValueError("invalid voltage-clamp detection rule")


def preprocessing_bytes(channels, rules):
    """Canonical preprocessing artifact to freeze alongside the predictor's other files."""
    channels, rules = tuple(channels), tuple(rules)
    if not rules or any(type(r) is not ClampRule for r in rules):
        raise ValueError("a full per-channel clamp policy is required")
    by_name = {r.component:r for r in rules}
    expected = [c.name for c in channels if c.name != "passive"]
    if len(rules) != len(by_name) or sorted(expected) != sorted(by_name):
        raise ValueError("every synaptic channel must use one frozen rule")
    for ch in channels:
        if ch.name == "passive":
            continue
        rule = by_name[ch.name]
        force = _number(ch.holding_mV - rule.reversal_mV)
        if force * rule.polarity <= 0 or set(ch.features) - VISIBLE:
            raise ValueError("invalid driving force, polarity or unsupported waveform feature")
    files = ("clamp.py", "conditional.py", "file_access.py", "measurements.py")
    return _encode(dict(schema="threshold-run-clamp/1", rules=[asdict(r) for r in rules],
        channels=[asdict(ch) for ch in channels], baseline="preceding_median",
        segment="contiguous_at_or_above_threshold", charge="suprathreshold_left_hold_pA_ms_div_1000",
        incomplete_event="reject", overlap="no_splitting", interval_sd="sample",
        passive="summary_only_unverified", source_files={
            f:sha256(Path(__file__).with_name(f).read_bytes()).hexdigest() for f in files}))


def detect(samples, rule: ClampRule, sampling_rate_hz):
    """Analyze one dense trace with prepended baseline. Last event must have ended."""
    if (type(rule) is not ClampRule or type(samples) not in (list, tuple)
            or len(samples) <= rule.baseline_samples or _number(sampling_rate_hz) <= 0):
        raise ValueError("missing baseline, measurement samples, or rule")
    values = [_number(x) for x in samples]
    baseline = values[:rule.baseline_samples]
    center = _number(median(baseline))
    if max(abs(x-center) for x in baseline) >= rule.threshold_pA:
        raise ValueError("unstable or contaminated pre-window baseline")
    data = [_number(x-center) for x in values[rule.baseline_samples:]]
    step = _number(1000./sampling_rate_hz)
    n = len(data)
    events, short = [], []
    start = None
    for k, value in enumerate(data):
        if rule.polarity * value >= rule.threshold_pA:
            if start is None:
                start = k
            continue
        if start is None:
            continue
        run = data[start:k]
        if len(run) < rule.min_width_samples:
            short.append(dict(start_index=start,stop_index=k))
        else:
            if events and start - events[-1]["stop_index"] < rule.min_gap_samples:
                raise ValueError("unresolved adjacent threshold runs")
            pos = max(range(len(run)),key=lambda i:abs(run[i]))
            total = _number(math.fsum(run))
            charge = _number(total * step)
            events.append(dict(start_index=start,stop_index=k,first_peak_index=start+pos,
                start_ms=_number(start*step),stop_ms=_number(k*step),peak_pA=run[pos],
                sample_sum_pA=total,signed_pA_ms=charge,absolute_pC=abs(charge)/1000.))
        start = None
    if start is not None:
        raise ValueError("right-censored event at measurement boundary")
    count = len(events)
    gaps = [b["start_index"] - a["start_index"] for a,b in zip(events,events[1:])]
    features = dict(event_rate=_number(count * sampling_rate_hz / n),
        mean_abs_peak=_number(math.fsum(abs(e["peak_pA"]) for e in events)/count) if count else None,
        mean_abs_charge=_number(math.fsum(e["absolute_pC"] for e in events)/count) if count else None,
        iei_cv=_number(stdev(gaps) * len(gaps)/sum(gaps)) if count >= 3 else None)
    return dict(baseline_pA=center,baseline_samples=len(baseline),analysis_samples=n,
                duration_ms=_number(n*step),event_count=count,events=events,events_sha256=_sha(events),
                discarded_short=short,features=features,rule_sha256=_sha(asdict(rule)),
                signed_total_raw_pA_ms=_number(math.fsum(values[rule.baseline_samples:])*step),
                signed_total_centered_pA_ms=_number(math.fsum(data)*step),
                full_event_area_verified=False, anatomical_origin=None)


def _object(pairs):
    unique = dict(pairs)
    if len(unique) != len(pairs):
        raise ValueError("duplicate raw export fields")
    return unique


def recompute(path, pin, registry, sample, channel, rule, summary_row, summary):
    """Recompute and bind a single complete export, requiring agreement before release."""
    payload = read_pinned(path, pin, sample.original_sha256)
    raw = json.loads(payload, object_pairs_hook=_object)
    if (type(raw) is not dict or raw.keys() != RAW_KEYS or raw["schema"] != "clamp-sample-export/1"
            or any(raw[k] != summary_row[k] for k in (
                "sample_id","animal_id","unit_id","split","condition","evidence_label","preparation",
                "identity_status","nucleus","laterality","cell_class","component","recording_mode"))
            or raw["component"] != rule.component or raw["recording_mode"] != "voltage_clamp"
            or raw["sign_convention"] != "outward_positive" or raw["current_unit"] != "pA"
            or raw["time_unit"] != "ms" or raw["offline_filter"] != "none"
            or raw["acquisition_filter_sha256"] != rule.acquisition_filter_sha256
            or _number(raw["temperature_C"]) != float(summary_row["temperature_C"])
            or _number(raw["sampling_rate_hz"]) != channel.sampling_rate_hz
            or _number(raw["duration_ms"]) != channel.duration_ms):
        raise ValueError("voltage-clamp export conflicts with summary or policy")
    _check_row(registry,sample,raw)
    n = acquisition_samples(channel.duration_ms, channel.sampling_rate_hz)
    idx = raw["sample_index"]
    values = raw["current_pA"]
    if (type(idx) is not list or type(values) is not list or len(idx) != n+rule.baseline_samples
            or len(values) != len(idx) or any(type(x) is not int or x != k-rule.baseline_samples
                                               for k,x in enumerate(idx))):
        raise ValueError("indices must cover both baseline and analysis interval exactly")
    hold = _number(_number(raw["command_mV"]) - _number(raw["junction_mV"]))
    before, after = (_number(raw[k]) for k in ("series_before_MOhm", "series_after_MOhm"))
    series = max(before, after)
    error = _number(series * max(abs(_number(v)) for v in values)/1000.)
    if (hold != channel.holding_mV or _number(raw["reversal_mV"]) != rule.reversal_mV
            or (hold-rule.reversal_mV) * rule.polarity <= 0 or min(before,after) <= 0
            or series > rule.max_series_MOhm or abs(after-before)/before > rule.max_series_change_fraction
            or error > rule.max_uncompensated_error_mV or raw["compensated"] is not False
            or raw["space_clamp_review"] != "qualified"):
        raise ValueError("clamp quality, corrected holding potential or polarity inconsistent")
    audit = detect(values, rule, channel.sampling_rate_hz)
    if int(summary_row["event_count"]) != audit["event_count"]:
        raise ValueError("summary count differs from recomputed threshold runs")
    verified = {}
    for key, stated in summary.items():
        value = audit["features"][key]
        if key == "event_rate":
            # One unique representation regardless of the input's text rounding.
            value = audit["event_count"] * 1000. / channel.duration_ms
        if value is None or abs(stated - value) > 1e-10:
            raise ValueError("unavailable or inconsistent recomputed feature")
        verified[key] = value if value else 0.
    audit.update(original_sha256=sha256(payload).hexdigest(),source_sha256=sample.source_sha256,
                 corrected_holding_mV=hold,driving_force_mV=hold-rule.reversal_mV,
                 series_before_MOhm=before,series_after_MOhm=after,max_uncompensated_error_mV=error,
                 reviewed_space_clamp_declared=True,space_clamp_verified=False,
                 issued_features=verified,issued_features_sha256=_sha(verified))
    return verified, audit
