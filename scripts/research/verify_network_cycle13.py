"""Audit cycle 13 primary entry points directly from original artifacts, including negative controls."""
import argparse
from copy import deepcopy
import csv
from functools import reduce
from hashlib import sha256
import json
from operator import getitem
from pathlib import Path
import subprocess

BASE=Path(__file__).resolve().parents[2]/"research/full_network_rebuild_20261219"
HERE=BASE/"cycle_13"
CURRENT=HERE/"current_02"
HISTORY=HERE/"history"
NAMES=("backend_inventory","smoke_receipts","mechanism_exchange_receipt","full_network_test_receipt")
PIN="13f47a4a246793b30e7a07ec4efdd472ecb75b5993e3fad38e53459240841eb7"
OLD="85b06fac0c583de17893fb6890994951f328300a6fcbe21f7f4a4dd4e1655dd4"
ROOT=BASE.parents[1]


def check(valid,reason):
    if not valid:
        raise ValueError(reason)


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def identical(a,b):
    return json.dumps(a,sort_keys=True,allow_nan=False)==json.dumps(b,sort_keys=True,allow_nan=False)


def matches(p,ref):
    check(p.resolve()==p and p.is_relative_to(BASE) and p.is_file() and "raw" not in p.parts
          and p.stat().st_size==ref["bytes"] and digest(p)==ref["sha256"],"wrong file "+str(p))


def links(obj):
    if type(obj) is list:
        for item in obj:
            yield from links(item)
    if type(obj) is dict:
        if {"path","sha256","bytes"}<=set(obj):
            p=BASE/obj["path"]
            matches(p,obj)
            yield obj["path"]
        else:
            for item in obj.values():
                yield from links(item)


def freeze(aliases):
    check(digest(CURRENT/"sha256.json")==PIN and digest(HISTORY/"SHA256SUMS")==OLD,"wrong release")
    listing=read(CURRENT/"sha256.json")
    check(set(listing)=={k+".json" for k in NAMES}|{"receipt.json"},"entry membership")
    for name,r in listing.items():
        matches(CURRENT/name,r)
        if aliases and name!="receipt.json":
            matches(BASE/name,r)
    for line in (HISTORY/"SHA256SUMS").read_text().splitlines():
        h,name=line.split("  ",1)
        check(digest(HISTORY/name)==h,"history changed")
    bundle=read(CURRENT/"receipt.json")
    paths=set()
    for key in bundle["input_files"]:
        folder=HERE/key
        label=(folder/"sha256.json").relative_to(ROOT).as_posix()
        check(digest(folder/"sha256.json")==bundle["source_sha256"][label],"evidence listing")
        members=read(folder/"sha256.json")
        check(len(members)==bundle["input_files"][key],"count")
        for name,r in members.items():
            matches(folder/name,r)
            paths.add(folder/name)
    revisions={}
    rows=[read(CURRENT/(name+".json")) for name in NAMES]
    for receipt in [bundle,*rows,rows[1]["version_comparison"]]:
        for k,h in receipt["source_sha256"].items():
            key=receipt["git_base"]+":"+k
            if key not in revisions:
                revisions[key]=sha256(subprocess.check_output(["git","show",key],cwd=ROOT)).hexdigest()
            check(revisions[key]==h,"source revision "+key)
    print("pinned aliases",aliases,"revisions and source paths",len(revisions),"indexed files",len(paths))
    return rows


def sources():
    def csv_table(p):
        with p.open(newline="") as f:
            return list(csv.DictReader(f))
    return dict(inventory=read(HERE/"entry_01/backend_inventory.json"),
        smoke=read(HERE/"entry_01/smoke_receipts.json"),
        previous=read(HISTORY/"backend_inventory.json"),
        swap=read(HISTORY/"mechanism_exchange_receipt.json"),
        regression=read(HERE/"regression_01/full_network_test_receipt.json"),
        reference=read(HERE/"entry_compare_01/receipt.json"),clocks=csv_table(HERE/"entry_compare_01/clocks.csv"),
        projection=csv_table(HERE/"entry_compare_01/flow.csv"),
        direction=csv_table(HERE/"fixed_clock_check_01/patterns.csv"),
        roster=read(HERE/"fixed_clock_check_01/lat_gids.json"),
        base=read(CURRENT/"receipt.json")["git_base"])


def logical(rows,source):
    inv,smoke,swap,test=rows
    for row in rows:
        check(row["maintenance"]["cycle"]==13 and row["animal_count"]==0 and
              row["biological_validation"] is False and row["maintenance"]["assembly_base"]==source["base"],
              "evidence scope")
    check(identical({k:inv[k] for k in source["inventory"]},source["inventory"]),"inventory differs")
    check(identical(inv["pathway_activity"],source["previous"]["pathway_activity"])
          and identical(inv["source_table"],source["previous"]["source_table"]),"address source or data type")
    check(inv["pathway_activity"]["reference"]["entry_full"]["limits"]["active_paths"]==[23,23]
          and inv["dynamic_backend_cells"]==2576 and inv["dynamic_backend_pathways"]==50
          and inv["registered_core_edges"]==46540 and inv["dynamic_backend_edges"]==70876
          and inv["positive_weight_addresses"]==70428 and inv["zero_weight_addresses"]==448
          and len(inv["populations"])==22 and not inv["behavior_model_connected"],"wiring")
    check(identical(smoke["version_comparison"],source["reference"]) and smoke["passed"] is True
          and smoke["independent_check"] is True and smoke["all_computed"] and not smoke["failures"]
          and smoke["previous_ports"]["original_port_audit_passed"] is False
          and smoke["previous_ports"]["failed_area_entries"]==30
          and smoke["cross_check"]["neutral_all_array_matches"]==9,"version or historical failures")
    durations={(r["case"],r["part"]):r for r in source["projection"]}
    clocks={r["case"]:r for r in source["clocks"]}
    check(len(smoke["receipts"])==len(clocks)==18 and len(durations)==36,"smoke roster")
    for r in smoke["receipts"]:
        label=r["case"]
        check(label in clocks and label.endswith(r["condition"]) and r["seed"]==20261219,"case")
        d=r["condition"].startswith("D")
        check((r["disease_profile"],r["disease_status"])==(("SCA_unspecified","unparameterized_neutral")
              if d else ("healthy","healthy_reference")),"disease label")
        b=r["behavior"]
        check(b["incomplete"] is True and b["valid_steps"]==0 and not b["observed"] and
              not b["generated"] and not r["behavioral_prediction"],"missing behavior")
        gate=r["exposure_delivery"]
        check(not gate["pressure_calibrated"] and not gate["carrier_resolved"] and
              not gate["biological_validation"] and not r["biological_validation"],"dose")
        check(gate["event_clock"]["physical_event_sha256"]==clocks[label]["physical_event_sha256"]
              and gate["event_clock"]["mode"]=="neural_step" and gate["event_clock"]["step_ms"]==r["dt_ms"]
              and gate["native_injection_count"]==int(clocks[label]["native"])
              and gate["pending_events_per_cell"]==int(clocks[label]["pending"]),"injection clock")
        for part in ("full","window"):
            ledger=r["terminal_projection"][part]["contact_flow"]
            check(all(ledger[k]==int(durations[label,part][k]) for k in
                ("arrived","generated","pending","start_pending","current_arrivals","prewindow_arrivals"))
                and ledger["arrived"]==ledger["generated"]+ledger["start_pending"]-ledger["pending"],"contact flow")
    check(identical({k:smoke[k] for k in source["smoke"] if k!="independent_check"},
                    {k:v for k,v in source["smoke"].items() if k!="independent_check"}),"raw smoke fields")
    intake=smoke["data_interfaces"]
    check(intake["real_animal_observations"]==0 and not intake["acquisition_verified"] and
          not intake["ledger_reopened"] and not intake["real_prediction_validated"] and
          intake["joint_input_rows_can_interact"] and intake["failed_disclosures_checked"]==13,"input access")
    check(identical({k:swap[k] for k in source["swap"] if k!="maintenance"},
                    {k:v for k,v in source["swap"].items() if k!="maintenance"}),"historical exchange changed")
    check(swap["current_version_reruns"]==0 and swap["all_conditions_sham"] and not swap["acoustic_stimulation"]
          and not swap["numerical_convergence_certified"] and not swap["signed_mechanism_inference_allowed"]
          and swap["version_controls"]["controls_on_revised_kernel"]==2,"swap or version boundary")
    arith=swap["contrast_audit"]
    check(not arith["general_sign_safety"] and arith["two_cell_null_false_reversal"]
          and not arith["endpoint_fix_in_snapshot"] and not arith["archived_sign_differences"]
          and not arith["archived_threshold_flags_changed"],"known cancellation failure")
    active=swap["active_route_controls"]
    check((active["settings"],active["original_archives"],active["additional_archives"],active["reused"],
           active["legacy_sham_events_only"])==(6,18,8,10,2) and
          not any(active[k] for k in ("pressure_calibrated","biological_validation","causal_identification",
                                      "numerical_convergence")) and
          active["common_gids_across_both_clocks"]=={k:len(v["both"]) for k,v in source["roster"].items()},
          "active control scope")
    for name,values in active["fixed_clock"].items():
        flags=[row[name]=="True" for row in source["direction"]]
        check(values["observed"]==flags and values["n_supported"]==sum(flags) and
              values["n_undefined"]==0 and values["stable"]==all(flags),"clock sign pattern")
    check(identical({k:test[k] for k in source["regression"]},source["regression"])
          and test["counts"]=={"passed":2191} and test["test_files"]==76 and test["passed"]
          and test["historical_signed_inhibitory_gate_passed"] is False,"test provenance")


def run(aliases):
    rows=freeze(aliases)
    source=sources()
    logical(rows,source)
    attached=list(links(rows))
    print("local evidence links",len(attached),"unique",len(set(attached)))
    cases=(
        ((0,"source_table",0,"count"),"100"),
        ((0,"dynamic_backend_edges"),46540),
        ((0,"pathway_activity","reference","entry_full","limits","active_paths"),[50,50]),
        ((0,"source_table",0,"generated_body_feedback"),True),
        ((1,"receipts",1,"disease_profile"),"SCA3"),
        ((1,"receipts",1,"behavior","valid_steps"),2),
        ((1,"receipts",2,"exposure_delivery","pressure_calibrated"),True),
        ((1,"receipts",2,"exposure_delivery","event_clock","physical_event_sha256"),"0"*64),
        ((1,"receipts",4,"exposure_delivery","pending_events_per_cell"),0),
        ((1,"receipts",1,"terminal_projection","window","contact_flow","arrived"),30),
        ((1,"receipts",3,"condition"),"H_sham"),
        ((1,"previous_ports","original_port_audit_passed"),True),
        ((1,"version_comparison","changed_words"),1),
        ((1,"data_interfaces","ledger_reopened"),True),
        ((1,"data_interfaces","real_prediction_validated"),True),
        ((1,"data_interfaces","joint_input_rows_can_interact"),False),
        ((2,"settings",0,"solver"),"exponential_midpoint"),
        ((2,"version_controls","complete_four_state_retest"),True),
        ((2,"signed_mechanism_inference_allowed"),True),
        ((2,"all_conditions_sham"),False),
        ((2,"acoustic_stimulation"),True),
        ((2,"current_version_reruns"),24),
        ((2,"active_route_controls","fixed_clock","direct_pattern","n_supported"),6),
        ((2,"active_route_controls","common_gids_across_both_clocks","mf"),89),
        ((2,"active_route_controls","causal_identification"),True),
        ((2,"contrast_audit","general_sign_safety"),True),
        ((2,"contrast_audit","endpoint_fix_in_snapshot"),True),
        ((3,"animal_count"),6),
        ((3,"biological_validation"),True),
        ((3,"historical_signed_inhibitory_gate_passed"),True),
        ((3,"counts","passed"),2192),
        ((3,"maintenance","assembly_base"),"0"*40),
        ((0,"supporting",0,"sha256"),"0"*64),
    )
    for path,value in cases:
        candidate=deepcopy(rows)
        target=reduce(getitem,path[:-1],candidate)
        check(target[path[-1]]!=value,"inactive control "+str(path))
        target[path[-1]]=value
        try:
            logical(candidate,source)
            if path[-1]=="sha256":
                list(links(candidate))
        except ValueError as exc:
            print("rejected",path,str(exc))
        else:
            raise ValueError("undetected error "+str(path))
    print("rejected",len(cases),"of",len(cases))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--aliases",action="store_true")
    run(parser.parse_args().aliases)
