"""Eight missing active MP records with the 100 microsecond event list held fixed."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
from functools import partial
import json
from pathlib import Path
import traceback
from types import SimpleNamespace

import numpy as np

import audit_network_route_history as native
from network_artifacts import RESEARCH, SOURCE, context, fresh, hash_file, index, save
from network_rescore import verify_inputs
from network_spike_support import require, gid_digest

BASE = RESEARCH/"cycle_13"
GRID = BASE/"route_grid_01"
PRIOR = BASE/"route_delay_01"
TABLE = BASE/"route_grid_check_01"
LOCKS = {
    GRID:"117e1b92f28ce3595d7f71c428f927a06607e3148981531cc6ab5dcb25b3a5b4",
    PRIOR:"c131f24d693408ef9cc49a75e303d8a47556857916f3ac51c05e1589ea547382",
    TABLE:"7db96fb7951e581dcfff19517f3f787a2d8bc2dacd7e689da16f510533d14ac9",
    RESEARCH/"cycle_02/lat_v2":"2e1b9e5ca4f8eb997997a06b3f76a831532710b74c84eba99630756ce35943ca"}
SOLVERS=("euler","exponential_midpoint")
ARMS=("direct","mf")
TARGETS={"direct":225,"mf":100}
PARAMS=("structure_seed","topology_sha256","effective_synapses_sha256","effective_cells_sha256")
FROZEN=("backend/neural.py","backend/neural_kernel.c","backend/neural_parameters.json",
        "backend/scaffold_edges.npz","manifest_v2.json","spec.py","contract.py","source_ports.py")


def read(path):
    return json.loads(path.read_bytes())


def design():
    for folder,pin in LOCKS.items():
        verify_inputs(folder,pin)
    for meta in (GRID/"receipt.json", PRIOR/"configuration.json"):
        recorded=read(meta)["source_sha256"]
        for name in FROZEN:
            file=SOURCE/name
            require(recorded["src/dn_sca_tus/full_network/"+name]==hash_file(file),"native source mismatch")
    with (TABLE/"sources.csv").open(newline="") as f:
        rows=list(csv.DictReader(f))
    grid={(r["solver"],int(r["step_us"]),r["arm"]):r for r in rows}
    require(len(grid)==len(rows)==18,"reference roster")
    result=[]
    for solver in SOLVERS:
        for us in (100,50,25):
            for arm in ("sham",*ARMS):
                known=grid[solver,us,arm]
                base=grid[solver,100,arm]
                active=us!=100 and arm in ARMS
                tag=f"{solver}_{us:03d}_{arm}"
                result.append(dict(solver=solver,step_us=us,arm=arm,tag=tag,simulate=active,
                    reference=known["path"],coarse=base["path"],pre_sha256=known["pre_sha256"],
                    sham_pre_sha256=grid[solver,us,"sham"]["pre_sha256"],
                    historical_only=known["native_checked"]=="False"))
    require(sum(r["simulate"] for r in result)==8 and sum(r["historical_only"] for r in result)==2,
            "reuse scope")
    return result


def execute(out,row):
    us,solver,arm=row["step_us"],row["solver"],row["arm"]
    require(row["simulate"] and arm in ARMS and us in (25,50) and solver in SOLVERS,"unplanned simulation")
    folder=fresh(out/row["tag"])
    engine=native.FullNetworkRunner(native.build_default_manifest(),seed=native.SEED,mode="MP",
                                       dt_ms=us/1000,exchange_ms=.5,membrane_solver=solver)
    # Preserve the archived per-arm collector. Only add the explicit event bin.
    fixed=SimpleNamespace(run_raw=partial(engine.run_raw,tus_event_step_ms=.1))
    rec,events=native.run_arm(folder,fixed,arm,us/1000,prefix=2000.)
    reference=RESEARCH/row["reference"]
    prior=read(reference/"receipt.json")
    require(all(rec["graph"][k]==prior["graph"][k] for k in PARAMS)
            and rec["numerics"]["membrane_solver"]==solver and rec["condition"]=="D_TUS"
            and rec["disease_status"]=="unparameterized_neutral" and rec["disease_profile"]=="SCA_unspecified"
            and not rec["animal_count"] and not rec["biological_validation"]
            and rec["behavior"]["incomplete"] and rec["behavior"]["valid_steps"]==0,
            "network or evidence differs from reference")
    n=TARGETS[arm]
    gate=rec["exposure_delivery"]
    clock=gate["event_clock"]
    require(gate["exposure"]==prior["exposure_delivery"]["exposure"] and clock["mode"]=="explicit"
            and clock["step_ms"]==.1 and clock["neural_steps_per_bin"]*us==100
            and gate["native_injection_count"]==1200*n and gate["native_queue_verified"]
            and gate["scheduled_events_per_cell"]==1200 and gate["pending_events_per_cell"]==0,
            "event protocol")
    with np.load(folder/"raw.npz",allow_pickle=False) as actual, np.load(
            RESEARCH/row["coarse"]/"raw.npz",allow_pickle=False) as original:
        for name in ("call_serial","call_gid","call_port","call_peak","call_tick"):
            old=original[name]
            if name=="call_tick":
                old=old*(100//us)
            require(old.dtype==actual[name].dtype and np.array_equal(old,actual[name]),"different "+name)
    with np.load(reference/"raw.npz",allow_pickle=False) as control:
        e=control["events"]
    prefix=events[events[:,0]<=2020000//us]
    require(np.array_equal(prefix,e[e[:,0]<=2020000//us])
            and gid_digest(prefix)==row["pre_sha256"]==row["sham_pre_sha256"],"prehistory mismatch")
    return dict(complete=True,events=len(events),spike_sha256=gid_digest(events),prefix=len(prefix),
                calls=gate["native_injection_count"],physical_event_sha256=clock["physical_event_sha256"])


def main(out,workers):
    sources=(__file__,native.__file__,native.EARLY,BASE/"fixed_route_clock_protocol.md",
             BASE/"route_grid_protocol.md",BASE/"route_clock_peer/SHA256SUMS",
             BASE/"logs/event_clock_after_01.txt",BASE/"logs/event_clock_group_01.txt",
             Path(__file__).with_name("network_rescore.py"),Path(__file__).with_name("network_spike_support.py"),
             *(p/"sha256.json" for p in LOCKS))
    inputs=context(*sources)
    config=design()
    save(out/"design.json",dict(inputs,seed=native.SEED,mode="MP",event_step_ms=.1,exchange_ms=.5,
         prefix_ms=2000.,stop_ms=2180.,gate="A",workers=workers,arms=config,expected_new=8))
    results={}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        jobs={pool.submit(execute,out,row):row["tag"] for row in config if row["simulate"]}
        for future in as_completed(jobs):
            tag=jobs[future]
            try:
                result=future.result()
            except Exception:
                result=dict(complete=False,error=traceback.format_exc())
            results[tag]=result
            save(out/(tag+".json"),result)
            print(tag,result.get("complete"),result.get("error","-"),flush=True)
    complete=sum(r["complete"] for r in results.values())
    unchanged=inputs==context(*sources)
    identities={arm:sorted({results[r["tag"]]["physical_event_sha256"] for r in config if r["simulate"]
                and r["arm"]==arm and results[r["tag"]]["complete"]}) for arm in ARMS}
    success=(complete==8 and unchanged and all(len(s)==1 for s in identities.values())
             and identities["mf"]!=identities["direct"])
    save(out/"receipt.json",dict(inputs,new_complete=complete,existing=10,historical_only=2,
         results=dict(sorted(results.items())),event_identities=identities,unchanged=unchanged,
         collection_passed=success,independent_recalculation=False,biological_effect_inferred=False))
    index(out)
    print("complete",complete,"reused",10,"unchanged",unchanged,"valid",success)
    return int(not success)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--workers",type=int,choices=range(1,5),default=4)
    args=parser.parse_args()
    raise SystemExit(main(fresh(args.output),args.workers))
