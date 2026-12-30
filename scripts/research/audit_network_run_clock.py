"""Short synthetic pre-arrival probes. The offline check never creates a backend."""
from __future__ import annotations

import argparse
import csv
from fractions import Fraction as Q
import json
import math
from pathlib import Path

import numpy as np

from scripts.research.network_artifacts import RESEARCH, SOURCE, context, fresh, hash_file, index, npz, save

E=RESEARCH/"cycle_08"
SEED=321082
MODES=("M0","MR","MP")
STEPS=(Q(1,10),Q(1,20),Q(1,40))


def name(mode,step):
    return f"{mode}-{int(step*1000)}us"


def simulate(folder):
    from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest
    manifest=build_default_manifest()
    exposure=AcousticExposure("direct_lcn",500.,480.,1000.,1.,"Lat_E_L",0.,1.)
    for mode in MODES:
        for step in STEPS:
            tag=name(mode,step)
            record,raw=FullNetworkRunner(manifest,dt_ms=float(step),mode=mode,seed=SEED).run_raw(
                "D_TUS",duration_ms=1.5,record_inputs=True,observation_start_ms=1.,
                exposure=exposure,tus_gain_nS_per_pa=1e-5,synthetic_opt_in=True)
            save(folder/(tag+".json"),raw["receipt"])
            vl,lat=(raw["population_gids"][p] for p in ("VL_R","Lat_E_L"))
            npz(folder/(tag+".npz"),vl=vl,lat=lat,times=raw["spike_times"],gids=raw["spike_ids"],
                vl_sources=raw["port_sources"]["delivered"][:,vl],
                vl_arrivals=raw["port_sources"]["arrivals"][:,vl],
                lat_injected=raw["port_sources"]["delivered"][1,lat])
            print(tag,record.command_clock["native_end_tick"],record.terminal_window)
    save(folder/"receipt.json",dict(context(__file__,E/"clock_protocol.md"),seed=SEED,
        trials=len(MODES)*len(STEPS),engineering_only=True))
    index(folder)


def area(peaks,step,tau,begin,end):
    """Direct discrete convolution of occupied time points, independent of queue recurrence."""
    return math.fsum(float(step)*peak*(elapsed/tau)*math.exp(1.-elapsed/tau)
        for arrival,peak in enumerate(peaks) if peak
        for k in range(max(begin,arrival)+1,end+1) for elapsed in (float((k-arrival)*step),))


def check(folder,source):
    meta=json.loads((source/"sha256.json").read_text())
    if not all(hash_file(source/p)==v["sha256"] for p,v in meta.items()):
        raise ValueError("source archive changed")
    params=json.loads((SOURCE/"backend/neural_parameters.json").read_text())
    assert params["rate_filter_initial_Hz"]==60 and params["slow_rate_tau_ms"]==100
    assert params["populations"]["Lat_E_L"][8]==1.2 and params["populations"]["VL_R"][8]==1.
    # Independent declared projection parameters. No presynaptic event can arrive by 1.5 ms.
    manifest=json.loads((SOURCE/"manifest_v2.json").read_text())
    projection,=[p for p in manifest["pathways"] if p["port"]=="LATIN"]
    assert (projection["indegree"],projection["peak_nS"],projection["delay_ms"])==(12,1.,3.)
    rows=[]; results={}
    for mode in MODES:
        for step in STEPS:
            tag=name(mode,step)
            r=json.loads((source/(tag+".json")).read_text())
            with np.load(source/(tag+".npz"),allow_pickle=False) as cache:
                data={k:cache[k] for k in cache.files}
            start=int(1/step)
            end=int(Q(3,2)/step)
            # Gate [0,1) is committed at ticks 1..start. The last arrival belongs to the observation window.
            commands=[0.]+[float(step/100)]*start
            tail=area(commands,step,1.2,start,end)
            base=float(12*step*60/1000)
            vl=[0. if mode=="MP" else base if mode=="M0" else base*math.exp(-float((j+1)*step/100))
                for j in range(end)]
            observed_vl_peak=math.fsum(vl[start:])
            observed_vl_area=area(vl,step,1.,start,end)
            injected=data["lat_injected"][:,0,:]
            rates=data["vl_sources"][2,:,0,:]
            gate=r["exposure_delivery"]
            tests={}
            errors=[]
            def close(key,actual,ref):
                delta=np.abs(np.asarray(actual)-ref)
                errors.append(float(delta.max()/abs(ref)) if ref else float(delta.max()))
                tests[key]=bool(np.all(delta<=1e-10*abs(ref)))
            tests.update(
                identity=(r["seed"],r["mode"],r["dt_ms"],r["disease_status"])==(
                    SEED,mode,float(step),"unparameterized_neutral"),
                evidence=r["behavior"]["incomplete"] and r["behavior"]["valid_steps"]==0
                         and not r["biological_validation"] and r["animal_count"]==0,
                native_clock=r["command_clock"]["native_run_verified"] and
                    r["command_clock"]["native_start_window_tick"]==start and
                    r["command_clock"]["native_end_tick"]==end,
                whole_gate=gate["completed_blocks"]==3 and gate["active_blocks"]==2 and
                    gate["integrated_events_per_cell"]==start and gate["pending_events_per_cell"]==0 and
                    gate["native_injection_count"]==225*start and gate["declared_bins_verified"],
                roster=len(data["vl"])==64 and len(data["lat"])==225,
                no_early_projection=not np.any(data["vl_arrivals"][0,:,3]),
                tail_includes_last_arrival=bool(np.all(injected[:,0]==1)),
                centroid=math.isclose(gate["scheduled_peak_centroid_ms"],float((1+step)/2),abs_tol=1e-14))
            close("tail_per_target",injected[:,2],tail)
            close("last_peak",injected[:,1],commands[-1])
            close("vl_per_target_peak",rates[:,1],observed_vl_peak)
            close("vl_per_target_area",rates[:,2],observed_vl_area)
            for key,begin in (("terminal_dose",0),("terminal_window",start)):
                close(key+"_arrived",r[key]["native_arrived_peak_sum_nS"],0.)
                close(key+"_delivered",r[key]["delivered_peak_sum_nS"],64*math.fsum(vl[begin:]))
                close(key+"_area",r[key]["delivered_alpha_area_nS_ms"],64*area(vl,step,1.,begin,end))
            results[tag]=tests
            rows.append(dict(mode=mode,step_ms=float(step),start_tick=start,end_tick=end,
                expected_target_tail_nS_ms=tail,actual_target_tail_nS_ms=float(injected[0,2]),
                actual_vl_arrived_nS=r["terminal_window"]["native_arrived_peak_sum_nS"],
                expected_vl_area_nS_ms=64*observed_vl_area,
                actual_vl_area_nS_ms=r["terminal_window"]["delivered_alpha_area_nS_ms"],
                max_scaled_error=max(errors)))
    with (folder/"grid.csv").open("x",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    checks=[v for by_name in results.values() for v in by_name.values()]
    save(folder/"receipt.json",dict(context(__file__,E/"clock_protocol.md",source/"sha256.json"),
        reference="analytic pre-arrival histories with twelve 1 nS contacts initialized at 60 Hz",
        seed=SEED,results=results,number=len(checks),passed=sum(checks),relative_tolerance=1e-10,
        absolute_tolerance=0.,max_scaled_error=max(r["max_scaled_error"] for r in rows)))
    index(folder)
    print("checks",sum(checks),"/",len(checks))
    if not all(checks):
        raise SystemExit("failed independent timing or source test")


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    out=fresh(args.output)
    if args.source:
        check(out,args.source)
    else:
        simulate(out)


if __name__=="__main__":
    main()
