from __future__ import annotations

"""Animal-level body trace contract.

This module imports measured trajectories and summarizes them. It does not
generate body motion from neural spikes. A future plant model must be added and
validated separately before behavior can be called a causal closed loop.
"""

from dataclasses import dataclass
import csv
from pathlib import Path
from typing import Mapping

import numpy as np


REQUIRED_BODY_COLUMNS = ("animal_id", "time_s", "limb", "position_cm", "velocity_cm_s", "contact")
LIMBS = {"LF", "RF", "LH", "RH"}
BODY_SPLITS = {"train", "calibration", "held_out", "final_confirmatory"}


@dataclass(frozen=True)
class BodyTraceRecord:
    animal_id: str
    time_s: float
    limb: str
    position_cm: float
    velocity_cm_s: float
    contact: int

    def validate(self) -> None:
        if not self.animal_id or self.limb not in LIMBS:
            raise ValueError("body trace animal_id and limb are invalid")
        values = (self.time_s, self.position_cm, self.velocity_cm_s)
        if not all(np.isfinite(value) for value in values) or self.time_s < 0:
            raise ValueError("body trace values must be finite and time must be non-negative")
        if self.contact not in (0, 1):
            raise ValueError("contact must be 0 or 1")


@dataclass(frozen=True)
class BodyTrace:
    records: tuple[BodyTraceRecord, ...]
    source_path: str
    evidence_label: str = "pending"
    model_status: str = "measured_trace_interface_only"

    def validate(self) -> None:
        if not self.records:
            raise ValueError("body trace is empty")
        for record in self.records:
            record.validate()


def load_body_trace(path: str | Path, *, evidence_label: str = "pending") -> BodyTrace:
    path = Path(path)
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = tuple(reader.fieldnames or ())
        missing = [column for column in REQUIRED_BODY_COLUMNS if column not in fields]
        if missing:
            raise ValueError(f"missing body trace columns: {missing}")
        records = []
        for row_number, row in enumerate(reader, start=2):
            try:
                record = BodyTraceRecord(
                    animal_id=str(row["animal_id"]).strip(),
                    time_s=float(row["time_s"]),
                    limb=str(row["limb"]).strip(),
                    position_cm=float(row["position_cm"]),
                    velocity_cm_s=float(row["velocity_cm_s"]),
                    contact=int(row["contact"]),
                )
                record.validate()
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid body trace at CSV row {row_number}: {exc}") from exc
            records.append(record)
    trace = BodyTrace(tuple(records), str(path), evidence_label)
    trace.validate()
    return trace


def summarize_body_trace(trace: BodyTrace) -> dict[str, object]:
    trace.validate()
    by_limb: dict[str, list[BodyTraceRecord]] = {limb: [] for limb in LIMBS}
    for record in trace.records:
        by_limb[record.limb].append(record)
    limbs = {}
    for limb, records in by_limb.items():
        velocities = np.asarray([record.velocity_cm_s for record in records], dtype=float)
        limbs[limb] = {
            "sample_count": len(records),
            "mean_velocity_cm_s": float(np.mean(velocities)) if len(velocities) else None,
            "contact_fraction": float(np.mean([record.contact for record in records])) if records else None,
        }
    return {
        "source_path": trace.source_path,
        "evidence_label": trace.evidence_label,
        "model_status": trace.model_status,
        "animal_ids": sorted({record.animal_id for record in trace.records}),
        "limbs": limbs,
        "claim_boundary": "Measured body trace summary only. No neural-to-body causal generation is implemented.",
    }


def split_body_trace(trace: BodyTrace, animal_splits: Mapping[str, str]) -> dict[str, BodyTrace]:
    """Split measured body traces by animal without leakage."""

    trace.validate()
    unknown = set(animal_splits.values()) - BODY_SPLITS
    if unknown:
        raise ValueError(f"unknown body data split: {sorted(unknown)}")
    animals = {record.animal_id for record in trace.records}
    missing = sorted(animals - set(animal_splits))
    if missing:
        raise ValueError(f"missing body animal split assignments: {missing}")
    groups: dict[str, list[BodyTraceRecord]] = {split: [] for split in BODY_SPLITS}
    for record in trace.records:
        groups[animal_splits[record.animal_id]].append(record)
    return {
        split: BodyTrace(tuple(records), trace.source_path, trace.evidence_label, trace.model_status)
        for split, records in groups.items()
        if records
    }
