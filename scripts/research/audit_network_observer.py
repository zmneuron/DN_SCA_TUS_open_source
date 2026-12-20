"""Construct synthetic masked forms without touching any animal or video.

All code-like identifiers below are deterministic fixture tokens. In a real study
the custodian generates independent random codes and verifies the original clips.
"""
import argparse
from dataclasses import asdict
from fractions import Fraction as Q
import hashlib
import json
from pathlib import Path

from dn_sca_tus.full_network import beam_intake as intake
from dn_sca_tus.full_network.beam import (SCHEDULE_HEADER, TrialSlot, freeze_beam_plan, read_schedule,
                                         evaluate_beam)
from dn_sca_tus.full_network.cohort import Animal, Cohort
from dn_sca_tus.full_network.file_access import SourceHandoff, handoff_bytes
from dn_sca_tus.full_network.measurements import ANIMAL_HEADER, SAMPLE_HEADER, load_registry
from scripts.research.audit_network_conditional import csvfile, digest
from scripts.research.audit_network_beam import document, policy
from scripts.research.network_artifacts import RESEARCH, ROOT, fresh, context, hash_file, index, save

G = RESEARCH/"cycle_09"
TEMPLATES = ROOT/"models/full_network/animal_data_templates"
CASES = (
    ("controlled_ID_A","H_sham",("completed:S", "refused:", "fall:CM", "not_collected:")),
    ("controlled_ID_B","D_sham",("timeout:M", "incomplete:X", "other_failure:S", "technical_failure:")),
)


def retain(content):
    return SourceHandoff(content, hashlib.sha256(content).hexdigest())


def local(doc, code, clip):
    form = {k:doc[k] for k in intake.FORM if k in doc}
    form.update(schema="beam-observer/1", clip_code=code, clip_sha256=clip)
    origin = doc["release_s"]
    def relative(x):
        return None if x is None else float(Q(str(x))-origin)
    for field in ("release_s","start_s","end_s"):
        form[field] = relative(form[field])
    for step in form["steps"]:
        for field in ("attempt_s","contact_s","off_s"):
            step[field] = relative(step[field])
        step["slip_times_s"] = [relative(t) for t in step["slip_times_s"]]
    for span in form["intervals"]:
        for field in ("start_s","stop_s"):
            span[field] = relative(span[field])
    form["frames"] = [{**{k:r[k] for k in sorted(intake.LOCAL_FRAME)}, "time_s": relative(r["time_s"])}
                      for r in doc["frames"]]
    return form


def prepare(root, *, shift=0, change_form=None, change_links=None):
    group = Cohort(tuple(Animal(a,"litter-"+a,"pilot",c,"acquisition-1") for a,c,_ in CASES))
    csvfile(root/"animals.csv", ANIMAL_HEADER, [{**{k:v for k,v in asdict(a).items() if k!="aliases"},
            "evidence_label":"synthetic","aliases_json":"[]"} for a in group.animals])
    slots = [TrialSlot(name, f"{name}-{stage}-{n}", f"attempt-{stage}-{n}", stage,n)
             for name,_,_ in CASES for stage in ("pre","post") for n in (1,2)]
    csvfile(root/"schedule.csv", SCHEDULE_HEADER, [asdict(s) for s in slots])
    save(root/"policy.json", asdict(policy()))
    plan_hash = freeze_beam_plan(root/"plan.json", group, intake.read_policy(root/"policy.json"),
                                 read_schedule(root/"schedule.csv"), split="pilot", action="synthetic_audit")
    links, paths, truth = [], {}, {}
    forms = fresh(root/"observer")
    for i,slot in enumerate(slots):
        owner = group.resolve(slot.animal_id)
        row = document(CASES[i//4][2][i%4], slot, owner, plan_hash, shift, True)
        if row["observer_id"] is not None:
            row["observer_id"] = "reader-7"
        truth[slot.sample_id] = json.loads(json.dumps(row))
        link = {k:row[k] for k in ("original_sha256","sample_id","identity_status")}
        if row["terminal"] in ("technical_failure", "not_collected"):
            link.update(dict.fromkeys(sorted(intake.CLIP)))
            link.update(absent=row["terminal"], status_reason=row["status_reason"])
        else:
            code = digest("synthetic code "+str(i))[:32]
            clip = digest("synthetic masked clip "+str(i))
            link.update(clip_code=code, clip_sha256=clip, clip_origin_s=row["release_s"],
                        status_reason=None, absent=None)
            link.update({k:row[k] for k in ("sync_error_s","clock_id","intervention_start_s","intervention_stop_s")})
            form = local(row,code,clip)
            if change_form:
                change_form(i,form)
            paths[code] = forms/(code+".json")
            save(paths[code],form)
        links.append(link)
    if change_links:
        change_links(links)
    save(root/"links.json", dict(schema="beam-crosswalk/1", plan_sha256=plan_hash, assignments=links))
    manifest = intake.return_inventory(paths, {k:hash_file(p) for k,p in paths.items()})
    with (root/"returns.json").open("xb") as f:
        f.write(manifest)
    return group, dict(plan=intake.read_plan(root/"plan.json",plan_hash), plan_sha256=plan_hash,
                       crosswalk=retain((root/"links.json").read_bytes()), form_files=paths,
                       returns=retain(manifest)), truth


def complete(root, group, args):
    assembly = intake.assemble_forms(group, **args)
    folder = fresh(root/"private")
    doc_paths = {}
    for sid, document_bytes in assembly.documents.items():
        path = folder/(sid+".json")
        with path.open("xb") as f:
            f.write(document_bytes)
        doc_paths[sid] = path
    save(root/"assembly.json", assembly.audit)
    csvfile(root/"samples.csv", SAMPLE_HEADER, [asdict(s) for s in assembly.samples])
    reg = load_registry(root/"animals.csv",root/"samples.csv",evidence_label="synthetic")
    inventory = handoff_bytes(reg, beam_files=doc_paths)
    with (root/"inventory.json").open("xb") as f:
        f.write(inventory)
    report = evaluate_beam(reg, plan=args["plan"], plan_sha256=args["plan_sha256"],
                           files=doc_paths, handoff=retain(inventory))
    save(root/"summary.json",report)
    return assembly, report

def audit(folder):
    checks = {}
    for delta in (0, 1000):
        group_dir = fresh(folder/str(delta))
        group, args, truth = prepare(group_dir, shift=delta)
        result, summary = complete(group_dir, group, args)
        for key, target in truth.items():
            checks[f"source/{delta}/{key}"] = json.loads(result.documents[key]) == target
        checks[f"missing/{delta}"] = (result.audit["n_forms"] == 6 and len(summary["trials"]) == 8
                                      and all(a["post"]["n_missing"] == 1 for a in summary["animals"]))
        checks[f"metadata/{delta}"] = not any(summary[k] for k in
            ("blinding_verified", "independent_videos_verified", "generated", "biological_validation"))
        block = ("controlled_ID","H_sham","D_sham","pilot","acquisition-1","intervention_","pre-","post-",
                 "animal_id","unit_id","sample_id","original_sha256","ordinal","phase","plan_sha256","clock_id")
        for code, file in args["form_files"].items():
            raw = file.read_text()
            checks[f"fields/{delta}/{code}"] = not any(word in raw for word in block)
        if not delta:
            base = summary
        else:
            for k in ("animals", "contrasts", "by_condition", "paired_balance"):
                checks[f"equivariance/{k}"] = base[k] == summary[k]
            for a,b in zip(base["trials"], summary["trials"]):
                checks["timing/"+a["sample_id"]] = all(a[k] == b[k] for k in
                    ("release_relative_s", "observed_s", "crossing_s", "trajectory","valid_steps",
                     "affected_steps","slip_events","pause_s","drag_union_s","comparable_frame_pairs"))
    def tamper(kind):
        def edit(i, form):
            if i != 0:
                return
            if kind == "identifier":
                form["frames"][0]["animal_id"]="controlled_ID_A"
            if kind == "other_clip":
                form["clip_sha256"]=digest("synthetic masked clip 1")
            if kind == "wrong_code":
                form["clip_code"]=digest("synthetic code 1")[:32]
            if kind == "lost_precision":
                form["release_s"]=1e-17
        return edit
    for fault in ("identifier","other_clip","wrong_code","lost_precision","link_digest","inventory_digest",
                  "code_reuse","missing_slot","missing_form","swap"):
        case = fresh(folder/fault)
        def edit(rows):
            if fault == "code_reuse":
                rows[2]["clip_code"]=rows[0]["clip_code"]
            if fault == "missing_slot":
                rows.pop()
        group, args, _ = prepare(case, change_form=tamper(fault), change_links=edit)
        if fault == "link_digest":
            args["crosswalk"]=SourceHandoff(args["crosswalk"].content, "0"*64)
        if fault == "inventory_digest":
            args["returns"]=SourceHandoff(args["returns"].content, "0"*64)
        paths = args["form_files"]
        a,b = list(paths)[:2]
        if fault == "missing_form":
            paths.pop(a)
        if fault == "swap":
            paths[a],paths[b]=paths[b],paths[a]
        try:
            intake.assemble_forms(group, **args)
        except ValueError as error:
            save(case/"rejection.json",dict(error=str(error)))
            checks[f"fault/{fault}"] = True
        else:
            checks[f"fault/{fault}"] = False
    failed = [k for k,v in checks.items() if not v]
    receipt = context(__file__, G/"observer_protocol.md", G/"agreement_protocol.md",
                      Path(__file__).with_name("audit_network_beam.py"),
                      Path(__file__).with_name("audit_network_conditional.py"), *TEMPLATES.glob("beam*"))
    save(folder/"receipt.json",dict(receipt, checks=checks, passed=sum(checks.values()), failed=failed,
         seed=None, recorded_videos=0, real_observers=0, source="synthetic", blinding_verified=False))
    index(folder)
    print(sum(checks.values()), "/", len(checks), "failed",failed)
    if failed:
        raise SystemExit("failed masked intake")


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    audit(fresh(p.parse_args().output))
