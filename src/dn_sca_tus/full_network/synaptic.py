from __future__ import annotations

"""EPSC/IPSC event-table import and conservative replay preparation.

The importer keeps excitatory and inhibitory events as measured labels. It does
not infer whether an EPSC came from mossy fibers or climbing fibers, or whether
an IPSC came from Purkinje cells or a local inhibitory source.
"""

from dataclasses import dataclass
import csv
from pathlib import Path
from typing import Iterable, Mapping

import numpy as np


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
DATA_SPLITS = {"train", "calibration", "held_out", "final_confirmatory"}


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

    def validate(self) -> None:
        if not self.animal_id or not self.cell_id:
            raise ValueError("animal_id and cell_id are required")
        values = (self.event_time_ms, self.peak_pA, self.rise_ms, self.decay_ms)
        if not all(np.isfinite(value) for value in values):
            raise ValueError("synaptic event values must be finite")
        if self.event_time_ms < 0 or self.peak_pA < 0 or self.rise_ms <= 0 or self.decay_ms <= 0:
            raise ValueError("synaptic event times, amplitudes and kinetics are invalid")
        if self.receptor not in RECEPTORS:
            raise ValueError(f"receptor must be EPSC or IPSC, got {self.receptor!r}")


@dataclass(frozen=True)
class SynapticEventTable:
    events: tuple[SynapticEvent, ...]
    source_path: str
    source_kind: str
    evidence_label: str

    def validate(self) -> None:
        if not self.events:
            raise ValueError("synaptic event table is empty")
        for event in self.events:
            event.validate()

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
) -> SynapticEventTable:
    """Load a CSV event table without assigning pathway identity.

    Required columns are listed in ``REQUIRED_COLUMNS``. Optional columns are
    ``source_label`` and ``evidence_label``. The function intentionally rejects
    missing or malformed metadata instead of silently filling it.
    """

    path = Path(path)
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = tuple(reader.fieldnames or ())
        missing = [column for column in REQUIRED_COLUMNS if column not in fields]
        if missing:
            raise ValueError(f"missing synaptic event columns: {missing}")
        events: list[SynapticEvent] = []
        for row_number, row in enumerate(reader, start=2):
            try:
                event = SynapticEvent(
                    animal_id=str(row["animal_id"]).strip(),
                    cell_id=str(row["cell_id"]).strip(),
                    event_time_ms=float(row["event_time_ms"]),
                    peak_pA=float(row["peak_pA"]),
                    rise_ms=float(row["rise_ms"]),
                    decay_ms=float(row["decay_ms"]),
                    receptor=str(row["receptor"]).strip().upper(),
                    source_label=(
                        str(row[source_label_column]).strip()
                        if source_label_column and source_label_column in row and row[source_label_column]
                        else "measured_unspecified_source"
                    ),
                    evidence_label=(
                        str(row["evidence_label"]).strip()
                        if row.get("evidence_label")
                        else evidence_label
                    ),
                )
                event.validate()
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid synaptic event at CSV row {row_number}: {exc}") from exc
            events.append(event)
    table = SynapticEventTable(tuple(events), str(path), source_kind, evidence_label)
    table.validate()
    return table


def summarize_synaptic_events(table: SynapticEventTable) -> dict[str, object]:
    """Return event summaries grouped by animal and cell.

    ``charge_proxy_pA_ms`` is an explicitly labelled proxy equal to peak times
    decay. It is not a replacement for integrating the recorded waveform.
    """

    table.validate()
    grouped: dict[tuple[str, str, str], list[SynapticEvent]] = {}
    for event in table.events:
        grouped.setdefault((event.animal_id, event.cell_id, event.receptor), []).append(event)
    rows = []
    for (animal_id, cell_id, receptor), events in sorted(grouped.items()):
        peaks = np.asarray([event.peak_pA for event in events], dtype=float)
        rises = np.asarray([event.rise_ms for event in events], dtype=float)
        decays = np.asarray([event.decay_ms for event in events], dtype=float)
        rows.append(
            {
                "animal_id": animal_id,
                "cell_id": cell_id,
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
        "source_kind": table.source_kind,
        "evidence_label": table.evidence_label,
        "animals": list(table.animals),
        "receptors": list(table.receptors),
        "rows": rows,
        "claim_boundary": "Event labels do not identify anatomical pathway origin. Charge proxy is not waveform integration.",
    }


def event_times_for_replay(table: SynapticEventTable, *, animal_id: str, cell_id: str, receptor: str) -> np.ndarray:
    """Return sorted event times for a single cell, preserving receptor identity."""

    table.validate()
    if receptor not in RECEPTORS:
        raise ValueError(f"unknown receptor {receptor}")
    values = [
        event.event_time_ms
        for event in table.events
        if event.animal_id == animal_id and event.cell_id == cell_id and event.receptor == receptor
    ]
    return np.sort(np.asarray(values, dtype=float))


def split_synaptic_events(
    table: SynapticEventTable,
    animal_splits: Mapping[str, str],
) -> dict[str, SynapticEventTable]:
    """Split events by animal and reject animal-level leakage.

    Every event from one animal is assigned to exactly one split. A cell or
    event cannot be used to create a second split for the same animal.
    """

    table.validate()
    unknown_splits = set(animal_splits.values()) - DATA_SPLITS
    if unknown_splits:
        raise ValueError(f"unknown data split: {sorted(unknown_splits)}")
    missing = sorted(set(table.animals) - set(animal_splits))
    if missing:
        raise ValueError(f"missing animal split assignments: {missing}")
    groups: dict[str, list[SynapticEvent]] = {split: [] for split in DATA_SPLITS}
    for event in table.events:
        groups[animal_splits[event.animal_id]].append(event)
    return {
        split: SynapticEventTable(tuple(events), table.source_path, table.source_kind, table.evidence_label)
        for split, events in groups.items()
        if events
    }
