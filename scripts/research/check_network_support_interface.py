"""Run the current report interface on archived events. No model rerun or parameter selection."""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import cell_endpoints, decompose_cells, interval_support
from dn_sca_tus.full_network.mechanism import describe_readout
from scripts.research import network_rescore as audit, network_spike_support as cv
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import STATES, CONTRASTS, require, write_table

BASE = RESEARCH/"cycle_10"
SOURCES = {
    BASE/"late_01":"8fbd80feac9b6f929c79e4b002a8b186d8958469513c482752455c9310938fe3",
    BASE/"late_check_02":"ba398a7fd11557825c92c3c32217efd0908c0cac1a56fa68dad02b79b276aa35",
}
PEER = BASE/"support_peer"
PLAN = BASE/"support_interface.md"
METRICS = {"CV":"isi_cv","CV2":"cv2"}
LABELS = {f"{code}{step}":(solver,step/1000) for code,solver in
          (("E","euler"),("M","exponential_midpoint")) for step in (100,50,25)}
LAT = "Lat_E_L"
SEED = 202612271


def verify_materials():
    for source, digest in SOURCES.items():
        audit.verify_inputs(source, digest)
    require(hash_file(PEER/"SHA256SUMS")=="073b6f7b4555a3d1a822bbe2b54b626f9d035c0d16a20535bffd3f839a451da5",
            "peer inventory")
    lines = (PEER/"SHA256SUMS").read_text().splitlines()
    for line in lines:
        digest,name=line.split()
        require(hash_file(PEER/name)==digest,"peer evidence changed")
    previous = json.loads((BASE/"late_check_02"/"receipt.json").read_text())
    require(previous["arithmetic_checks"] and previous["source_digest"]==SOURCES[BASE/"late_01"] and
            previous["primary_ms"]==[2000,5000] and previous["seed"]==SEED, "source review missing")
    return len(lines)


def check_earliest_events(events, setting_and_state, dt, group):
    mask=(events[:,1]>=group[0]) & (events[:,1]<=group[-1])
    ticks = {}
    for tick,gid in events[mask].tolist():
        if round(100/dt)<tick<=round(500/dt):
            ticks.setdefault(gid,[]).append(tick)
    return [(setting_and_state,gid,t) for gid,t in ticks.items() if len(t)>=3]


def scalar_for_json(value):
    """Only an undefined in-memory estimate maps to the archived null."""
    if math.isnan(value):
        return None
    require(math.isfinite(value), "infinite endpoint")
    return value


def run(out):
    peer_members=verify_materials()
    graph,groups,_,_,_=audit.read_graph()
    refs = {}
    with (PEER/"main_denominators.csv").open() as f:
        for r in csv.DictReader(f):
            k=(r["setting"],r["k"],METRICS[r["measure"]],r["scope"])
            require(k not in refs,"duplicate peer result")
            refs[k]=r
    checks, signatures, singular, grid, local_rows, used = [], {}, [], {}, [], set()

    def peer_match(label,k,key,scope,denominators,summary):
        identity=(label,k,key,scope)
        require(identity not in used, "repeated peer reference")
        used.add(identity)
        ref=refs[identity]
        for state in STATES:
            require(denominators[state]==int(ref["n_"+state]),"threshold denominator")
        for field in (*STATES,*CONTRASTS):
            checks.append(cv.compare_optional(summary[field],float(ref[field]) if ref[field] else None))

    for label,(m,h) in LABELS.items():
        source=BASE/"late_01"/f"{m}_{round(10000*h)}"
        with gzip.open(source/"exchange.json.gz") as f:
            old=json.load(f)
        states={}
        for state in STATES:
            r=old["state_receipts"][state]
            with np.load(source/f"{state}.npz",allow_pickle=False) as raw:
                events=raw["events"]
            audit.verify_run(r,events,groups,graph,h,2000,5000,m,SEED)
            for i,key in enumerate(("effective_synapses_sha256","effective_cells_sha256")):
                sig=r["graph"][key]
                require(signatures.setdefault((key,state[i]),sig)==sig,"parameter pairing")
            states[state]=cell_endpoints(dict(n_cells=2576,duration_ms=5000,receipt=r,
                                              spike_times=events[:,0]*h,spike_ids=events[:,1]),2000,5000)
            singular.extend(check_earliest_events(events,(label,state),h,groups[LAT]))
        grid[m,h]=states
        single=interval_support({(m,h):states},groups)["populations"]
        prior=decompose_cells(states,groups)
        for pop in groups:
            for key in METRICS.values():
                for sample in ("all","common"):
                    local=prior[pop][key][sample]
                    prev=old["decompositions"][pop][key][sample]
                    require(local["n"]==prev["n"] and local.get("gid_sha256")==prev.get("gid_sha256"),
                            "original readout roster")
                    for field in (*STATES,*CONTRASTS):
                        x=local["readouts"][field] if field in STATES else local[field]
                        y=prev["readouts"][field] if field in STATES else prev[field]
                        checks.append(cv.compare_optional(scalar_for_json(x), y))
                level=single[pop]["levels"]["3"]
                require(level["gid_sha256"]==prior[pop][key]["common"]["gid_sha256"],"single mask")
                if pop==LAT:
                    description=describe_readout(prior,LAT,key,"all",len(groups[LAT]))
                    old_style=prior[LAT][key]["all"]
                    vals={**old_style["readouts"],**{c:old_style[c] for c in CONTRASTS}}
                    peer_match(label,"3",key,"per_state",description["state_denominators"],vals)
                    local_rows.append(dict(label=label,scope="per_state",metric=key,threshold=3,
                                      **{f"n_{s}":description["state_denominators"][s] for s in STATES},
                                      **vals))
                    for k,item in single[pop]["levels"].items():
                        vals=item["settings"][0][key]
                        peer_match(label,k,key,"common4",dict.fromkeys(STATES,item["n_common"]),vals)
                        local_rows.append(dict(label=label,scope="common4",metric=key,threshold=int(k),
                                      **{f"n_{s}":item["n_common"] for s in STATES},**vals))
                    for k in ("11","31"):
                        peer_match(label,k,key,"per_state",{
                            s:int((states[s]["spike_count"][groups[pop]]>=int(k)).sum()) for s in STATES},
                            statewise_threshold(states,groups[pop],key,int(k)))
    require(singular==[(("M100","UU"),1679,[4263,4688,5000])],"early boundary changed")
    joint=interval_support(grid,groups)
    write_table(out/"per_setting.csv",local_rows)
    save(out/"joint.json",joint)
    with (PEER/"window_support.csv").open() as f:
        registered={row["k"]:row for row in csv.DictReader(f)
                    if row["start"]=="2000" and row["stop"]=="5000"}
    by_label={v:k for k,v in LABELS.items()}
    refs_late={}
    with (BASE/"late_check_02"/"lat_windows.csv").open() as f:
        for r in csv.DictReader(f):
            if r["roster"]=="window" and r["start_ms"]=="2000" and r["stop_ms"]=="5000":
                refs_late[r["solver"],float(r["dt_ms"]),r["min_spikes"],r["metric"]]=r
    levels=joint["populations"][LAT]["levels"]
    for k,level in levels.items():
        require(level["gid_sha256"]==registered[k]["gid_sha256"] and
                level["n_common"]==int(registered[k]["shared24"]), "independent roster")
        for r in level["settings"]:
            label=by_label[r["solver"],r["dt_ms"]]
            for key in METRICS.values():
                peer_match(label,k,key,"shared24",dict.fromkeys(STATES,level["n_common"]),r[key])
                ref=refs_late[r["solver"],r["dt_ms"],k,key]
                require(ref["gid_sha256"]==level["gid_sha256"] and int(ref["n_common"])==level["n_common"],
                        "joint audit mask")
                for field in (*STATES,*CONTRASTS):
                    checks.append(cv.compare_optional(r[key][field],float(ref[field])))
    require(len(used)==len(refs)==108,"incomplete independent reference grid")
    risk=joint["populations"][LAT]["screens"]["isi_cv"]["interaction"]
    require(risk["threshold_reversal_in_any_setting"],"threshold reversal not signaled")
    keyrow=next(row for row in local_rows if row["label"]=="E25" and row["scope"]=="common4"
                and row["threshold"]==3 and row["metric"]=="isi_cv")
    jointrow=next(row for row in levels["3"]["settings"] if row["solver"]=="euler" and row["dt_ms"]==.025)
    require(keyrow["delta_intrinsic"]>0>jointrow["isi_cv"]["delta_intrinsic"],"denominator counterexample lost")
    comparison=dict(label="E25",metric="isi_cv",effect="DU-DD",local_n=keyrow["n_DD"],
                    local=keyrow["delta_intrinsic"],joint_n=levels["3"]["n_common"],
                    joint=jointrow["isi_cv"]["delta_intrinsic"])
    write_table(out/"counterexample.csv",[comparison])
    save(out/"receipt.json",dict(context(__file__,audit.__file__,cv.__file__,PLAN,PEER/"SHA256SUMS",
              *(path/"sha256.json" for path in SOURCES)), applied_to="archived_integer_events",
              source_commit=json.loads((BASE/"late_01/receipt.json").read_text())["git_base"],
              files_peer=peer_members, peer_rows=len(used), checks=len(checks), max_scaled_error=max(checks),
              support_report_sha256=hash_file(out/"joint.json"), first_window_exception=singular,
              counterexample=comparison, engineering_checks=True, new_model_runs=0,
              independent_animal_validation=False, signed_convergence_certified=False))
    index(out)
    print(len(checks),max(checks),comparison)


def statewise_threshold(states,ids,metric,threshold):
    values={s:float(np.mean(states[s][metric][ids[states[s]["spike_count"][ids]>=threshold]])) for s in STATES}
    return {**values,**dict(zip(CONTRASTS,cv.contrasts(tuple(values.values()))))}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    run(fresh(p.parse_args().output))
