"""Run only the missing MF mechanism interventions. Do not resample the old controls."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import itertools
import json
from pathlib import Path
import traceback

import numpy as np

from dn_sca_tus.full_network import DiseaseProfile, FullNetworkRunner, build_default_manifest
from scripts.research import independent_network_solver as reference, network_rescore as archive
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, npz, save

PLAN = RESEARCH/"cycle_12/mf_protocol.md"
HIST = RESEARCH/"cycle_02/lat_v2"
SHA = "2e1b9e5ca4f8eb997997a06b3f76a831532710b74c84eba99630756ce35943ca"
ARCHIVED = {"1111":"intact","0111":"drop_direct_MF_PC","1100":"drop_relay_PC","0100":"drop_both_MF_PC"}
KEYS = (("mossy_fibers_to_purkinje",),("MF_to_Granule",),("Granule_to_PC",),
        ("Basket_to_PC","Stellate_to_PC"))
CELLS = ["".join(bits) for bits in itertools.product("01",repeat=4)]
DESIGN = [(group,cell) for group in ("rest","driven") for cell in CELLS]
SEED = 20261219


def overrides(cell):
    if cell not in CELLS:
        raise ValueError("four binary switches required")
    return {name:0. for bit,paths in zip(cell,KEYS) if bit=="0" for name in paths}


def command(ms):
    return reference.input_block(round(ms/.5)%200,True)[1]


def prepare():
    archive.verify_inputs(HIST,SHA)
    rows,missing = {},[]
    for drive,bits in DESIGN:
        name = drive+"_"+bits
        meta = {"condition":"D_sham","drive":drive,"switches":bits,"paths":overrides(bits)}
        if bits in ARCHIVED:
            stem = f"{ARCHIVED[bits]}_{drive}_{SEED}_0.1_2000"
            content = json.loads((HIST/(stem+".json")).read_bytes())
            r = content["receipt"]
            if (r["overrides"]["pathways"]!=meta["paths"] or r["overrides"]["intrinsic"] or
                    content["driven"]!=(drive=="driven") or r["mode"]!="MP" or
                    r["dt_ms"]!=.1 or r["condition"]!="D_sham" or r["duration_ms"]!=2000):
                raise ValueError("archived treatment differs from design")
            meta["reuse"] = stem
        else:
            meta["reuse"] = None
            missing.append((drive,bits))
        rows[name] = meta
    if len(rows)!=32 or len(missing)!=24:
        raise ValueError("missing intervention")
    return rows,missing


def simulate(folder,drive,bits):
    if bits in ARCHIVED or (drive,bits) not in DESIGN:
        raise ValueError("do not simulate an archived cell or unknown combination")
    info = dict(drive=drive,switches=bits,seed=SEED,dt_ms=.1,duration_ms=2000.,
                override=overrides(bits))
    name = drive+"_"+bits
    base = fresh(folder/name)
    save(base/"start.json",info)
    try:
        profile = DiseaseProfile("mf_switches_"+bits,overrides(bits))
        runner = FullNetworkRunner(build_default_manifest(),dt_ms=.1,exchange_ms=.5,mode="MP",
            seed=SEED,membrane_solver="euler",disease_profiles={"SCA_unspecified":profile})
        r,raw = runner.run_raw("D_sham",duration_ms=2000.,observation_start_ms=1000.,
            input_provider=command if drive=="driven" else None,
            input_sampling="exchange_hold",record_inputs=True)
        ev = np.column_stack((np.rint(raw["spike_times"]/.1),raw["spike_ids"])).astype("<i4")
        npz(base/"ports.npz",events=ev,stats=raw["port_stats"],**raw["port_sources"])
        save(base/"record.json",raw["receipt"])
        if (r.disease_status!="profiled_hypothesis" or not r.behavior["incomplete"] or
                r.behavior["valid_steps"]!=0 or r.tus_route!="sham" or r.animal_count or
                not r.terminal_projection["checked_from_spikes"] or r.biological_validation):
            raise ValueError("run exceeds registered scope")
        status = dict(**info,complete=True,spikes=len(ev),spike_sha256=r.spike_sha256,
                      max_hG_over_C=r.numerics["max_hG_over_C"])
    except Exception:
        status = dict(**info,complete=False,failure=traceback.format_exc())
    save(base/"status.json",status)
    return status


def run(folder,workers):
    rows,missing = prepare()
    src = (__file__,PLAN,HIST/"sha256.json",reference.__file__,archive.__file__)
    start = context(*src)
    save(folder/"design.json",dict(**start,seed=SEED,parameters=rows,workers=workers,
         structure_unchanged=True,mode="MP",solver="euler",split_ms=1000,design="ABCD"))
    results = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(simulate,folder,*cell):cell for cell in missing}
        for job in as_completed(jobs):
            drive,bits = jobs[job]
            name = drive+"_"+bits
            try:
                row = job.result()
            except Exception:
                row = dict(complete=False,failure=traceback.format_exc())
            results[name] = row
            print(name,row["complete"],row.get("spikes"),row.get("failure",""),flush=True)
    unchanged = context(*src)==start
    ok = unchanged and all(r["complete"] for r in results.values())
    save(folder/"receipt.json",dict(**start,results=dict(sorted(results.items())),
         reused=8,requested_new=len(missing),completed_new=sum(r["complete"] for r in results.values()),
         all_computed=ok,unchanged=unchanged,independent_reconstruction=False,
         calibrated_profile=False,generated_behavior=False,acoustic_intervention=False))
    index(folder)
    return ok


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--workers",type=int,choices=range(1,9),default=4)
    args = parser.parse_args()
    raise SystemExit(int(not run(fresh(args.output),args.workers)))
