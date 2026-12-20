"""Check archived blinded-form joins without the intake, generator or scoring code."""
import argparse
from collections import Counter
import csv
from fractions import Fraction
import json
from pathlib import Path

from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save

G = RESEARCH/"cycle_09"
ERRORS = {"identifier":"identifying nested", "other_clip":"mismatched", "wrong_code":"mismatched",
          "lost_precision":"translated exactly", "link_digest":"altered observer",
          "inventory_digest":"altered observer", "code_reuse":"repeated clip", "missing_slot":"incomplete roster",
          "missing_form":"do not match", "swap":"file"}


def load(file):
    return json.loads(file.read_bytes(),parse_float=Fraction)


def verify(source, folder, pinned):
    listing = source/"sha256.json"
    if hash_file(listing) != pinned:
        raise ValueError("archive digest mismatch")
    checks = {}
    inventory = load(listing)
    files = {p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file() and p!=listing}
    checks["complete"] = set(inventory)==files
    for key in sorted(files.intersection(inventory)):
        p = source/key
        checks["file/"+key] = inventory[key] == {"bytes":p.stat().st_size,"sha256":hash_file(p)}
    for case, match in ERRORS.items():
        p = source/case
        checks[case] = (match in load(p/"rejection.json")["error"] and
                         not (p/"summary.json").exists() and not (p/"private").exists())
    signed = []
    for delta in ("0","1000"):
        root=source/delta
        assembly=load(root/"assembly.json")
        links=load(root/"links.json")["assignments"]
        forms=load(root/"returns.json")["forms"]
        stats=load(root/"summary.json")
        with (root/"schedule.csv").open() as f:
            slots={r["sample_id"]:{**r,"ordinal":int(r["ordinal"])} for r in csv.DictReader(f)}
        checks[delta+"/roster"] = (len(slots)==len(links)==8 and len(forms)==6 and
            {l["clip_code"] for l in links if l["clip_code"] is not None} == set(forms) and
            assembly["plan_sha256"] == hash_file(root/"plan.json") == stats["plan_sha256"] and
            assembly["crosswalk_sha256"] == hash_file(root/"links.json") and
            assembly["returns_sha256"] == hash_file(root/"returns.json") and
            not assembly["scored"] and not stats["blinding_verified"] and not stats["biological_validation"])
        checks[delta+"/terminals"] = Counter(r["terminal"] for r in stats["trials"]) == {
            k:1 for k in ("completed","refused","fall","timeout","incomplete","other_failure",
                          "not_collected","technical_failure")}
        for link in links:
            sid=link["sample_id"]
            tag=delta+"/"+sid
            slot=slots[sid]
            file=root/"private"/(sid+".json")
            doc=load(file)
            score,=[r for r in stats["trials"] if r["sample_id"]==sid]
            checks[tag+"/identity"] = (all(doc[k]==v==score[k] for k,v in slot.items()) and
                doc["original_sha256"]==link["original_sha256"] and
                assembly["derived"][sid]==hash_file(file)==score["source_sha256"])
            if link["absent"]:
                checks[tag+"/missing"] = (doc["terminal"]==link["absent"]==score["terminal"]
                    and doc["status_reason"]==link["status_reason"] and not score["observed"]
                    and score["valid_steps"] is None and not any(doc[k] for k in ("steps","frames","intervals")))
                continue
            code=link["clip_code"]
            path=root/"observer"/(code+".json")
            form=load(path)
            checks[tag+"/form"] = (forms[code]["sha256"]==hash_file(path) and form["clip_code"]==code
                 and form["clip_sha256"]==link["clip_sha256"] and
                 all(doc[k]==form[k]==score[k] for k in ("observer_id","blinded","terminal","progress_cm","status_reason")))
            signed.append([delta,sid,form["observer_id"],doc["observer_id"],score["observer_id"]])
            offset=link["clip_origin_s"]
            def normalize(key,x):
                if key=="slip_times_s":
                    return [v-offset for v in x]
                if key.endswith("_s") and x is not None and key!="velocity_cm_s":
                    return x-offset
                return x
            for key in ("release_s","start_s","end_s"):
                checks[tag+"/"+key]=normalize(key,doc[key])==form[key]
            for group in ("steps","frames","intervals"):
                private=doc[group]
                identity=set(slot) if group=="frames" else set()
                if identity:
                    checks[tag+"/frame_ids"]=all(all(r[k]==slot[k] for k in identity) for r in private)
                restored=[{k:normalize(k,v) for k,v in r.items() if k not in identity} for r in private]
                checks[tag+"/"+group]=restored==form[group]
        if delta=="0":
            base=stats
        else:
            checks["translation"]=all(stats[k]==base[k] for k in ("animals","by_condition","paired_balance","contrasts"))
    with (folder/"identities.csv").open("x",newline="") as f:
        writer=csv.writer(f,lineterminator="\n")
        writer.writerow(["shift_s","sample","observer_form","joined","reported"])
        writer.writerows(signed)
    failed=[k for k,v in checks.items() if not v]
    prior=load(source/"receipt.json")
    save(folder/"receipt.json", dict(context(__file__,listing,G/"observer_protocol.md"),
            source="synthetic", source_digest=pinned, files=len(inventory), checks=checks, checked=len(checks),
            passed=sum(checks.values()), failed=failed, prior_failed=prior["failed"],
            real_observers=0, recorded_videos=0, verified_blinding=False))
    index(folder)
    print(len(signed),"observer forms,", len(inventory),"files,", len(checks), "checks, failed",failed)
    if failed:
        raise SystemExit("inconsistent observer joins")


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    verify(args.source,fresh(args.output),args.sha256)
