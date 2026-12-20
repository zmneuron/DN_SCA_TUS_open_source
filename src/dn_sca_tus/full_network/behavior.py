"""Legacy anonymous event summaries. Use beam.py for identified, scheduled trials."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Mapping, Sequence

from .spec import finite


@dataclass(frozen=True)
class BehaviorMetrics:
    beam_time_s: float | None = None
    speed_cm_s: float | None = None
    slips: int | None = None
    pauses: int | None = None
    drags: int | None = None
    falls: int | None = None
    refused: bool | None = None
    incomplete: bool = True
    valid_steps: int = 0
    observed: bool = False
    generated: bool = False
    terminal: str = "not_collected"
    scope: str = "missing_behavior"


def summarize_behavior(events: Sequence[Mapping[str,object]]) -> BehaviorMetrics:
    """One anonymous test annotation only. No hind-step denominator without trial keys."""
    if not events:
        return BehaviorMetrics()
    terminal={"complete","fall","incomplete","refused","timeout","failure"}
    labels=[]
    times=[]
    for event in events:
        if (not isinstance(event,Mapping) or not {"event","time_s"}<=event.keys()
                or event.keys()-{"event","time_s","speed_cm_s"}):
            raise ValueError("use the registered beam trial interface for identified events")
        name=event["event"]
        if not isinstance(name, str) or name not in terminal|{"start","step","pause","drag","slip"}:
            raise ValueError("unknown event")
        if (not finite(event["time_s"]) or event["time_s"]<0
                or ("speed_cm_s" in event and (not finite(event["speed_cm_s"]) or event["speed_cm_s"]<0))):
            raise ValueError("invalid behavioral event clock or speed")
        times.append(Decimal(str(event["time_s"])))
        labels.append(name)
    stop=labels[-1]
    if (any(b<a for a,b in zip(times,times[1:])) or stop not in terminal
            or any(x in terminal for x in labels[:-1]) or "start" in labels[1:]):
        raise ValueError("one ordered trial with a single terminal state required")
    if ((stop=="refused" and len(labels)!=1) or
            (stop=="complete" and (labels[0]!="start" or times[-1]<=times[0]))):
        raise ValueError("ambiguous start, refusal or completion")
    step_available=False
    for label in labels:
        if label=="step":
            step_available=True
        elif label=="slip":
            if not step_available:
                raise ValueError("duplicate or orphan slip")
            step_available=False
    # No timing length and no foot identity. Raw counts must not be used
    # as an affected-step ratio or a model-derived crossing speed.
    return BehaviorMetrics(beam_time_s=float(times[-1]-times[0]) if stop=="complete" else None,
                           slips=labels.count("slip"),pauses=labels.count("pause"),
                           drags=labels.count("drag"),falls=int(stop=="fall"),refused=stop=="refused",
                           incomplete=stop!="complete",observed=True,terminal=stop,
                           scope="anonymous_event_counts_no_hind_step_denominator")
