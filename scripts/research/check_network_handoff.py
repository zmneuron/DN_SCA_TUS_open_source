"""Independent offline checks: parse serialized tables without any custody API or reissue."""
import argparse
import csv
from fractions import Fraction as Q
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save


def load(path):
    return json.loads(path.read_bytes())


def canonical(d):
    return sha256(json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def check(source,folder):
    checked={}; events=[]
    def add(key,flag):
        if key in checked:
            raise ValueError("duplicate check")
        checked[key]=bool(flag)
    for key,record in load(source/"sha256.json").items():
        p=source/key
        add("artifact/"+key,hash_file(p)==record["sha256"] and p.stat().st_size==record["bytes"])
    conflicts={"same_mouse":["fixture-0-0","replica"],"between_splits":["fixture-0-0","fixture-2-0"],
               "flat":["fixture-0-0","fixture-2-0"],"renamed_pair":["fixture-0-0","fixture-1-0"]}
    expected={"decimal":None,"summary":None,"initial_swap":"handoff","after_swap":"identity",
              "stripped":"preprocessing","force":"polarity","unclosed":"right-censored",
              **{k:"waveform" for k in conflicts}}
    add("roster",{p.name for p in source.iterdir() if p.is_dir()}==set(expected))
    for name,error in expected.items():
        case=source/name
        report=load(case/"execution.json")
        opens=report["open_events"]
        roots=list((case/"private").glob("*"))
        root=roots[0] if roots else case/"not-created"
        plan=root/"inputs.plan.json"
        add(name+"/status",report["error"] is None if error is None else error in (report["error"] or ""))
        inventory=load(case/"source_handoff.json")
        roles={"observation":"outcome_files","feature":"feature_files","clamp":"clamp_files"}
        allowed={roles[s["role"]]+"/"+s["sample_id"]:(s["split"] if s["role"]=="observation" else "issue")
                 for s in inventory["files"]}
        add(name+"/permissions",all(phase==allowed.get(k) for phase,k in opens))
        add(name+"/one_read_each",len(opens)==len(set(k for _,k in opens)))
        if name in ("initial_swap","after_swap","stripped"):
            add(name+"/zero_open",not opens)
        if plan.exists():
            add(name+"/handoff",load(plan)["source_handoff"]["sha256"]==hash_file(case/"source_handoff.json"))
        if error:
            add(name+"/locked",not any(k.startswith("outcome_files/") for _,k in opens)
                and not (root/"inputs.issued.json").exists() and not (case/"packet.json").exists()
                and not list((case/"ledger").glob("*.freeze.json")))
            if name in conflicts:
                entry=load(root/"inputs.signal_conflict.json")
                ids=conflicts[name]
                add(name+"/flag",entry["groups"][0]["samples"]==ids and not entry["duplicate_acquisition_proven"]
                    and not entry["automatic_exclusion"] and (root/"inputs.failed.json").is_file())
                files=[case/"originals"/(k+".json") if k!="replica" else case/"replica.json" for k in ids]
                a,b=[json.loads(p.read_bytes(),parse_float=Q,parse_int=Q) for p in files]
                add(name+"/numeric_equality",hash_file(files[0])!=hash_file(files[1]) and
                    all(a[k]==b[k] for k in ("current_pA","sample_index","sampling_rate_hz")))
            if name=="force":
                raw=json.loads((case/"originals/fixture-0-0.json").read_bytes(),parse_float=Q,parse_int=Q)
                drive=abs(raw["command_mV"]-raw["junction_mV"]-raw["reversal_mV"])
                bound=max(map(abs,raw["current_pA"]))*max(raw["series_before_MOhm"],raw["series_after_MOhm"])/1000
                add("force/numeric",drive==Q(1,10) and bound==Q(1,5))
            continue
        packet=load(case/"packet.json")
        issue=load(root/"inputs.issued.json")
        levels={ch:("summary_only" if name=="summary" else "sampled_clamp_recomputed")
                for ch in (("EPSC","IPSC","passive") if name=="summary" else ("EPSC","IPSC"))}
        ledger=case/"ledger"
        add(name+"/packet",canonical(packet)==issue["packet_sha256"] and not packet["algorithm_execution_verified"]
            and packet["verified_origin"] is None and not
            any(word in json.dumps(packet) for word in ("sample_id","CLAMP-","D_TUS","H_sham","BLIND-",
                 "held_out","final_confirmatory","signal_sha256","source_handoff")))
        add(name+"/complete",len(opens)==len(inventory["files"]))
        for k,p in enumerate([plan,root/"inputs.issued.json",case/"packet.json",case/"response.json",
                root/"inputs.bound.json"]+[ledger/(part+"."+phase+".json")
                for part in ("held_out","final_confirmatory") for phase in ("freeze","opened","scores")]):
            add(name+"/level/"+str(k),load(p)["input_verification"]==levels)
        for split in ("held_out","final_confirmatory"):
            score=load(ledger/(split+".scores.json"))
            observed=score["endpoints"]["firing_rate_hz"]["animals"]
            errors=[]
            for row in observed:
                owner=row["animal_id"]
                with (case/"samples.csv").open() as f:
                    sample,=[r for r in csv.DictReader(f) if r["animal_id"]==owner and r["modality"]=="spontaneous"]
                with (case/"sealed"/(sample["sample_id"]+".csv")).open() as f:
                    record,=list(csv.DictReader(f))
                actual=len(json.loads(record["spike_times_ms_json"]))*1000/Q(record["valid_duration_ms"])
                token,=[t for t,v in issue["mapping"].items() if v==owner]
                pred=packet["rows"][token]["EPSC.event_rate"]
                if name=="summary":
                    pred+=packet["rows"][token]["IPSC.event_rate"]
                add(name+"/scored/"+owner,row["observed"]==actual and row["prediction"]==pred)
                errors.append(abs(actual-pred))
            add(name+"/error/"+split,sum(errors)/len(errors)==score["endpoints"]["firing_rate_hz"]["mae"]
                and score["verified_origin"] is None and not score["algorithm_execution_verified"]
                and not score["biological_validation"])
        if name=="summary":
            add("summary/no_originals",not (root/"inputs.clamp.json").exists())
            continue
        audit=load(root/"inputs.clamp.json")
        for p in sorted((case/"originals").glob("*.json")):
            x=json.loads(p.read_bytes(),parse_float=Q,parse_int=Q)
            channel=x["component"]
            n=x["sample_index"].index(0)
            baseline=median(x["current_pA"][:n])
            corrected=[(v-baseline)*(-1 if channel=="EPSC" else 1) for v in x["current_pA"][n:]]
            occupied=[k for k,v in enumerate(corrected) if v>=10]
            charge=sum(corrected[k] for k in occupied)/x["sampling_rate_hz"]
            peak=max(corrected)
            hz=1000/x["duration_ms"]
            token,=[t for t,v in issue["mapping"].items() if v==x["animal_id"]]
            features=packet["rows"][token]
            info=audit["recordings"][p.stem]
            add(p.stem+"/support",occupied==list(range(100,110)) and info["event_count"]==1)
            add(p.stem+"/features",features[channel+".event_rate"]==float(hz)
                and features[channel+".mean_abs_charge"]==float(charge)
                and features[channel+".mean_abs_peak"]==float(peak))
            add(p.stem+"/access",x["series_after_MOhm"]==x["series_before_MOhm"]*Q(6,5)
                and x["command_mV"]-x["junction_mV"]==(Q("-60.2") if channel=="EPSC" else 0))
            events.append(dict(sample=p.stem,channel=channel,baseline_pA=float(baseline),peak_pA=float(peak),
                               event_rate_hz=float(hz),threshold_area_pC=float(charge)))
        ordered=[packet["rows"][k] for k in sorted(issue["mapping"],key=issue["mapping"].get)]
        add("decimal/offsets",ordered[0]==ordered[1] and ordered[2]==ordered[3])
    with (folder/"events.csv").open("x",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(events[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(events)
    failed=[k for k,v in checked.items() if not v]
    save(folder/"receipt.json",dict(context(__file__,source/"sha256.json",RESEARCH/"cycle_08/custody_protocol.md"),
        reviewed_cases=len(expected),checks=checked,passed=sum(checked.values()),count=len(checked),failed=failed,
        file_checks=sum(k.startswith("artifact/") for k in checked),source="synthetic sealed archive after execution"))
    index(folder)
    print("checks",sum(checked.values()),"/",len(checked),"failed",failed)
    if failed:
        raise SystemExit("failed handoff checks")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    check(args.source,fresh(args.output))
