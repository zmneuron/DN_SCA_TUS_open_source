"""Keep the actual prehistory and compare a bounded engineering pulse against its controls."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from dn_sca_tus.full_network import (AcousticExposure,FullNetworkRunner,build_default_manifest,
                                    roster,cell_endpoints,summarize_cells)
from scripts.research.audit_network_population import clean,write_csv,GRID,SEED,GAIN
from scripts.research.audit_network_delivery import expected
from scripts.research.network_artifacts import RESEARCH,context,fresh,hash_file,index,npz,save

REG=RESEARCH/"cycle_03/protocol.md"
PRIOR=RESEARCH/"cycle_02/lat_v2"
PULSE=AcousticExposure("direct_lcn",500.,480.,1000.,.5,"Lat_E_L",2000.,2500.)
WINDOWS=((0,1000),(1000,2000),(2000,2500),(2500,3000))
METRICS=("firing_rate_hz","isi_cv","cv2","long_pause_fraction","long_pause_time_fraction")
FOCUS=("Lat_E_L","Lat_I_local_L","Lat_I_NO_L","PC_L","IO_L","VL_R")


def tick_events(raw,dt):
    return np.column_stack((np.rint(raw["spike_times"]/dt),raw["spike_ids"])).astype("<i4")


def run(folder):
    folder=fresh(folder)
    save(folder/"protocol.json",dict(context(__file__,REG,PRIOR/"sha256.json"),grid=GRID,windows=WINDOWS,
         exposure=vars(PULSE),synthetic_gain=GAIN,
         limitation="No empirical sustained effect. Continuous network trajectory after a finite drive."))
    rows=[]; differences=[]; passed=[]; checks=[]
    manifest=build_default_manifest()
    for seed,dt in GRID:
        runid=f"s{seed}_dt{dt}"
        runner=FullNetworkRunner(manifest,seed=seed,dt_ms=dt)
        ref=PRIOR/f"intact_rest_{seed}_{dt}_5000.npz"
        with np.load(ref,allow_pickle=False) as data:
            earlier=data["events"]
        cutoff=round(2000/dt)
        sham=earlier[earlier[:,0]<=round(3000/dt)]
        pre=earlier[earlier[:,0]<=cutoff]
        arrays={}
        receipts={}
        values={}
        audit={}
        correct=expected(3000.,dt,PULSE,GAIN)
        for condition in ("H_sham","H_TUS","D_sham","D_TUS"):
            active=condition.endswith("TUS")
            opts=(dict(exposure=PULSE,tus_gain_nS_per_pa=GAIN,synthetic_opt_in=True)
                  if active else {})
            r,raw=runner.run_raw(condition,duration_ms=3000.,**opts)
            groups=roster(raw)
            ev=tick_events(raw,dt)
            arrays[condition]=ev
            receipts[condition]=raw["receipt"]
            a=r.exposure_delivery
            match=bool(np.array_equal(ev[ev[:,0]<=cutoff],pre))
            if active:
                match=match and abs(a["scheduled_peak_sum_nS_per_cell"]-sum(correct.values()))<=1e-10
                match=match and a["first_arrival_tick"]==min(correct) and a["last_arrival_tick"]==max(correct)
                match=match and a["on_ms"]==250. and a["pending_events_per_cell"]==0
            else:
                match=match and np.array_equal(ev,sham)
            audit[condition]=match
            for start,stop in WINDOWS:
                per=cell_endpoints(raw,start,stop)
                values[condition,start]=per
                for pop,row in summarize_cells(per,groups).items():
                    rows.append(dict(seed=seed,dt_ms=dt,start=start,stop=stop,condition=condition,
                                     population=pop,**clean(row)))
                for k,v in per.items():
                    arrays[f"{condition}_{start}_{k}"]=v
        for name in ("TUS","sham"):
            audit[f"{name}_neutral"]=np.array_equal(arrays[f"H_{name}"],arrays[f"D_{name}"])
        if seed==SEED and dt==.1:
            for ex in (.1,1.,2.):
                check=FullNetworkRunner(manifest,seed=seed,dt_ms=dt,exchange_ms=ex)
                r,raw=check.run_raw("D_TUS",duration_ms=3000.,exposure=PULSE,
                                    tus_gain_nS_per_pa=GAIN,synthetic_opt_in=True)
                audit[f"exchange_{ex}"]=bool(np.array_equal(tick_events(raw,dt),arrays["D_TUS"]) and
                    r.terminal_dose==receipts["D_TUS"]["terminal_dose"] and
                    r.exposure_delivery["tick_peak_sha256"]==receipts["D_TUS"]["exposure_delivery"]["tick_peak_sha256"])
                receipts[f"block_{ex}"]=raw["receipt"]
            _,control=runner.run_raw("D_TUS",duration_ms=3000.,exposure=PULSE,tus_gain_nS_per_pa=0.)
            receipts["zero_gain"]=control["receipt"]
            audit["zero_gain"]=np.array_equal(tick_events(control,dt),sham)
        for start,stop in WINDOWS:
            for pop in FOCUS:
                ids=groups[pop]
                for metric in METRICS:
                    baseline=values["D_sham",start][metric][ids]
                    active=values["D_TUS",start][metric][ids]
                    valid=np.isfinite(baseline)&np.isfinite(active)
                    delta=active[valid]-baseline[valid]
                    differences.append(dict(seed=seed,dt_ms=dt,start=start,stop=stop,population=pop,
                                metric=metric,total_cells=len(ids),n_pairs=len(delta),
                                n_sham=int(np.isfinite(baseline).sum()),n_TUS=int(np.isfinite(active).sum()),
                                sham=float(baseline[valid].mean()) if len(delta) else None,
                                active=float(active[valid].mean()) if len(delta) else None,
                                paired_delta=float(delta.mean()) if len(delta) else None,
                                increased=int(sum(delta>0)),decreased=int(sum(delta<0)),unchanged=int(sum(delta==0))))
        npz(folder/f"{runid}.npz",**arrays)
        passed.append(all(audit.values()))
        checks.append(dict(key=runid,tests=audit,reference=hash_file(ref)))
        save(folder/f"{runid}.json",receipts)
        print(runid,passed[-1],"Lat_E_L differences",[(x["metric"],x["paired_delta"]) for x in
            differences if x["seed"]==seed and x["dt_ms"]==dt and x["start"]==2000 and
            x["population"]=="Lat_E_L"],flush=True)
    write_csv(folder/"populations.csv",rows)
    write_csv(folder/"contrasts.csv",differences)
    save(folder/"checks.json",dict(checks=checks,passed=all(passed),animal_count=0,biological_validation=False))
    index(folder)
    return int(not all(passed))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    raise SystemExit(run(parser.parse_args().output))
