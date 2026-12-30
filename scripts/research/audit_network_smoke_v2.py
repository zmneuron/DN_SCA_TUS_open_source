"""Freeze independent count, topology, seed and zero-drive comparisons at three time steps."""
import argparse
from dataclasses import asdict
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import AcousticExposure,FullNetworkRunner,build_default_manifest
from dn_sca_tus.full_network.backend import NeuralCircuit
from dn_sca_tus.full_network.contract import verify_backend
from dn_sca_tus.full_network.spec import MANIFEST_FILE
from scripts.research.network_artifacts import context,fresh,hash_file,index,npz,save

SEED=20261219
DT=(.1,.05,.025)


def audit(folder):
    folder=fresh(folder)
    config=context(__file__)
    m=build_default_manifest()
    base=NeuralCircuit(seed=SEED)
    alt=NeuralCircuit(seed=SEED,intrinsic_overrides={"Lat_E_L":{"init_mV":-60.}})
    try:
        changes=[]
        for pop in base.population_names:
            gids=base.population_gids(pop)
            changed=base._fp[gids]!=alt._fp[gids]
            changes.append(dict(population=pop,n=len(gids),changed_bias=int(changed[:,6].sum()),
                                changed_initial=int(changed[:,10].sum()),
                                changed_other=int(changed.sum()-changed[:,10].sum())))
        inventory=dict(config,schema="full-network-backend/2",model_id=m.model_id,version=m.version,
                       manifest_sha256=hash_file(MANIFEST_FILE),population_count_total=m.total_cells,
                       population_counts=m.population_counts,manifest_pathways=len(m.pathways),
                       registered_core_edges=m.registered_core_edges,dynamic_backend_cells=len(base.cells),
                       dynamic_backend_edges=len(base.edges),dynamic_backend_pathways=len(base.pathways),
                       contract=verify_backend(m,base,{}),pathways=base.pathways,
                       cells_are_reduced_units=True,initial_override_test=changes,
                       self_contacts=int(np.sum(base.edges[:,0]==base.edges[:,1])),
                       zero_weight_paths=[p["name"] for p in base.pathways if not p["peak_nS"]],
                       no_incoming_paths=[g for g in base.population_names if
                                          not any(p["target"]==g for p in base.pathways)])
        save(folder/"backend_inventory.json",inventory)
        valid=[np.array_equal(base.edges,alt.edges),
               all(r["changed_other"]==0 and (r["population"]=="Lat_E_L" or not r["changed_initial"])
                   for r in changes)]
    finally:
        base.close()
        alt.close()
    exposure=AcousticExposure("direct_lcn",500.,480.,1000.,.5,"Lat_E_L")
    rows=[]
    for dt in DT:
        runner=FullNetworkRunner(m,seed=SEED,dt_ms=dt,exchange_ms=.5)
        events={}
        for condition in ("H_sham","D_sham","H_TUS","D_TUS"):
            args=(dict(exposure=exposure,tus_gain_nS_per_pa=1e-5,synthetic_opt_in=True)
                  if condition.endswith("TUS") else {})
            r,raw=runner.run_raw(condition,duration_ms=20.,**args)
            events[condition]=np.column_stack((np.rint(raw["spike_times"]/dt),raw["spike_ids"])).astype("<i4")
            valid.extend([r.behavior["incomplete"],r.behavior["valid_steps"]==0,
                          r.disease_status==("unparameterized_neutral" if condition[0]=="D" else "healthy_reference"),
                          r.tus_active_time_fraction==(.5 if args else 0.)])
            rows.append(asdict(r))
        for route in ("sham","TUS"):
            valid.append(np.array_equal(events["H_"+route],events["D_"+route]))
        npz(folder/f"spikes_dt{dt}.npz",**events)
    variants=[]
    for seed in (1,2,3,4,5):
        run=FullNetworkRunner(m,seed=seed)
        row=run.run("H_sham",duration_ms=20.)
        variants.append(dict(seed=seed,graph=row.graph,n_spikes=row.n_spikes,spike_sha256=row.spike_sha256))
    valid.extend([len({r["graph"]["topology_sha256"] for r in rows+variants})==1,
                  len({r["graph"]["effective_cells_sha256"] for r in variants})==len(variants)])
    save(folder/"smoke_receipts.json",dict(config,schema="full-network-engineering-smoke-multidt/2",
         claim_boundary="Fixed engineering graph, synthetic gain. No independent animals, calibrated transfer or behavior.",
         manifest=dict(model_id=m.model_id,version=m.version,total_cells=m.total_cells,
                       registered_core_edges=m.registered_core_edges),receipts=rows,
         engineering_exposure=dict(asdict(exposure),gain_nS_per_pa=1e-5),fixed_graph_computational_seeds=variants,
         passed=bool(all(valid))))
    index(folder)
    for r in rows:
        print(r["dt_ms"],r["condition"],r["n_spikes"],r["population_spike_counts"]["Lat_E_L"],
              r["terminal_dose"]["delivered_alpha_area_nS_ms"])
    print("engineering invariants",all(valid))
    return int(not all(valid))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True,type=Path)
    raise SystemExit(audit(p.parse_args().output))
