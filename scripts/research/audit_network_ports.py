"""Validate receptor bins and integrated conductance against event-based reconstruction."""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
import json
from pathlib import Path

import numpy as np
from dn_sca_tus.full_network import (FullNetworkRunner,build_default_manifest,cell_endpoints,
                                    four_network_exchange_raw,roster,summarize_cells)
from dn_sca_tus.full_network.ports import COLUMNS,PORT_METRICS,port_endpoints
from scripts.research import reconstruct_network_ports as independent
from scripts.research.audit_network_delivery import expected
from scripts.research.audit_network_population import (SEED,EXPOSURE,GAIN,clean,exchange_fixture,write_csv)
from scripts.research.network_artifacts import RESEARCH,context,fresh,hash_file,index,npz,save

ARCHIVE=RESEARCH/"cycle_02"
REG=RESEARCH/"cycle_03/protocol.md"
SLOW="mossy_fibers_to_dn_excitatory_glutamatergic_slow"
FOCUS=("Lat_E_L","Lat_I_local_L","Lat_I_NO_L","PC_L","IO_L")
DT=.1
WINDOWS=((0,100),(100,500),(500,1000),(1000,2000),(2000,5000))


def compare(a,b):
    if not (a.shape==b.shape and np.isfinite(a).all() and np.isfinite(b).all()):
        raise ValueError("invalid compared arrays")
    limits=np.maximum(1.,np.abs(b))*1e-8
    difference=np.abs(a-b)
    ok=difference<=limits
    for idx in (0,3,4,5):
        ok[...,idx]=(difference[...,idx]==0.)
    where=np.argwhere(~ok)
    return dict(passed=bool(ok.all()),n_values=int(a.size),n_failures=len(where),
                first_error=where[0].tolist() if len(where) else None,
                largest_scaled=float(np.max(difference/np.maximum(1.,np.abs(b)))),
                abs_max_by_column=dict(zip(COLUMNS,map(float,difference.reshape(-1,len(COLUMNS)).max(axis=0)))))


def static_check(runner,folder,key,raws,rows):
    prefix=f"{key}_s{SEED}_dt0.1_T500"
    reference=ARCHIVE/"population_v2"/prefix
    original=json.loads(reference.with_name(prefix+".json").read_text())
    report={}
    arrays={}
    with np.load(reference.with_name(prefix+".npz"),allow_pickle=False) as stored:
        for name,raw in raws.items():
            stamp=raw["receipt"]
            net=runner._backend(stamp["overrides"]["pathways"],stamp["overrides"]["intrinsic"])
            try:
                events=stored[name]
                now=np.column_stack((np.rint(raw["spike_times"]/DT),raw["spike_ids"])).astype("<i4")
                control=original["states"][name]
                unchanged=np.array_equal(events,now) and control["terminal_dose"]==stamp["terminal_dose"]
                extra=None
                if stamp["exposure_delivery"]["exposure"] is not None:
                    if stamp["exposure_delivery"]["exposure"]!=asdict(EXPOSURE) or stamp["tus_gain_nS_per_pa"]!=GAIN:
                        raise ValueError("reference synthetic input changed")
                    extra=(net.population_gids(EXPOSURE.target_population),expected(500,DT,EXPOSURE,GAIN))
                replay,sources=independent.port_stats(net,events,5000,extra=extra)
                observed=raw["port_stats"]
                check=compare(observed,replay)
                report[name]=dict(comparison=check,spikes_and_terminal_unchanged=unchanged,
                                  archived_spikes_sha256=control["spike_sha256"],positive_arrivals=sources,
                                  passed=unchanged and check["passed"])
                arrays[name]=observed
                groups=roster(raw)
                stats=cell_endpoints(raw)
                stats.update(port_endpoints(observed,groups,DT,500))
                summary=summarize_cells(stats,groups)
                for pop in FOCUS:
                    rows.append(dict(fixture=key,state=name,population=pop,**clean(summary[pop])))
                print(key,name,"events",unchanged,"ports",check["passed"],
                      "scaled_error",check["largest_scaled"],flush=True)
            finally:
                net.close()
    npz(folder/f"{key}_native_ports.npz",**arrays)
    save(folder/f"{key}_reconstruction.json",report)
    return all(r["passed"] for r in report.values())


def long_check(runner,folder):
    ref=ARCHIVE/"lat_v2/intact_rest_20261219_0.1_5000.npz"
    with np.load(ref,allow_pickle=False) as stored:
        events=stored["events"]
    net=runner._backend({})
    zero=(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
    lat=net.population_gids("Lat_E_L")
    rows=[]
    checks=[]
    arrays={}
    try:
        for start,stop in WINDOWS:
            net.observe_ports()
            for _ in range(round((stop-start)/.5)):
                net.advance(*zero)
            expected0,_=independent.port_stats(net,events,round(stop/DT),start=round(start/DT),only={SLOW})
            actual=net.port_stats()
            check=compare(actual[lat,2],expected0[lat,2])
            checks.append(check["passed"])
            arrays[f"lat_{start}_{stop}"]=actual[lat]
            spikes=events[(events[:,0]>round(start/DT))&(events[:,0]<=round(stop/DT))]
            target=spikes[(spikes[:,1]>=lat[0]) & (spikes[:,1]<=lat[-1])]
            row=dict(start_ms=start,stop_ms=stop,rate_hz=len(target)*1000/(len(lat)*(stop-start)),
                     exact_positive_bin_counts=check["abs_max_by_column"]["positive_bins"]==0,
                     largest_scaled_error=check["largest_scaled"],passed=check["passed"])
            for i,component in enumerate(("EX","IN","SLOW")):
                row[f"{component}_mean_nS"]=float(actual[lat,i,2].mean()/(stop-start))
                row[f"{component}_positive_bins_per_cell"]=float(actual[lat,i,0].mean())
            rows.append(row)
        times,gids=net.spikes()
        checks.append(np.array_equal(events,np.column_stack((np.rint(times/DT),gids)).astype("<i4")))
    finally:
        net.close()
    npz(folder/"long_lat_ports.npz",**arrays)
    write_csv(folder/"long_lat.csv",rows)
    save(folder/"long_checks.json",dict(source_sha256=hash_file(ref),ordered_spikes_match=checks[-1],
                                         windows=rows,passed=bool(all(checks))))
    return all(checks)


def run(output):
    folder=fresh(output)
    manifest=build_default_manifest()
    runner=FullNetworkRunner(manifest,seed=SEED,dt_ms=DT)
    cfg=context(__file__,independent.__file__,REG,ARCHIVE/"population_v2/sha256.json",ARCHIVE/"lat_v2/sha256.json")
    save(folder/"setup.json",dict(cfg,seed=SEED,dt_ms=DT,columns=COLUMNS,metrics=PORT_METRICS,
         limitation="Binned conductance and clamp proxies only; EX includes externally injected EX."))
    rows=[]
    passed=[]
    for key in ("primary","pc","mf","composite"):
        if key=="primary":
            raws={}
            for name in ("H_sham","D_sham","H_TUS","D_TUS"):
                opts=(dict(exposure=EXPOSURE,tus_gain_nS_per_pa=GAIN,synthetic_opt_in=True)
                      if name.endswith("TUS") else {})
                _,raws[name]=runner.run_raw(name,duration_ms=500.,record_inputs=True,**opts)
        else:
            result,raws=four_network_exchange_raw(manifest,**exchange_fixture(key),seed=SEED,dt_ms=DT,
                                                  duration_ms=500.,metric="firing_rate_hz",record_inputs=True)
            receipt=result.to_dict()
            receipt.update(schema="engineering-port-and-population-swap/3",fixture=key,
                           scope="Engineering input and intrinsic exchange. Signed charges are clamp proxies only.")
            save(folder/f"{key}_exchange.json",receipt)
        passed.append(static_check(runner,folder,key,raws,rows))
    write_csv(folder/"focus_ports.csv",rows)
    passed.append(long_check(runner,folder))
    save(folder/"receipt.json",dict(cfg,passed=bool(all(passed)),checks=passed))
    index(folder)
    return int(not all(passed))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    raise SystemExit(run(parser.parse_args().output))
