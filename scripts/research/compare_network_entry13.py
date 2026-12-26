"""Compare MP smoke outputs to the preceding tagged series. Offline after capture."""
import argparse
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import struct

import numpy as np

import check_network_contact_flow as contact
from scripts.research import check_network_inventory as prior, check_network_entry as endpoint
from scripts.research import network_rescore as proof
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import require, write_table

U = RESEARCH/"cycle_13"
OLD = prior.NEW
ENTRY = U/"entry_01"
CHECK = U/"entry_check_01"
LAT = endpoint.LAT
TRANSPORT = ("command","git_base","source_sha256")
NEW_FIELDS = ("exposure_delivery.event_clock","terminal_projection.full.contact_flow",
              "terminal_projection.window.contact_flow")
read = prior.read


def require_same(a,b,label):
    def structure(x):
        return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
    require(structure(a)==structure(b),label)


def compare_top(name):
    old, now = [read(folder/name) for folder in (OLD,ENTRY)]
    keys = set(TRANSPORT)
    if name == "smoke_receipts.json":
        keys.add("receipts")
    require_same({k:v for k,v in old.items() if k not in keys},
                 {k:v for k,v in now.items() if k not in keys}, "top-level drift "+name)
    return old,now


def check_clock(rec):
    gate = rec["exposure_delivery"]
    step = Fraction(str(rec["dt_ms"]))
    group = "sham" if rec["condition"].endswith("_sham") else (
        "partial_gate" if rec["case"].startswith("partial_gate_") else "legacy_drive")
    geom,pulses = endpoint.gate_plan(group,rec["dt_ms"])
    gids = np.arange(1582,1807,dtype="<i4") if pulses else np.empty(0,dtype="<i4")
    code = sha256(b"physical-ex-events/1\0"+struct.pack("<iQ",0,len(gids))+gids.tobytes())
    for tick,peak in sorted(pulses.items()):
        time = tick*step
        code.update(f"{time.numerator}/{time.denominator}\n".encode("ascii"))
        code.update(struct.pack("<d",peak))
    expected = dict(schema="physical-ex-events/1",mode="neural_step",step_ms=float(step),
                    neural_steps_per_bin=1,physical_event_sha256=code.hexdigest())
    require_same(gate["event_clock"],expected,"physical clock")
    require(gate["pending_events_per_cell"]==geom["pending_events_per_cell"]==int(group=="partial_gate")
            and gate["scheduled_events_per_cell"]==len(pulses)
            and gate["native_injection_count"]==len(gids)*len(pulses),"last event or addresses")
    return dict(case=rec["case"],fixture=group,step_ms=rec["dt_ms"],bins=len(pulses),
                native=len(gids)*len(pulses),pending=geom["pending_events_per_cell"],
                physical_event_sha256=code.hexdigest())


def bodies(old,new):
    trimmed=deepcopy(new)
    for part in ("full","window"):
        trimmed["terminal_projection"][part].pop("contact_flow")
    trimmed["exposure_delivery"].pop("event_clock")
    changes,extras=[],set()
    leaves=prior.fields(old,trimmed,new["case"],changes,extras)
    require(not changes and not extras,"unplanned fields or changed leaves")
    require_same(old,trimmed,"case drift")
    return leaves


def same_arrays(stem,arrays):
    with np.load(OLD/(stem+".npz"),allow_pickle=False) as before, np.load(
            ENTRY/(stem+".npz"),allow_pickle=False) as after:
        require(before.files == after.files,"array roster")
        for key in before.files:
            row=prior.compare_array(stem,key,before[key],after[key])
            require(row["changed_words"]==0 and row["old_sha256"]==row["new_sha256"],"raw array "+key)
            arrays.append(row)
        require(hash_file(ENTRY/(stem+".npz"))==hash_file(OLD/(stem+".npz")),"archive bytes "+stem)
        return after["events"] if stem!="backend" else None


def main(out,entry_pin,check_pin):
    locks={OLD:prior.LOCKS[OLD],prior.CHECK:prior.LOCKS[prior.CHECK],ENTRY:entry_pin,CHECK:check_pin}
    files={str(k.relative_to(RESEARCH)):proof.verify_inputs(k,v) for k,v in locks.items()}
    _,now=compare_top("backend_inventory.json")
    old,smoke=compare_top("smoke_receipts.json")
    seen=read(CHECK/"receipt.json")
    require(seen["engineering_checks"] and seen["source_fingerprint"]==entry_pin
            and seen["source_commit"]==smoke["git_base"]==now["git_base"]
            and (seen["neutral_all_array_matches"],seen["motor_positive_controls"],seen["legacy_event_matches"])
            == (9,18,12) and not seen["calibrated_acoustics"] and not seen["behavioral_prediction"],
            "failed reference checks")
    path_checks={}
    for name in ("pathways","arrivals","checked","pairs","motor"):
        a,b=(p/(name+".csv") for p in (prior.CHECK,CHECK))
        require(a.read_bytes()==b.read_bytes(),"offline tables "+name)
        path_checks[name]=hash_file(a)
    rows=prior.table(CHECK/"arrivals.csv")
    require(len(rows)==len({(r["case"],r["path"]) for r in rows})==900
            and all("full_contact_count" in r and "window_contact_count" in r for r in rows), "path rows")
    _,groups,links,_,_=proof.read_graph()
    degree=np.bincount(links[:,0],minlength=2576)
    arrays,clock,flow=[],[],[]
    same_arrays("backend",arrays)
    leaves=0
    for a,b in zip(old["receipts"],smoke["receipts"],strict=True):
        leaves+=bodies(a,b)
        events=same_arrays(b["case"],arrays)
        clock.append(check_clock(b))
        us=int(round(b["dt_ms"]*1000))
        for part,cut in (("full",0),("window",10000)):
            tally=b["terminal_projection"][part]["contact_flow"]
            row=contact.inspect(events,degree,us,cut//us,20000//us,groups[LAT],m=tally)
            flow.append(dict(case=b["case"],part=part,**row))
    require(len(arrays)==311 and len(clock)==18 and len(flow)==36 and sum(r["pending"] for r in clock)==6,
            "clock or flow population")
    write_table(out/"raw.csv",arrays)
    write_table(out/"clocks.csv",clock)
    write_table(out/"flow.csv",flow)
    summary=dict(verified=True,source_commit=smoke["git_base"],prior_commit=old["git_base"],
        previous_version_same_cases=18,path_windows=2*len(rows),step_default="neural_step",pending_cases=6,raw_arrays=len(arrays),
        raw_values=sum(r["values"] for r in arrays),changed_words=sum(r["changed_words"] for r in arrays),
        prior_leaf_count=leaves,changed_leaves=0,additions=NEW_FIELDS,contact_rows=len(flow),
        max_flow_relative_error=max(r["err_receipt"] for r in flow),identical_offline_tables=path_checks,
        physical_clocks=len(clock),evidence_files=files,entry_pin=entry_pin,check_pin=check_pin,
        simulations_in_check=0,additional_independent_animals=0)
    save(out/"receipt.json",dict(context(__file__,prior.__file__,proof.__file__,endpoint.__file__,
         contact.__file__,contact.flow.__file__,Path(require.__code__.co_filename),U/"maintenance_protocol.md",
         *(k/"sha256.json" for k in locks)),**summary))
    index(out)
    print(summary)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for name in ("entry-pin","check-pin"):
        parser.add_argument("--"+name,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    main(fresh(args.output),args.entry_pin,args.check_pin)
