from __future__ import annotations

"""Metadata gate for public records used as neighboring validation data."""

from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np


@dataclass(frozen=True)
class PublicRecordMetadata:
    source_id: str
    species: str
    age_days: Optional[float]
    region: str
    modality: str
    animal_id: Optional[str]
    cell_id: Optional[str]
    sampling_rate_hz: Optional[float]
    time_unit: Optional[str]
    voltage_unit: Optional[str]
    condition: Optional[str]
    evidence_label: str = "public-neighbor"

    def validate(self) -> None:
        if not self.source_id or not self.species or not self.region or not self.modality:
            raise ValueError("source_id, species, region and modality are required")
        if self.evidence_label != "public-neighbor":
            raise ValueError("public records must carry the public-neighbor evidence label")
        if self.age_days is not None and (not np.isfinite(self.age_days) or self.age_days <= 0):
            raise ValueError("age_days must be positive when provided")
        if self.sampling_rate_hz is not None and (not np.isfinite(self.sampling_rate_hz) or self.sampling_rate_hz <= 0):
            raise ValueError("sampling_rate_hz must be positive when provided")

    def mouse_level_gate(self) -> Tuple[bool, Tuple[str, ...]]:
        """Return whether this record has enough provenance for mouse-level use."""

        try:
            self.validate()
        except ValueError as exc:
            return False, (str(exc),)
        missing = []
        for name, value in (
            ("age_days", self.age_days),
            ("animal_id", self.animal_id),
            ("cell_id", self.cell_id),
            ("sampling_rate_hz", self.sampling_rate_hz),
            ("time_unit", self.time_unit),
            ("voltage_unit", self.voltage_unit),
            ("condition", self.condition),
        ):
            if value is None or value == "":
                missing.append(name)
        if missing:
            return False, ("missing required mouse-level metadata: " + ", ".join(missing),)
        return True, ()


def require_mouse_level_metadata(metadata: PublicRecordMetadata) -> None:
    ready, reasons = metadata.mouse_level_gate()
    if not ready:
        raise RuntimeError("public record blocked from mouse-level analysis: " + "; ".join(reasons))
