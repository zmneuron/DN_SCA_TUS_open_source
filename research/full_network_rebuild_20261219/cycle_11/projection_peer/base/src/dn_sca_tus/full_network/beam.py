"""Prespecified beam trials. Only independently annotated development data enter here."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

from .body import numeric
from .cohort import Cohort, Registry, HOLDOUTS, SPLITS, _digest, _encode, _key, _sha
from .custody import write_once
from .file_access import read_pinned, stage_sources
from .measurements import exact_rows

SCHEDULE_HEADER=("animal_id","sample_id","unit_id","phase","ordinal")
PHASES=("pre","post")


@dataclass(frozen=True)
class BeamPolicy:
    pre_trials: int
    post_trials: int
    length_cm: float
    width_cm: float
    height_cm: float
    start_line_cm: float
    finish_line_cm: float
    refusal_s: float
    timeout_s: float
    nominal_fps: float
    max_gap_s: float
    max_sync_error_s: float
    calibration_sha256: str
    annotation_manual_sha256: str

    def __post_init__(self):
        _digest(self.calibration_sha256)
        _digest(self.annotation_manual_sha256)
        if (any(type(n) is not int or n<1 for n in (self.pre_trials,self.post_trials))
                or not 0<=numeric(self.start_line_cm)<numeric(self.finish_line_cm)<=numeric(self.length_cm)
                or any(numeric(x)<=0 for x in (self.width_cm,self.refusal_s,self.timeout_s,
                                                self.nominal_fps,self.max_gap_s))
                or min(numeric(self.height_cm),numeric(self.max_sync_error_s))<0):
            raise ValueError("invalid trial counts, beam geometry, timing or registration tolerances")

    @property
    def timed_length(self):
        return numeric(self.finish_line_cm)-numeric(self.start_line_cm)


@dataclass(frozen=True)
class TrialSlot:
    animal_id: str
    sample_id: str
    unit_id: str
    phase: str
    ordinal: int

    def __post_init__(self):
        for field in (self.animal_id,self.sample_id,self.unit_id):
            _key(field)
        if self.phase not in PHASES or type(self.ordinal) is not int or self.ordinal<1:
            raise ValueError("invalid phase or trial sequence")


def read_schedule(path):
    slots=[]
    for row in exact_rows(Path(path).read_bytes(),SCHEDULE_HEADER):
        n=int(row["ordinal"])
        if str(n)!=row["ordinal"]:
            raise ValueError("expected a positive integer ordinal")
        slots.append(TrialSlot(**{**row,"ordinal":n}))
    return tuple(slots)


def _sources():
    return {f:sha256(Path(__file__).with_name(f).read_bytes()).hexdigest() for f in
            ("beam.py","beam_trial.py","beam_stats.py","beam_intake.py","body.py","cohort.py","file_access.py",
             "measurements.py","custody.py","spec.py")}


def beam_plan(cohort: Cohort, policy: BeamPolicy, slots, *, split: str, action: str):
    """Build a roster before filming. One complete allocation for every selected animal."""
    if (type(cohort) is not Cohort or type(policy) is not BeamPolicy or split not in SPLITS-HOLDOUTS
            or cohort.evidence_label not in {"synthetic","animal","public-neighbor"}):
        raise ValueError("only a registered non-holdout cohort is eligible")
    owners=[a.animal_id for a in cohort.animals if a.split==split]
    if not owners:
        raise ValueError("no registered animals in this split")
    if action=="synthetic_audit":
        if cohort.evidence_label!="synthetic":
            raise ValueError("synthetic audit cannot authorize measured data")
    else:
        cohort.authorize(action,owners)
    ordered={}
    ids=set()
    units=set()
    for slot in slots:
        if type(slot) is not TrialSlot:
            raise ValueError("registered trial allocation required")
        owner=cohort.require(slot.animal_id,split=split)
        if owner!=slot.animal_id:
            raise ValueError("use canonical identities in the frozen trial roster")
        key=(owner,slot.phase,slot.ordinal)
        sample=_key(slot.sample_id)
        unit=(owner,_key(slot.unit_id))
        if key in ordered or sample in ids or unit in units:
            raise ValueError("duplicate assignment, sample or trial")
        ordered[key]=asdict(slot)
        ids.add(sample)
        units.add(unit)
    if len(ordered)!=len(owners)*(policy.pre_trials+policy.post_trials):
        raise ValueError("trial count does not match predeclared allocation")
    expected=[(a,phase,i+1) for a in owners for phase,n in zip(PHASES,(policy.pre_trials,policy.post_trials))
              for i in range(n)]
    if set(expected)!=set(ordered):
        raise ValueError("missing or extra scheduled trials")
    return dict(schema="beam-plan/2",cohort_sha256=_sha(asdict(cohort)),origin=cohort.evidence_label,
                contact="instantaneous_same_foot_beam_support_surface",
                conflict_rule="quarantine_before_aggregation",sync="relative_upper_bound_s",
                deadline="completed_or_fall_else_timeout",
                policy=asdict(policy),split=split,action=action,slots=[ordered[k] for k in expected],
                endpoint="affected_hind_steps_per_judgeable_hind_step",change="post_minus_pre",
                estimator="pool_within_animal_phase_then_equal_weight_animal_changes",
                source_sha256=_sources())


def freeze_beam_plan(path, cohort, policy, slots, *, split, action):
    """Keep the returned digest outside the data-delivery and scoring environments."""
    return write_once(Path(path),beam_plan(cohort,policy,slots,split=split,action=action))


def approved_plan(cohort, plan, digest):
    """Authorize the full planned roster before accepting either clips or scored records."""
    if type(cohort) is not Cohort or type(plan) is not dict or _sha(plan)!=_digest(digest):
        raise ValueError("unregistered or altered beam plan")
    try:
        policy=BeamPolicy(**plan["policy"])
        slots=[TrialSlot(**s) for s in plan["slots"]]
        current=beam_plan(cohort,policy,slots,split=plan["split"],action=plan["action"])
    except (TypeError,KeyError) as exc:
        raise ValueError("invalid stored beam plan") from exc
    if _encode(current)!=_encode(plan):
        raise ValueError("changed beam source, protocol or roster")
    return policy,slots,current


def _approved(registry, plan, digest, files):
    if type(registry) is not Registry:
        raise ValueError("unregistered beam samples")
    policy,slots,current=approved_plan(registry.cohort,plan,digest)
    planned={slot.sample_id for slot in slots}
    declared={s.sample_id for s in registry.samples if s.modality=="beam_trial"
              and registry.cohort.split_for(s.animal_id)==current["split"]}
    if set(files)!=planned or declared!=planned:
        raise ValueError("missing, unregistered or undeclared beam trials")
    for slot in slots:
        sample=registry.resolve(slot.sample_id)
        expected="synthetic" if current["origin"]=="synthetic" else "behavior"
        if (sample.animal_id!=slot.animal_id or sample.unit_id!=slot.unit_id
                or sample.preparation!=expected or sample.source_sha256==sample.original_sha256):
            raise ValueError("trial conflicts with registered owner, original, preparation or unit")
    return policy,slots,current


def evaluate_beam(registry: Registry, *, plan: dict, plan_sha256: str, files, handoff=None):
    """Read a complete development cohort. The network never consumes these outcomes."""
    from .beam_trial import parse_trial
    from .beam_stats import summarize
    files={k:Path(v) for k,v in files.items()}
    policy,slots,approved=_approved(registry,plan,plan_sha256,files)
    pins,origin=stage_sources(registry,handoff,beam_files=files)
    trials=[]
    clocks={}
    previous={}
    for slot in slots:
        sample=registry.resolve(slot.sample_id)
        owner=registry.cohort.resolve(slot.animal_id)
        payload=read_pinned(files[slot.sample_id],pins["beam",slot.sample_id],sample.source_sha256)
        row=parse_trial(payload,slot,sample,owner,policy,plan_sha256)
        if row["observed"]:
            common=tuple(row[k] for k in ("clock_id","intervention_start_s","intervention_stop_s"))
            if clocks.setdefault(owner.animal_id,common)!=common:
                raise ValueError("intervention clock mismatch within animal")
            if row["release_s"]<previous.get(owner.animal_id,0):
                raise ValueError("overlapping or reordered trials")
            previous[owner.animal_id]=row["end_s"]
        trials.append(row)
    result=summarize(registry.cohort,approved["split"],trials)
    return dict(schema="external-beam/2",plan_sha256=plan_sha256,registry_sha256=registry.sha256,
                source_handoff=origin,split=approved["split"],action=approved["action"],
                declared_origin=approved["origin"],verified_origin=None,
                independent_videos_verified=False,blinding_verified=False,
                biological_validation=False,generated=False,neural_prediction=False,
                trials=trials,**result)
