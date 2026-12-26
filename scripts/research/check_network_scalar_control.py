"""Read raw synthetic scalar-control CSVs, frozen source identities and scoring receipts.

Does not import model, feature, prediction, or disclosure functions. The recorded file
observer verifies staged Python reads only, not the absence of untracked data copies.
"""
import argparse
import csv
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from scripts.research.network_artifacts import RESEARCH, ROOT, context, fresh, hash_file, index, save
from scripts.research.network_rescore import verify_inputs
from scripts.research.network_spike_support import require, write_table

BASE = RESEARCH/"cycle_13"
SOURCE = BASE/"scalar_01"
PIN = "29dc6ada68786a236d617d7d82cb548c9ade5275c82091ef18631623150e1971"
REVISION = "58c9155971466d8d774b700371738b74138237cf"
TARGET = "firing_rate_hz"
SPLITS = ("held_out","final_confirmatory")
SCENARIOS = {"reference":[], "final_only":[2,3], **{f"owner_{i}":[i] for i in range(4)},
             "seed":[], "renamed":[], "labels":[], "median":[]}


def digest(data):
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False,
                             separators=(",", ":")).encode()).hexdigest()


def document(root, name):
    return json.loads((root/(name+".json")).read_bytes())


def table(folder, name):
    with (folder/(name+".csv")).open(newline="",encoding="utf-8") as f:
        return list(csv.DictReader(f))


def unique(rows, key):
    result = {r[key]:r for r in rows}
    require(len(result)==len(rows), "duplicate "+key)
    return result


def sources():
    meta = document(SOURCE,"receipt")
    require(meta["cases"] == SCENARIOS and meta["git_base"]==REVISION and meta["animal_count"]==0
            and not meta["biological_validation"], "run context")
    names = ("conditional.py", "clamp.py", "file_access.py", "measurements.py", "cohort.py", "scalar_control.py")
    h = {}
    for name in names:
        path = "src/dn_sca_tus/full_network/"+name
        h[name] = sha256(subprocess.check_output(["git","show",REVISION+":"+path],cwd=ROOT)).hexdigest()
        require(meta["source_sha256"][path] == h[name], "implementation identity")
    return dict(code_sha256=h.pop("scalar_control.py"),
                preprocessing_sha256=digest(dict(schema="declared-summaries/1",source_files=h,
                   mode="summary_only",acquisition_verified=False,raw_detection_verified=False)),
                model_sha256=digest(dict(schema="synthetic-scalar-control/1",input="passive.input_resistance",
                                         unit="MOhm",output=TARGET,label="arithmetic_only")),
                parameters_sha256=digest(dict(divisor=20,fitted=False)))


def from_csv(folder, case, roster, locks):
    people = unique(table(folder,"animals"),"animal_id")
    samples = unique(table(folder,"samples"),"sample_id")
    expected = {("s"+str(4-i) if case=="renamed" else "BLIND-"+str(i)):i for i in range(4)}
    require(expected == roster["identities"] and people.keys()==expected.keys()
            and roster["offsets"]==SCENARIOS[case], "identity change")
    rows = {}
    for sid, s in samples.items():
        item, = table(folder,sid)
        who = s["animal_id"]
        require(hash_file(folder/(sid+".csv"))==s["source_sha256"] and s["preparation"]=="synthetic"
                and all(item[k]==s[k] for k in ("sample_id","animal_id","unit_id","preparation",
                        "identity_status","evidence_label","original_sha256"))
                and all(item[k]==people[who][k] for k in ("split","condition","evidence_label"))
                and item["evidence_label"]=="synthetic" and s["identity_status"]=="confirmed", "source table")
        rows[sid] = item
    answer = {}
    for who, i in expected.items():
        group = people[who]
        split = SPLITS[i//2]
        cond = ("D_TUS","H_sham")[(i+int(case=="labels"))%2]
        require(group["split"]==split and group["condition"]==cond, "split or label")
        owner = [r for r in rows.values() if r["animal_id"]==who]
        obs, = [r for r in owner if "spike_count" in r]
        features = [r for r in owner if "feature" in r]
        require(len(owner)==len(features)+1 and len({r["unit_id"] for r in owner})==len(owner)
                and all(r["feature"]=="input_resistance" and r["unit"]=="MOhm" and
                        r["preprocessing_sha256"]==locks["preprocessing_sha256"] for r in features),
                "input identities and dimensions")
        values = sorted(Fraction(r["value"]) for r in features)
        x0 = 40+i+20*int(i in SCENARIOS[case])
        require(values == ([x0-10,x0,x0+25] if case=="median" else [x0]), "perturbation")
        x = values[len(values)//2]
        pred = float(Fraction.from_float(float(x))/20)
        times = json.loads(obs["spike_times_ms_json"],parse_float=Fraction,parse_int=Fraction)
        require(obs["qc_status"]=="valid" and obs["time_unit"]=="ms" and obs["start_ms"]=="0"
                and Fraction(obs["stop_ms"])==Fraction(obs["valid_duration_ms"])==1000
                and times==sorted(set(times)) and all(0<t<=1000 for t in times)
                and len(times)==int(obs["spike_count"]), "synthetic reference")
        base, = table(SOURCE/"reference/staged",f"source-{i}-5")
        base.update(animal_id=who,condition=cond)
        require(base==obs,"outcome payload changed")
        answer[who] = dict(ordinal=i,split=split,input_mohm=float(x),prediction=pred,
                           observed=float(len(times)),n_features=len(features),sample_id=obs["sample_id"])
    return answer


def read_control(case, locks, exported, known_tokens):
    folder = SOURCE/case
    ledger = folder/"study"
    private, = (folder/"protected").iterdir()
    recorded = document(folder,"receipt")
    roster = document(folder,"roster")
    clean = from_csv(folder/"staged",case,roster,locks)
    plan = document(private,"inputs.plan")
    issued = document(private,"inputs.issued")
    bound = document(private,"inputs.bound")
    audit = document(private,"inputs.scalar")
    crosswalk = issued["mapping"]
    require(len(crosswalk)==4 and set(crosswalk.values())==clean.keys() and
            not known_tokens.intersection(crosswalk), "ambiguous blind codes")
    known_tokens.update(crosswalk)
    require(plan["execution"]=="synthetic-scalar-control/1" and
            plan["seed"]==roster["seed"]==20261219+int(case=="seed") and not plan["uses"]
            and all(plan[k]==h for k,h in locks.items()), "frozen method")
    require(digest(plan)==recorded["plan_sha256"]==issued["plan_sha256"]==audit["plan_sha256"]
            ==bound["plan_sha256"]==document(ledger,"inputs.plan")["sha256"] and
            digest(issued)==bound["issued_sha256"]==document(ledger,"inputs.issued")["issued_sha256"]
            and digest(audit)==issued["packet_sha256"] and not (ledger/"inputs.scalar.json").exists(),
            "protected links")
    values = {k:clean[who]["input_mohm"] for k,who in crosswalk.items()}
    forecasts = {k:{TARGET:clean[who]["prediction"]} for k,who in crosswalk.items()}
    require(sorted(values.values())==sorted(recorded["inputs"]) and
            digest(values)==issued["processed_input_sha256"] and
            digest({k:dict(x=x,y=forecasts[k][TARGET]) for k,x in values.items()})==digest(audit["rows"]),
            "individual input and result")
    response = dict(schema="conditional-response/2",packet_sha256=digest(audit),seed=plan["seed"],
                    input_verification={"passive":"summary_only"},artifacts=locks,predictions=forecasts)
    require(digest(response)==bound["response_sha256"] and not bound["algorithm_execution_verified"],
            "response identity")
    joint = document(ledger,"joint")
    require(joint==document(private,"joint") and joint["splits"]==recorded["split_digests"] and
            digest(document(ledger,"protocol"))==joint["protocol_sha256"], "joint seal")
    logs = recorded["observed_opens"]
    require(len(logs)==4 and [r["phase"] for r in logs]==[s for s in SPLITS for _ in range(2)]
            and all(r["phase"]==r["split"] for r in logs)
            and sorted((r["source"],r["phase"]) for r in logs)==
                sorted((x["sample_id"]+".csv", x["split"]) for x in clean.values()), "access observer")
    for split in SPLITS:
        sealed = document(ledger,split+".freeze")
        scores = document(ledger,split+".scores")
        opened = document(ledger,split+".opened")
        complete = document(ledger,split+".completion")
        marker = document(private,split+".pin")
        require(digest(sealed)==joint["splits"][split]==marker["sha256"]==scores["freeze_sha256"] and
                sealed["input_receipt_sha256"]==digest(bound) and digest(scores)==complete["scores_sha256"]
                and digest(opened)==complete["opened_sha256"] and
                all((ledger/f"{split}.{k}.json").read_bytes()==(private/f"{split}.{k}.json").read_bytes()
                    for k in ("opened","scores","completion")), "custody copies")
        require(scores["prediction_type"]=="synthetic_arithmetic_control" and
                scores["scalar_control"]["trace_sha256"]==digest(audit) and
                scores["scalar_control"]["scalar_relation_recomputed"] and
                not scores["scalar_control"]["external_packet_released"] and
                not any(scores[k] for k in ("biological_validation","row_independence_verified",
                    "algorithm_execution_verified","derived_input_lineage_verified","animal_confirmatory")),
                "scope")
        subset = {k:v for k,v in clean.items() if v["split"]==split}
        matrix = {TARGET:{w:v["prediction"] for w,v in subset.items()}}
        require(sealed["predictions"]==matrix and digest(matrix)==bound["predictions_sha256"][split],
                "sealed values")
        metric = scores["endpoints"][TARGET]
        owners = unique(metric["animals"],"animal_id")
        mae = sum(abs(Fraction.from_float(v["prediction"])-Fraction.from_float(v["observed"]))
                  for v in subset.values())/len(subset)
        require(len(owners)==len(subset)==metric["n_estimable"]==metric["n_registered"]==2
                and float(mae)==metric["mae"], "equal-identity MAE")
        for who,row in subset.items():
            match = exported.pop((case,row["ordinal"]))
            require(match["split"]==split and float(match["mae"])==float(mae) and
                    all(float(match[k]).hex()==owners[who][k].hex()==row[k].hex()
                        for k in ("observed","prediction")), "raw-to-public prediction")
            row["mae"] = float(mae)
    return {r["ordinal"]:r for r in clean.values()}


def main(out):
    count = verify_inputs(SOURCE,PIN)
    locks = sources()
    exported = {(r["case"],int(r["ordinal"])):r for r in table(SOURCE,"results")}
    require(len(exported)==40,"missing original predictions")
    rows, known_tokens = [], set()
    for case, offsets in SCENARIOS.items():
        values = read_control(case,locks,exported,known_tokens)
        if case=="reference":
            ref = values
        for i,r in sorted(values.items()):
            changed = i in offsets
            require((r["prediction"].hex()!=ref[i]["prediction"].hex())==changed and
                    r["observed"]==ref[i]["observed"], "nonlocal perturbation")
            rows.append(dict(case=case, **r,perturbed=changed,
                             change=r["prediction"]-ref[i]["prediction"]))
        print(case,"verified",len(values),flush=True)
    require(not exported and len(rows)==40 and len(known_tokens)==40,"coverage")
    write_table(out/"comparison.csv",rows)
    status = dict(passed=True, indexed_files=count, synthetic_batches=len(SCENARIOS),
                  synthetic_identities_per_batch=4, raw_predictions=len(rows), split_errors_checked=20,
                  altered=sum(r["perturbed"] for r in rows),
                  unchanged_nonreference=sum(not r["perturbed"] and r["case"]!="reference" for r in rows),
                  early_staged_reads_observed=0, simulated_runs=0, ledger_reopened=False,
                  independent_source_verified=False, algorithm_execution_verified=False,
                  scope="Offline arithmetic and registered Python access log, not physiological validation")
    save(out/"receipt.json",dict(context(__file__,SOURCE/"sha256.json",BASE/"scalar_protocol.md"),
                                 **status, pins=locks, input_revision=REVISION))
    index(out)
    print(status)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    main(fresh(parser.parse_args().output))
