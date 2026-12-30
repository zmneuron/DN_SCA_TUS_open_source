"""Inspect the live default scaffold and record short MP entry tests, without calibration."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import math
from pathlib import Path
import traceback

import numpy as np

from dn_sca_tus.full_network import (AcousticExposure, FullNetworkRunner, build_default_manifest,
                                     cell_endpoints, roster, summarize_cells)
from dn_sca_tus.full_network.backend import NeuralCircuit
from dn_sca_tus.full_network.contract import verify_backend
from dn_sca_tus.full_network.motor import causal_motor_handoff
from dn_sca_tus.full_network.spec import MANIFEST_FILE
from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, npz, save

PROTOCOL = RESEARCH / "cycle_10/smoke_protocol.md"
SEED = 20261219
DT = (.1, .05, .025)
CONDITIONS = ("H_sham","D_sham","H_TUS","D_TUS")
LEGACY = AcousticExposure("direct_lcn", 500., 480., 1000., .5, "Lat_E_L")
FRACTIONAL = AcousticExposure("direct_lcn", 500., 480., 320., .37, "Lat_E_L", .0875, 20.)
GAIN = 1.e-5


def inventory(out, manifest, meta):
    circuit = NeuralCircuit(seed=SEED, structure_seed=manifest.seed, dt_ms=.1, exchange_ms=.5, mode="MP")
    try:
        contract = verify_backend(manifest,circuit,{})
        edges = circuit.edges
        zero = [r for r in circuit.pathways if r["peak_nS"]==0]
        npz(out/"backend.npz", edges=edges, fp=circuit._fp, ip=circuit._ip, paths=circuit._paths,
            candidate=np.array([r["candidate_Lat_to_VL"] for r in circuit.cells], dtype=np.uint8))
        ranks = []
        for pop in manifest.populations:
            gids = circuit.population_gids(pop.name)
            ranks.append(dict(**asdict(pop),gid_first=int(gids[0]),gid_last=int(gids[-1]),
                              incoming_addresses=int(np.isin(edges[:,1], gids).sum()),
                              outgoing_addresses=int(np.isin(edges[:,0], gids).sum())))
        result = dict(meta,schema="full-network-backend/3",model_id=manifest.model_id,version=manifest.version,
            manifest_sha256=hash_file(MANIFEST_FILE), population_count_total=manifest.total_cells,
            population_counts=manifest.population_counts, populations=ranks, manifest_pathways=len(manifest.pathways),
            registered_core_edges=manifest.registered_core_edges, dynamic_backend_cells=len(circuit.cells),
            dynamic_backend_edges=len(edges), dynamic_backend_pathways=len(circuit.pathways),
            contract=contract, pathways=circuit.pathways, cells_are_reduced_units=True,
            self_contacts=int(np.sum(edges[:,0]==edges[:,1])), zero_weight_paths=[r["name"] for r in zero],
            zero_weight_addresses=sum(r["n_edges"] for r in zero),
            positive_weight_addresses=len(edges)-sum(r["n_edges"] for r in zero),
            no_incoming_paths=[r["name"] for r in ranks if r["incoming_addresses"]==0],
            default_disease="SCA_unspecified",disease_status="unparameterized_neutral",
            parameter_archive_sha256=hash_file(out/"backend.npz"), parameter_snapshot_dt_ms=.1,
            active_mode="MP", default_membrane_solver="euler",
            structure_is_biologically_validated=False, behavior_model_connected=False)
        save(out/"backend_inventory.json",result)
    finally:
        circuit.close()


def clean(table):
    return {pop:{k:(None if isinstance(v,float) and math.isnan(v) else v) for k,v in row.items()}
            for pop,row in table.items()}


def entry(out, runner, name, h, condition, exposure):
    args=({"exposure":exposure,"tus_gain_nS_per_pa":GAIN,"synthetic_opt_in":True}
          if condition.endswith("_TUS") else {})
    receipt, raw = runner.run_raw(condition, duration_ms=20., observation_start_ms=10., record_inputs=True,
                                  record_motor=True, **args)
    events = np.column_stack((np.rint(raw["spike_times"]/h), raw["spike_ids"])).astype("<i4")
    units = raw["motor_units"]
    bundle = dict(events=events, stats=raw["port_stats"], **raw["port_sources"],
                  motor_units=units,motor_pools=raw["motor_pools"])
    for i in (0,1):
        stream, pending = causal_motor_handoff(units,block_ms=.5,additional_delay_ms=.5*i)
        bundle[f"handoff{i}"] = stream
        bundle[f"pending{i}"] = pending
    cells = cell_endpoints(raw, start_ms=10.)
    bundle.update(cells)
    npz(out/f"{name}.npz", **bundle)
    return dict(asdict(receipt),case=name, archive_sha256=hash_file(out/f"{name}.npz"),
                observation_ms=[10,20],population_endpoints=clean(summarize_cells(cells,roster(raw))),
                handoff_block_lags=[1,2], behavioral_prediction=False)


def run(out):
    m = build_default_manifest()
    meta = context(__file__,PROTOCOL)
    inventory(out,m,meta)
    rows, failures = [], []
    for h in DT:
        runner = FullNetworkRunner(m,seed=SEED,dt_ms=h,exchange_ms=.5)
        for group,exposure,conditions in (("legacy_drive",LEGACY,CONDITIONS),
                                         ("partial_gate",FRACTIONAL,CONDITIONS[2:])):
            for condition in conditions:
                case = f"{group}_{round(h*10000)}_{condition}"
                try:
                    row = entry(out,runner,case,h,condition,exposure)
                    rows.append(row)
                    gate = row["exposure_delivery"]
                    print(case,row["n_spikes"],row["population_spike_counts"]["Lat_E_L"],
                          gate["scheduled_events_per_cell"],gate["pending_events_per_cell"],flush=True)
                except Exception:
                    failures.append(dict(case=case,trace=traceback.format_exc()))
                    print(failures[-1],flush=True)
    ok = not failures and len(rows)==18 and meta==context(__file__,PROTOCOL)
    save(out/"smoke_receipts.json", dict(meta,schema="full-network-engineering-smoke-multidt/3",
         claim_boundary="Synthetic gain, unparameterized disease, no animal measurements or embodied feedback.",
         manifest=dict(model_id=m.model_id,version=m.version,total_cells=m.total_cells,
                       registered_core_edges=m.registered_core_edges), receipts=rows,
         legacy_input=dict(asdict(LEGACY),gain_nS_per_pa=GAIN), fractional_input=dict(asdict(FRACTIONAL),gain_nS_per_pa=GAIN),
         all_computed=ok, failures=failures, independent_check=False))
    index(out)
    print("computation complete",ok)
    return int(not ok)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    raise SystemExit(run(fresh(p.parse_args().output)))
