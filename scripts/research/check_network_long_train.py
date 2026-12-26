"""Reapply the second reader's numeric checks to the long spike train contract.

The only admission changes are specified in long_train_protocol.md. Preserve the
original independent programs, the explicit differences and both sets of results.
"""
import argparse
from difflib import unified_diff
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
from zipfile import ZIP_DEFLATED, ZipFile

from scripts.research.network_artifacts import ROOT, RESEARCH, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import require

BASE=RESEARCH/"cycle_13"
PEER=BASE/"long_train_peer"
PIN="671251d6c985abccb3bd62b321a15ebb0348e3083b6960dd11c7f5cef34df48a"
BEFORE="3d945b3928fa2b995f8cb4d877cf72c10fa6e84f"
AFTER="4cf5ab21846f689237dea1bc42ced9dab681aae0"
EDITS={
    "probe.py":[('("mixed_numeric_format",True,False)','("mixed_numeric_format",True,True)'),
                ('fields={"compact":a,"standard":b}',
                 'fields={"compact":a,"standard":b,"multiline":json.dumps(values,indent=2)}')],
    "verify.py":[('assert r["accepted"]==(n<=zero["csv_limit"])','assert r["accepted"] is True')]
}


def data(p):
    return json.loads(p.read_bytes())


def put(p,content):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("xb") as stream:
        stream.write(content)


def prepare(scratch,out):
    require(hash_file(PEER/"SHA256SUMS")==PIN,"independent inventory")
    sources={}
    inventory=(PEER/"SHA256SUMS").read_text().splitlines()
    require(len(inventory)==39,"peer coverage")
    for row in inventory:
        expected,name=row.split("  ",1)
        p=PEER/name
        require(not p.is_symlink() and hash_file(p)==expected,"changed peer source "+name)
        if name.startswith("./pinned/"):
            path=name[len("./pinned/"):]
            def git(rev):
                return subprocess.check_output(["git","show",rev+":"+path],cwd=ROOT)
            require(p.read_bytes()==git(BEFORE),"original source")
            value=git(AFTER)
            put(scratch/name,value)
            sources[path]=sha256(value).hexdigest()
    require(len(sources)==10,"missing dependencies")
    patch=[]
    for name,edits in EDITS.items():
        original=(PEER/name).read_text()
        revised=original
        for old,new in edits:
            require(revised.count(old)==1,"probe clause changed")
            revised=revised.replace(old,new)
        patch.extend(unified_diff(original.splitlines(True),revised.splitlines(True),
                                  "peer/"+name,"adapted/"+name))
        put(scratch/name,revised.encode())
    put(out/"adapter.diff","".join(patch).encode())
    return sources


def execute(scratch,out):
    runs=[]
    env=dict(os.environ, TMPDIR=str(scratch), VECLIB_MAXIMUM_THREADS="1", BLIS_NUM_THREADS="1",
             OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",OMP_NUM_THREADS="1",NUMEXPR_NUM_THREADS="1")
    for name in EDITS:
        args=[sys.executable,"-I","-S","-B",name,"results"]
        with (out/(name+".log")).open("xb") as stream:
            rc=subprocess.run(args,cwd=scratch,env=env,stdout=stream,stderr=subprocess.STDOUT).returncode
        runs.append(dict(argv=args,returncode=rc))
        print(name,rc,flush=True)
        if rc:
            break
    save(out/"commands.json",runs)
    require(len(runs)==2 and not any(x["returncode"] for x in runs),"probe failed")


def verify(work,out):
    overview=data(work/"overview.json")
    initial=data(PEER/"stage4/overview.json")
    info=data(work/"format/result.json")
    audit=data(out/"verify.py.log")
    require(overview["numeric_comparisons"]==810 and overview["maximum_abs_error"]<=1e-12
            and overview["synthetic_only"] and not overview["network_called"]
            and overview["coverage_controls"]==2 and overview["negative_controls"]==13,
            "numerical regression")
    require(audit["verified_completed_splits"]==19 and audit["verified_failed_splits"]==13
            and all(bool(v) for v in audit.values()),"disclosure inventory")
    require(set(info["records"])=={"compact","standard","multiline","limit_plus_0","limit_plus_1"}
            and info["csv_limit"]==131072 and info["n_spikes"]==14400,"format coverage")
    hashes=set()
    for key,row in info["records"].items():
        files=work/"format"/key
        hashes.add(hash_file(files/"one.csv"))
        require(row["accepted"] and row["required_estimable"] and not row["second_attempt"]["accepted"]
                and row["files"]==dict(opened=True,failed=False,scores=True,completion=True)
                and row["observed"]==dict(firing_rate_hz=80.,isi_cv=0.,cv2=0.,long_pause_fraction=0.,
                                          long_pause_time_fraction=0.),"format "+key)
        require(data(files/"ledger/held_out.freeze.json")["measurement"]["csv_schema"]
                =="spike-train-csv/2","format contract")
        if key!="multiline":
            require(row["json_chars"]==initial["format_pairs"][key]["length"],"altered fixture")
    require(len(hashes)==5,"non-distinct source bytes")
    old,new=initial["conditional"],overview["conditional"]
    require(len(old)==13 and old.keys()==new.keys() and new["mixed_numeric_format"]["accepted"]
            and [k for k in sorted(old) if old[k]["accepted"]!=new[k]["accepted"]]==["mixed_numeric_format"],
            "unexpected feature acceptance")
    for source in ("overview.json","format/result.json","scores/summary.json","conditional/summary.json"):
        put(out/source,(work/source).read_bytes())
    return dict(formats={k:r["json_chars"] for k,r in info["records"].items()},
                comparisons=overview["numeric_comparisons"],max_error=overview["maximum_abs_error"],
                novel_acceptance=["limit_plus_1","standard","mixed_numeric_format"],
                additional_format="multiline",original_inputs_unchanged=True,
                completed_splits=audit["verified_completed_splits"],
                failed_splits=audit["verified_failed_splits"],retries_rejected=True)


def archive(work,out):
    pack=out/"isolated.zip"
    files={f.relative_to(work).as_posix():f for f in work.rglob("*") if f.is_file()}
    with ZipFile(pack,"x",compression=ZIP_DEFLATED) as z:
        for k,f in sorted(files.items()):
            z.write(f,k)
    with ZipFile(pack) as z:
        require(z.namelist()==sorted(files) and all(sha256(z.read(k)).hexdigest()==hash_file(p)
                for k,p in files.items()),"isolated archive mismatch")
    return len(files)


def run(out):
    meta=context(__file__,BASE/"long_train_protocol.md",PEER/"SHA256SUMS")
    scratch=Path(mkdtemp(prefix="dn_long_train13_"))
    print("preserved scratch",scratch,flush=True)
    result={}
    try:
        result["tested_sources"]=prepare(scratch,out)
        execute(scratch,out)
        result.update(verify(scratch/"results",out))
    except Exception as exc:
        result["error"]=repr(exc)
    result["archived_files"]=archive(scratch,out)
    passed="error" not in result
    save(out/"receipt.json",dict(meta,passed=passed,original=BEFORE,tested=AFTER,
         synthetic=True,ledger_reopened=False,seed=None,role_reran_new_version=False,
         independent_data=False,scope="Adapted peer checks by maintainer on fresh synthetic ledgers",**result))
    index(out)
    print({k:v for k,v in result.items() if k!="tested_sources"})
    return int(not passed)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    raise SystemExit(run(fresh(parser.parse_args().output)))
