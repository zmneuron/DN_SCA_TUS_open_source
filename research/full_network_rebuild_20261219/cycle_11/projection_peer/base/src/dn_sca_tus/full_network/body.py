"""One camera stream per scheduled beam trial. No generated body motion.

Only beam.evaluate_beam binds frames to registered animals and videos. The
six-column compatibility reader cannot identify a trial or authenticate cells.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction as Q
from math import isfinite
from pathlib import Path

from .cohort import Cohort, HOLDOUTS, SPLITS, _key
from .measurements import exact_rows

REQUIRED_BODY_COLUMNS = ("animal_id", "time_s", "limb", "position_cm", "velocity_cm_s", "contact")
LIMBS = ("LF", "RF", "LH", "RH")
BODY_SPLITS = SPLITS
FRAME_ID = frozenset(("animal_id","sample_id","unit_id","phase","ordinal"))
FRAME_FIELDS = FRAME_ID | {"frame","time_s","limb","position_cm","velocity_cm_s","contact","missing_reason"}


def numeric(value):
    """Use exact time differences on round-trippable decimal metadata and frame clocks."""
    if type(value) not in (int,float,Decimal):
        raise ValueError("finite numeric annotation required")
    try:
        x = float(value)
        if not isfinite(x) or Decimal(str(x)) != Decimal(str(value)):
            raise ValueError("annotation outside the supported decimal range")
        return Q(str(value))
    except (OverflowError,ArithmeticError) as exc:
        raise ValueError("invalid annotation precision") from exc


def represent(value):
    """Do not serialize overflow or turn a nonzero rational measurement into zero."""
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError("measurement is not representable") from exc
    if not isfinite(result) or (result == 0 and value != 0):
        raise ValueError("measurement is not representable")
    return result


def _intervals(rows, duration, gap):
    covered = contact = signed = Q(0)
    intervals = 0
    for (a,t,v,c),(b,u,_,d) in zip(rows,rows[1:]):
        dt = u-t
        if b!=a+1 or c is None or d is None or (gap is not None and dt>gap):
            continue
        covered += dt
        contact += c*dt
        signed += v*dt
        intervals += 1
    return dict(sample_count=len(rows),visible_samples=sum(r[3] is not None for r in rows),
                valid_intervals=intervals, covered_s=represent(covered),
                uncovered_s=represent(duration-covered),coverage=represent(covered/duration) if duration else None,
                contact_s=represent(contact) if covered else None,
                contact_fraction=represent(contact/covered) if covered else None,
                mean_velocity_cm_s=represent(signed/covered) if covered else None)


def frame_summary(rows, *, identity, begin_s, stop_s, max_gap_s):
    """Summarize a single trial. Missing rows, invisible endpoints or long gaps break coverage."""
    begin, stop, gap = map(numeric,(begin_s,stop_s,max_gap_s))
    if (begin<0 or stop<=begin or gap<=0 or type(rows) is not list
            or type(identity) is not dict or identity.keys()!=FRAME_ID
            or identity["phase"] not in ("pre","post") or type(identity["ordinal"]) is not int
            or identity["ordinal"]<1):
        raise ValueError("invalid trial identity or frame window")
    for key in ("animal_id","sample_id","unit_id"):
        _key(identity[key])
    by_limb={limb:[] for limb in LIMBS}
    clock={}
    for row in rows:
        if (type(row) is not dict or row.keys()!=FRAME_FIELDS
                or any(type(row[k]) is not type(v) or row[k]!=v for k,v in identity.items())):
            raise ValueError("frame does not belong to this registered animal, phase and trial")
        index,limb,t=row["frame"],row["limb"],numeric(row["time_s"])
        if (type(index) is not int or index<0 or limb not in LIMBS or not begin<=t<=stop
                or clock.setdefault(index,t)!=t):
            raise ValueError("frame index, limb or time conflicts with trial clock")
        samples=by_limb[limb]
        if samples and (index<=samples[-1][0] or t<=samples[-1][1]):
            raise ValueError("duplicate or non-increasing frames for one limb")
        contact=row["contact"]
        if row["missing_reason"] is not None:
            _key(row["missing_reason"])
            if any(row[k] is not None for k in ("contact","position_cm","velocity_cm_s")):
                raise ValueError("unobserved frame must have no inferred trajectory or contact")
            velocity=None
        else:
            if type(contact) is not int or contact not in (0,1):
                raise ValueError("observed contact must be an integer zero or one")
            numeric(row["position_cm"])
            velocity=numeric(row["velocity_cm_s"])
        samples.append((index,t,velocity,contact))
    times=[clock[k] for k in sorted(clock)]
    if any(a>=b for a,b in zip(times,times[1:])):
        raise ValueError("inconsistent frame clock across limbs")
    return {limb:_intervals(samples,stop-begin,gap) for limb,samples in by_limb.items()}


@dataclass(frozen=True)
class BodyTraceRecord:
    animal_id: str
    time_s: float
    limb: str
    position_cm: float
    velocity_cm_s: float
    contact: int

    def validate(self):
        _key(self.animal_id)
        if self.limb not in LIMBS or numeric(self.time_s)<0:
            raise ValueError("invalid limb or time")
        numeric(self.position_cm)
        numeric(self.velocity_cm_s)
        if type(self.contact) is not int or self.contact not in (0,1):
            raise ValueError("contact must be 0 or 1")


@dataclass(frozen=True)
class BodyTrace:
    records: tuple[BodyTraceRecord,...]
    source_path: str
    evidence_label: str="pending"
    model_status: str="unregistered_trace_diagnostic"

    def validate(self):
        if (not self.records or self.evidence_label not in ("pending","synthetic")
                or self.model_status!="unregistered_trace_diagnostic"):
            raise ValueError("use the registered beam interface for animal evidence")
        last={}
        for row in self.records:
            if type(row) is not BodyTraceRecord:
                raise ValueError("expected body trace records")
            row.validate()
            if row.animal_id!=self.records[0].animal_id or row.time_s<=last.get(row.limb,-1):
                raise ValueError("mixed animal or non-increasing limb time")
            last[row.limb]=row.time_s


def load_body_trace(path: str | Path, *, evidence_label: str="pending") -> BodyTrace:
    """Unregistered single-trial diagnostic only. Do not use for measured input."""
    if evidence_label not in ("pending","synthetic"):
        raise ValueError("unregistered traces cannot verify animal provenance")
    records=[]
    for row in exact_rows(Path(path).read_bytes(),REQUIRED_BODY_COLUMNS):
        try:
            if row["contact"] not in ("0","1"):
                raise ValueError("invalid binary contact")
            r=BodyTraceRecord(row["animal_id"],float(row["time_s"]),row["limb"],
                              float(row["position_cm"]),float(row["velocity_cm_s"]),int(row["contact"]))
            r.validate()
        except (ValueError,TypeError) as exc:
            raise ValueError("invalid body trace annotation") from exc
        records.append(r)
    trace=BodyTrace(tuple(records),str(path),evidence_label)
    trace.validate()
    return trace


def summarize_body_trace(trace: BodyTrace) -> dict:
    trace.validate()
    groups={k:[] for k in LIMBS}
    for r in trace.records:
        g=groups[r.limb]
        g.append((len(g),numeric(r.time_s),numeric(r.velocity_cm_s),r.contact))
    intervals=[t for g in groups.values() for _,t,_,_ in g]
    span=max(intervals)-min(intervals)
    return dict(source_path=trace.source_path,evidence_label=trace.evidence_label,
                model_status=trace.model_status,animal_ids=[trace.records[0].animal_id],
                limbs={k:_intervals(g,span,None) for k,g in groups.items()},
                claim_boundary="Unregistered diagnostic only. Frame gaps and trial boundaries unknown.",
                generated=False,registered=False,biological_validation=False,verified_origin=None)


def split_body_trace(trace: BodyTrace, animal_splits: Cohort) -> dict[str,BodyTrace]:
    """Legacy diagnostics may be indexed by an existing synthetic development cohort only."""
    trace.validate()
    if type(animal_splits) is not Cohort or animal_splits.evidence_label!="synthetic" or trace.evidence_label!="synthetic":
        raise ValueError("a single synthetic cohort is required")
    owner=animal_splits.resolve(trace.records[0].animal_id)
    if owner.split in HOLDOUTS or owner.condition=="D_TUS":
        raise ValueError("legacy traces cannot access protected outcomes")
    return {owner.split:trace}
