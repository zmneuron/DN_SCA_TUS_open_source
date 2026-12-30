"""Run only the two frozen late-window synthetic pulses with the production public runner."""
import argparse
from pathlib import Path
import traceback

import numpy as np

from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest
from scripts.research import check_network_alpha_tails as diagnosis
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, npz, save

PLAN = RESEARCH/"cycle_12/tail_repair.md"


def run(out):
    files = (__file__,PLAN,diagnosis.__file__)
    fixed = context(*files)
    runner = FullNetworkRunner(build_default_manifest(),seed=20261219,mode="MP",dt_ms=.1,
                               exchange_ms=.5,membrane_solver="euler")
    pulse = AcousticExposure("direct_lcn",1.,480.,1000.,.5,"Lat_E_L",0.,.1)
    cases = []
    save(out/"design.json",dict(fixed,pulse=vars(pulse),gain=1.,dt_ms=.1,seed=20261219,
                                condition="D_TUS",time_windows_ms=[[900,910],[960,970]]))
    for start in (900,960):
        tag = str(start)
        reference,_ = diagnosis.exact_area([(1,.2)],.1,1.2,10*start,10*(start+10))
        row = dict(start_ms=start,reference_decimal=str(reference),float_reference=float(reference))
        try:
            r,x = runner.run_raw("D_TUS",exposure=pulse,duration_ms=start+10,record_inputs=True,
                            tus_gain_nS_per_pa=1.,synthetic_opt_in=True,
                            observation_start_ms=start,input_sampling="exchange_hold")
            events = np.column_stack([np.rint(x["spike_times"]/.1),x["spike_ids"]]).astype("<i4")
            save(out/(tag+".json"),x["receipt"])
            npz(out/(tag+".npz"),events=events,stats=x["port_stats"],**x["port_sources"])
            y = x["port_sources"]["delivered"][1,:,:,2]
            expected = np.zeros_like(y)
            expected[x["population_gids"]["Lat_E_L"],0] = float(reference)
            checks = dict(areas=np.array_equal(y,expected),no_late_injections=not x["port_sources"]["arrivals"][1].any(),
                       clock=r.terminal_window_ms==[float(start),float(start+10)],gate=r.tus_active_blocks==1,
                       labels=r.disease_status=="unparameterized_neutral" and r.disease_profile=="SCA_unspecified"
                        and r.behavior["incomplete"] and r.behavior["valid_steps"]==0 and
                        not r.animal_count and not r.biological_validation)
            row.update(checks=checks,passed=all(checks.values()),events=len(events),positive=int(np.sum(y>0)))
        except Exception:
            row.update(passed=False,failure=traceback.format_exc())
        cases.append(row)
        print(row,flush=True)
    ok = context(*files)==fixed and all(r["passed"] for r in cases)
    save(out/"receipt.json",dict(fixed,cases=cases,passed=ok))
    index(out)
    return ok


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    raise SystemExit(int(not run(fresh(p.parse_args().output))))
