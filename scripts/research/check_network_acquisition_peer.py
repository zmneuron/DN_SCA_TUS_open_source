"""Reapply the pinned independent clamp checks to an isolated revised Git snapshot.

Only the three internally reviewed, hash-pinned synthetic probes are imported.
The archive's preparatory rerun script is never invoked. No ledger is opened.
"""
import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile

from scripts.research.network_artifacts import ROOT, RESEARCH, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import require

BASE = RESEARCH/"cycle_13"
PACK = BASE/"clamp_clock_peer/clock_569f1218.tar.gz"
EXPECTED = "3b71080d4b4d43409373416bbb343a908e86939ccc30fa5808e24d2f055ce860"
MANIFEST = "7a55dd2f9b88ddf5d13edc1bf2a9a3064b4ca93e1b8c400b5763a9f664000df6"
OLD = "569f1218bdae524dbd5a0bb5d4f664205483de9c"
REVISED = "53b953bb27b50637d7ff9d8deed1ef380a9012f8"
LIB = "src/dn_sca_tus/full_network/"
PROBES = ("probe.py", "morphology.py", "extension.py")
# extension.main expects a broken reference version and uses a mock replacement.
# Keep its original reference and variant functions but measure only the installed implementation.
ADAPTER = """
from itertools import product
from pathlib import Path
import sys
sys.path.insert(0,str(Path.cwd()))
from probe import save, neural
import extension
dest = Path('results')
rows = extension.test_integer()
extra = [extension.test_extra(dest, sign, key) for sign,key in product(
    [1,-1],['gap_island','gap_eq','gap_lt','force_eq','force_gt'])]
save(dest/'grid.json',rows)
save(dest/'variants.json',extra)
print('clocks',len(rows),'variants',len(extra),'native loads',neural._library.cache_info().misses)
assert not neural._library.cache_info().currsize
"""


def digest(data):
    return sha256(data).hexdigest()


def load_archive():
    require(hash_file(PACK) == EXPECTED, "peer archive changed")
    with tarfile.open(PACK,"r:gz") as bundle:
        require(all(f.isfile() and not Path(f.name).is_absolute() and ".." not in Path(f.name).parts
                    for f in bundle.getmembers()), "unexpected archive entry")
        data = {f.name:bundle.extractfile(f).read() for f in bundle.getmembers()}
        require(len(data)==len(bundle.getmembers())==220, "archive inventory")
    require(digest(data["SHA256SUMS"]) == MANIFEST, "archive checksum anchor")
    stated = {p:h for h,p in (r.split("  ",1) for r in data["SHA256SUMS"].decode().splitlines())}
    require(stated == {k:digest(v) for k,v in data.items() if k!="SHA256SUMS"}, "original files")
    require(data["evidence/commit.txt"].decode().strip()==OLD, "original source")
    return data


def put(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as handle:
        handle.write(data)


def source(rev,name):
    return subprocess.check_output(["git","show",rev+":"+name],cwd=ROOT)


def stage(out, data):
    rows=list(csv.DictReader(io.StringIO(data["evidence/source.tsv"].decode()),delimiter="\t"))
    require(len({r["path"] for r in rows})==len(rows)==12, "pinned sources")
    for r in rows:
        raw=source(OLD,r["path"])
        require(raw==data["pinned/"+r["path"]] and digest(raw)==r["sha256"]
                and len(raw)==int(r["bytes"]), "reference bytes")
    names=sorted([r["path"] for r in rows if r["path"].startswith(LIB)]+[LIB+"scalar_control.py"])
    pins={}
    for name in names:
        raw=source(REVISED,name)
        put(out/"pinned"/name, raw)
        pins[name]=digest(raw)
    for script in PROBES:
        put(out/script, data[script])
    return pins


def execute(out):
    runner = ("import runpy,sys;sys.path.insert(0,'.');sys.argv.pop(0);"
              "runpy.run_path(sys.argv[0],run_name='__main__')")
    records=[]
    for name,params in (("probe", [runner,"probe.py","results"]),
                        ("extension", [ADAPTER]), ("morphology",[runner,"morphology.py","results"])):
        cmd = [sys.executable,"-I","-B","-c",*params]
        with (out/(name+".log")).open("xb") as log:
            result = subprocess.run(cmd,cwd=out,stdout=log,stderr=subprocess.STDOUT)
        records.append(dict(name=name,command=cmd,returncode=result.returncode))
        save(out/(name+".command.json"),records[-1])
        print(name,result.returncode,flush=True)
    return records


def compare(folder, data):
    def old(name):
        return json.loads(data["results/"+name+".json"])
    def new(name):
        return json.loads((folder/(name+".json")).read_bytes())
    initial, revised = old("interface"), new("interface")
    a,b = initial["tests"],revised["tests"]
    require(len(a)==37 and a.keys()==b.keys() and not revised["failures"]
            and not revised["backend_calls"] and all(t["accepted"]==t["expected"] for t in b.values()),
            "interface mismatch")
    corrected = sorted(k for k in b if a[k]["accepted"]!=b[k]["accepted"])
    require(corrected==sorted(initial["failures"])==["fraction_6","near_28","near_6"] and
            all(not b[k]["accepted"] and b[k]["rejected_at"]=="Channel" for k in corrected),
            "unexpected changed admission")
    signals=[]
    for k in sorted(a):
        if not b[k]["accepted"]:
            continue
        key="records/"+k+"/audit"
        before,after=old(key),new(key)
        changed={x for x in before if before[x]!=after[x]}
        require(before.keys()==after.keys() and changed=={"source_sha256"}, "signal drift "+k)
        for audit,source_bytes in [(before,data["results/records/"+k+"/A.csv"]),
                                   (after,(folder/"records"/k/"A.csv").read_bytes())]:
            require(digest(source_bytes)==audit["source_sha256"],"summary reference")
        signals.append(dict(key=k,unchanged_fields=len(after)-1,source_before=before["source_sha256"],
                            source_after=after["source_sha256"],events=after["event_count"],
                            original=after["original_sha256"],signal=after["signal_sha256"]))
    require(len(signals)==5, "valid example roster")
    ref,grid=old("grid"),new("grid")
    keys=("precision","ms","hz","oracle")
    require(len(ref)==len(grid)==336 and
            all(all(i[k]==j[k] for k in keys) and j["pinned"]==j["oracle"] for i,j in zip(ref,grid)),
            "arithmetic disagreement")
    errors={p:sum(i["precision"]==p and i["pinned"]!=i["oracle"] for i in ref) for p in (6,28,56)}
    require(errors=={6:45,28:4,56:0},"historical boundary cases")
    for file in ("variants.json","named.json","morphology.json","enumeration.csv"):
        require((folder/file).read_bytes()==data["results/"+file],"differences in "+file)
    form=new("morphology")
    require(form["enumerated"]==24480 and form["named"]==68 and not form["backend_calls"]
            and len(new("variants"))==10 and not form["mismatches"] and not form["named_mismatches"],
            "morphology coverage")
    return dict(interface=len(b),corrected=corrected,unchanged_admission=len(a)-len(corrected),
                unchanged_signals=signals,arithmetic_cases=len(grid),old_mismatches=errors,
                current_mismatches=0,variants=10,morphology=form)


def main(out):
    details=context(__file__,PACK,BASE/"acquisition_clock_protocol.md")
    data=load_archive()
    pins=stage(out,data)
    log=execute(out)
    detail={}
    try:
        require(all(r["returncode"]==0 for r in log),"isolated execution failed")
        detail=compare(out/"results",data)
        require(all(hash_file(out/"pinned"/name)==h for name,h in pins.items()),"isolated source drift")
        require(all((out/file).read_bytes()==data[file] for file in PROBES),"probe drift")
    except Exception as exc:
        detail={"error":str(exc)}
    result=dict(details,reference=OLD,tested=REVISED,tested_sha256=pins,archive_sha256=EXPECTED,
                passed="error" not in detail,data_origin="synthetic",seed=None,
                original_agent_reran_revision=False,original_probe_failures_retained=True,
                scope="Same peer-authored tests, reapplied by maintainer. No biological evidence.",
                **detail)
    save(out/"receipt.json",result)
    index(out)
    print({k:v for k,v in detail.items() if k!="unchanged_signals"})
    return int(not result["passed"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    raise SystemExit(main(fresh(parser.parse_args().output)))
