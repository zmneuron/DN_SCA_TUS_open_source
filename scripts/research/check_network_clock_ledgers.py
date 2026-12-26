"""Independent custody readback for the synthetic, sampled and summary-only fixtures.

Never invokes a detector, prediction callback or unblinding API. Recorded identity and
arithmetic are testable. The order in which files were actually viewed is not.
"""
import argparse
import csv
from fractions import Fraction as Q
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import subprocess

from scripts.research.network_artifacts import RESEARCH, ROOT, context, fresh, hash_file, index, save
from scripts.research.network_rescore import verify_inputs
from scripts.research.network_spike_support import require, write_table

BASE = RESEARCH/"cycle_13"
INPUT = {
    "acquisition_ledger_01":"991ce18f87ec11dd13dd737927641e02a9a423db40cc172c98e79c08daa02e2b",
    "acquisition_summary_01":"cb9c19fcbb7f85fed28c612b51da9a139ff0e980150119f5949c6cd042ace9b4",
    "acquisition_wave_check_01":"966b1ba4bad511e9793d187cc7e60fb4aa1ce65fd249242eb6749c21d8426929"}
SPLITS=("held_out","final_confirmatory")
TARGET="firing_rate_hz"


def obj(p):
    return json.loads(p.read_bytes())


def doc(folder,key):
    return obj(folder/(key+".json"))


def digest(data):
    return sha256(json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=False,
                             allow_nan=False).encode()).hexdigest()


def table(folder,key):
    with (folder/(key+".csv")).open(newline="",encoding="utf-8") as stream:
        return list(csv.DictReader(stream,strict=True))


def unique(rows,key):
    res={r[key]:r for r in rows}
    require(len(rows)==len(res), "duplicate "+key)
    return res


def record(people,units,folder,sid):
    sample=units[sid]
    rows=table(folder,sid)
    owner=people[sample["animal_id"]]
    require(hash_file(folder/(sid+".csv"))==sample["source_sha256"] and
            all(all(x[k]==sample[k] for k in ("sample_id","animal_id","unit_id","evidence_label",
                                              "preparation","original_sha256","identity_status"))
                and x["condition"]==owner["condition"] and x["split"]==owner["split"] and
                x["evidence_label"]==x["preparation"]=="synthetic" for x in rows),
            "raw CSV and roster")
    return rows


def source_files(root,packet,report,sampled):
    revision=report["git_base"]
    code=root/"algorithms"
    preprocessing=obj(code/"preprocessing")
    expected="threshold-run-clamp/4" if sampled else "declared-summaries/2"
    require(preprocessing["schema"]==expected and preprocessing["clock"]=="positive_integer_samples_exact_decimal"
            and preprocessing["metadata"]=="exact_decimal","preprocessing scope")
    require(packet["artifacts"]=={name+"_sha256":hash_file(code/name)
            for name in ("code","model","parameters","preprocessing")},"artifact mismatch")
    for name in ("clamp","conditional","measurements","file_access","cohort"):
        key=name+".py"
        path="src/dn_sca_tus/full_network/"+key
        git=sha256(subprocess.check_output(["git","show",revision+":"+path],cwd=ROOT)).hexdigest()
        require(preprocessing["source_files"][key]==report["source_sha256"][path]==git,"Git source "+key)
    script="audit_network_clamp.py" if sampled else "audit_network_conditional.py"
    require(report["command"][0]=="scripts/research/"+script and report["seed"]==packet["seed"]==20261219
            and report["animal_count"]==0 and not report["biological_validation"],"declared command")
    return expected


def input_row(root,sampled,plan,people,units,who,waves):
    sources=root/("summaries" if sampled else "custodian_inputs")
    aggregated={}
    for component, ids in plan["records"][who].items():
        values=[]
        for sid in ids:
            s=units[sid]
            rows=record(people,units,sources,sid)
            require(s["animal_id"]==who and (s["component"] or "passive")==component
                    and all(r["preprocessing_sha256"]==plan["preprocessing_sha256"] for r in rows),
                    "feature assignment")
            attributes=unique(rows,"feature")
            first=rows[0]
            duration=Q(first["duration_ms"])
            hz=Q(first["sampling_rate_hz"])
            count=duration*hz/1000
            require(count.denominator==1 and count>0,"clock")
            if sampled:
                raw=doc(root/"originals",sid)
                require(hash_file(root/"originals"/(sid+".json"))==s["original_sha256"]
                        and raw["animal_id"]==who and raw["component"]==component
                        and Q(str(raw["sampling_rate_hz"]))==hz and Q(str(raw["duration_ms"]))==duration,
                        "sampled clock")
                detected=[e for e in waves if e["recording"]==sid and e["component"]==component]
                require(len(detected)==int(first["event_count"])==2,"events")
                v={"event_rate":len(detected)*hz/count,
                   "mean_abs_charge":sum(Q(e["absolute_pC"]) for e in detected)/len(detected),
                   "mean_abs_peak":sum(abs(Q(e["peak_pA"])) for e in detected)/len(detected)}
            else:
                v={k:Q(r["value"]) for k,r in attributes.items()}
                if component!="passive":
                    require(v["event_rate"]==int(first["event_count"])*1000/duration,"declared frequency")
            values.append(v)
        for key in values[0]:
            aggregated[component+"."+key]=float(median(v[key] for v in values))
    return aggregated


def observation(root,sid,people,units):
    row,=record(people,units,root/"sealed",sid)
    start,stop,ms,rate=(Q(row[key]) for key in ("start_ms","stop_ms","valid_duration_ms","sampling_rate_hz"))
    times=json.loads(row["spike_times_ms_json"],parse_float=Q,parse_int=Q)
    require(row["qc_status"]=="valid" and row["time_unit"]=="ms" and stop-start==ms
            and (ms*rate/1000).denominator==1 and len(times)==int(row["spike_count"])
            and all(start<t<=stop for t in times) and all(a<b for a,b in zip(times,times[1:])),
            "observation clock")
    return float(len(times)*1000/ms)


def review(folder,sampled,waves):
    receipt=doc(folder,"receipt")
    root=folder/"valid" if sampled else folder
    private,=list((root/"private").iterdir())
    ledger=root/"ledger"
    plan=doc(private,"inputs.plan")
    issued=doc(private,"inputs.issued")
    bound=doc(private,"inputs.bound")
    packet=doc(root,"outgoing" if sampled else "outgoing_synthetic")
    response=doc(root,"response" if sampled else "incoming_synthetic")
    version=source_files(root,packet,receipt,sampled)
    joint=doc(ledger,"joint")
    require(digest(plan)==doc(ledger,"inputs.plan")["sha256"]==issued["plan_sha256"]
            ==bound["plan_sha256"]==doc(private,"inputs.opened")["plan_sha256"]
            and digest(issued)==doc(ledger,"inputs.issued")["issued_sha256"]==bound["issued_sha256"]
            and digest(packet)==issued["packet_sha256"]==response["packet_sha256"]
            and digest(response)==bound["response_sha256"]
            and doc(private,"inputs.submitted")=={"issued_sha256":digest(issued),"plan_sha256":digest(plan)}
            and joint==doc(private,"joint") and digest(doc(ledger,"protocol"))==joint["protocol_sha256"]
            and set(joint["splits"])==set(SPLITS),"custody references")
    levels={k:("sampled_clamp_recomputed" if sampled else "summary_only")
            for k in (("EPSC","IPSC") if sampled else ("EPSC","IPSC","passive"))}
    require(all(v["input_verification"]==levels for v in (plan,issued,packet,response,bound))
            and plan["measurement"]["schema"]=="detected-spike-measurement/4"
            and plan["measurement"]["clock"]=="positive_integer_samples_exact_decimal"
            and plan["measurement"]["settings"]["preparation"]=="synthetic"
            and response["artifacts"]==packet["artifacts"] and
            all(plan[k]==v for k,v in packet["artifacts"].items()),"declared verification levels")
    people=unique(table(root,"animals"),"animal_id")
    units=unique(table(root,"samples"),"sample_id")
    require(len(units)==len({(x["animal_id"],x["unit_id"]) for x in units.values()})==(12 if sampled else 24)
            and len({x["original_sha256"] for x in units.values()})==len(units),"unit overlap")
    mapping=issued["mapping"]
    require(len(mapping)==len(people)==len(set(mapping.values()))==4 and set(mapping.values())==set(people)
            and mapping.keys()==packet["rows"].keys()==response["predictions"].keys(),"token mapping")
    result={}
    for token,who in mapping.items():
        expected=input_row(root,sampled,plan,people,units,who,waves)
        row=packet["rows"][token]
        require(expected.keys()==row.keys() and all(abs(row[k]-v)<=1e-12 for k,v in expected.items()),
                "anonymous row")
        y=expected["EPSC.event_rate"]+(0 if sampled else expected["IPSC.event_rate"])
        require(response["predictions"][token]=={TARGET:y},"registered arithmetic")
        sid,=[s for s,r in units.items() if r["animal_id"]==who and r["modality"]=="spontaneous"]
        truth=observation(root,sid,people,units)
        result[who]=dict(mode=version,split=people[who]["split"],owner=who,sample=sid,
                         predicted=y,observed=truth,absolute_error=abs(y-truth))
    for split in SPLITS:
        frozen=doc(ledger,split+".freeze")
        scores=doc(ledger,split+".scores")
        complete=doc(ledger,split+".completion")
        opened=doc(ledger,split+".opened")
        require(digest(frozen)==scores["freeze_sha256"]==complete["freeze_sha256"]==joint["splits"][split]
                ==doc(private,split+".pin")["sha256"] and digest(bound)==frozen["input_receipt_sha256"]
                and digest(joint)==opened["joint_sha256"] and opened["split"]==complete["split"]==split
                and digest(opened)==complete["opened_sha256"] and digest(scores)==complete["scores_sha256"]
                and frozen["measurement"]==plan["measurement"]==scores["measurement"]
                and all((ledger/f"{split}.{n}.json").read_bytes()==(private/f"{split}.{n}.json").read_bytes()
                        for n in ("opened","scores","completion")),"disclosure copy or identity mismatch")
        subset={k:v for k,v in result.items() if v["split"]==split}
        predictions={TARGET:{k:v["predicted"] for k,v in subset.items()}}
        metric=scores["endpoints"][TARGET]
        indexed=unique(metric["animals"],"animal_id")
        mae=sum(v["absolute_error"] for v in subset.values())/len(subset)
        require(frozen["predictions"]==predictions and digest(predictions)==bound["predictions_sha256"][split]
                and len(subset)==2 and indexed.keys()==subset.keys() and metric["mae"]==mae
                and not any(scores[k] for k in ("biological_validation","algorithm_execution_verified",
                    "animal_confirmatory","row_independence_verified","derived_input_lineage_verified")),
                "scoring scope or aggregate")
        for k,v in subset.items():
            r=indexed[k]
            require(r["prediction"]==v["predicted"] and r["observed"]==v["observed"]
                    and r["absolute_error"]==v["absolute_error"] and r["condition"]==people[k]["condition"]
                    and r["unit_status"][0]["sample_id"]==v["sample"],"score identity")
            v["partition_mae"]=mae
    return list(result.values())


def run(out):
    counts={name:verify_inputs(BASE/name,pin) for name,pin in INPUT.items()}
    waves=table(BASE/"acquisition_wave_check_01","events")
    require(len(waves)==16 and doc(BASE/"acquisition_wave_check_01","receipt")["passed"],"verified events")
    checked=[]
    for name,sampled in (("acquisition_ledger_01",True),("acquisition_summary_01",False)):
        checked.extend(review(BASE/name,sampled,waves))
    write_table(out/"scores.csv",checked)
    for case in ("unit","threshold"):
        path=BASE/"acquisition_ledger_01"/case
        root,=list((path/"private").iterdir())
        require({p.name for p in root.iterdir()}=={"inputs.opened.json","inputs.failed.json","inputs.plan.json"}
                and not list((path/"ledger").glob("*.scores.json")) and not (path/"outgoing.json").exists(),
                "bad control released")
    result=dict(passed=True,verified_files=counts,verified_scores=len(checked),verified_splits=4,
                negative_controls=2,events=len(waves),animal_observations=0,acquisition_verified=False,
                ledger_reopened=False,access_order_attested=False,
                scope="Offline synthetic arithmetic, identity and custody record checks only")
    save(out/"receipt.json",dict(context(__file__,BASE/"acquisition_readback_protocol.md",
        *(BASE/name/"sha256.json" for name in INPUT)),**result))
    index(out)
    print(result)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    run(fresh(parser.parse_args().output))
