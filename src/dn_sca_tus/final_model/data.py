from __future__ import annotations

"""Mouse-level data contracts for the final model.

The schema intentionally keeps silent cells and failed attempts.  A missing
mouse summary is represented by ``None`` and is never converted to zero.
"""

from dataclasses import dataclass
from typing import Iterable, Optional, Sequence, Tuple

import numpy as np


EVIDENCE_LABELS = {"engineering", "synthetic", "public-neighbor", "animal-confirmatory", "hypothesis"}
CELL_IDENTITY = {"confirmed", "uncertain", "failed"}
CELL_ACTIVITY = {"active", "silent", "failed"}
SPLITS = {"train", "calibration", "held_out"}


@dataclass(frozen=True)
class CellObservation:
    mouse_id: str
    cell_id: str
    condition: str
    identity_status: str
    activity_status: str
    isi_cv: Optional[float] = None
    # Explicit evidence labels are required for confirmatory use.  The safe
    # default prevents an unlabeled record from being upgraded accidentally.
    evidence_label: str = "engineering"
    attempt_status: str = "recorded"

    def validate(self) -> None:
        if not self.mouse_id or not self.cell_id or not self.condition:
            raise ValueError("mouse_id, cell_id and condition are required")
        if self.identity_status not in CELL_IDENTITY:
            raise ValueError(f"unknown identity_status: {self.identity_status}")
        if self.activity_status not in CELL_ACTIVITY:
            raise ValueError(f"unknown activity_status: {self.activity_status}")
        if self.evidence_label not in EVIDENCE_LABELS:
            raise ValueError(f"unknown evidence_label: {self.evidence_label}")
        if self.isi_cv is not None and (not np.isfinite(self.isi_cv) or self.isi_cv < 0):
            raise ValueError("isi_cv must be finite and non-negative when present")

    @property
    def eligible_for_primary(self) -> bool:
        return (
            self.identity_status == "confirmed"
            and self.activity_status == "active"
            and self.isi_cv is not None
            and np.isfinite(self.isi_cv)
        )


@dataclass(frozen=True)
class MouseRecord:
    mouse_id: str
    split: str
    cells: Tuple[CellObservation, ...]
    evidence_label: str = "engineering"

    def validate(self) -> None:
        if not self.mouse_id:
            raise ValueError("mouse_id is required")
        if self.split not in SPLITS:
            raise ValueError(f"unknown split: {self.split}")
        if self.evidence_label not in EVIDENCE_LABELS:
            raise ValueError(f"unknown evidence_label: {self.evidence_label}")
        seen = set()
        for cell in self.cells:
            cell.validate()
            if cell.mouse_id != self.mouse_id:
                raise ValueError("cell mouse_id does not match its MouseRecord")
            if cell.cell_id in seen:
                raise ValueError(f"duplicate cell_id: {cell.cell_id}")
            seen.add(cell.cell_id)


@dataclass(frozen=True)
class MouseSummary:
    mouse_id: str
    split: str
    n_attempted: int
    n_eligible: int
    primary_isi_cv_median: Optional[float]
    status: str


def summarize_mouse(record: MouseRecord) -> MouseSummary:
    """Summarize one mouse without zero-imputing silent or failed cells."""

    record.validate()
    values = np.asarray([cell.isi_cv for cell in record.cells if cell.eligible_for_primary], dtype=float)
    if values.size == 0:
        return MouseSummary(record.mouse_id, record.split, len(record.cells), 0, None, "missing_primary")
    return MouseSummary(
        record.mouse_id,
        record.split,
        len(record.cells),
        int(values.size),
        float(np.median(values)),
        "estimable",
    )


def validate_mouse_partitions(records: Sequence[MouseRecord]) -> None:
    """Reject repeated mouse identifiers and train/calibration/holdout leakage."""

    seen = {}
    for record in records:
        record.validate()
        previous = seen.get(record.mouse_id)
        if previous is not None and previous != record.split:
            raise ValueError(f"mouse {record.mouse_id} appears in multiple partitions")
        if previous is not None:
            raise ValueError(f"mouse {record.mouse_id} appears more than once")
        seen[record.mouse_id] = record.split


def summarize_dataset(records: Iterable[MouseRecord]) -> Tuple[MouseSummary, ...]:
    validated = tuple(records)
    validate_mouse_partitions(validated)
    return tuple(summarize_mouse(record) for record in validated)
