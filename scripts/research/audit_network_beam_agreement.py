"""Exhaustive synthetic contact decisions and a separate, offline archive reader."""
import argparse
from collections import Counter
import csv
from fractions import Fraction as Q
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile

from scripts.research.network_artifacts import RESEARCH, fresh, index, context, save, hash_file

G = RESEARCH / "cycle_09"
TABLE = (("K", "H_sham", ("completed:C", "completed:S", "fall:M", "incomplete:X")),)
CASES = ("secure", "slip", "miss")


def grid():
    tol, eps = Q(".005"), Q(".000001")
    for n, kind in enumerate(CASES):
        if kind == "miss":
            left, right = -tol, tol
        else:
            left, right = Q(".01")+tol, Q(".2" if kind == "secure" else ".1")-tol
        offsets = [left-eps, left, left+eps, (right+left)/2, right-eps, right, right+eps]
        for slot, t in enumerate(offsets):
            for observed in (0, 1):
                yield f"{kind}-{slot}-{observed}", n, t, observed, "LH"
        for mode in ("other", "invisible", "absent"):
            value = int(kind == "miss") if mode != "invisible" else None
            foot = {"other":"RH", "absent":None, "invisible":"LH"}[mode]
            yield f"{kind}-{mode}", n, offsets[3], value, foot


def collect(folder):
    from dn_sca_tus.full_network.beam import evaluate_beam
    from scripts.research.audit_network_beam import fixture
    counts = Counter()
    with zipfile.ZipFile(folder/"sources.zip", mode="x", compression=zipfile.ZIP_DEFLATED) as archive:
        for shift in (0, 1000):
            for key, trial, t, value, foot in grid():
                name = f"{shift}/{key}"
                def edit(i, doc):
                    reference = doc["frames"][0]
                    doc["frames"] = []
                    if i != trial or foot is None:
                        return
                    reference.update(limb=foot, time_s=float(doc["start_s"]+t), contact=value)
                    if value is None:
                        reference.update(velocity_cm_s=None, position_cm=None, missing_reason="blocked")
                    doc["frames"].append(reference)
                with tempfile.TemporaryDirectory(prefix="dn_beam_qa_") as location:
                    root = Path(location)
                    try:
                        reg, opts = fixture(root, table=TABLE, edit=edit, shift=shift, front=False)
                        try:
                            report = evaluate_beam(reg, **opts)
                        except ValueError as exc:
                            save(root/"rejection.json", {"error":str(exc)})
                            counts["refused"] += 1
                        else:
                            save(root/"summary.json", report)
                            counts["scored"] += 1
                    finally:
                        for p in sorted(root.rglob("*")):
                            if p.is_file():
                                archive.write(p, name+"/"+p.relative_to(root).as_posix())
    save(folder/"receipt.json", dict(context(__file__, G/"joint_grid.md", G/"agreement_protocol.md",
         Path(__file__).with_name("audit_network_beam.py"), Path(__file__).with_name("audit_network_conditional.py")),
         source="synthetic", measured_videos=0, cases=dict(counts), seed=None, directions_evaluated=False))
    print(dict(counts))
    index(folder)


def verify(source, folder, pinned):
    from scripts.research.check_network_beam import compare_labels
    listing = source/"sha256.json"
    if hash_file(listing) != pinned:
        raise ValueError("archive digest disagreement")
    record = json.loads(listing.read_bytes())
    if any(v["sha256"] != hash_file(source/k) or v["bytes"] != (source/k).stat().st_size for k, v in record.items()):
        raise ValueError("changed evidence")
    checks = {}
    matrix = []
    results = {}
    with zipfile.ZipFile(source/"sources.zip") as z:
        keys = sorted({x.rsplit("/",1)[0] for x in z.namelist() if x.endswith("/plan.json")})
        checks["unique"] = len(z.namelist()) == len(set(z.namelist())) and len(keys) == 102 and z.testzip() is None
        for prefix in keys:
            shift, name = prefix.split("/")
            def read(rel):
                return json.loads(z.read(prefix+"/"+rel), parse_float=Q)
            plan = read("plan.json")
            inventory = read("inventory.json")
            checks[prefix+"/schedule"] = len(inventory["files"]) == len(plan["slots"]) == 4
            expected = []
            bad = []
            for slot in plan["slots"]:
                sid = slot["sample_id"]
                path = "annotations/"+sid+".json"
                doc = read(path)
                row, = [r for r in inventory["files"] if r["sample_id"] == sid]
                checks[prefix+"/"+sid] = (hashlib.sha256(z.read(prefix+"/"+path)).hexdigest() == row["file_sha256"]
                    and hashlib.sha256(z.read(prefix+"/plan.json")).hexdigest() == doc["plan_sha256"]
                    and all(doc[k] == v for k, v in slot.items()))
                pairs = compare_labels(doc)
                expected.append(len(pairs))
                bad.extend(f"{sid}: contact conflict for LH step {s} and frame {f}" for s, f, ok in pairs if not ok)
            scored = prefix+"/summary.json" in z.namelist()
            denied = prefix+"/rejection.json" in z.namelist()
            ok = (scored != denied) and (denied == bool(bad))
            if denied:
                err = read("rejection.json")["error"]
                ok &= len(bad) == 1 and err.startswith(bad[0])
            if scored:
                r = read("summary.json")
                a, = r["animals"]
                ok &= (len(r["trials"]) == 4 and [x["comparable_frame_pairs"] for x in r["trials"]] == expected
                       and a["pre"]["metrics"]["affected_fraction"] == Q(1,2)
                       and a["post"]["metrics"]["affected_fraction"] == 1
                       and a["post"]["affected_bounds"] == [Q(1,2),1]
                       and a["affected_change_bounds"] == [0,Q(1,2)]
                       and not any(r[k] for k in ("generated", "neural_prediction", "biological_validation",
                                                   "independent_videos_verified")))
            checks[prefix+"/decision"] = ok
            decision = "refused" if denied else ("compared" if sum(expected) else "no_pair")
            results[int(shift), name] = decision
            matrix.append([shift, name, sum(expected), bool(bad), decision, ok])
    counts = {}
    for shift in (0, 1000):
        tally = Counter(v for (offset, _),v in results.items() if offset == shift)
        counts[shift] = dict(tally)
        checks[f"matrix/{shift}"] = tally == {"refused":11, "compared":11, "no_pair":29}
    a,b = ({name:v for (offset,name), v in results.items() if offset == shift} for shift in (0,1000))
    checks["translation"] = a == b
    with (folder/"matrix.csv").open("x",newline="") as f:
        writer = csv.writer(f,lineterminator="\n")
        writer.writerow(["shift_s","case","eligible_pairs","conflict","reported","pass"])
        writer.writerows(matrix)
    failed = [k for k, v in checks.items() if not v]
    save(folder/"receipt.json",dict(context(__file__, listing, G/"joint_grid.md", G/"agreement_protocol.md",
              Path(__file__).with_name("check_network_beam.py")), source="synthetic", measured_videos=0,
              checked=len(checks), passed=sum(checks.values()), failed=failed, by_offset=counts,
              source_digest=pinned, decisions=checks))
    index(folder)
    print(len(checks), "checks,", counts, "failed", failed[:10])
    if failed:
        raise SystemExit("failed joint annotation checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.source is None:
        collect(fresh(args.output))
    else:
        verify(args.source, fresh(args.output), args.sha256)
