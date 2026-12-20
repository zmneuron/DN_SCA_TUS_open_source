"""Independent closed-form F-I test on the actual reduced cell roster."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import FullNetworkRunner, build_default_manifest
from scripts.research.audit_network_population import write_csv
from scripts.research.network_artifacts import RESEARCH,context,fresh,index,npz,save

TARGETS=("Lat_E_L","Lat_I_local_L","Lat_I_NO_L","PC_L")
CURRENTS=(-50.,-25.,0.,25.,50.)
DT=(.1,.05,.025)
PROTOCOLS=(RESEARCH/"cycle_02/physiology_protocol.md",RESEARCH/"cycle_03/protocol.md")
SEED=20261219


def formula(constants,step,dt,discrete):
    """Exact threshold passage times for the leak recurrence or the continuous ODE."""
    c,g,leak,th,reset,ref,bias=constants[:,:7].T
    start=constants[:,10]
    steady=leak+(bias+step)/g
    active=steady>th
    inverse_tau=-np.log1p(-dt*g/c)/dt if discrete else g/c
    def time(v):
        crossing=np.full(len(c),np.inf)
        crossing[active]=np.log((steady[active]-v[active])/(steady[active]-th[active]))/inverse_tau[active]
        return np.ceil(crossing/dt) if discrete else crossing
    first=time(start)
    interval=time(reset)+(np.rint(ref/dt) if discrete else ref)
    def cumulative(stop):
        t=round(stop/dt) if discrete else stop
        count=np.zeros(len(c),int)
        select=(first<=t)
        count[select]=1+np.floor((t-first[select])/interval[select]).astype(int)
        return count
    rate=1000./(interval*dt if discrete else interval)
    return cumulative(600)-cumulative(100),rate


def run(folder):
    folder=fresh(folder)
    m=build_default_manifest()
    all_zero={p.backend_name:0. for p in m.pathways}
    zero=(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
    rows=[]
    arrays={}
    valid=[]
    for dt in DT:
        runner=FullNetworkRunner(m,seed=SEED,dt_ms=dt)
        previous={}
        for step in CURRENTS:
            net=runner._backend(all_zero)
            try:
                dc=np.zeros(len(net.cells))
                for pop in TARGETS:
                    dc[net.population_gids(pop)]=step
                before=net._fp.copy()
                for _ in range(1200):
                    net.advance(*zero,dc_pA=dc)
                t,g=net.spikes()
                counts=np.bincount(g[t>100.],minlength=len(net.cells))
                valid.append(np.array_equal(before,net._fp))
                for pop in TARGETS:
                    ids=net.population_gids(pop)
                    constants=before[ids]
                    observed=counts[ids]
                    exact,grid_hz=formula(constants,step,dt,True)
                    ideal,steady_hz=formula(constants,step,dt,False)
                    same=np.array_equal(observed,exact)
                    monotone=bool(np.all(steady_hz>=previous.get(pop,0.)))
                    previous[pop]=steady_hz
                    valid.extend((same,monotone))
                    key=f"{pop}_{dt}_{step:g}"
                    arrays[key]=np.column_stack((ids,constants[:,6],constants[:,10],observed,exact,ideal,
                                                 grid_hz,steady_hz))
                    rows.append(dict(population=pop,dt_ms=dt,step_pA=step,n_cells=len(ids),
                                     observed_rate_hz=float(2*observed.mean()),
                                     steady_discrete_hz=float(grid_hz.mean()),steady_ode_hz=float(steady_hz.mean()),
                                     silent=int(np.sum(observed==0)),ode_count_disagreements=int(sum(observed!=ideal)),
                                     max_ode_difference_spikes=int(np.max(np.abs(observed-ideal))),
                                     discrete_count_disagreements=int(sum(observed!=exact)),
                                     monotone_steady_rate=monotone))
            finally:
                net.close()
    npz(folder/"per_cell.npz",**arrays)
    write_csv(folder/"fi.csv",rows)
    save(folder/"receipt.json",dict(context(__file__,*PROTOCOLS),cell_columns=[
        "gid","bias_pA_before_step","init_mV","observed_count","closed_form_discrete_count",
        "continuous_count","grid_steady_hz","ode_steady_hz"],seed=SEED,dt_ms=DT,dc_pA=CURRENTS,
        disconnected=len(all_zero),start_after_ms=100.,stop_inclusive_ms=600.,populations=TARGETS,
        limitations="All synapses disconnected. Current added from t=0, no adaptation or rebound.",
        compared_cell_counts=sum(r["n_cells"] for r in rows),passed=all(valid)))
    index(folder)
    print("discrete mismatch",sum(r["discrete_count_disagreements"] for r in rows),
          "continuous mismatch",sum(r["ode_count_disagreements"] for r in rows),
          "passed",all(valid))
    return int(not all(valid))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    raise SystemExit(run(parser.parse_args().output))
