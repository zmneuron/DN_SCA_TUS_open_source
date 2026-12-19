from __future__ import annotations

"""Animal-level behavior output contract for the closed-loop network."""

from dataclasses import dataclass
from typing import Mapping, Sequence

import numpy as np


@dataclass(frozen=True)
class BehaviorMetrics:
    beam_time_s: float | None
    speed_cm_s: float | None
    slips: int
    pauses: int
    drags: int
    falls: int
    refused: bool
    incomplete: bool
    valid_steps: int


def summarize_behavior(events: Sequence[Mapping[str, object]]) -> BehaviorMetrics:
    """Summarize one animal without treating failed trials as zero success."""

    if not events:
        return BehaviorMetrics(None, None, 0, 0, 0, 0, False, True, 0)
    required = {"event", "time_s"}
    if any(not required.issubset(event) for event in events):
        raise ValueError("behavior events require event and time_s")
    times = np.asarray([float(event["time_s"]) for event in events], dtype=float)
    if not np.all(np.isfinite(times)) or np.any(times < 0):
        raise ValueError("behavior times must be finite and non-negative")
    labels = [str(event["event"]) for event in events]
    def count(label: str) -> int:
        return sum(item == label for item in labels)
    terminal = [float(event["time_s"]) for event in events if str(event["event"]) == "complete"]
    speed_values = [float(event["speed_cm_s"]) for event in events if "speed_cm_s" in event]
    if speed_values and not np.all(np.isfinite(speed_values)):
        raise ValueError("speed values must be finite")
    return BehaviorMetrics(
        beam_time_s=min(terminal) if terminal else None,
        speed_cm_s=float(np.mean(speed_values)) if speed_values else None,
        slips=count("slip"),
        pauses=count("pause"),
        drags=count("drag"),
        falls=count("fall"),
        refused="refused" in labels,
        incomplete="incomplete" in labels or not terminal,
        valid_steps=count("step"),
    )
