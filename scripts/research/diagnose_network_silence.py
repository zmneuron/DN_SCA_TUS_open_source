"""Diagnose low Lat_E estimability via longer windows and controlled pathway deletion."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import (FullNetworkRunner,build_default_manifest,cell_endpoints,
                                     roster,summarize_cells,DiseaseProfile)
from scripts.research import independent_network_solver as ref
from scripts.research.audit_network_population import GRID, SEED, clean, write_csv
from scripts.research.network_artifacts import RESEARCH,context,fresh,hash_file,index,npz,save

PROTOCOL=RESEARCH/"cycle_02/lat_silence_protocol.md"
WINDOWS=((0,100),(100,500),(500,1000),(1000,2000),(2000,5000),(0,5000))
SITES=("Lat_E_L","Lat_I_local_L","Lat_I_NO_L","PC_L","IO_L","Granule_L","Golgi_L","MF_L","VL_R")


def drive(ms):
    return ref.input_block(round(ms/.5)%200,True)[1]


def fixtures(m):
    to_lat={p.name for p in m.pathways if p.target=="Lat_E_L"}
    pc={"PC_DN_E"}
    local={"DN_I_local_E"}
    fast_slow={"MF_DN_fast","MF_DN_slow"}
    relay={"Granule_PC","Basket_PC","Stellate_PC"}
    ids={p.name:p.backend_name for p in m.pathways}
    if to_lat!=pc|local|fast_slow|{"DN_E_DN_E","IO_DN_E"}:
        raise ValueError("unexpected target anatomy")
    cuts=dict(intact=set(),drop_PC=pc,drop_local=local,drop_both_inhibitory=pc|local,
              drop_MF=fast_slow,drop_slow={"MF_DN_slow"},drop_recurrence={"DN_E_DN_E"},
              isolate_Lat=to_lat,isolate_all=set(ids),PC_only=to_lat-pc,MF_only=to_lat-fast_slow,
              drop_direct_MF_PC={"MF_PC"},drop_relay_PC=relay,drop_both_MF_PC=relay|{"MF_PC"})
    return {key:{ids[name]:0. for name in sorted(paths)} for key,paths in cuts.items()}


def run(m,*,folder,seed,dt,duration,key,overrides,driven,reference,rows,checks):
    profile=DiseaseProfile("diagnostic_"+key,overrides)
    runner=FullNetworkRunner(m,seed=seed,dt_ms=dt,disease_profiles={"SCA_unspecified":profile} if overrides else {})
    r,raw=runner.run_raw("D_sham",duration_ms=duration,input_sampling="exchange_hold",input_provider=drive if driven else None)
    groups=roster(raw)
    ev=np.column_stack((np.rint(raw["spike_times"]/dt),raw["spike_ids"])).astype("<i4")
    identifier=f"{key}_{'driven' if driven else 'rest'}_{seed}_{dt}_{duration}"
    arrays=dict(events=ev)
    info={"receipt":raw["receipt"],"key":key,"driven":driven}
    checks.extend([r.tus_route=="sham",r.disease_status==("profiled_hypothesis" if overrides else
                  "unparameterized_neutral"),r.graph["verified"]])
    if duration==5000:
        early=ev[ev[:,0]<=round(500/dt)]
        source=reference/f"primary_s{seed}_dt{dt}_T500.npz"
        with np.load(source,allow_pickle=False) as before:
            info["first_500_ms_equal"]=np.array_equal(early,before["D_sham"])
            info["source_sha256"]=hash_file(source)
            checks.append(info["first_500_ms_equal"])
    windows=WINDOWS if duration==5000 else ((0,1000),(1000,2000),(0,2000))
    for first,last in windows:
        cells=cell_endpoints(raw,first,last)
        metrics=summarize_cells(cells,groups)
        which=(ev[:,0]>round(first/dt))&(ev[:,0]<=round(last/dt))
        for pop in SITES:
            mask=which & (ev[:,1]>=groups[pop][0]) & (ev[:,1]<=groups[pop][-1])
            rows.append(dict(case=identifier,seed=seed,dt_ms=dt,duration_ms=duration,fixture=key,
                             input="driven" if driven else "rest",start=first,stop=last,population=pop,
                             spike_sha256=sha256(ev[mask].tobytes()).hexdigest(),**clean(metrics[pop])))
        for metric,values in cells.items():
            arrays[f"lat_{first}_{last}_{metric}"]=values[groups["Lat_E_L"]]
    npz(folder/(identifier+".npz"),**arrays)
    save(folder/(identifier+".json"),info)
    row=next(row for row in reversed(rows) if row["population"]=="Lat_E_L" and
             row["start"]==(2000 if duration==5000 else 1000))
    print(identifier,"late Hz",round(row["firing_rate_hz"],3),"silent",row["n_silent"],
          "CV n",row["n_isi_cv"],flush=True)


def audit(output,reference):
    folder=fresh(output)
    m=build_default_manifest()
    cases=fixtures(m)
    args=dict(folder=folder,reference=reference,rows=[],checks=[])
    save(folder/"protocol.json",dict(context(__file__,ref.__file__,PROTOCOL),cases=cases,grid=GRID,
         reference=hash_file(reference/"sha256.json"),windows=WINDOWS,
         limits="Same fixed engineering graph. Path interventions change recurrent feedback. No animals."))
    for seed,dt in GRID:
        run(m,seed=seed,dt=dt,duration=5000,key="intact",overrides={},driven=False,**args)
    for key,overrides in cases.items():
        for driven in (False,True):
            run(m,seed=SEED,dt=.1,duration=2000,key=key,overrides=overrides,driven=driven,**args)
    rows=args["rows"]
    write_csv(folder/"windows.csv",rows)
    paired=[]
    for inp in ("rest","driven"):
        table={r["fixture"]:r for r in rows if r["population"]=="Lat_E_L" and r["input"]==inp
               and r["duration_ms"]==2000 and r["start"]==1000}
        for a,b in (("drop_PC","drop_both_inhibitory"),("isolate_Lat","isolate_all"),
                    ("drop_direct_MF_PC","intact"),("drop_relay_PC","intact"),("drop_both_MF_PC","intact")):
            paired.append(dict(first=a,second=b,input=inp,events_identical=
                               table[a]["spike_sha256"]==table[b]["spike_sha256"],
                               difference_Hz=table[a]["firing_rate_hz"]-table[b]["firing_rate_hz"]))
        args["checks"].append(table["isolate_Lat"]["spike_sha256"]==table["isolate_all"]["spike_sha256"])
    save(folder/"comparisons.json",dict(engineering_checks=all(args["checks"]),paired=paired,
                                       animal_count=0,biological_validation=False))
    index(folder)
    return int(not all(args["checks"]))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--reference",type=Path,required=True)
    args=parser.parse_args()
    raise SystemExit(audit(args.output,args.reference))
