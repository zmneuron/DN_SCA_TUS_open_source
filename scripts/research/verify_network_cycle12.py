"""Offline validation of the published local aliases at a particular snapshot, with injected errors."""
from __future__ import annotations

import argparse
from copy import deepcopy
import csv
from hashlib import sha256
import json
from pathlib import Path
from operator import getitem
from functools import reduce

BASE = Path(__file__).resolve().parents[2]/"research/full_network_rebuild_20261219"
HERE = BASE/"cycle_12"
RECORD = HERE/"current_01"
LOCK = "efabeb0d8a2c84852a0305989efef9a05a051a206ce77498bef0b0a944c48675"
NAMES = ("backend_inventory","smoke_receipts","mechanism_exchange_receipt","full_network_test_receipt")


def check(x, reason):
    if not x:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def matches(path, stamp):
    check(path.is_relative_to(BASE) and path.resolve()==path and path.is_file() and
          path.stat().st_size==stamp["bytes"] and sha256(path.read_bytes()).hexdigest()==stamp["sha256"],
          "file mismatch "+str(path))


def references(obj):
    if type(obj) is list:
        for member in obj:
            yield from references(member)
    elif type(obj) is dict:
        if set(obj)=={"path","bytes","sha256"}:
            matches(BASE/obj["path"],obj)
            yield obj["path"]
        else:
            for v in obj.values():
                yield from references(v)


def logical(rows):
    inv,smoke,swap,tests = rows
    for r in rows:
        check(r["animal_count"]==0 and r["biological_validation"] is False and
              r["maintenance"]["assembly_base"]==inv["maintenance"]["assembly_base"],"scope")
    check(tests["historical_signed_inhibitory_gate_passed"] is False and tests["counts"]=={"passed":1433}
          and tests["passed"] and tests["historical_assets_verified"],"old direction check or regression scope")
    check(smoke["previous_ports"]["original_port_audit_passed"] is False and
          smoke["previous_ports"]["failed_area_entries"]==30,"prior release failures")
    check(len(smoke["receipts"])==18 and smoke["cross_check"]["neutral_all_array_matches"]==9,"case set")
    for arm in smoke["receipts"]:
        beh = arm["behavior"]
        check(beh["valid_steps"]==0 and beh["incomplete"] and not beh["observed"] and not beh["generated"],
              "missingness")
        check(not arm["exposure_delivery"]["pressure_calibrated"],"dose claim")
        if arm["condition"][0]=="D":
            check((arm["disease_profile"],arm["disease_status"])==("SCA_unspecified","unparameterized_neutral"),
                  "disease identity")
    check(swap["all_conditions_sham"] and not swap["signed_mechanism_inference_allowed"] and
          not swap["acoustic_stimulation"] and not swap["numerical_convergence_certified"],"swap scope")
    v = swap["version_controls"]
    check(v["controls_on_revised_kernel"]==len(v["same_state_version_checks"])==2 and
          v["original_states_by_setting"]==24 and v["complete_four_state_retest"] is False,"partial rerun")
    for group in ("entry_full","entry_window","intact_5s"):
        with (HERE/"inventory_01/windows.csv").open() as stream:
            subset = [p for p in csv.DictReader(stream) if p["category"]==group]
        value = inv["pathway_activity"]["reference"][group]
        check(len(subset)==value["records"],"window count")
        for k,pair in value["limits"].items():
            x = list(map(int,(row[k] for row in subset)))
            check(pair==[min(x),max(x)],"range "+k)
    for p,group in zip(inv["source_table"],inv["populations"],strict=True):
        check(p["generated_body_feedback"] is False and type(p["base_min"]) is float and
              type(p["base_max"]) is float and type(p["units_without_incoming"]) is int and
              all(type(p[k]) is type(v) and p[k]==v for k,v in group.items()),"input types")
    check(sum(p["count"] for p in inv["source_table"])==2576 and
          sum(p["outgoing_addresses"] for p in inv["source_table"])==70876 and
          inv["pathway_activity"]["unused_intact_ids"]==[19,44],"address scope")


def run(aliases):
    check(sha256((RECORD/"sha256.json").read_bytes()).hexdigest()==LOCK,"incorrect frozen index")
    items = read(RECORD/"sha256.json")
    check(set(items)=={k+".json" for k in NAMES}|{"receipt.json"},"entry set")
    for name,metadata in items.items():
        matches(RECORD/name,metadata)
        if aliases and name!="receipt.json":
            matches(BASE/name,metadata)
    rows = [read(RECORD/(k+".json")) for k in NAMES]
    logical(rows)
    links = list(references(rows))
    print("checked pinned entries",len(rows),"links",len(links),"unique",len(set(links)),"aliases",aliases)
    # Field-level errors, independently of the outer immutable hash.
    bad_values = (
        ((0,"source_table",0,"count"),"100"),
        ((0,"source_table",0,"generated_body_feedback"),"False"),
        ((0,"pathway_activity","reference","entry_full","limits","active_paths"),[50,50]),
        ((0,"pathway_activity","unused_intact_ids"),[]),
        ((1,"receipts",1,"behavior","valid_steps"),12),
        ((1,"receipts",1,"exposure_delivery","pressure_calibrated"),True),
        ((1,"receipts",1,"disease_profile"),"SCA3"),
        ((1,"previous_ports","original_port_audit_passed"),True),
        ((2,"version_controls","complete_four_state_retest"),True),
        ((2,"signed_mechanism_inference_allowed"),True),
        ((2,"acoustic_stimulation"),True),
        ((3,"biological_validation"),True),
        ((3,"historical_signed_inhibitory_gate_passed"),True),
    )
    for path,bad in bad_values:
        faulty = deepcopy(rows)
        target = reduce(getitem,path[:-1],faulty)
        check(target[path[-1]]!=bad,"unchanged negative control")
        target[path[-1]] = bad
        try:
            logical(faulty)
        except ValueError as exc:
            print("rejected",path,str(exc))
        else:
            raise ValueError("accepted changed fields "+str(path))
    print("rejected",len(bad_values),"of",len(bad_values))


if __name__=="__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--aliases",action="store_true")
    run(cmd.parse_args().aliases)
