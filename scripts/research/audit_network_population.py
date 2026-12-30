"""Run preregistered population readouts with cell-level inputs to independent checks."""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
from pathlib import Path
import math

import numpy as np

from dn_sca_tus.full_network import (AcousticExposure,FullNetworkRunner,NetworkState,build_default_manifest,
    cell_endpoints,decompose_cells,four_network_exchange_raw,roster,summarize_cells)
from dn_sca_tus.full_network.endpoints import STATES, SPIKE_METRICS
from scripts.research.network_artifacts import RESEARCH,context,fresh,index,npz,save

SEED=20261219
GRID=((SEED,.1),(SEED,.05),(SEED,.025),*((seed,.1) for seed in range(SEED+1,SEED+5)))
EXPOSURE=AcousticExposure("direct_lcn",500.,480.,1000.,.5,"Lat_E_L")
GAIN=1.e-5
PC="purkinje_to_dn_excitatory_glutamatergic"
MF="mossy_fibers_to_dn_excitatory_glutamatergic"
PROTOCOL=RESEARCH/"cycle_02/physiology_protocol.md"


def clean(obj):
    if isinstance(obj,dict):
        return {k:clean(v) for k,v in obj.items()}
    if isinstance(obj,(list,tuple)):
        return [clean(v) for v in obj]
    if isinstance(obj,float):
        if math.isinf(obj):
            raise FloatingPointError("infinite observation")
        if math.isnan(obj):
            return None
    return obj


def exchange_fixture(key):
    if key not in ("null","composite","pc","mf"):
        raise ValueError(key)
    pair=({PC:1.1},{PC:.9}) if key in ("composite","pc") else ({MF:1.5},{MF:1.}) if key=="mf" else ({},{})
    drive=(dict(tus_route=EXPOSURE.route,exposure=EXPOSURE,tus_gain_nS_per_pa=GAIN,
                synthetic_opt_in=True) if key=="composite" else {})
    return dict(disease_input=NetworkState("D",pair[0],{}),tus_input=NetworkState("U",pair[1],{},**drive),
                disease_intrinsic={"Lat_E_L":{"bias_pA":185.}} if key!="null" else {},
                tus_intrinsic={"Lat_E_L":{"bias_pA":190.}} if key!="null" else {})


def primary(m,seed,dt,duration):
    runner=FullNetworkRunner(m,seed=seed,dt_ms=dt)
    states={}
    for name in ("H_sham","H_TUS","D_sham","D_TUS"):
        kwargs=(dict(exposure=EXPOSURE,tus_gain_nS_per_pa=GAIN,synthetic_opt_in=True)
                if name.endswith("TUS") else {})
        _,states[name]=runner.run_raw(name,duration_ms=duration,**kwargs)
    return states


def collect(key,seed,dt,duration,raws,folder,records,contrasts):
    prefix=f"{key}_s{seed}_dt{dt}_T{duration:g}"
    groups=roster(next(iter(raws.values())))
    summary=dict(fixture=key,seed=seed,dt_ms=dt,duration_ms=duration,states={},windows={})
    arrays={}
    checks=[]
    for name,raw in raws.items():
        summary["states"][name]=raw["receipt"]
        arrays[name]=np.column_stack((np.rint(raw["spike_times"]/dt),raw["spike_ids"])).astype("<i4")
        checks.append(all(np.array_equal(v,raw["population_gids"][pop])
                          for pop,v in groups.items() if pop!="total"))
    if key=="primary":
        checks.extend(np.array_equal(arrays["H_"+k],arrays["D_"+k]) for k in ("sham","TUS"))
    if key=="null":
        checks.extend(np.array_equal(arrays["DD"],arr) for arr in arrays.values())
    for start in ([0,100] if duration>100 else [0]):
        per={s:cell_endpoints(raw,start) for s,raw in raws.items()}
        rows={s:summarize_cells(cells,groups) for s,cells in per.items()}
        for name,counts in rows.items():
            for pop,row in counts.items():
                records.append(dict(fixture=key,seed=seed,dt_ms=dt,duration_ms=duration,start_ms=start,
                                    state=name,population=pop,**clean(row)))
            for metric,values in per[name].items():
                arrays[f"{name}_{start}_{metric}"]=values
        out={"population":rows}
        if key!="primary":
            out["contrasts"]=decompose_cells(per,groups)
            for pop,metrics in out["contrasts"].items():
                for metric,by_set in metrics.items():
                    for sample,e in by_set.items():
                        ef={k:e[k] for k in ("delta_input","delta_intrinsic","delta_total","interaction","closure_error")}
                        if key=="null":
                            checks.append(all(math.isnan(v) or v==0. for v in ef.values()))
                        ns=e["n"] if sample=="all" else {s:e["n"] for s in STATES}
                        contrasts.append(dict(fixture=key,seed=seed,dt_ms=dt,duration_ms=duration,start_ms=start,
                                              population=pop,metric=metric,sample=sample,**clean(e["readouts"]),
                                              **{f"n_{k}":v for k,v in ns.items()},**clean(ef)))
        summary["windows"][str(start)]=out
    summary.update(passed=bool(all(checks)))
    npz(folder/f"{prefix}.npz",**arrays)
    save(folder/f"{prefix}.json",clean(summary))
    print(prefix,{s:len(arrays[s]) for s in raws},summary["passed"],flush=True)
    return summary["passed"]


def write_csv(path,rows):
    with path.open("x",encoding="utf-8",newline="") as handle:
        writer=csv.DictWriter(handle,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    folder=fresh(args.output)
    m=build_default_manifest()
    roster_file={}
    start=0
    for p in m.populations:
        roster_file[p.name]=[start,start+p.count]
        start+=p.count
    save(folder/"protocol.json",dict(context(__file__,PROTOCOL),grid=GRID,roster_half_open=roster_file,
          metrics=SPIKE_METRICS,cell_matrix_rule="unestimated cells use IEEE NaN in NPZ only",
          state_rule="DD UD DU UU denote engineering swaps only; H/D disease is neutral in primary cases",
          primary_exposure=asdict(EXPOSURE),primary_gain=GAIN))
    rows=[]; contrasts=[]; checks=[]
    for seed,dt in GRID:
        checks.append(collect("primary",seed,dt,500,primary(m,seed,dt,500.),folder,rows,contrasts))
    for key in ("pc","null","mf","composite"):
        grid=GRID if key=="pc" else ((SEED,.1),)
        for seed,dt in grid:
            for duration in ((20,500) if (seed,dt)==(SEED,.1) else (500,)):
                result,raws=four_network_exchange_raw(m,**exchange_fixture(key),seed=seed,dt_ms=dt,
                                    duration_ms=float(duration),metric="firing_rate_hz")
                checks.append(collect(key,seed,dt,duration,raws,folder,rows,contrasts))
                if (key,seed,dt,duration)==("pc",SEED,.1,500):
                    payload=result.to_dict()
                    payload.update(schema="engineering-population-swap/2",fixture="pc",
                                   claim_boundary="PC input x intrinsic test only; no acoustic intervention or animal inference.")
                    save(folder/"mechanism_exchange_receipt.json",payload)
    write_csv(folder/"populations.csv",rows)
    write_csv(folder/"contrasts.csv",contrasts)
    save(folder/"status.json",dict(passed=bool(all(checks)),runs=len(checks)*4,
                       comparison_sets=len(checks),animal_count=0,biological_validation=False))
    index(folder)
    return int(not all(checks))


if __name__=="__main__":
    raise SystemExit(main())
