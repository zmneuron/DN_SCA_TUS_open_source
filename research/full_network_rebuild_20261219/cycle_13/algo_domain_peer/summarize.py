"""Verify the saved event traces and give the reader a stable comparison across replays."""
import hashlib,json,sys
from collections import Counter
from pathlib import Path
base=Path(__file__).resolve().parent
job=sys.argv[1]
assert job and Path(job).name==job and job not in (".","..")
def read(item): return json.loads((base/item).read_bytes())
def digest(item): return hashlib.sha256((base/item).read_bytes()).hexdigest()
shadow=read("shadow/control/fresh/fresh.json")
old_ok=[x for x in shadow if x["case"].startswith(("cross_bytes_","manual")) and x["operation"].startswith("open ")]
assert len(old_ok)==3 and all(x["result"]=="ok" for x in old_ok)
index=read(job+"/legacy/index.json")
assert len(index)==len({x["case"] for x in index})==90
report={"shadow_unmodified_d811bc69_opens":old_ok, "source_commit":"dc532fc116c74965e1b10a6f9bb3c7c9bb8e8fff",
        "old_source_commit":"d811bc693d41b112778ab8c58954b2613ea5122c",
        "algorithm_execution_verified":False,"biological_validation":False,"real_sources_used":False}
for rel,expected,blocked,scored in (("legacy/prepare",208,0,0),("legacy/check",90,80,10),("fresh/fresh",224,122,30)):
    file=job+"/"+rel+".json"
    rows=read(file)
    rejected=[x for x in rows if x["result"]!="ok"]
    opened=[x for x in rows if "declared_ephys" in x]
    assert (len(rows),len(rejected),len(opened))==(expected,blocked,scored)
    assert not any(x[k] for x in rejected for k in ("ledger_content_changed","marker_before","marker_after","opens","manual_iterator_reads"))
    if rel=="fresh/fresh":
        assert not any(x[k] for x in rejected for k in ("ledger_exists","custody_exists"))
    if rel=="legacy/check":
        assert {x["case"] for x in rows}=={x["case"] for x in index}
    assert all(x["algorithm_execution_verified"] is False and x["biological_validation"] is False for x in opened)
    report[rel]=dict(sha256=digest(file),operations=len(rows),fixtures=len({x["case"] for x in rows}),
                     opens_while_rejected=sum(len(x["opens"]) for x in rejected),
                     persistent_ledger_differences_while_rejected=sum(x["ledger_content_changed"] for x in rejected),
                     results=Counter(x["result"] for x in rows),rejected_by_operation=Counter(x["operation"] for x in rejected),
                     score_receipts=[{k:x[k] for k in ("case","declared_ephys","algorithm_overlap_with_declared_samples",
                         "preparation_check","measurement_frozen","manual_iterator_reads","opens")} for x in opened])
report["reencoded"]=[]
for proof in sorted((base/job/"fresh").glob("recoded_*/recode.json")):
    p=proof.parent
    result=read(proof)
    assert result["registered"]==digest(p/"train-spontaneous.csv") and result["recoded"]==digest(p/"equivalent.csv")
    assert (p/"train-spontaneous.csv").read_bytes().replace(b"\r\n",b"\n")==(p/"equivalent.csv").read_bytes()
    report["reencoded"].append(dict(case=p.name,**result))
assert len(report["reencoded"])==4
output=base/job/"summary.json"
output.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
print(digest(output),job+" summary")
