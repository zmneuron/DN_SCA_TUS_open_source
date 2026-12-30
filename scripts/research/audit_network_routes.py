"""Engineering counterexamples for route, gain and carrier identifiability on a fixed graph."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import (AcousticExposure, FullNetworkRunner, build_default_manifest,
                                     roster, cell_endpoints, summarize_cells)
from scripts.research.audit_network_population import clean, write_csv
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, npz, save

REG = RESEARCH / "cycle_04/protocol.md"
HISTORY = RESEARCH / "cycle_03/history"
SEEDS = tuple(range(20261219, 20261224))
DT = .1
WINDOWS = ((2000,2500), (2500,3000))
# case -> route, common population, pressure placeholder, synthetic gain, carrier metadata
CASES = {
    "sham": ("sham",None,0.,0.,None),
    "direct": ("direct_lcn","Lat_E_L",500.,1e-5,480.),
    "sensory": ("sensory_auditory","MF_L",500.,1e-5,480.),
    "off_focus": ("off_focus","PC_L",500.,1e-5,480.),
    "sensory_io": ("sensory_auditory","IO_L",500.,1e-5,480.),
    "off_focus_io": ("off_focus","IO_L",500.,1e-5,480.),
    "same_product": ("direct_lcn","Lat_E_L",250.,2e-5,480.),
    "carrier_only": ("direct_lcn","Lat_E_L",500.,1e-5,500.),
    "zero_pressure": ("direct_lcn","Lat_E_L",0.,1e-5,480.),
    "zero_gain": ("direct_lcn","Lat_E_L",500.,0.,480.),
}
IDENTICAL = (("direct","same_product"),("direct","carrier_only"),
             ("sensory_io","off_focus_io"),("sham","zero_pressure"),("sham","zero_gain"))


def settings(name):
    route,pop,p,gain,freq=CASES[name]
    if route=="sham":
        return "D_sham", {}
    return "D_TUS",dict(tus_route_override=route,tus_gain_nS_per_pa=gain,synthetic_opt_in=True,
                        exposure=AcousticExposure(route,p,freq,1000.,.5,pop,2000.,2500.))


def audit_seed(folder,seed,manifest,rows,comparisons):
    runner=FullNetworkRunner(manifest,seed=seed,dt_ms=DT,exchange_ms=.5)
    ref=HISTORY/f"s{seed}_dt0.1.npz"
    if hash_file(ref)!=json.loads((HISTORY/"sha256.json").read_text())[ref.name]["sha256"]:
        raise ValueError("historical reference modified")
    with np.load(ref,allow_pickle=False) as data:
        frozen={k:data[k] for k in ("D_sham","D_TUS")}
    pre=frozen["D_sham"][frozen["D_sham"][:,0]<=20000]
    receipts,events,checks,selected,signature={},{},{},{},{}
    for name, source in CASES.items():
        condition,kwargs=settings(name)
        r,raw=runner.run_raw(condition,duration_ms=3000.,**kwargs)
        groups=roster(raw)
        ev=np.column_stack((np.rint(raw["spike_times"]/DT),raw["spike_ids"])).astype("<i4")
        events[name]=ev
        receipts[name]=asdict(r)
        checks[f"{name}_common_history"]=np.array_equal(ev[ev[:,0]<=20000],pre)
        checks[f"{name}_background"]=(r.graph==receipts["sham"]["graph"] and
            r.external_input_sha256==receipts["sham"]["external_input_sha256"] and
            r.disease_status=="unparameterized_neutral" and not r.biological_validation
            and r.animal_count==0 and r.behavior["incomplete"] and not r.behavior["valid_steps"])
        if name in ("direct","sham"):
            checks[f"{name}_archive"]=np.array_equal(ev,frozen[condition])
        a=r.exposure_delivery
        gids=groups[source[1]].astype("<i4") if source[2]*source[3] else np.empty(0,dtype="<i4")
        checks[f"{name}_addresses"]=(a["scheduled_gids_sha256"]==sha256(gids.tobytes()).hexdigest()
                        and len(gids)==a["scheduled_target_count"] and a["target_population"]==source[1])
        checks[f"{name}_timing"]=(a["on_ms"]==(0 if name=="sham" else 250)
                and a["scheduled_events_per_cell"]==(2500 if len(gids) else 0)
                and a["first_arrival_tick"]==(20001 if len(gids) else None)
                and a["last_arrival_tick"]==(24995 if len(gids) else None)
                and abs(a["integrated_peak_sum_nS_per_cell"]-(2.5 if len(gids) else 0))<=1e-10
                and not a["pending_events_per_cell"])
        for start,stop in WINDOWS:
            cells=cell_endpoints(raw,start,stop)
            values=summarize_cells(cells,groups)
            selected[name,start]=values
            part=ev[(ev[:,0]>start*10)&(ev[:,0]<=stop*10)]
            for pop,indices in groups.items():
                mask=(part[:,1]>=indices[0])&(part[:,1]<=indices[-1])
                digest=sha256(part[mask].tobytes()).hexdigest()
                signature[name,start,pop]=digest
                rows.append(dict(seed=seed,case=name,route=source[0],target=source[1],start=start,stop=stop,
                                 population=pop,event_sha256=digest,**clean(values[pop])))
        print(seed,name,len(ev),r.spike_sha256[:12],flush=True)
    for left,right in combinations(CASES,2):
        a,b=[receipts[key] for key in (left,right)]
        same_input=(a["exposure_delivery"]["scheduled_spatial_tick_peak_sha256"]==
                    b["exposure_delivery"]["scheduled_spatial_tick_peak_sha256"])
        same_events=np.array_equal(events[left],events[right])
        same_terminal=a["terminal_dose"]==b["terminal_dose"]
        if (left,right) in IDENTICAL:
            checks[f"equivalence_{left}_{right}"]=same_input and same_events and same_terminal
        for start,stop in WINDOWS:
            for pop in groups:
                first,last=[selected[k,start][pop] for k in (left,right)]
                comparisons.append(dict(seed=seed,left=left,right=right,start=start,stop=stop,population=pop,
                    same_drive=int(same_input),same_entire_raster=int(same_events),
                    same_terminal=int(same_terminal),same_count=int(first["spike_count"]==last["spike_count"]),
                    same_window_events=int(signature[left,start,pop]==signature[right,start,pop]),
                    delta_spikes=int(last["spike_count"]-first["spike_count"]),
                    delta_hz=last["firing_rate_hz"]-first["firing_rate_hz"],
                    delta_cv=clean(last["isi_cv"]-first["isi_cv"]),
                    n_cv_left=first["n_isi_cv"],n_cv_right=last["n_isi_cv"]))
    npz(folder/f"s{seed}.npz",**events)
    save(folder/f"s{seed}.json",receipts)
    return {k:bool(v) for k,v in checks.items()}


def main(output):
    folder=fresh(output)
    manifest=build_default_manifest()
    save(folder/"protocol.json",dict(context(__file__,REG,HISTORY/"sha256.json",
        Path(__file__).with_name("audit_network_population.py")),seeds=SEEDS,cases=CASES,
        equivalent_pairs=IDENTICAL,dt_ms=DT,windows_ms=WINDOWS,drive_window_ms=[2000,2500],
        limitation="Synthetic EX drive only. Equality counterexamples cannot identify biological routes."))
    rows,comparisons,checks=[],[],{}
    for seed in SEEDS:
        checks[str(seed)]=audit_seed(folder,seed,manifest,rows,comparisons)
    write_csv(folder/"populations.csv",rows)
    write_csv(folder/"pairs.csv",comparisons)
    failed=[(seed,k) for seed,group in checks.items() for k,value in group.items() if not value]
    save(folder/"checks.json",dict(checks=checks,passed=not failed,failures=failed,
                                    biological_validation=False,animal_count=0))
    index(folder)
    print("failures",failed)
    return int(bool(failed))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    raise SystemExit(main(**vars(parser.parse_args())))
