"""Replay the fixed independent synthetic probes against a new local Git revision."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from network_artifacts import RESEARCH, ROOT, context, fresh, hash_file, index, save

CYCLE=RESEARCH/"cycle_13"
PEER=CYCLE/"replay_binding_peer"


def git(*options):
    return subprocess.check_output(["git",*options],cwd=ROOT)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--rev",default="HEAD")
    args=parser.parse_args()
    out=fresh(args.output)
    rev=git("rev-parse","--verify",args.rev+"^{commit}").decode().strip()
    check=PEER/"check.py"
    expected=next(x.split()[0] for x in (PEER/"SHA256SUMS").read_text().splitlines()
                  if x.endswith("  check.py"))
    if hash_file(check)!=expected:
        raise ValueError("independent check changed")
    with TemporaryDirectory(prefix="dn_replay_confirm_") as tmp:
        root=Path(tmp)
        shutil.copyfile(check,root/"check.py")
        evidence=fresh(out/"evidence")
        (evidence/"commit.txt").write_text(rev+"\n")
        with (PEER/"evidence/source.tsv").open() as src:
            paths={row["path"] for row in csv.DictReader(src,delimiter="\t")}
        paths.update(p for p in git("ls-tree","-r","--name-only",rev,
                     "src/dn_sca_tus/full_network").decode().splitlines() if p.endswith(".py"))
        with (evidence/"source.tsv").open("x",newline="") as sink:
            writer=csv.writer(sink,delimiter="\t",lineterminator="\n")
            writer.writerow(["path","git_blob","bytes","sha256"])
            for p in sorted(paths):
                dest=root/"pinned"/p
                if not dest.resolve().is_relative_to(root/"pinned") or "raw" in dest.parts:
                    raise ValueError("unapproved export")
                blob=git("rev-parse",rev+":"+p).decode().strip()
                payload=git("cat-file","blob",blob)
                dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_bytes(payload)
                writer.writerow([p,blob,len(payload),sha256(payload).hexdigest()])
        shutil.copytree(evidence,root/"evidence")
        with (out/"run.log").open("xb") as f:
            run=subprocess.run([sys.executable,"-I","-B","check.py",str(out.resolve()/"result")],
                               cwd=root,stdout=f,stderr=subprocess.STDOUT)
    status=out/"result/status.json"
    report=json.loads(status.read_text()) if status.is_file() else {}
    passed=(run.returncode==0 and report.get("commit")==rev and report.get("regression_count")==254
            and report.get("regression_failures")==[] and report.get("new_counterexample_cases")==[]
            and report.get("network_runs")==0 and report.get("biological_validation") is False)
    save(out/"receipt.json",{**context(__file__,check,PEER/"SHA256SUMS",CYCLE/"replay_registration_protocol.md"),
        "checked_commit":rev,"checked_files":len(paths),"probe_exit":run.returncode,"passed":passed,
        "scope":"unchanged peer program on a new source pin, operator rerun, no new animal data",
        "old_counterexample_cases":json.loads((PEER/"results/final_02/status.json").read_text())["new_counterexample_cases"]})
    index(out)
    print(report)
    if not passed:
        raise SystemExit(1)


if __name__=="__main__":
    main()
