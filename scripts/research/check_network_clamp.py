"""Offline rational threshold/area audit of the synthetic custody run, without detector code."""
import argparse
import csv
from fractions import Fraction as Q
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
from statistics import median
from scripts.research.network_artifacts import context, fresh, hash_file, index, save, RESEARCH

D=RESEARCH/"cycle_07"


def read(path):
    return json.loads(path.read_bytes())


def digest(payload):
    raw=json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
    return sha256(raw).hexdigest()


def events(raw):
    # Fixed test oracle, with no dependency on the detector or its output.
    assert raw["sample_index"]==list(range(-20,10000)) and raw["sampling_rate_hz"]==10000
    values=[Q(str(x)) for x in raw["current_pA"]]
    baseline=median(values[:20])
    trace=[x-baseline for x in values[20:]]
    sign=1 if raw["component"]=="IPSC" else -1
    above=[i for i,x in enumerate(trace) if sign*x>=10]
    table=[]
    for _,items in groupby(enumerate(above),key=lambda pair:pair[1]-pair[0]):
        idx=[i for j,i in items]
        assert len(idx)>=2 and idx[-1]<9999
        area=sum(trace[i] for i in idx)/10
        peak=max(idx,key=lambda i:abs(trace[i]))
        table.append(dict(start_index=idx[0],stop_index=idx[-1]+1,first_peak_index=peak,
            start_ms=idx[0]/10,stop_ms=(idx[-1]+1)/10,peak_pA=float(trace[peak]),
            signed_pA_ms=float(area),absolute_pC=float(abs(area)/1000),sample_sum_pA=float(area*10)))
    return float(baseline),table


def run(data,controls,folder,cache=None):
    folder=fresh(folder)
    checks={}; rows=[]
    if cache:
        c=read(cache)
        for name,original in c["files"].items():
            checks["valid_cache/"+name]=hash_file(data/name)==original
        base=c["git_base"]
    else:
        for name,pin in read(data/"sha256.json").items():
            checks["valid_cache/"+name]=hash_file(data/name)==pin["sha256"]
        base=read(data/"receipt.json")["git_base"]
    for name,pin in read(controls/"sha256.json").items():
        checks["control/"+name]=hash_file(controls/name)==pin["sha256"]
    valid=data/"valid"
    root,=list((valid/"private").iterdir())
    private=read(root/"inputs.clamp.json")
    issue=read(root/"inputs.issued.json")
    packet=read(valid/"outgoing.json")
    plan=read(root/"inputs.plan.json")
    checks["lineage"]=(digest(private)==issue["clamp_audit_sha256"]
        and digest(packet)==private["packet_sha256"]==issue["packet_sha256"]
        and digest(plan)==private["plan_sha256"]==issue["plan_sha256"]
        and hash_file(valid/"algorithms/preprocessing")==packet["artifacts"]["preprocessing_sha256"]
            ==plan["preprocessing_sha256"]==private["preprocessing_sha256"])
    checks["roster"]=len(private["recordings"])==8 and len(packet["rows"])==4
    checks["identity"]=all(word not in json.dumps(packet) for word in (
        "CLAMP-MOUSE","H_sham","D_TUS","held_out","final_confirmatory","original_sha256","sample_index"))
    tokens={v:k for k,v in issue["mapping"].items()}
    for sid,reported in private["recordings"].items():
        path=valid/"originals"/(sid+".json")
        raw=read(path)
        token=tokens[raw["animal_id"]]
        center,table=events(raw)
        component=raw["component"]
        checks[sid+"_files"]=(hash_file(path)==reported["original_sha256"] and
            hash_file(valid/"summaries"/(sid+".csv"))==reported["source_sha256"])
        checks[sid+"_events"]=(len(table)==reported["event_count"]==2
            and digest(reported["events"])==reported["events_sha256"]
            and reported["baseline_pA"]==center and reported["features"]["iei_cv"] is None)
        for j,(event,stored) in enumerate(zip(table,reported["events"])):
            for key,value in event.items():
                err=abs(stored[key]-value)
                checks[f"{sid}_{j}_{key}"]=err <= (0 if key.endswith("index") else 1e-10)
            rows.append(dict(recording=sid,component=component,**event))
        for key,expected in (("event_rate",2.),("mean_abs_charge",.0275),("mean_abs_peak",27.5)):
            checks[sid+"_"+key]=(abs(packet["rows"][token][component+"."+key]-expected)<=1e-10
                                  and abs(reported["features"][key]-expected)<=1e-10)
    checks["collapsed_tails"]=len({digest(v) for v in packet["rows"].values()})==1
    for split in ("held_out","final_confirmatory"):
        r=read(valid/(split+".json"))
        score=r["endpoints"]["firing_rate_hz"]
        checks[split]=(not r["algorithm_execution_verified"] and not r["animal_confirmatory"]
                and r["verified_origin"] is None and not r["biological_validation"]
                and score["mae"]==1. and score["n_estimable"]==2 and all(
                    a["observed"]==3. and a["prediction"]==2. for a in score["animals"]))
    for kind,j in (("threshold",0),("unit",1)):
        negative=controls/kind
        sub,=list((negative/"private").iterdir())
        checks[kind+"_stopped"]=((sub/"inputs.opened.json").exists() and
            (sub/"inputs.failed.json").exists() and not (sub/"inputs.issued.json").exists()
            and not (negative/"outgoing.json").exists())
        for i in (1,3):
            sid=f"fixture-{i}-{j}"
            path=negative/"originals"/(sid+".json")
            with (negative/"summaries"/(sid+".csv")).open() as f:
                report={r["feature"]:float(r["value"]) for r in csv.DictReader(f)}
            checks[kind+sid]=(hash_file(path)==hash_file(valid/"originals"/(sid+".json")) and
                  (report["event_rate"]==1. if j==0 else report["mean_abs_charge"]==27.5))
    with (folder/"events.csv").open("x",newline="") as h:
        out=csv.DictWriter(h,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)
    save(folder/"receipt.json",dict(context(__file__,D/"clamp_protocol.md"),valid_commit=base,
         controls_commit=read(controls/"receipt.json")["git_base"],checks=checks,
         validation_scope="Synthetic rational count, unit, blinding and release replay only",
         acquisition_verified=False,passed=all(checks.values())))
    index(folder)
    print("checks",len(checks),"events",len(rows),"failures",[k for k,v in checks.items() if not v])
    return int(not all(checks.values()))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--controls",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--cache",type=Path)
    a=p.parse_args()
    raise SystemExit(run(a.data,a.controls or a.data,a.output,a.cache))
