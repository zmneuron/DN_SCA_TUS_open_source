from __future__ import annotations

"""EPSC/IPSC event-table import and conservative replay preparation.

The importer keeps excitatory and inhibitory events as measured labels. It does
not infer whether an EPSC came from mossy fibers or climbing fibers, or whether
an IPSC came from Purkinje cells or a local inhibitory source.
"""

from dataclasses import dataclass, field, replace
import csv
from hashlib import sha256
import io
from pathlib import Path
from typing import Mapping

import numpy as np

from .cohort import Cohort, Registry, SPLITS, EVIDENCE, _key
from .origin import RegisteredSource, bind
from .spec import CONDITIONS, finite


REQUIRED_COLUMNS = (
    "animal_id",
    "cell_id",
    "event_time_ms",
    "peak_pA",
    "rise_ms",
    "decay_ms",
    "receptor",
)
RECEPTORS = {"EPSC", "IPSC"}
DATA_SPLITS = SPLITS
_DEVELOPMENT = {"train": "fit", "calibration": "calibrate"}


def _identifier(value, name):
    if (not isinstance(value, str) or value.strip() != value or not value.isprintable()
            or value.casefold() in {"", "none", "na", "n/a", "null", "nan", "pending", "unknown", "-", "?"}):
        raise ValueError(f"invalid or missing {name}")


def _authorize_replay(animal_splits, animal_id, split, condition, evidence_label):
    """Check access before decoding any time, voltage, amplitude or kinetics."""
    _identifier(animal_id, "animal_id")
    if evidence_label == "animal" and not isinstance(animal_splits,Cohort):
        raise ValueError("animal data require the shared cohort registry")
    if evidence_label not in EVIDENCE or (condition is not None and condition not in CONDITIONS | {"synthetic"}):
        raise ValueError("unknown condition or evidence label")
    if not isinstance(animal_splits, Mapping) or animal_id not in animal_splits:
        raise ValueError("unregistered animal ID")
    if split not in _DEVELOPMENT or animal_splits[animal_id] not in _DEVELOPMENT:
        raise ValueError("replay forbidden outside train and calibration")
    if animal_splits[animal_id] != split:
        raise ValueError("split conflicts with registry")
    if condition == "D_TUS":
        raise ValueError("D_TUS outcomes forbidden during prospective development")
    if isinstance(animal_splits, Cohort):
        if evidence_label != animal_splits.evidence_label:
            raise ValueError("evidence conflicts with registry")
        animal_splits.authorize(_DEVELOPMENT[split], [animal_id])
        return animal_splits.require(animal_id, split=split, condition=condition)
    return animal_id


@dataclass(frozen=True)
class SynapticEvent:
    animal_id: str
    cell_id: str
    event_time_ms: float
    peak_pA: float
    rise_ms: float
    decay_ms: float
    receptor: str
    source_label: str = "measured_unspecified_source"
    evidence_label: str = "pending"
    recording_id: str | None = None
    split: str | None = None
    condition: str | None = None
    record_start_ms: float | None = None
    record_stop_ms: float | None = None
    reported_source: str | None = None

    def validate(self) -> None:
        _identifier(self.animal_id, "animal_id")
        _identifier(self.cell_id, "cell_id")
        if self.recording_id is not None:
            _identifier(self.recording_id, "recording_id")
        if self.split is not None and self.split not in DATA_SPLITS:
            raise ValueError("unknown event split")
        if self.condition is not None and self.condition not in CONDITIONS | {"synthetic"}:
            raise ValueError("unknown event condition")
        if self.evidence_label not in EVIDENCE or not self.source_label:
            raise ValueError("missing or invalid evidence or source label")
        if self.record_start_ms is not None or self.record_stop_ms is not None:
            if (not finite(self.record_start_ms) or not finite(self.record_stop_ms)
                    or not finite(self.event_time_ms) or
                    not self.record_start_ms <= self.event_time_ms < self.record_stop_ms):
                raise ValueError("event outside the declared recording")
        values = (self.event_time_ms, self.peak_pA, self.rise_ms, self.decay_ms)
        if not all(finite(value) for value in values):
            raise ValueError("synaptic event values must be finite")
        if self.event_time_ms < 0 or self.peak_pA <= 0 or self.rise_ms <= 0 or self.decay_ms <= 0:
            raise ValueError("synaptic event times, amplitudes and kinetics are invalid")
        if self.receptor not in RECEPTORS:
            raise ValueError(f"receptor must be EPSC or IPSC, got {self.receptor!r}")


@dataclass(frozen=True)
class SynapticEventTable:
    events: tuple[SynapticEvent, ...]
    source_path: str
    source_kind: str
    evidence_label: str
    source_sha256: str | None = None
    _source: RegisteredSource | None = field(default=None, kw_only=True, repr=False, compare=False)
    _cohort: Cohort | None = field(default=None, kw_only=True, repr=False, compare=False)

    @property
    def _owners(self):
        return self._source.registry.cohort if self._source is not None else self._cohort

    def validate(self) -> None:
        self._validate_rows()
        if self._source is not None:
            origin = self._source
            verified = load_synaptic_events(origin.path, registry=origin.registry, sample_id=origin.sample_id,
                                            source_kind=self.source_kind, evidence_label=self.evidence_label)
            if verified != self:
                raise ValueError("events do not match the registered original")

    def _validate_rows(self) -> None:
        if self.evidence_label != "synthetic" and type(self._source) is not RegisteredSource:
            raise ValueError("event access requires a registered original")
        if self.evidence_label not in EVIDENCE:
            raise ValueError("unrecognized evidence for event table")
        if self.source_kind=="synthetic" and self.evidence_label!="synthetic":
            raise ValueError("cannot relabel synthetic events")
        if not self.events:
            raise ValueError("synaptic event table is empty")
        partitions, windows, last, spellings = {}, {}, {}, {}
        for event in self.events:
            event.validate()
            if self._owners is not None:
                animal=self._owners.resolve(event.animal_id)
                if (animal.animal_id!=event.animal_id or animal.split!=event.split
                        or animal.condition!=event.condition or self._owners.evidence_label!=self.evidence_label):
                    raise ValueError("event conflicts with its cohort")
            stream=(_key(event.animal_id), _key(event.cell_id),
                    _key(event.recording_id) if event.recording_id else None, event.receptor)
            if stream in last and event.event_time_ms<=last[stream]:
                raise ValueError("duplicate or unordered event on one recording")
            # Registered aliases are resolved at ingestion. Without such a mapping, two
            # spellings for one normalized identity must not silently create extra rows.
            for depth,raw in enumerate((event.animal_id,event.cell_id,event.recording_id),1):
                if raw is not None and spellings.setdefault(stream[:depth],raw)!=raw:
                    raise ValueError("multiple spellings of one normalized event identity")
            last[stream]=event.event_time_ms
            window=(event.record_start_ms,event.record_stop_ms)
            if windows.setdefault(stream,window)!=window:
                raise ValueError("conflicting event recording windows")
            pair = (event.split, event.condition)
            if partitions.setdefault(stream[0], pair) != pair:
                raise ValueError("one animal has conflicting splits or conditions")
            if event.evidence_label!=self.evidence_label:
                raise ValueError("event and table evidence conflict")

    @property
    def animals(self) -> tuple[str, ...]:
        return tuple(sorted({event.animal_id for event in self.events}))

    @property
    def receptors(self) -> tuple[str, ...]:
        return tuple(sorted({event.receptor for event in self.events}))


def load_synaptic_events(
    path: str | Path,
    *,
    source_kind: str = "future_experiment",
    evidence_label: str = "pending",
    source_label_column: str | None = None,
    animal_splits: Mapping[str, str] | None = None,
    registry: Registry | None = None,
    sample_id: str | None = None,
) -> SynapticEventTable:
    """Load a CSV event table without assigning pathway identity.

    Required columns are listed in ``REQUIRED_COLUMNS``. Optional columns are
    ``source_label`` and ``evidence_label``. The function intentionally rejects
    missing or malformed metadata instead of silently filling it.
    """

    path = Path(path)
    origin = bind(path, registry, sample_id, animal_splits)
    if origin is not None:
        if source_label_column is not None:
            raise ValueError("registered event files cannot relabel unverified pathway sources")
        path = origin.path
        animal_splits = registry.cohort
        content = origin.read("synaptic_events")
    else:
        content = path.read_bytes()
    reader=csv.reader(io.StringIO(content.decode("utf-8"),newline=""),strict=True)
    fields=tuple(next(reader,()))
    missing=[column for column in REQUIRED_COLUMNS if column not in fields]
    if missing:
        raise ValueError(f"missing synaptic event columns: {missing}")
    optional={"source_label","evidence_label","recording_id","split","condition",
              "record_start_ms","record_stop_ms"}
    if source_label_column:
        optional.add(source_label_column)
    if (len(fields)!=len(set(fields)) or (source_label_column and source_label_column not in fields)
            or set(fields)-set(REQUIRED_COLUMNS)-optional):
        raise ValueError("duplicate, unrecognized or missing requested event header")
    # Complete identity and access checks for the whole file before decoding numeric columns.
    staged=[]
    labels=set()
    for row_number,values in enumerate(reader, start=2):
        if len(values)!=len(fields):
            raise ValueError(f"invalid synaptic event CSV row width at {row_number}")
        row=dict(zip(fields,values))
        owner=row["animal_id"]
        _identifier(owner,"animal_id")
        _identifier(row["cell_id"],"cell_id")
        label=row.get("evidence_label",evidence_label)
        if label not in EVIDENCE or (evidence_label!="pending" and label!=evidence_label):
            raise ValueError("event evidence mismatch")
        labels.add(label)
        split, condition=row.get("split"),row.get("condition")
        if (split is not None and split not in _DEVELOPMENT) or condition=="D_TUS":
            raise ValueError("events forbidden during development")
        if animal_splits is not None or label=="animal":
            if split is None and animal_splits is not None:
                split=animal_splits.get(owner)
            owner=_authorize_replay(animal_splits,owner,split,condition,label)
            if isinstance(animal_splits,Cohort):
                condition=animal_splits.resolve(owner).condition
        if origin is not None:
            sample = origin.sample("synaptic_events")
            row["cell_id"] = origin.check_cell("synaptic_events", owner, row["cell_id"],
                                               row["receptor"], label, sample.preparation)
            if not row.get("recording_id"):
                raise ValueError("a biological event needs a recording identity")
        staged.append((row_number,row,owner,split,condition,label))
    if len(labels)>1 or (source_kind=="synthetic" and labels!={"synthetic"}):
        raise ValueError("mixed or relabelled evidence")
    if labels != {"synthetic"} and origin is None:
        raise ValueError("invalid synaptic event access: a verified registry and sample are required")
    if origin is not None and len({row[1]["recording_id"] for row in staged}) != 1:
        raise ValueError("a registered event file must contain one recording")
    events=[]
    for row_number,row,owner,split,condition,label in staged:
        try:
            event=SynapticEvent(
                animal_id=owner,cell_id=row["cell_id"],recording_id=row.get("recording_id"),
                split=split,condition=condition,event_time_ms=float(row["event_time_ms"]),
                peak_pA=float(row["peak_pA"]),rise_ms=float(row["rise_ms"]),decay_ms=float(row["decay_ms"]),
                receptor=row["receptor"].strip().upper(),evidence_label=label,
                source_label=(row[source_label_column].strip() if source_label_column else
                              "synthetic" if label=="synthetic" else "measured_unspecified_source"),
                reported_source=row.get("source_label"),
                record_start_ms=float(row["record_start_ms"]) if "record_start_ms" in row else None,
                record_stop_ms=float(row["record_stop_ms"]) if "record_stop_ms" in row else None)
            event.validate()
        except (TypeError,ValueError) as exc:
            raise ValueError(f"invalid synaptic event at CSV row {row_number}: {exc}") from exc
        events.append(event)
    table=SynapticEventTable(tuple(events),str(path),source_kind,next(iter(labels),evidence_label),
                             sha256(content).hexdigest(), _source=origin,
                             _cohort=animal_splits if isinstance(animal_splits,Cohort) and origin is None else None)
    table._validate_rows()
    return table


def summarize_synaptic_events(table: SynapticEventTable) -> dict[str, object]:
    """Return event summaries grouped by animal and cell.

    ``charge_proxy_pA_ms`` is an explicitly labelled proxy equal to peak times
    decay. It is not a replacement for integrating the recorded waveform.
    """

    table.validate()
    grouped: dict[tuple[str, str, str, str], list[SynapticEvent]] = {}
    for event in table.events:
        _check_event_access(event)
        key = (event.animal_id, event.cell_id, event.recording_id or "", event.receptor)
        grouped.setdefault(key, []).append(event)
    rows = []
    for (animal_id, cell_id, recording_id, receptor), events in sorted(grouped.items()):
        peaks = np.asarray([event.peak_pA for event in events], dtype=float)
        rises = np.asarray([event.rise_ms for event in events], dtype=float)
        decays = np.asarray([event.decay_ms for event in events], dtype=float)
        first=events[0]
        gaps=np.diff([e.event_time_ms for e in events])
        span=first.record_stop_ms-first.record_start_ms if first.record_start_ms is not None else None
        rows.append(
            {
                "animal_id": animal_id,
                "condition": first.condition,
                "record_duration_ms": span,
                "event_frequency_hz": len(events)*1000./span if span is not None else None,
                "interval_mean_ms": float(np.mean(gaps)) if gaps.size else None,
                "interval_cv": float(np.std(gaps,ddof=1)/np.mean(gaps)) if gaps.size>1 else None,
                "reported_sources_unverified": sorted({e.reported_source for e in events if e.reported_source}),
                "cell_id": cell_id,
                "recording_id": recording_id or None,
                "split": events[0].split,
                "receptor": receptor,
                "event_count": len(events),
                "peak_mean_pA": float(np.mean(peaks)),
                "peak_median_pA": float(np.median(peaks)),
                "rise_mean_ms": float(np.mean(rises)),
                "decay_mean_ms": float(np.mean(decays)),
                "charge_proxy_pA_ms": float(np.sum(peaks * decays)),
                "source_labels": sorted({event.source_label for event in events}),
                "evidence_labels": sorted({event.evidence_label for event in events}),
            }
        )
    return {
        "source_path": table.source_path,
        "source_sha256": table.source_sha256,
        "source_kind": table.source_kind,
        "evidence_label": table.evidence_label,
        "animals": list(table.animals),
        "receptors": list(table.receptors),
        "rows": rows,
        "claim_boundary": "Event labels do not identify anatomical pathway origin. Charge proxy is not waveform integration.",
    }


def _check_event_access(event):
    if (event.split is not None and event.split not in _DEVELOPMENT) or event.condition == "D_TUS":
        raise ValueError("events forbidden during development")


def event_times_for_replay(
    table: SynapticEventTable, *, animal_id: str, cell_id: str, receptor: str,
    recording_id: str | None = None,
) -> np.ndarray:
    """Legacy times only. Never pool separate recordings on the same cell."""
    table.validate()
    if receptor not in RECEPTORS:
        raise ValueError(f"unknown receptor {receptor}")
    if table._owners is not None:
        animal_id=table._owners.resolve(animal_id).animal_id
    animal,cell=_key(animal_id),_key(cell_id)
    recording=None if recording_id is None else _key(recording_id)
    selection = [
        event for event in table.events
        if _key(event.animal_id) == animal and _key(event.cell_id) == cell and event.receptor == receptor
        and (recording is None or (event.recording_id is not None and _key(event.recording_id)==recording))
    ]
    if len({event.recording_id for event in selection}) > 1:
        raise ValueError("select one recording_id; independent clocks cannot be merged")
    for event in selection:
        _check_event_access(event)
    return np.sort(np.asarray([event.event_time_ms for event in selection], dtype=float))


def split_synaptic_events(
    table: SynapticEventTable,
    animal_splits: Mapping[str, str],
) -> dict[str, SynapticEventTable]:
    """Split events by animal and reject animal-level leakage.

    Every event from one animal is assigned to exactly one split. A cell or
    event cannot be used to create a second split for the same animal.
    """

    if table._owners is not None and animal_splits != table._owners:
        raise ValueError("cannot reassign a registered event file")
    if (table._owners is None and isinstance(animal_splits,Cohort)
            and table.evidence_label=="synthetic"):
        # A trusted assignment can disambiguate animal aliases, never cells or clocks.
        # Validate the merged sequence so duplicates and split conflicts remain errors.
        rows=[]
        for e in table.events:
            _identifier(e.animal_id,"animal_id")
            rows.append(replace(e,animal_id=animal_splits.resolve(e.animal_id).animal_id))
        table=replace(table,events=tuple(rows))
    table.validate()
    unknown_splits = set(animal_splits.values()) - DATA_SPLITS
    if unknown_splits:
        raise ValueError(f"unknown data split: {sorted(unknown_splits)}")
    missing = sorted(animal for animal in table.animals if animal not in animal_splits)
    if missing:
        raise ValueError(f"missing animal split assignments: {missing}")
    groups: dict[str, list[SynapticEvent]] = {split: [] for split in DATA_SPLITS}
    for event in table.events:
        split=animal_splits[event.animal_id]
        if event.split is not None and event.split!=split:
            raise ValueError("event split conflicts with registry")
        owner,condition=event.animal_id,event.condition
        if isinstance(animal_splits,Cohort):
            owner=animal_splits.require(owner,split=split,condition=condition)
            condition=animal_splits.resolve(owner).condition
            if event.evidence_label!=animal_splits.evidence_label:
                raise ValueError("event evidence conflicts with registry")
        elif event.evidence_label=="animal":
            raise ValueError("animal events require the shared cohort registry")
        groups[split].append(replace(event,animal_id=owner,split=split,condition=condition))
    cohort=animal_splits if isinstance(animal_splits,Cohort) and table._source is None else None
    out={split:replace(table,events=tuple(events),_cohort=cohort) for split,events in groups.items() if events}
    for part in out.values():
        part.validate()
    return out
