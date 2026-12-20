"""Offline recomputation from raw synthetic rows, without running the packet or scoring APIs."""
from __future__ import annotations

import argparse
import csv
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path

from scripts.research import network_rescore,network_spike_support
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import require,write_table

U = RESEARCH/"cycle_13"
SRC = U/"joint_01"
DIGEST = "68610070a653c09f08203cd1ac62154794d73718c982ca11272414ad98c182e8"


def read(p):
    return json.loads(p.read_bytes())


def one(p):
    with p.open(newline="") as f:
        x, = csv.DictReader(f)
    return x


def canonical(obj):
    return sha256(json.dumps(obj,ensure_ascii=False,separators=(",",":"),sort_keys=True).encode()).hexdigest()


def run(out):
    nfiles = network_rescore.verify_inputs(SRC,DIGEST)
    rows,contrasts = [],[]
    reference = SRC/"per_row_0"
    for mode in ("per_row","pooled"):
        baseline = {}
        for amount in (0,20):
            d = SRC/f"{mode}_{amount}"
            custody, = list((d/"private").iterdir())
            pkt = read(d/"packet.json")
            issued = read(custody/"inputs.issued.json")
            report = read(d/"submitted.json")
            ids = {v:k for k,v in issued["mapping"].items()}
            require(canonical(pkt)==issued["packet_sha256"]==report["packet_sha256"] and
                    canonical(report)==read(custody/"inputs.bound.json")["response_sha256"] and
                    len(ids)==len(pkt["rows"])==4,"binding")
            for k,h in pkt["artifacts"].items():
                require(hash_file(d/"selected_algorithm"/k.removesuffix("_sha256"))==h and
                        h==read(SRC/(mode+"_0")/"packet.json")["artifacts"][k],"changed algorithm")
            for path in sorted((d/"custodian_inputs").glob("*.csv")):
                ref = reference/"custodian_inputs"/path.name
                if amount and path.name in ("source-2-4.csv","source-3-4.csv"):
                    before,after = one(ref),one(path)
                    require(F(after.pop("value"))-F(before.pop("value"))==20 and before==after,"offset")
                else:
                    require(path.read_bytes()==ref.read_bytes(),"non-targeted feature")
            require(len(list((d/"custodian_inputs").glob("*.csv")))==20,"number of feature files")
            resistance,truth = {},{}
            for i in range(4):
                row = one(d/"custodian_inputs"/f"source-{i}-4.csv")
                who = row["animal_id"]
                p = d/"sealed"/f"source-{i}-5.csv"
                require(p.read_bytes()==(reference/"sealed"/p.name).read_bytes(),"changed outcome")
                raw = one(p)
                times = json.loads(raw["spike_times_ms_json"])
                require(float(raw["valid_duration_ms"])==1000 and all(0<t<=1000 for t in times) and
                        len(times)==len(set(times))==int(raw["spike_count"]) and raw["animal_id"]==who,
                        "held outcome")
                truth[who] = len(times)
                resistance[who] = F(row["value"])
                require(float(resistance[who])==pkt["rows"][ids[who]]["passive.input_resistance"],"packet value")
            for split in ("held_out","final_confirmatory"):
                scores = read(d/"ledger"/(split+".scores.json"))
                require(scores==read(custody/(split+".scores.json")) and
                        scores["prediction_type"]=="conditional_on_joint_anonymous_inputs" and
                        scores["row_independence_verified"] is False and scores["biological_validation"] is False,
                        "score scope")
                endpoint = scores["endpoints"]["firing_rate_hz"]
                errors = []
                for item in endpoint["animals"]:
                    who = item["animal_id"]
                    q = resistance[who]/20 if mode=="per_row" else sum(resistance.values())/80
                    require(float(q)==report["predictions"][ids[who]]["firing_rate_hz"]==item["prediction"]
                            and truth[who]==item["observed"],"prediction or outcome")
                    errors.append(abs(q-truth[who]))
                    rows.append(dict(mode=mode,offset=amount,split=split,identity=who,input_MOhm=float(resistance[who]),
                                     expected_fraction=str(q),prediction=float(q),outcome=truth[who]))
                    if not amount:
                        baseline[who] = q
                    else:
                        expected = F(1,2) if mode=="pooled" else int(split=="final_confirmatory")
                        require(q-baseline[who]==expected,"effect drift")
                        contrasts.append(dict(mode=mode,split=split,identity=who,delta_hz=float(expected)))
                require(len(errors)==2 and abs(float(sum(errors)/2)-endpoint["mae"])<1e-14,"equal mouse score")
    require(len(contrasts)==8 and len(rows)==16,"comparison count")
    write_table(out/"rescore.csv",rows)
    write_table(out/"contrasts.csv",contrasts)
    save(out/"receipt.json",dict(context(__file__,network_rescore.__file__,network_spike_support.__file__,
         U/"role_protocol.md",SRC/"sha256.json"),archive_sha256=DIGEST,source_files=nfiles,
         independent_of_application_functions=True,recorded_synthetic_cases=len(rows),contrasts=contrasts,
         raw_outcome_files_identical=True,all_scoring_checks=True,held_row_dependency_possible=True,
         predictor_execution_attested=False,biological_interpretation=False,simulations_executed=0))
    index(out)
    print(nfiles,"inputs",len(rows),"case scores",len(contrasts),"exact contrasts")
    for row in contrasts:
        print(row)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output",type=Path,required=True)
    run(fresh(cli.parse_args().output))
