"""Strict roster import and cell-first scoring of already detected spontaneous spike trains.

The prediction program must never receive the outcome files. A custodian
materializes them only after reservation of the single allowed disclosure.
Spikes are not detected here. Freeze the acquisition and detector separately.
"""
from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import io
import json
import math
from pathlib import Path
import re
from types import MappingProxyType
from typing import Mapping

from .cohort import (Animal, Cohort, Endpoint, HOLDOUTS, Outcome, Registry, Sample, _digest,
                     _key)
from .spec import finite
from .file_access import ensure_paths, read_pinned

@dataclass(frozen=True)
class MeasurementSpec:
    """One candidate measurement for source review, never a model assignment."""
    modality: str
    unit: str
    constraint: str
    component: str | None = None
    passive_feature: str | None = None


PASSIVE_MODALITY = "passive_intrinsic"
MEASUREMENTS = MappingProxyType({
    "input_resistance": MeasurementSpec(PASSIVE_MODALITY, "MOhm", "effective_resistance",
                                        passive_feature="input_resistance"),
    "capacitance": MeasurementSpec(PASSIVE_MODALITY, "pF", "C_pF", passive_feature="capacitance"),
    "time_constant": MeasurementSpec(PASSIVE_MODALITY, "ms", "effective_tau", passive_feature="tau"),
    "threshold": MeasurementSpec("spike_threshold", "mV", "Vth_mV"),
    "fi_curve": MeasurementSpec("fi_response", "pA_Hz", "intrinsic_response"),
    "epsc": MeasurementSpec("synaptic_current", "pA", "excitatory_waveform", component="EPSC"),
    "ipsc": MeasurementSpec("synaptic_current", "pA", "inhibitory_waveform", component="IPSC"),
})
PASSIVE_UNITS = MappingProxyType({m.passive_feature: m.unit for m in MEASUREMENTS.values()
                                  if m.passive_feature is not None})
EPHYS_MODALITIES = frozenset({
    "spontaneous", "synaptic_events", "synaptic_summary",
    *(m.modality for m in MEASUREMENTS.values()),
})
FILE_MODALITIES = EPHYS_MODALITIES | {"beam_trial", "body_trace"}
ANIMAL_HEADER = ("animal_id","litter_id","split","condition","batch_id","aliases_json","evidence_label")
SAMPLE_HEADER = ("sample_id","animal_id","modality","preparation","source_sha256","identity_status",
                 "evidence_label","unit_id","component","original_sha256")
SPIKE_HEADER = ("sample_id","animal_id","unit_id","split","condition","evidence_label","preparation",
                "identity_status","nucleus","laterality","cell_class","recording_mode","temperature_C",
                "start_ms","stop_ms","time_unit","sampling_rate_hz","valid_duration_ms",
                "detector_sha256","original_sha256","qc_status","spike_count","spike_times_ms_json")
SPIKE_UNITS = MappingProxyType({"firing_rate_hz":"Hz","isi_cv":"1","cv2":"1",
                                "long_pause_fraction":"fraction","long_pause_time_fraction":"fraction"})
# The final column is one flat array of JSON numbers, with no inner quote.
# Strip only this complete terminal field for CSV parsing. JSON validation
# still consumes the exact original text, including whitespace and decimals.
_SPIKE_ARRAY = re.compile(rb',("?)(\[[0-9eE+.,\-\t\r\n ]*\])\1(?:\r\n|\n|\r)?\Z')


def exact_rows(data: bytes, header):
    """Reject unreviewed columns, ragged rows and duplicated headers."""
    # csv.field_size_limit is process-global. Do not change it around a reader.
    if header == SPIKE_HEADER and len(data) > csv.field_size_limit():
        match = _SPIKE_ARRAY.search(data)
        if match is not None:
            field = match[2]
            if not match[1] and (b"," in field or b"\n" in field or b"\r" in field):
                raise ValueError("spike arrays with commas or line breaks require CSV quotes")
            # Require exactly one logical observation, even for multiline arrays.
            row, = _csv_rows(data[:match.start()+1]+b"[]", header)
            if row["spike_times_ms_json"] != "[]":
                raise ValueError("invalid final spike column")
            row["spike_times_ms_json"] = field.decode("ascii")
            yield row
            return
    yield from _csv_rows(data, header)


def _csv_rows(data, header):
    reader = csv.reader(io.StringIO(data.decode("utf-8-sig"),newline=""),strict=True)
    try:
        if tuple(next(reader,())) != header:
            raise ValueError("unrecognized CSV columns or column order")
        for i, row in enumerate(reader,2):
            if len(row)!=len(header) or any(value.strip()!=value for value in row):
                raise ValueError(f"invalid CSV row {i}")
            yield dict(zip(header,row))
    except csv.Error as exc:
        if "field larger than field limit" in str(exc):
            raise ValueError("oversized CSV field outside the supported spike array") from exc
        raise ValueError("invalid CSV quoting") from exc


def load_registry(animals: str|Path, samples: str|Path, *, evidence_label: str) -> Registry:
    """Read the custodian's metadata crosswalk only. Never infer or randomize a split."""
    if evidence_label not in {"synthetic","public-neighbor","animal","pending"}:
        raise ValueError("a single declared dataset origin is required")
    people=[]
    for row in exact_rows(Path(animals).read_bytes(),ANIMAL_HEADER):
        if row.pop("evidence_label")!=evidence_label or evidence_label=="pending":
            raise ValueError("ambiguous or mixed animal origin")
        aliases=json.loads(row.pop("aliases_json"))
        if not isinstance(aliases,list):
            raise ValueError("aliases must be a JSON array")
        people.append(Animal(**row,aliases=tuple(aliases)))
    cohort=Cohort(tuple(people),evidence_label)
    units=[]
    for row in exact_rows(Path(samples).read_bytes(),SAMPLE_HEADER):
        if row["modality"] not in FILE_MODALITIES:
            raise ValueError("undeclared sample modality")
        _key(row["unit_id"])
        _digest(row["original_sha256"])
        row["component"]=row["component"] or None
        units.append(Sample(**row))
    if not people and evidence_label!="pending":
        raise ValueError("no registered animals")
    return cohort.register(units)


CLOCK_RULE = "positive_integer_samples_exact_decimal"
_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _declared(value):
    """Preserve the written decimal for comparisons, including interpolated times.

    The float conversion checks only the finite and nonzero acquisition range.
    It must never select a sample slot, duration or side of a threshold.
    """
    if isinstance(value, str) and not _DECIMAL.fullmatch(value):
        raise ValueError("decimal acquisition field required")
    try:
        d = value if isinstance(value, Decimal) else Decimal(str(value))
        if not d.is_finite() or not math.isfinite(float(d)) or (d and not float(d)):
            raise ValueError("acquisition value outside supported numeric range")
    except (InvalidOperation, OverflowError) as exc:
        raise ValueError("invalid decimal acquisition value") from exc
    return Fraction(d)


def _samples(elapsed: Fraction, sampling_rate_hz):
    if not finite(sampling_rate_hz) or sampling_rate_hz <= 0 or elapsed <= 0:
        raise ValueError("invalid sampling clock")
    rate = _declared(sampling_rate_hz)
    count, remainder = divmod(elapsed.numerator * rate.numerator,
                              1000 * elapsed.denominator * rate.denominator)
    if remainder or count < 1:
        raise ValueError("full measurement window must span a positive integer number of samples")
    return count


def acquisition_samples(duration_ms, sampling_rate_hz):
    if not finite(duration_ms):
        raise ValueError("invalid sampling clock")
    return _samples(_declared(duration_ms), sampling_rate_hz)


@dataclass(frozen=True)
class SpikePolicy:
    preparation: str
    nucleus: str
    laterality: str
    cell_class: str
    recording_mode: str
    min_temperature_C: float
    max_temperature_C: float
    start_ms: float
    stop_ms: float
    detector_sha256: str
    sampling_rate_hz: float
    pause_threshold_ms: float = 100.

    def validate(self):
        if (self.preparation not in {"terminal_slice","in_vivo","ex_vivo","synthetic"}
                or self.nucleus!="Lat" or self.laterality not in {"left","right"}
                or self.cell_class not in {"glutamatergic","gabaergic","glycinergic","mixed_inhibitory"}
                or self.recording_mode not in {"cell_attached","extracellular","current_clamp","loose_patch"}):
            raise ValueError("invalid spontaneous spike preparation or identity contract")
        _digest(self.detector_sha256)
        if (not all(finite(x) for x in (self.start_ms,self.stop_ms,self.min_temperature_C,
                                        self.max_temperature_C,self.pause_threshold_ms))
                or not 0<=self.start_ms<self.stop_ms or self.min_temperature_C>self.max_temperature_C
                or self.pause_threshold_ms!=100.):
            raise ValueError("invalid recording window, temperature or pause rule")
        _samples(_declared(self.stop_ms) - _declared(self.start_ms), self.sampling_rate_hz)

    def endpoints(self, names=None):
        self.validate()
        chosen=tuple(SPIKE_UNITS if names is None else names)
        if not chosen or not set(chosen)<=set(SPIKE_UNITS) or len(set(chosen))!=len(chosen):
            raise ValueError("invalid spontaneous endpoint roster")
        return tuple(Endpoint(k,"spontaneous",self.preparation,SPIKE_UNITS[k]) for k in chosen)

    def validate_roster(self, registry):
        self.validate()
        registry.check_development_sources(self.detector_sha256)
        if self.preparation == "synthetic" and registry.cohort.evidence_label != "synthetic":
            raise ValueError("synthetic observations cannot be relabelled")
        if any(s.modality not in FILE_MODALITIES for s in registry.samples):
            raise ValueError("undeclared sample modality")
        required = {a.animal_id for a in registry.cohort.animals if a.split in HOLDOUTS}
        observed = {s.animal_id for s in registry.samples if s.modality == "spontaneous"}
        if required - observed:
            raise ValueError("a registered recording or an explicit missing record is required for each holdout")
        for sample in registry.samples:
            if (registry.cohort.split_for(sample.animal_id) in HOLDOUTS
                    and _key(sample.modality) == "spontaneous"
                    and (sample.modality != "spontaneous" or sample.preparation != self.preparation)):
                raise ValueError("separate holdout preparations before freezing spontaneous data")

    def validate_development(self, registry, uses):
        """Count declared ephys samples once across actions for this same-preparation design."""
        seen = set()
        for use in uses:
            for sample in registry.authorize(use["action"], use["sample_ids"]):
                if sample.modality in EPHYS_MODALITIES:
                    if sample.preparation != self.preparation:
                        raise ValueError("development and holdout ephys differ in preparation")
                    seen.add(sample.sample_id)
        return len(seen)

    def development_algorithm_matches(self, registry, uses, *digests):
        """Audit the development side of the registry after the holdout and D_TUS exclusions."""
        algorithms = {_digest(d) for d in (*digests, self.detector_sha256)}
        declared = {sid for use in uses for sid in use["sample_ids"]}
        total = 0
        for sample in registry.samples:
            if not algorithms.intersection((sample.source_sha256, sample.original_sha256)):
                continue
            owner = registry.cohort.resolve(sample.animal_id)
            # These roles are already categorically forbidden by check_development_sources.
            if owner.split in HOLDOUTS or owner.condition == "D_TUS":
                continue
            if sample.modality in EPHYS_MODALITIES and sample.preparation != self.preparation:
                raise ValueError("algorithm payload and holdout differ in ephys preparation")
            if sample.sample_id not in declared:
                raise ValueError("algorithm payload matches an undeclared development sample")
            total += 1
        return total

    def payload(self,endpoints):
        by_name={e.name:asdict(e) for e in self.endpoints(endpoints)}
        if by_name!=endpoints:
            raise ValueError("spontaneous endpoint units or preparation differ from frozen policy")
        return {"schema":"detected-spike-measurement/4","settings":asdict(self),
                "clock":CLOCK_RULE, "metadata":"exact_decimal_full_window",
                "csv_schema":"spike-train-csv/2",
                "interval":"(start,stop]","sd":"sample","minimum_complete_intervals_cv":2,
                "time_unit":"ms","full_observation_required":True,
                "timestamp_rule":"interpolated times, at most one event per (k-1,k] acquisition slot",
                "original_verified_by_program":False, "detector_quality_verified":False}


@dataclass(frozen=True)
class SealedSpikeFiles:
    """Custodian-side references, deliberately not iterable and never opened at construction."""
    files: Mapping[str,Path]

    def __post_init__(self):
        if not isinstance(self.files, Mapping):
            raise ValueError("one path per registered observation is required")
        object.__setattr__(self,"files",MappingProxyType({k:Path(p) for k,p in self.files.items()}))


def _spike_metrics(times, policy):
    """Use exact declared times until continuous endpoint conversion."""
    origin, stop = _declared(policy.start_ms), _declared(policy.stop_ms)
    elapsed = stop - origin
    samples = _samples(elapsed, policy.sampling_rate_hz)
    if not isinstance(times,list) or not all(
            t.is_finite() if isinstance(t,Decimal) else finite(t) for t in times):
        raise ValueError("finite spike times required")
    values=[_declared(t) for t in times]
    if (any(t<=origin or t>stop for t in values)
            or any(b<=a for a,b in zip(values,values[1:]))):
        raise ValueError("duplicate, unordered or out-of-window spike")
    slots = [math.ceil((t-origin)*samples/elapsed) for t in values]
    if len(set(slots)) != len(slots):
        raise ValueError("multiple events within the same sampled interval")
    gaps=[b-a for a,b in zip(values,values[1:])]
    result={k:None for k in SPIKE_UNITS}
    result["firing_rate_hz"]=float(len(times)*1000/elapsed)
    if len(gaps)>=2:
        # Normalize before converting to float to avoid squaring extreme times.
        mean = sum(gaps)/len(gaps)
        residuals = (float((g-mean)/mean) for g in gaps)
        result["isi_cv"] = math.hypot(*residuals)/math.sqrt(len(gaps)-1)
        pairs = (float(2*abs(b-a)/(a+b)) for a,b in zip(gaps,gaps[1:]))
        result["cv2"] = math.fsum(pairs)/(len(gaps)-1)
        if (not result["isi_cv"] or not result["cv2"]) and any(g != mean for g in gaps):
            raise ValueError("interval variability below supported numeric range")
    threshold=_declared(policy.pause_threshold_ms)
    if elapsed>threshold and gaps:
        long=[g for g in gaps if g>threshold]
        result["long_pause_fraction"]=len(long)/len(gaps)
        result["long_pause_time_fraction"]=float(sum(long)/sum(gaps))
    return result


def _check_row(registry, sample, row):
    owner=registry.cohort.require(row["animal_id"], split=row["split"],condition=row["condition"])
    if (owner!=sample.animal_id or registry.resolve(row["sample_id"])!=sample
            or _key(row["unit_id"])!=_key(sample.unit_id)
            or row["evidence_label"]!=sample.evidence_label or row["preparation"]!=sample.preparation
            or row["identity_status"]!=sample.identity_status):
        raise ValueError("source metadata conflicts with registered roster")


def _observe_cell(registry, sample, path, policy, pin):
    payload=read_pinned(path, pin, sample.source_sha256)
    row, = exact_rows(payload,SPIKE_HEADER)
    _check_row(registry,sample,row)
    if _digest(row["original_sha256"]) != sample.original_sha256:
        raise ValueError("spike provenance differs from the registered original")
    status=row["qc_status"]
    if status!="valid":
        if (status not in {"failed", "qc_failed", "missing", "incomplete", "not_collected"}
                or row["spike_count"] or row["spike_times_ms_json"]):
            raise ValueError("technical failure must have a reason and no spike values")
        return status, {}
    if sample.identity_status!="confirmed":
        raise ValueError("unconfirmed cells need an explicit QC exclusion")
    start, stop = _declared(policy.start_ms), _declared(policy.stop_ms)
    if (row["time_unit"] != "ms" or _declared(row["sampling_rate_hz"]) != _declared(policy.sampling_rate_hz)
            or _digest(row["detector_sha256"]) != _digest(policy.detector_sha256)
            or _declared(row["valid_duration_ms"]) != stop-start
            or any(row[k]!=getattr(policy,k) for k in ("nucleus","laterality","cell_class","recording_mode","preparation"))
            or not _declared(policy.min_temperature_C) <= _declared(row["temperature_C"]) <= _declared(policy.max_temperature_C)
            or _declared(row["start_ms"])!=start or _declared(row["stop_ms"])!=stop):
        raise ValueError("recording conditions differ from frozen measurement policy")
    # Preserve the supplied decimal strings at the strict pause boundary.
    try:
        times = json.loads(row["spike_times_ms_json"], parse_float=Decimal, parse_int=Decimal)
    except InvalidOperation as exc:
        raise ValueError("invalid decimal timestamp") from exc
    values = _spike_metrics(times,policy)
    if str(len(times))!=row["spike_count"]:
        raise ValueError("spike count conflicts with detected times")
    return "silent" if not times else "not_estimable", values


def observation_ids(registry, policy):
    return {s.sample_id for s in registry.samples if s.modality == "spontaneous"
            and s.preparation == policy.preparation and registry.cohort.split_for(s.animal_id) in HOLDOUTS}


def _read_reserved_spikes(registry, split, files, policy, endpoints, pins):
    """Called by the disclosure gate only after the split is reserved."""
    expected={s.sample_id:s for s in registry.samples if s.modality=="spontaneous"
              and s.preparation==policy.preparation and registry.cohort.split_for(s.animal_id)==split}
    if set(files.files)!=set(expected):
        raise ValueError("outcome file roster not identical to the registered sample list")
    ensure_paths(files.files, {name:pins[name] for name in expected})
    for name,sample in expected.items():
        status,values=_observe_cell(registry,sample,files.files[name],policy,pins[name])
        for endpoint in endpoints:
            value=values.get(endpoint)
            yield Outcome(name,endpoint,value,"measured" if value is not None else status)
