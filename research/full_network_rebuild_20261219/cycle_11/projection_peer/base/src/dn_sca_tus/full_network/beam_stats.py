"""Descriptive summaries of complete trial allocations. No tests of efficacy."""
from collections import Counter, defaultdict
from statistics import median

from .beam_trial import TERMINALS
from .body import numeric, represent
from .cohort import _balance
from .spec import CONDITIONS

PRIMARY_BEHAVIOR="affected_fraction"
METRICS=(PRIMARY_BEHAVIOR,"completion_fraction","refusal_fraction","fall_given_start",
         "judgeable_fraction","median_crossing_s","median_speed_cm_s",
         "pause_s_per_start","drag_union_s_per_start")


def ratio(num,den):
    return num/den if den else None


def _mean(values):
    return represent(sum(map(numeric,values))/len(values)) if values else None


def _middle(rows, key):
    return represent(median(numeric(r[key]) for r in rows)) if rows else None


def _phase(rows):
    observed=[r for r in rows if r["observed"]]
    started=[r for r in observed if r["started"]]
    finished=[r for r in started if r["completed"]]
    totals=Counter(r["terminal"] for r in rows)
    def total(key):
        return sum(r[key] for r in started if r[key] is not None)
    def durations(key):
        return represent(sum(numeric(r[key]) for r in started)) if started else None
    candidate=total("hind_candidates")
    valid=total("valid_steps")
    affected=total("affected_steps")
    hidden=total("unjudgeable")
    if (candidate!=valid+hidden or not 0<=affected<=valid or
            affected!=total("slipped_steps")+total("missed_contacts")):
        raise ValueError("inconsistent hind-step accounting")
    metrics=dict(affected_fraction=ratio(affected,valid),judgeable_fraction=ratio(valid,candidate),
                 completion_fraction=ratio(len(finished),len(observed)),
                 refusal_fraction=ratio(totals["refused"],len(observed)),
                 fall_given_start=ratio(totals["fall"],len(started)),
                 median_crossing_s=_middle(finished,"crossing_s"),
                 median_speed_cm_s=_middle(finished,"speed_cm_s"),
                 pause_s_per_start=_mean([r["pause_s"] for r in started]),
                 drag_union_s_per_start=_mean([r["drag_union_s"] for r in started]))
    def missing(name):
        if not observed:
            return "no_observed_trials"
        if not started:
            return "no_started_trials"
        if name in ("affected_fraction","judgeable_fraction"):
            return "no_hind_candidates" if not candidate else "all_hind_candidates_unjudgeable"
        return "no_completed_trials"
    return dict(n_assigned=len(rows),n_observed=len(observed),n_started=len(started),
                n_completed=len(finished),n_missing=len(rows)-len(observed),
                n_observed_noncompletion=len(observed)-len(finished),
                terminal_counts={k:totals[k] for k in TERMINALS},hind_candidates=candidate,
                valid_steps=valid,unjudgeable=hidden,affected_steps=affected if valid else None,
                affected_bounds=[affected/candidate,(affected+hidden)/candidate] if candidate else None,
                counts={k:sum(r[k] for r in started if r[k] is not None)
                        if any(r[k] is not None for r in started) else None for k in
                        ("slipped_steps","missed_contacts","slip_events","fore_candidates","drags","pauses")},
                duration_s={k:durations(k) for k in ("pause_s","drag_limb_s","drag_union_s")},
                missing_reasons={k:missing(k) for k,v in metrics.items() if v is None},
                metrics=metrics)


def _pair(owner,rows):
    pre,post=(_phase([r for r in rows if r["phase"]==p]) for p in ("pre","post"))
    change={}
    missing={}
    for k in METRICS:
        a,b=pre["metrics"][k],post["metrics"][k]
        change[k]=None if a is None or b is None else b-a
        if change[k] is None:
            missing[k]={phase:row["missing_reasons"][k] for phase,row in (("pre",pre),("post",post))
                        if k in row["missing_reasons"]}
    x,y=pre["affected_bounds"],post["affected_bounds"]
    return dict(animal_id=owner.animal_id,condition=owner.condition,batch_id=owner.batch_id,
                litter_id=owner.litter_id,pre=pre,post=post,change=change,
                affected_change_bounds=[y[0]-x[1],y[1]-x[0]] if x and y else None,missing=missing)


def _group(animals):
    metrics={}
    for k in METRICS:
        paired=[r for r in animals if r["change"][k] is not None]
        stage={}
        for phase in ("pre","post"):
            values=[r[phase]["metrics"][k] for r in animals if r[phase]["metrics"][k] is not None]
            stage[phase]=dict(n=len(values),mean=_mean(values),
                paired_mean=_mean([r[phase]["metrics"][k] for r in paired]))
        metrics[k]=dict(**stage,n_paired=len(paired),n_unpaired=len(animals)-len(paired),
                        mean_paired_change=_mean([r["change"][k] for r in paired]),
                        paired_ids=[r["animal_id"] for r in paired],
                        unpaired={r["animal_id"]:r["missing"][k] for r in animals if k in r["missing"]})
    # Bound support can include a mouse with fully occluded candidates; report it separately.
    bounds=[r for r in animals if r["affected_change_bounds"] is not None]
    return dict(n_registered=len(animals),metrics=metrics,n_with_bounds=len(bounds),
                bounded_ids=[r["animal_id"] for r in bounds],
                affected_change_bounds=[_mean([r["affected_change_bounds"][j] for r in bounds])
                                        for j in (0,1)] if bounds else None)


def summarize(cohort,split,trials):
    owners=[owner for owner in cohort.animals if owner.split==split]
    data=defaultdict(list)
    for row in trials:
        data[row["animal_id"]].append(row)
    animals=[_pair(owner,data[owner.animal_id]) for owner in owners]
    groups={c:_group([a for a in animals if a["condition"]==c]) for c in sorted(CONDITIONS)}
    contrasts={}
    for prefix in ("H","D"):
        a,b=groups[prefix+"_TUS"],groups[prefix+"_sham"]
        contrasts[prefix]={}
        for k in METRICS:
            x,y=(g["metrics"][k] for g in (a,b))
            diff=(x["mean_paired_change"]-y["mean_paired_change"]
                  if x["n_paired"] and y["n_paired"] else None)
            contrasts[prefix][k]=dict(n_active=x["n_paired"],n_sham=y["n_paired"],
                                      active_minus_sham_change=diff)
    paired={k:{row["animal_id"] for row in animals if k not in row["missing"]} for k in METRICS}
    return dict(animals=animals,by_condition=groups,n_registered=len(animals),
                contrasts=contrasts,unit="animal",descriptive_only=True,
                registered_balance=_balance(owners),
                paired_balance={k:_balance(a for a in owners if a.animal_id in ids) for k,ids in paired.items()},
                missing_trial_bounds_inferred=False,causal_effect_estimated=False)
