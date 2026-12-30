"""New native source observations and an independently fixed physical impulse schedule."""
import argparse
from pathlib import Path

import numpy as np
from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, npz, save

BASE=RESEARCH/"cycle_08"
SEED=20261219
DTS=(.1,.05,.025)
TARGET="Lat_E_L"
ZERO=(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))


def gates(folder):
    spec=AcousticExposure("direct_lcn",500.,480.,1000.,.5,TARGET,20.,80.)
    for h in DTS:
        runner=FullNetworkRunner(build_default_manifest(),dt_ms=h,seed=SEED)
        for label,gain in (("zero",0.),("tiny",1.e-100),("standard",1.e-5)):
            key=f"{SEED}-{round(h*10000)}-{label}"
            receipt,raw=runner.run_raw("D_TUS",duration_ms=100.,record_inputs=True,
                                      observation_start_ms=20.,exposure=spec,
                                      tus_gain_nS_per_pa=gain,synthetic_opt_in=True)
            ticks=np.rint(raw["spike_times"]/h).astype("<i4")
            npz(folder/(key+".npz"),tick=ticks,gid=raw["spike_ids"],stats=raw["port_stats"],
                **raw["port_sources"])
            save(folder/(key+".json"),raw["receipt"])
            print(key,receipt.spike_sha256[:16],receipt.port_observation["source_split"]["injected_positive_calls"],
                  flush=True)


def fixed(folder):
    m=build_default_manifest()
    inputs={p.backend_name:0. for p in m.pathways}
    intrinsic={TARGET:{"bias_pA":0.,"init_mV":-65.}}
    for h in DTS:
        for solver in ("euler","exponential_midpoint"):
            key=f"fixed-{round(h*10000)}-{solver}"
            runner=FullNetworkRunner(m,dt_ms=h,seed=SEED,membrane_solver=solver)
            net=runner._backend(inputs,intrinsic)
            try:
                gids=net.population_gids(TARGET)
                addr=int(gids[0])
                net.track_port_sources(round(20/h))
                grid=round(100/h)
                by_tick={round((k+.5)/h):.005 for k in range(20,80)}
                values=np.empty((grid,2))
                times=[]
                calls=0
                for step in range(grid):
                    if step==round(20/h):
                        net.observe_ports()
                    if step+1 in by_tick:
                        times.append(step+1)
                        for i,expected in enumerate(gids):
                            gid=net.inject(TARGET,i,1,0,by_tick[step+1])
                            calls+=1
                            if gid!=expected:
                                raise ValueError("wrong target")
                            net.check_injection(calls,int(expected),step+1,0,by_tick[step+1])
                    net.advance(*ZERO,neural_steps=1)
                    actual=net.state(addr)
                    values[step]=actual["V_mV"],actual["g_ex_nS"]
                t,g=net.spikes()
                events=net.verified_events(t,g)
                source=net.port_sources()
                combined=net.port_stats()
                net.verify_port_export(combined,source,round(20/h))
                npz(folder/(key+".npz"),events=events,targets=gids,voltage=values[:,0],g=values[:,1],
                    injected_ticks=np.array(times),stats=combined,**source)
                status=dict(dt_ms=h,solver=solver,clock="right_edge",applied_onset_ms=20.5,
                    peak_nS=.005,period_ms=1.,terminal_ms=100.,monitored_gid=addr,params=net._fp[addr].tolist(),
                    target_gid_count=len(gids),seed=SEED,graph=net.verified_graph,numerics=net.numerical_status(),
                    native_calls=net.injection_count,pathways_nS=inputs,intrinsic=intrinsic)
                save(folder/(key+".json"),status)
                print(key,net.injection_count,flush=True)
            finally:
                net.close()


def run(folder):
    folder=fresh(folder)
    cfg=context(__file__,BASE/"protocol.md")
    gates(folder)
    fixed(folder)
    save(folder/"receipt.json",dict(cfg,seed=SEED,dt_ms=DTS,full_network_gate_cases=9,
        isolated_fixed_event_cases=6,synthetic_only=True,independently_verified=False))
    index(folder)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    run(p.parse_args().output)
