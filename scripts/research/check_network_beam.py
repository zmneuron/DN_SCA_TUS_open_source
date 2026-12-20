"""Reconstruct frozen synthetic beam tables from CSV and JSON with rational arithmetic.

No imports from the network, annotation generator, custody, or scoring modules.
The separate consistency screen is post hoc for the first archived fixture.
"""
import argparse
from collections import Counter
import csv
from fractions import Fraction as Q
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save


FOLDER = RESEARCH / "cycle_09"
VARIANTS = ("baseline", "shift", "no_fore")
GROUPS = ("H_sham", "H_TUS", "D_sham", "D_TUS")
ABSENT = {"technical_failure", "not_collected"}
STATES = ABSENT | {"completed", "fall", "refused", "incomplete", "timeout", "other_failure"}
PHASES = ("pre", "post")
LIMBS = ("LH", "RH", "LF", "RF")
HIND = {"LH", "RH"}
DETECT = ("slipped_steps", "missed_contacts", "slip_events")
COUNTS = DETECT + ("fore_candidates", "pauses", "drags")
DURATION = ("pause_s", "drag_limb_s", "drag_union_s")
TOL = Q(1, 10**10)


def load(path):
    return json.loads(path.read_bytes(), parse_float=Q)


def table(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def digest(d):
    return sha256(json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def divide(n, d):
    return Q(n, d) if d else None


def mean(values):
    return divide(sum(values), len(values))


def difference(after, before):
    return None if None in (after, before) else after - before


def tracks(doc, gap):
    duration = Q(doc["end_s"] - doc["release_s"])
    tracks = {}
    for foot in LIMBS:
        frames = {x["frame"]: x for x in doc["frames"] if x["limb"] == foot}
        visible = {j: x for j, x in frames.items() if x["missing_reason"] is None}
        weights = {j: visible[j+1]["time_s"] - x["time_s"] for j, x in visible.items() if j+1 in visible}
        valid = {j: dt for j, dt in weights.items() if 0 < dt <= gap}
        covered = sum(valid.values(), Q(0))
        on = sum((dt for j, dt in valid.items() if visible[j]["contact"] == 1), Q(0))
        distance = sum(dt * visible[j]["velocity_cm_s"] for j, dt in valid.items())
        tracks[foot] = dict(sample_count=len(frames), visible_samples=len(visible),
                            valid_intervals=len(valid), covered_s=covered, uncovered_s=duration-covered,
                            coverage=covered/duration, contact_s=on if valid else None,
                            contact_fraction=divide(on, covered), mean_velocity_cm_s=divide(distance, covered))
    return tracks


def conflicts(doc):
    """Find only explicit instantaneous disagreement well inside secure support."""
    for step in doc["steps"]:
        if step["outcome"] != "secure" or step["off_s"] is None:
            continue
        for frame in doc["frames"]:
            if frame["limb"] != step["limb"] or frame["contact"] != 0:
                continue
            t = frame["time_s"]
            if min(t - step["contact_s"], step["off_s"] - t) > doc["sync_error_s"]:
                yield dict(sample_id=doc["sample_id"], limb=step["limb"], step=step["step_id"],
                           frame=frame["frame"], time_s=float(t), on_s=float(step["contact_s"]),
                           off_s=float(step["off_s"]), sync_error_s=float(doc["sync_error_s"]))


def compare_labels(doc):
    """Independent scalar pairing including truncated supports, pre-slip and attempted misses."""
    checked = []
    for f in doc["frames"]:
        if f["missing_reason"] is not None:
            continue
        for s in doc["steps"]:
            if s["limb"] != f["limb"] or s["outcome"] == "unjudgeable":
                continue
            t = f["time_s"]
            if s["outcome"] == "miss":
                eligible = abs(t-s["attempt_s"]) <= doc["sync_error_s"]
                expected = 0
            else:
                right = min(s["slip_times_s"] + [s["off_s"] or doc["end_s"]])
                eligible = min(t-s["contact_s"], right-t) > doc["sync_error_s"]
                expected = 1
            if eligible:
                checked.append((s["step_id"], f["frame"], f["contact"] == expected))
    return checked


def trial(doc, policy, file_hash):
    excluded = {"steps", "frames", "intervals"}
    values = {k: v for k, v in doc.items() if k not in excluded}
    values["source_sha256"] = file_hash
    values["observed"] = doc["terminal"] not in ABSENT
    values.update(dict.fromkeys(("started", "completed", "observed_s", "crossing_s", "speed_cm_s",
                                "release_relative_s", "trajectory", "hind_candidates", "unjudgeable",
                                "valid_steps", "affected_steps", *COUNTS, *DURATION)))
    if doc["schema"] == "beam-trial/2":
        values["comparable_frame_pairs"] = len(compare_labels(doc)) if values["observed"] else None
    if not values["observed"]:
        return values
    start = doc["start_s"]
    end = doc["end_s"]
    anchor = doc["intervention_start_s" if doc["phase"] == "pre" else "intervention_stop_s"]
    values.update(started=start is not None, completed=doc["terminal"] == "completed",
                  observed_s=Q(end-doc["release_s"]), release_relative_s=Q(doc["release_s"]-anchor),
                  trajectory=tracks(doc, policy["max_gap_s"]))
    if values["completed"]:
        values.update(crossing_s=Q(end-start),
                      speed_cm_s=divide(policy["finish_line_cm"]-policy["start_line_cm"], end-start))
    hind = [s for s in doc["steps"] if s["limb"] in HIND]
    kinds = Counter(s["outcome"] for s in hind)
    valid = len(hind) - kinds["unjudgeable"]
    values.update(hind_candidates=len(hind), unjudgeable=kinds["unjudgeable"], valid_steps=valid,
                  affected_steps=valid-kinds["secure"], slipped_steps=kinds["slip"],
                  missed_contacts=kinds["miss"], slip_events=sum(len(s["slip_times_s"]) for s in hind),
                  fore_candidates=len(doc["steps"])-len(hind))
    if doc["schema"] == "beam-trial/2" and not valid:
        values.update(dict.fromkeys((*DETECT, "affected_steps")))
    spans = [(r["start_s"], r["stop_s"]) for r in doc["intervals"] if r["kind"] == "drag"]
    stops = sorted({x for pair in spans for x in pair})
    # Partition the line at every endpoint instead of merging intervals.
    union = sum((b-a for a, b in zip(stops, stops[1:]) if any(u <= a and v >= b for u, v in spans)), Q(0))
    pauses = [r["stop_s"] - r["start_s"] for r in doc["intervals"] if r["kind"] == "pause"]
    values.update(drags=len(spans), drag_limb_s=sum((b-a for a, b in spans), Q(0)),
                  drag_union_s=union, pauses=len(pauses), pause_s=sum(pauses, Q(0)))
    return values


def phase(all_rows):
    states = Counter(r["terminal"] for r in all_rows)
    n = len(all_rows) - sum(states[k] for k in ABSENT)
    started = [r for r in all_rows if r["start_s"] is not None]
    done = [r for r in all_rows if r["terminal"] == "completed"]
    fields = ("valid_steps", "hind_candidates", "affected_steps", *COUNTS, *DURATION)
    sums = {k: sum(row[k] for row in started if row[k] is not None) for k in fields}
    total = sums["hind_candidates"]
    denominator = sums["valid_steps"]
    y = sums["affected_steps"]
    hidden = sum(r["unjudgeable"] for r in started)
    if total != denominator+hidden or not 0 <= y <= denominator:
        raise ValueError("raw step counts cannot form the specified partition")
    metrics = dict(completion_fraction=divide(len(done), n), refusal_fraction=divide(states["refused"], n),
                   fall_given_start=divide(states["fall"], len(started)), affected_fraction=divide(y, denominator),
                   judgeable_fraction=divide(denominator, total), pause_s_per_start=divide(sums["pause_s"], len(started)),
                   drag_union_s_per_start=divide(sums["drag_union_s"], len(started)))
    for name in ("crossing_s", "speed_cm_s"):
        metrics["median_"+name] = median([r[name] for r in done]) if done else None
    reasons = {}
    for k, v in metrics.items():
        if v is not None:
            continue
        if not n:
            reason = "no_observed_trials"
        elif not started:
            reason = "no_started_trials"
        elif k.startswith("median"):
            reason = "no_completed_trials"
        elif not total:
            reason = "no_hind_candidates"
        else:
            reason = "all_hind_candidates_unjudgeable"
        reasons[k] = reason
    return dict(n_assigned=len(all_rows), n_observed=n, n_started=len(started), n_completed=len(done),
                n_missing=len(all_rows)-n, n_observed_noncompletion=n-len(done),
                terminal_counts={s: states[s] for s in STATES}, hind_candidates=total,
                valid_steps=denominator, unjudgeable=hidden, affected_steps=y if denominator else None,
                affected_bounds=[Q(y, total), Q(y+hidden, total)] if total else None,
                counts={k: sums[k] if started and (k not in DETECT or denominator or
                        all_rows[0]["schema"] == "beam-trial/1") else None for k in COUNTS},
                duration_s={k: sums[k] if started else None for k in DURATION},
                metrics=metrics, missing_reasons=reasons)


def individual(owner, records):
    item = {k: owner[k] for k in ("animal_id", "litter_id", "condition", "batch_id")}
    for stage in PHASES:
        item[stage] = phase([r for r in records if r["phase"] == stage and r["animal_id"] == owner["animal_id"]])
    a, b = item["pre"], item["post"]
    item["change"] = {k: difference(b["metrics"][k], v) for k, v in a["metrics"].items()}
    item["missing"] = {k: {p: item[p]["missing_reasons"][k] for p in PHASES if item[p]["metrics"][k] is None}
                       for k, change in item["change"].items() if change is None}
    ranges = [z-y for y in a["affected_bounds"] or [] for z in b["affected_bounds"] or []]
    item["affected_change_bounds"] = [min(ranges), max(ranges)] if ranges else None
    return item


def group(animals, names):
    outcomes = {}
    for k in names:
        paired = [a for a in animals if all(a[p]["metrics"][k] is not None for p in PHASES)]
        fields = {}
        for p in PHASES:
            values = [a[p]["metrics"][k] for a in animals if a[p]["metrics"][k] is not None]
            fields[p] = dict(n=len(values), mean=mean(values), paired_mean=mean([a[p]["metrics"][k] for a in paired]))
        outcomes[k] = dict(**fields, n_paired=len(paired), n_unpaired=len(animals)-len(paired),
                           paired_ids=[a["animal_id"] for a in paired],
                           mean_paired_change=difference(fields["post"]["paired_mean"], fields["pre"]["paired_mean"]),
                           unpaired={a["animal_id"]: a["missing"][k] for a in animals if a not in paired})
    bounded = [a for a in animals if a["affected_change_bounds"] is not None]
    bounds = [mean([a["affected_change_bounds"][i] for a in bounded]) for i in (0, 1)] if bounded else None
    return dict(n_registered=len(animals), metrics=outcomes, n_with_bounds=len(bounded),
                affected_change_bounds=bounds, bounded_ids=[a["animal_id"] for a in bounded])


def balance(rows):
    # The archived synthetic cohort has one batch. Check that constraint rather than assuming comparability.
    batches = {r["batch_id"] for r in rows}
    if len(batches) > 1:
        raise ValueError("this archived fixture must have a single batch")
    counts = {c: sum(r["condition"] == c for r in rows) for c in GROUPS}
    missing = sorted(c for c, n in counts.items() if not n)
    return dict(status="missing_conditions" if missing else "connected", n_animals=len(rows),
                n_litters=len({a["litter_id"] for a in rows}), by_condition=counts,
                litters_by_condition={c: len({a["litter_id"] for a in rows if a["condition"] == c}) for c in GROUPS},
                batch_by_condition={b: counts for b in batches}, missing_conditions=missing,
                batch_adjusted_identifiable=not missing)

class Ledger:
    def __init__(self):
        self.rows = []
        self.keys = set()
        self.max_error = Q(0)

    def check(self, name, expected, actual):
        if isinstance(expected, (dict, list)) and type(actual) is type(expected):
            if isinstance(expected, dict):
                self.check(name+"/@fields", "|".join(sorted(expected)), "|".join(sorted(actual)))
                keys = sorted(expected.keys() & actual.keys())
            else:
                self.check(name+"/@size", len(expected), len(actual))
                keys = range(min(len(expected), len(actual)))
            for k in keys:
                self.check(f"{name}/{k}", expected[k], actual[k])
            return
        if name in self.keys:
            raise ValueError(f"duplicate check {name}")
        self.keys.add(name)
        error = None
        if type(expected) is Q and type(actual) in (Q, int):
            error = abs(expected-actual)
            self.max_error = max(error, self.max_error)
            ok = error <= TOL
        else:
            ok = type(expected) is type(actual) and expected == actual
        self.rows.append((name, str(expected), str(actual), None if error is None else float(error), ok))


def reconstruct(root, log, problems):
    case = root.name
    def compare(key, expected, actual):
        log.check(f"{case}/{key}", expected, actual)
    roster = table(root/"animals.csv")
    slots = table(root/"schedule.csv")
    samples = table(root/"samples.csv")
    for s in samples:
        s["component"] = s["component"] or None
    for row in slots:
        row["ordinal"] = int(row["ordinal"])
    plan = load(root/"plan.json")
    version = {"beam-plan/1":"1", "beam-plan/2":"2"}[plan["schema"]]
    recorded = load(root.parent/"receipt.json")["source_sha256"]
    for name, code_hash in plan["source_sha256"].items():
        compare("code/"+name, recorded["src/dn_sca_tus/full_network/"+name], code_hash)
    if version == "2":
        compare("manual", hash_file(FOLDER/"agreement_protocol.md"), plan["policy"]["annotation_manual_sha256"])
    plan_hash = hash_file(root/"plan.json")
    manifest = load(root/"inventory.json")
    ids = {r["sample_id"] for r in slots}
    compare("six_synthetic_ids", 6, len(roster))
    compare("slot_count", 24, len(ids))
    compare("assignments", slots, plan["slots"])
    compare("grid", sorted(f"{r['animal_id']}/{p}/{n}" for r in roster for p in PHASES for n in (1, 2)),
            sorted(f"{r['animal_id']}/{r['phase']}/{r['ordinal']}" for r in slots))
    compare("samples", sorted(ids), sorted(r["sample_id"] for r in samples))
    compare("manifest", sorted(ids), sorted(r["sample_id"] for r in manifest["files"]))
    compare("annotations", sorted(ids), sorted(p.stem for p in (root/"annotations").glob("*.json")))
    people = []
    for row in roster:
        person = dict(row)
        person["aliases"] = json.loads(person.pop("aliases_json"))
        compare("origin/"+person["animal_id"], "synthetic", person.pop("evidence_label"))
        people.append(person)
    cohort = dict(animals=people, evidence_label="synthetic")
    compare("cohort_digest", digest(cohort), plan["cohort_sha256"])
    registry_hash = digest(dict(cohort=cohort, samples=samples))
    compare("registry_digest", registry_hash, manifest["registry_sha256"])
    compare("mode", ["pilot", "synthetic_audit", "synthetic"], [plan["split"], plan["action"], plan["origin"]])
    trial_table = []
    for slot in slots:
        ref = slot["sample_id"]
        path = root/"annotations"/(ref+".json")
        doc = load(path)
        compare("version/"+ref, "beam-trial/"+version, doc["schema"])
        if version == "2":
            compare("joint_contact/"+ref, [], [str(pair) for pair in compare_labels(doc) if not pair[-1]])
        person, = [a for a in roster if a["animal_id"] == slot["animal_id"]]
        source, = [s for s in samples if s["sample_id"] == ref]
        pin, = [s for s in manifest["files"] if s["sample_id"] == ref]
        file_hash = hash_file(path)
        compare("input/"+ref, dict(**slot, condition=person["condition"], plan_sha256=plan_hash,
                                   original_sha256=source["original_sha256"], evidence_label="synthetic"),
                {k: doc[k] for k in (*slot, "condition", "plan_sha256", "original_sha256", "evidence_label")})
        compare("sample/"+ref, [slot["animal_id"], slot["unit_id"], "beam_trial", "synthetic", file_hash],
                [source[k] for k in ("animal_id", "unit_id", "modality", "preparation", "source_sha256")])
        compare("pin/"+ref, [slot["animal_id"], slot["unit_id"], "beam", file_hash, path.stat().st_size],
                [pin["animal_id"], pin["unit_id"], pin["role"], pin["file_sha256"], pin["pin"]["size"]])
        problems.extend(dict(case=case, **row) for row in conflicts(doc))
        trial_table.append(trial(doc, plan["policy"], file_hash))
    compare("terminal_support", sorted(STATES), sorted({r["terminal"] for r in trial_table}))
    animals = [individual(a, trial_table) for a in roster]
    measures = tuple(animals[0]["change"])
    summaries = {c: group([r for r in animals if r["condition"] == c], measures) for c in GROUPS}
    designs = {k: balance([a for a in animals if a["change"][k] is not None]) for k in measures}
    contrasts = {"H": {}, "D": {}}
    for prefix in contrasts:
        for k in measures:
            x, y = (summaries[prefix+s]["metrics"][k] for s in ("_TUS", "_sham"))
            contrasts[prefix][k] = dict(n_active=x["n_paired"], n_sham=y["n_paired"],
                active_minus_sham_change=difference(x["mean_paired_change"], y["mean_paired_change"]))
    result = dict(schema="external-beam/"+version, plan_sha256=plan_hash, registry_sha256=registry_hash,
                  source_handoff=dict(schema="source-handoff/1", mode="external_inventory_matched",
                                      independent_origin_verified=False, records=len(slots),
                                      sha256=hash_file(root/"inventory.json")),
                  split="pilot", action="synthetic_audit", declared_origin="synthetic", verified_origin=None,
                  independent_videos_verified=False, blinding_verified=False, biological_validation=False,
                  generated=False, neural_prediction=False, trials=trial_table, animals=animals,
                  by_condition=summaries, n_registered=len(roster), contrasts=contrasts, unit="animal",
                  descriptive_only=True, registered_balance=balance(animals), paired_balance=designs,
                  missing_trial_bounds_inferred=False, causal_effect_estimated=False)
    compare("summary", result, load(root/"summary.json"))
    return result


def check(source, folder, frozen_hash):
    log = Ledger()
    problems = []
    listing = source/"sha256.json"
    if hash_file(listing) != frozen_hash:
        raise ValueError("source archive index does not match pinned digest")
    files = load(listing)
    paths = {p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file() and p != listing}
    log.check("complete_file_list", sorted(files), sorted(paths))
    for key in sorted(files.keys() & paths):
        path = source/key
        log.check("archive/"+key, files[key], dict(bytes=path.stat().st_size, sha256=hash_file(path)))
    source_receipt = load(source/"receipt.json")
    log.check("cases", list(VARIANTS), source_receipt["cases"])
    log.check("declared_source", ["synthetic", 0, False, False, 0],
              [source_receipt[k] for k in ("origin", "animal_count", "biological_validation", "generated_gait", "measured_videos")])
    base, shifted, trimmed = [reconstruct(source/name, log, problems) for name in VARIANTS]
    for label, other in (("translation", shifted), ("omit_fore", trimmed)):
        log.check(label+"/condition", base["by_condition"], other["by_condition"])
        log.check(label+"/contrasts", base["contrasts"], other["contrasts"])
        for a, b in zip(base["trials"], other["trials"]):
            key = label+"/"+a["sample_id"]
            invariant = ("valid_steps", "unjudgeable", "hind_candidates", "affected_steps", "missed_contacts",
                         "slip_events", "slipped_steps", "release_relative_s", "observed_s", "crossing_s",
                         "speed_cm_s", "trajectory", "terminal", *DURATION)
            log.check(key+"/fixed", {k: a[k] for k in invariant}, {k: b[k] for k in invariant})
            if a["observed"]:
                shift = 1000 if label == "translation" else 0
                log.check(key+"/offset", shift, b["end_s"]-a["end_s"])
                log.check(key+"/fore", a["fore_candidates"] if label == "translation" else 0, b["fore_candidates"])
    first = [r for r in base["trials"] if r["phase"] == "pre" and r["condition"] == "H_sham" and r["valid_steps"]]
    group_stats = base["by_condition"]["H_sham"]["metrics"]["affected_fraction"]["pre"]
    examples = dict(equal_mouse=group_stats["mean"], paired_only=group_stats["paired_mean"],
                    pooled_steps=divide(sum(r["affected_steps"] for r in first), sum(r["valid_steps"] for r in first)),
                    pooled_trials=mean([Q(r["affected_steps"], r["valid_steps"]) for r in first]),
                    mean_of_trial_means=mean([mean([Q(r["affected_steps"], r["valid_steps"]) for r in first
                                                 if r["animal_id"] == who]) for who in ("A", "B")]))
    log.check("denominators", dict(equal_mouse=Q(11,20), paired_only=Q(1,10), pooled_steps=Q(2,11),
                                   pooled_trials=Q(2,3), mean_of_trial_means=Q(3,4)), examples)
    log.check("irregular_contact", Q(1,4), first[0]["trajectory"]["LH"]["contact_fraction"])
    log.check("transit", [Q(4), Q(25)], [first[0]["crossing_s"], first[0]["speed_cm_s"]])
    c = base["animals"][2]
    log.check("uncertain", [Q(1,3), Q(2,3)], c["pre"]["affected_bounds"])
    log.check("fully_occluded", [None, [Q(0), Q(1)]], [c["post"]["metrics"]["affected_fraction"], c["post"]["affected_bounds"]])
    with (folder/"checks.csv").open("x", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(("path", "reference", "reported", "absolute_error", "pass"))
        writer.writerows(log.rows)
    save(folder/"consistency.json", dict(screen="visible_no_contact_inside_secure_support",
         conflicts=problems, distinct_baseline_samples=sorted({r["sample_id"] for r in problems if r["case"] == "baseline"}),
         post_hoc_for_beam_01=True, evidence="synthetic", videos=0))
    failed = [row[0] for row in log.rows if not row[-1]]
    coverage = [row.get("comparable_frame_pairs") or 0 for row in base["trials"]]
    save(folder/"receipt.json", dict(context(__file__, listing, FOLDER/"protocol.md", FOLDER/"crosscheck_protocol.md",
                                              FOLDER/"agreement_protocol.md"),
         source="synthetic", archive_sha256=frozen_hash, file_checks=len(files), checks=len(log.rows),
         arithmetic_passed=len(log.rows)-len(failed), failed=failed, max_abs_error=float(log.max_error),
         absolute_tolerance=float(TOL), denominators={k: str(v) for k, v in examples.items()},
         variants=len(VARIANTS), trial_slots_per_variant=len(base["trials"]), measured_videos=0,
         support_conflicts_by_variant={c: sum(r["case"] == c for r in problems) for c in VARIANTS},
         comparable_pairs_baseline=sum(coverage) if base["schema"] == "external-beam/2" else None,
         consistent_under_screen=not problems if sum(coverage) or problems else None,
         full_annotation_validity_verified=False))
    index(folder)
    print(len(log.rows), "arithmetic checks,", len(failed), "failed,", len(problems), "support conflicts across variants")
    if failed:
        print(failed[:12])
        raise SystemExit("arithmetic disagreement")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    options = parser.parse_args()
    check(options.source, fresh(options.output), options.sha256)
