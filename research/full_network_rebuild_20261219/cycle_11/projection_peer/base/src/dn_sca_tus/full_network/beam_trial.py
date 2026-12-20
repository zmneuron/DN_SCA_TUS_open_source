"""Validate a single raw annotation file. No inference of missing steps or unobserved feet."""
from bisect import bisect_left, bisect_right
from decimal import Decimal
from fractions import Fraction as Q
import json

from .body import LIMBS, frame_summary, numeric, represent
from .cohort import _key

OBSERVED=("completed","fall","refused","timeout","incomplete","other_failure")
ABSENT=("technical_failure","not_collected")
TERMINALS=OBSERVED+ABSENT
HIND=("LH","RH")
DETAILS=("clock_id","intervention_start_s","intervention_stop_s","sync_error_s","observer_id",
         "blinded","release_s","start_s","end_s","progress_cm")
STEP_FIELDS={"step_id","limb","attempt_s","contact_s","off_s","outcome","slip_times_s","missing_reason"}
SPAN_FIELDS={"kind","limb","start_s","stop_s"}
KINDS=("secure","miss","slip","unjudgeable")


def _literal(s):
    # Validate the decimal first, before building any very large fraction.
    x=Decimal(s)
    numeric(x)
    return float(x)


def _object(pairs):
    data=dict(pairs)
    if len(data)!=len(pairs):
        raise ValueError("repeated JSON field in beam annotation")
    return data


def _fraction(value):
    return None if value is None else numeric(value)


def _steps(steps,start,stop):
    previous={}
    last_time=start
    counts={k:0 for k in KINDS}
    events=0
    for number,step in enumerate(steps,1):
        if (type(step) is not dict or step.keys()!=STEP_FIELDS
                or type(step["step_id"]) is not int or step["step_id"]!=number
                or step["outcome"] not in KINDS or step["limb"] not in LIMBS
                or type(step["slip_times_s"]) is not list):
            raise ValueError("malformed, missing or repeated step identity")
        leg=step["limb"]
        kind=step["outcome"]
        t=numeric(step["attempt_s"])
        on,off=map(_fraction,(step["contact_s"],step["off_s"]))
        raw=[numeric(x) for x in step["slip_times_s"]]
        if (not last_time<=t<stop or leg in previous and t<=previous[leg]
                or any(b<=a for a,b in zip(raw,raw[1:]))):
            raise ValueError("unordered step, overlapping same-foot support or duplicate slip")
        if kind in ("secure","slip"):
            if (on is None or not t<=on<stop or off is not None and not on<off<=stop
                    or bool(raw)!=(kind=="slip") or any(not on<x<(off or stop) for x in raw)):
                raise ValueError("invalid support interval or slip not matched to this step")
            previous[leg]=off or stop
        else:
            if on is not None or off is not None or raw:
                raise ValueError("missed contact or unseen step cannot have support events")
            previous[leg]=t
        if kind=="unjudgeable":
            _key(step["missing_reason"])
        elif step["missing_reason"] is not None:
            raise ValueError("judgeable landing cannot have an exclusion reason")
        if leg in HIND:
            counts[kind]+=1
            events+=len(raw)
        last_time=t
    valid=sum(counts.values())-counts["unjudgeable"]
    return dict(hind_candidates=sum(counts.values()),valid_steps=valid,unjudgeable=counts["unjudgeable"],
                missed_contacts=counts["miss"] if valid else None,
                slipped_steps=counts["slip"] if valid else None,slip_events=events if valid else None,
                affected_steps=counts["miss"]+counts["slip"] if valid else None,
                fore_candidates=len(steps)-sum(counts.values()))


def _agreement(data, sync, stop):
    """Compare instantaneous visible samples only, after both streams pass validation."""
    tracks = {leg: ([], []) for leg in LIMBS}
    for row in data["frames"]:
        if row["contact"] is not None:
            times, frames = tracks[row["limb"]]
            times.append(numeric(row["time_s"]))
            frames.append(row)
    compared = 0
    for step in data["steps"]:
        kind = step["outcome"]
        times, frames = tracks[step["limb"]]
        if kind == "unjudgeable" or not frames:
            continue
        if kind == "miss":
            attempt = numeric(step["attempt_s"])
            first = bisect_left(times, attempt-sync)
            past = bisect_right(times, attempt+sync)
            contact = 0
        else:
            cutoff = (numeric(step["slip_times_s"][0]) if kind == "slip"
                      else _fraction(step["off_s"]) or stop)
            first = bisect_right(times, numeric(step["contact_s"])+sync)
            past = bisect_left(times, cutoff-sync)
            contact = 1
        for j in range(first, past):
            compared += 1
            if frames[j]["contact"] != contact:
                raise ValueError(f"{data['sample_id']}: contact conflict for {step['limb']} "
                                 f"step {step['step_id']} and frame {frames[j]['frame']}; review required")
    return compared


def _spans(rows,start,stop):
    pauses=[]
    drags=[]
    ends={}
    for row in rows:
        if type(row) is not dict or row.keys()!=SPAN_FIELDS:
            raise ValueError("malformed pause or drag interval")
        kind,limb=row["kind"],row["limb"]
        a,b=numeric(row["start_s"]),numeric(row["stop_s"])
        if (kind not in ("pause","drag") or (kind=="drag" and limb not in LIMBS)
                or (kind=="pause" and limb is not None) or not start<=a<b<=stop
                or a < ends.get(limb,start)):
            raise ValueError("invalid, overlapping or unordered intervals in one track")
        ends[limb]=b
        (pauses if kind=="pause" else drags).append((a,b))
    union=Q(0)
    last=start
    for a,b in sorted(drags):
        union+=max(0,b-max(a,last))
        last=max(last,b)
    return dict(pauses=len(pauses),pause_s=represent(sum(b-a for a,b in pauses)),
                drags=len(drags),drag_limb_s=represent(sum(b-a for a,b in drags)),drag_union_s=represent(union))


def _identity(slot,sample,owner,policy,digest):
    return dict(schema="beam-trial/2",plan_sha256=digest,animal_id=owner.animal_id,phase=slot.phase,
                ordinal=slot.ordinal,sample_id=sample.sample_id,unit_id=sample.unit_id,
                original_sha256=sample.original_sha256,split=owner.split,condition=owner.condition,
                identity_status=sample.identity_status,preparation=sample.preparation,
                evidence_label=sample.evidence_label,calibration_sha256=policy.calibration_sha256,
                annotation_manual_sha256=policy.annotation_manual_sha256)


def parse_trial(payload,slot,sample,owner,policy,digest):
    data=json.loads(payload,parse_float=_literal,parse_constant=_literal,object_pairs_hook=_object)
    expected=_identity(slot,sample,owner,policy,digest)
    extras={"terminal","status_reason","steps","intervals","frames",*DETAILS}
    if (type(data) is not dict or data.keys()!=expected.keys()|extras
            or any(type(data[k]) is not type(v) or data[k]!=v for k,v in expected.items())
            or any(type(data[k]) is not list for k in ("steps","intervals","frames"))
            or data["terminal"] not in TERMINALS):
        raise ValueError("beam annotation conflicts with frozen allocation or video metadata")
    term=data["terminal"]
    if term in ABSENT+("incomplete","other_failure"):
        _key(data["status_reason"])
    elif data["status_reason"] is not None:
        raise ValueError("contradictory termination and missingness reasons")
    summary=dict(**expected,**{k:data[k] for k in DETAILS},source_sha256=sample.source_sha256,
                 terminal=term,status_reason=data["status_reason"],observed=term in OBSERVED,
                 started=None,completed=None,observed_s=None,crossing_s=None,speed_cm_s=None,
                 release_relative_s=None,trajectory=None,comparable_frame_pairs=None)
    if term in ABSENT:
        if any(data[k] is not None for k in DETAILS) or data["steps"] or data["intervals"] or data["frames"]:
            raise ValueError("missing trial contains outcome annotations")
        summary.update({k:None for k in (*_steps([],0,0),*_spans([],0,0))})
        return summary
    _key(data["clock_id"])
    _key(data["observer_id"])
    if sample.identity_status!="confirmed" or data["blinded"] is not True:
        raise ValueError("unconfirmed identity or undeclared blinded annotation")
    sync=numeric(data["sync_error_s"])
    release,end=map(numeric,(data["release_s"],data["end_s"]))
    on,off=map(numeric,(data["intervention_start_s"],data["intervention_stop_s"]))
    if (not 0<=sync<=numeric(policy.max_sync_error_s) or not 0<=release<end or not 0<=on<off
            or slot.phase=="pre" and end+sync>on or slot.phase=="post" and release-sync<off):
        raise ValueError("ambiguous timing relative to intervention or invalid synchronization error")
    start=_fraction(data["start_s"])
    progress=_fraction(data["progress_cm"])
    timed=policy.timed_length
    refusal=numeric(policy.refusal_s)
    timeout=numeric(policy.timeout_s)
    if term=="completed":
        if progress is None or progress!=timed:
            raise ValueError("completion requires both timing lines")
    elif progress is not None and not 0<=progress<timed:
        raise ValueError("invalid progress for a non-completion")
    if start is None:
        if (term not in ("refused","incomplete","other_failure") or data["steps"] or data["intervals"]
                or progress is not None or (end-release>=refusal)!=(term=="refused")):
            raise ValueError("invalid non-starter, refusal duration or movement annotations")
    elif (term=="refused" or not release<=start<end or start-release>=refusal or end-start>timeout
          or term=="timeout" and end-start!=timeout
          or term in ("incomplete","other_failure") and end-start==timeout):
        raise ValueError("invalid start, completion, refusal or timeout boundary")
    if term=="completed":
        summary.update(crossing_s=represent(end-start),speed_cm_s=represent(timed/(end-start)))
    summary.update(started=start is not None,completed=term=="completed",observed_s=represent(end-release),
                   release_relative_s=represent(release-(on if slot.phase=="pre" else off)))
    summary.update(_steps(data["steps"],start if start is not None else release,end))
    summary.update(_spans(data["intervals"],start if start is not None else release,end))
    key={k:expected[k] for k in ("animal_id","phase","ordinal","sample_id","unit_id")}
    summary["trajectory"]=frame_summary(data["frames"],identity=key,begin_s=data["release_s"],
                                        stop_s=data["end_s"],max_gap_s=policy.max_gap_s)
    summary["comparable_frame_pairs"]=_agreement(data,sync,end)
    return summary
