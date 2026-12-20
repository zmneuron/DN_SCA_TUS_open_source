"""Check already saved pressure probes, including a failed JSON export. No network execution."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re

import numpy as np

from scripts.research.network_artifacts import RESEARCH, context, fresh, hash_file, index, save

BASE=RESEARCH/"cycle_07"


def audit(source, log, folder):
    reference=BASE/"solver_peer/evidence/inhibition.json"
    old=json.loads(reference.read_bytes())["results"]
    text=log.read_text()
    rows, controls, tests = [], [], {}
    for method in ("euler","exponential_midpoint"):
        for ref in old:
            h=ref["dt_ms"]
            name=f"{method}_{round(h*10000)}"
            with np.load(source/f"isolated_{name}.npz",allow_pickle=False) as f:
                t,v,exact,g,alpha=(f[k] for k in ("t_ms","V_mV","reference_mV","g_nS","exact_g_nS"))
            in_grid=round(10/h)
            # Right edge of step k is k*h, impulse is applied at the left edge of step 2.
            j=np.arange(1,in_grid+1)
            age=np.maximum(0, j-1-(.5 if method!="euler" else 0))*h/1.14
            G=1750*age*np.exp(1.-age)
            q=h*(1+G)/56
            exceeded=np.flatnonzero(q>1.)
            first_rejected=int(exceeded[0])+1 if method=="euler" and len(exceeded) else None
            stop=first_rejected-1 if first_rejected else in_grid
            y=[-50.]
            for idx in range(stop):
                a=1-q[idx] if method=="euler" else math.exp(-q[idx])
                equilibrium=(-40.-80.*G[idx])/(1.+G[idx])
                y.append(y[-1]*a+(1.-a)*equilibrium)
            err=float(np.max(abs(exact-v)))
            discrepancy=float(np.max(abs(y-v)))
            tests[name+"_voltage"]=bool(len(v)==stop+1 and np.all((v>=-80)&(v<=-40))
                and discrepancy<1e-10 and np.max(abs(alpha-g))<1e-9 and
                np.array_equal(t,h*np.arange(stop+1)))
            rows.append(dict(method=method,dt_ms=h,completed_steps=stop,rejected_step=first_rejected,
                 max_q_if_completed=float(q.max()),min_mV=float(v.min()),max_mV=float(v.max()),
                 max_error_DOP853_mV=err,max_error_discrete_mV=discrepancy))
            for code,w in (("DD",.15),("UD",100.)):
                case=f"{name}_{code}"
                expected_failure=bool(first_rejected and code=="UD")
                receipt=source/f"{case}.json"
                if expected_failure:
                    match=re.search(rf"{case} None Euler monotonicity failure at tick (\d+), GID (\d+), hG/C=([\d.]+)",text)
                    assert match, case
                    tick,gid,ratio=int(match[1]),int(match[2]),float(match[3])
                    expected=first_rejected + round(3.5/h)
                    tests[case]=not receipt.exists() and not (source/f"{case}.npz").exists() and tick==expected and (
                          1844<=gid<1956 and ratio>1 and math.isclose(ratio,q[first_rejected-1],rel_tol=1e-12))
                    row=dict(rejected_at=tick,first_gid=gid,violation=ratio,spikes=None)
                else:
                    r=json.loads(receipt.read_bytes())
                    with np.load(source/f"{case}.npz",allow_pickle=False) as f:
                        ev,st=f["events"],f["ports"]
                    digest=sha256(ev.astype("<i4").tobytes()).hexdigest()
                    count=int(((ev[:,1]>=1844)&(ev[:,1]<1956)).sum())
                    ok=(digest==r["spike_sha256"] and (method!="euler" or digest==ref[code]["spike_sha256"])
                        and r["numerics"]["membrane_solver"]==method and st.shape==(112,3,7)
                        and not np.any(st[:,(0,2),:]) and np.allclose(st[:,1,1],w*17.5,atol=1e-10,rtol=0)
                        and r["population_spike_counts"]["Lat_I_NO_L"]==count==0)
                    tests[case]=bool(ok)
                    row=dict(rejected_at=None,first_gid=None,violation=None,spikes=count,
                             diagnostics=r["numerics"],sha256=digest)
                controls.append(dict(case=case,dt_ms=h,peak_nS=w,old_euler_count=ref[code]["simulated_spikes"],**row))
    errors=[r["max_error_DOP853_mV"] for r in rows if r["method"]=="exponential_midpoint"]
    tests["midpoint_convergence"]=all(x>y for x,y in zip(errors,errors[1:])) and errors[-1]<.1
    failures=[k for k,v in tests.items() if not v]
    save(folder/"receipt.json",dict(context(__file__,reference,BASE/"protocol.md",log),
        input_files={p.name:hash_file(p) for p in sorted(source.iterdir())},source=source.as_posix(),
        read_only=True,raw_arrays_reused=True,simulations_executed=0,results=rows,network=controls,
        error_ratios=[b/a for a,b in zip(errors,errors[1:])],
        checks=tests,failures=failures,engineering_checks=not failures))
    index(folder)
    print("DOP853 max absolute errors (mV)",errors)
    print(len(tests),"checks",failures)
    return int(bool(failures))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("source","log","output"):
        p.add_argument("--"+arg,required=True,type=Path)
    args=p.parse_args()
    raise SystemExit(audit(args.source,args.log,fresh(args.output)))
