"""Offline post-arrival audit. Events, not the neural system, are held fixed."""
from __future__ import annotations

import argparse
from functools import lru_cache
import gzip
import json
import math
from pathlib import Path

import numpy as np
import scipy
from scipy.linalg import expm
from scipy.signal import lfilter
from scipy.special import gammainc

from scripts.research import network_rescore as archive, network_spike_support as tables
from scripts.research.network_artifacts import RESEARCH, SOURCE, context, fresh, hash_file, index, save
from scripts.research.network_spike_support import STATES, require, validate_events, write_table

PLAN = RESEARCH/"cycle_11/arrival_protocol.md"
SHORT, LONG = (RESEARCH/"cycle_10"/key for key in ("entry_01", "late_01"))
PEER = RESEARCH/"cycle_08/port_peer"
SHA = {
    SHORT: "c66d6948d45825b029af458b7c9922368d7a189b71a7462c57c7d7df3aa2e9e4",
    LONG: "8fbd80feac9b6f929c79e4b002a8b186d8958469513c482752455c9310938fe3",
    PEER: "9f5c7da0def64daa2c91b3934a34bca827256043e211cf2ce41fd6333b46b0bb",
}
DT = (.1, .05, .025)
MODES = ("MP","MR","M0")
RATE, SLOW = 46.08, 100.
AREAS = ("right", "exact_impulses", "continuous")
ORIGINS = ("initial", "before", "within")


def read_archives():
    files = [archive.verify_inputs(p,SHA[p]) for p in (SHORT,LONG)]
    require(hash_file(PEER/"SHA256SUMS")==SHA[PEER], "peer inventory drift")
    locked = {p:h for h,p in (s.split("  ") for s in (PEER/"SHA256SUMS").read_text().splitlines())}
    for name in ("collision_mr.npz","collision_mr.json","mr_reference.npz"):
        require(hash_file(PEER/"results"/name)==locked["results/"+name], "MR drift")
    return files+[3]


def trajectories():
    """Return every independently addressed record, including redundant neutral controls."""
    receipts = json.loads((SHORT/"smoke_receipts.json").read_bytes())["receipts"]
    for r in receipts:
        key = r["case"]
        kind,_,arm = key.partition("_"+str(round(10000*r["dt_ms"]))+"_")
        require(arm==r["condition"] and kind in ("legacy_drive","partial_gate"),"condition label")
        yield "entry",kind+"_"+arm,key,r,SHORT/(key+".npz")
    for solver in ("euler","exponential_midpoint"):
        for h in DT:
            group = LONG/f"{solver}_{round(h*10000)}"
            with gzip.open(group/"exchange.json.gz") as fp:
                receipts = json.load(fp)["state_receipts"]
            for state in STATES:
                r = receipts[state]
                require(r["overrides"]["profile_name"]==state and r["dt_ms"]==h and
                        r["numerics"]["membrane_solver"]==solver,"mismatched archived cell")
                yield "late",solver+"_"+state,group.name+"_"+state,r,group/(state+".npz")
    r = json.loads((PEER/"results/collision_mr.json").read_bytes())
    yield "peer","mr_collision","collision_mr",r,PEER/"results/collision_mr.npz"


def extract(tag, r, path, graph, vl, links):
    h = r["dt_ms"]
    a,b = [round(t/h) for t in r["terminal_window_ms"]]
    require(r["graph"]["topology_sha256"]==graph and r["mode"]==("MR" if tag=="peer" else "MP")
            and r["duration_ms"]==b*h and r["behavior"]["incomplete"] and not r["animal_count"]
            and r["behavior"]["valid_steps"]==0 and not r["biological_validation"] and h in DT,
            "unexpected graph or run")
    require("Lat_to_VL" not in r["overrides"]["pathways"] and
            "VL_R" not in r["overrides"]["intrinsic"], "changed projection")
    with np.load(path,allow_pickle=False) as data:
        if tag=="peer":
            ticks = np.rint(data["times"]/h)
            require(np.allclose(ticks*h,data["times"],rtol=0.,atol=1e-13),
                    "spike time does not lie on grid")
            events = np.column_stack((ticks, data["ids"])).astype("<i4")
        else:
            events = data["events"]
        validate_events(events,2576,b,r["spike_sha256"])
        raw = data["arrivals"]
        require(not raw[1,:,3].any(), "non-network LATIN pulses")
        by_target = raw[0,:,3]
        surrogate = data["delivered"][2,vl,0]
    contact = np.bincount(links[:,0], minlength=2576)
    t,g = events.T
    sends = contact[g]>0
    g = g[sends]
    delivered = t[sends].astype(np.int64) + round(3/h)
    current = (delivered>=a)&(delivered<b)
    source_n = np.bincount(g[current], minlength=2576)
    target_n = np.bincount(links[:,1],weights=source_n[links[:,0]],minlength=2576)
    require(np.array_equal(by_target[:,0],target_n) and np.array_equal(by_target[:,1],target_n),
            "target contacts or mass differ")
    counts = np.bincount(delivered, weights=contact[g], minlength=b+1)
    require(counts.sum()==float(contact[g].sum()),"projection accounting")
    if tag=="peer":
        matrix = np.zeros((len(vl),b))
        for i,j in links:
            ticks = delivered[(g==i)&(delivered<b)]
            np.add.at(matrix[j-vl[0]],ticks,1.)
        check_mr_targets(matrix,surrogate,a,h)
    else:
        require(not surrogate.any(),"surrogate on MP trajectory")
    return h,a,b,counts


def check_mr_targets(inp, s, a, h):
    d = math.exp(-h/SLOW)
    rate = np.full(len(inp),RATE/len(inp))
    out = np.zeros_like(inp)
    obs = np.zeros_like(inp)
    x,g = np.zeros(len(inp)),np.zeros(len(inp))
    for j in range(inp.shape[1]):
        rate = rate*d + inp[:,j]*(-math.expm1(-h/SLOW))/h
        out[:,j] = h*rate
        x += math.e*out[:,j]
        g = math.exp(-h)*(g+h*x)
        x *= math.exp(-h)
        obs[:,j] = g
    with np.load(PEER/"results/mr_reference.npz",allow_pickle=False) as ref:
        require(np.array_equal(inp,ref["arrived_latin"]), "MR contact grid")
        for note,y,z in (("input",out,ref["delivered_surrogate"]),("g",obs,ref["conductance"]),
                         ("peak",s[:,1],out[:,a:].sum(axis=1)),("area",s[:,2],h*obs[:,a:].sum(axis=1))):
            require(np.allclose(y,z,atol=0.,rtol=1e-10),"MR target mismatch "+note)


def filtered(t):
    """Cumulative area at t for unit arrived peak, jump to 1/100 nS/ms, tau_ex=1."""
    t = np.asarray(t)
    a = 1-1/SLOW
    return math.e*(-np.expm1(-t/SLOW) - np.exp(-t/SLOW)/SLOW *
                   (-np.expm1(-a*t)/a + gammainc(2.,a*t)/(a*a)))


def matrix_reference(mode, t):
    # Rate, alpha driver, alpha conductance, cumulative area.
    a = np.array([[-1/SLOW,0.,0.,0.],[math.e,-1.,0.,0.],[0.,1.,-1.,0.],[0.,0.,1.,0.]])
    if mode=="M0":
        a[0,0] = 0.
    initial = {"MP":[0.,math.e,0.,0.],"MR":[1/SLOW,0.,0.,0.],"M0":[1.,0.,0.,0.]}[mode]
    return float((expm(t*a) @ initial)[3])


def constant(t):
    return math.e*(t-2+(t+2)*math.exp(-t))


def check_references():
    rows = []
    for name in MODES:
        for a,b in ((0,.00625),(0,.1),(.1,.2),(1,1.5),(1,8),(0,20),(13,40),(0,5000),(2000,5000)):
            fn = {"MP":lambda t: math.e*gammainc(2.,t), "MR":filtered, "M0":constant}[name]
            ref = matrix_reference(name,b)-matrix_reference(name,a)
            value = float(fn(b)-fn(a))
            diff = abs(value-ref)/max(1.,abs(ref))
            require(diff<=1e-10, "matrix reference "+name)
            rows.append(dict(mode=name,start_ms=a,stop_ms=b,closed_form=value,
                             matrix_exponential=ref,scaled_error=diff))
    return rows

@lru_cache(maxsize=6)
def weights(h,a,b):
    """Apply the adjoint of the slow filter to the window, once per grid."""
    clock = np.arange(b)
    delta = h*np.arange(1,b+1)
    suffix = np.r_[np.cumsum((h*delta*np.exp(1.-delta))[::-1])[::-1],0.]
    left = np.maximum(a-clock,0)
    right = b-clock
    sampled = suffix[left]-suffix[right]
    exact = math.e*(gammainc(2.,right*h)-gammainc(2.,left*h))
    surv = math.exp(-h/SLOW)
    def adjoint(signal):
        return lfilter([-math.expm1(-h/SLOW)],[1.,-surv],signal[::-1])[::-1]
    occupied = (clock>=a).astype(float)
    rate_w = (adjoint(sampled),adjoint(exact),filtered(right*h)-filtered(left*h),adjoint(occupied))
    # One unit stored at t=0 gives mass (1-d)*d^i per bin. In the initial
    # condition the C solver applies h*r0*d^(i+1) instead of this exact mass.
    stored = RATE*h/math.expm1(h/SLOW)
    initial = np.array([stored*rate_w[0][0],stored*rate_w[1][0],
                        SLOW*RATE*rate_w[2][0],stored*rate_w[3][0]])
    fixed = np.array([h*sampled.sum(),h*exact.sum(),constant(b*h)-constant(a*h),(b-a)*h])*RATE
    return (sampled,exact,exact,occupied),rate_w,initial,fixed


def split_counts(counts,a,b,h,factor):
    """A peak at b is pending. Origins are based on graph arrival, not soma spike."""
    require(a>=0 and a<b<=len(counts) and factor in (1,2,4) and h>0 and
            np.all(np.isfinite(counts)) and np.all(counts>=0),"bad time grid")
    old_at = np.flatnonzero(counts[:b])
    inp = counts[old_at]
    ix = old_at*factor
    num = int(np.searchsorted(old_at,a))
    mp,mr,rate,fixed = weights(h/factor,a*factor,b*factor)
    results = {}
    for mode,w in (("MR",mr),("MP",mp),("M0",None)):
        v = np.zeros((3,4))
        if mode=="M0":
            v[0] = fixed
        else:
            if mode=="MR":
                v[0] = rate
            for j,z in enumerate(w):
                weighted = z[ix]*inp
                v[1,j],v[2,j] = weighted[:num].sum(),weighted[num:].sum()
        require(np.all(v>=0) and np.all(np.isfinite(v)), "invalid contribution")
        parts = {k+"_"+origin:float(v[i,j]) for i,origin in enumerate(ORIGINS)
                 for j,k in enumerate((*AREAS,"peaks"))}
        parts.update({k:float(v[:,j].sum()) for j,k in enumerate((*AREAS,"peaks"))})
        results[mode] = dict(**parts, observation_error=parts["right"]-parts["exact_impulses"],
                             delivery_error=parts["exact_impulses"]-parts["continuous"],
                             initial_share=None if not parts["right"] else parts["right_initial"]/parts["right"])
    # Conservation of finite stored mass across a window. Initial reservoir at
    # the left boundary excludes contacts arriving exactly on that boundary.
    store = RATE*(h/factor)/math.expm1(h/(factor*SLOW))
    def residual(k):
        before = old_at<k
        return float(store*math.exp(-k*h/SLOW) +
                     np.sum(inp[before]*np.exp(-(k-old_at[before])*h/SLOW)))
    old,new = residual(a),residual(b)
    balance = old + float(inp[num:].sum()) - new
    delivered = results["MR"]["peaks"]
    error = abs(balance-delivered)/max(1.,abs(delivered))
    require(error<=1e-10,"rate reservoir imbalance")
    return results,dict(stored_start_nS=old,stored_end_nS=new,expected_nS=balance,
                        delivered_nS=delivered,scaled_error=error)


def trajectory_rows(tag,arm,key,r,path,graph,vl,links):
    h,start,end,c = extract(tag,r,path,graph,vl,links)
    for a,src in ((start,"terminal_window"),(0,"terminal_dose")):
        meta = dict(tag=tag,arm=arm,case=key,solver=r["numerics"]["membrane_solver"],
                    registered_mode=r["mode"],seed=r["seed"],neural_dt_ms=h,
                    window=src,start_ms=a*h,stop_ms=end*h,
                    before_nS=int(c[:a].sum()),at_start_nS=int(c[a]),arrived_nS=int(c[a:end].sum()),
                    at_end_nS=int(c[end]),pending_nS=int(c[end:].sum()))
        for factor in (1,2,4):
            settings, balance = split_counts(c,a,end,h,factor)
            if factor==1:
                baseline = settings
            for mode,vals in settings.items():
                actual = r["mode"]==mode and factor==1
                max_error = 0.
                if actual:
                    obs = r[src]
                    require(obs["native_arrived_peak_sum_nS"]==meta["arrived_nS"], "arrived count")
                    for field,k in (("delivered_peak_sum_nS","peaks"),("delivered_alpha_area_nS_ms","right")):
                        expected = vals[k]
                        err = abs(obs[field]-expected)/max(1.,abs(expected))
                        require(err <= 1e-10 and (expected!=0. or obs[field]==0.),"native mismatch "+key+" "+k)
                        max_error = max(max_error,err)
                for k in ("continuous","continuous_initial","continuous_before","continuous_within"):
                    require(vals[k]==baseline[mode][k], "continuous answer changed with virtual grid")
                if mode=="MP":
                    require(vals["exact_impulses"]==vals["continuous"] and
                            vals["peaks"]==meta["arrived_nS"], "MP identity")
                yield dict(**meta,factor=factor,read_dt_ms=h/factor,mode=mode,as_recorded=actual,
                           max_recorded_error=max_error if actual else None,**vals),balance if mode=="MR" else None


def contrasts(rows):
    store = {(r["solver"],r["mode"],r["neural_dt_ms"],r["window"],r["arm"].rsplit("_",1)[-1]):r
             for r in rows if r["tag"]=="late" and r["factor"]==1}
    out = []
    for solver in ("euler","exponential_midpoint"):
        for mode in MODES:
            for wnd in ("terminal_window","terminal_dose"):
                for h in DT:
                    packet = [store[solver,mode,h,wnd,s] for s in STATES]
                    for k in (*AREAS,"peaks"):
                        dd,ud,du,uu = seq = [item[k] for item in packet]
                        out.append(dict(solver=solver,readout=mode,window=wnd,neural_dt_ms=h,field=k,
                                        **dict(zip(STATES,seq)),input_change=ud-dd,intrinsic_change=du-dd,
                                        total=uu-dd,interaction=math.fsum((uu,-ud,-du,dd))))
    return out


def grid_change(rows):
    store = {(r["tag"],r["arm"],r["mode"],r["window"],r["neural_dt_ms"]):r
             for r in rows if r["tag"]!="peer" and r["factor"]==1}
    out = []
    for key,r in store.items():
        if key[-1]==DT[-1]:
            continue
        fine = store[(*key[:-1],key[-1]/2)]
        delta = {k:fine[k]-r[k] for k in (*AREAS,"delivery_error","observation_error")}
        require(math.isclose(delta["right"],math.fsum(delta[k] for k in
                ("continuous","delivery_error","observation_error")),rel_tol=1e-10,abs_tol=1e-10),"closure")
        out.append(dict(coarse=r["case"],fine=fine["case"],mode=r["mode"],window=r["window"],**delta))
    return out


def run(out):
    checked = read_archives()
    graph,groups,links,_,_ = archive.read_graph()
    vl = groups["VL_R"]
    params = json.loads((SOURCE/"backend/neural_parameters.json").read_bytes())
    require(params["slow_rate_tau_ms"]==SLOW and params["rate_filter_initial_Hz"]==60 and
            np.all(np.bincount(links[:,1])[vl]==12),"unexpected source rate")
    tests = check_references()
    write_table(out/"matrix.csv",tests)
    rows, balances = [],[]
    for inputs in trajectories():
        for row, ledger in trajectory_rows(*inputs,graph,vl,links):
            rows.append(row)
            if ledger:
                balances.append(dict(case=row["case"],window=row["window"],factor=row["factor"],
                                     arrived_nS=row["arrived_nS"],**ledger))
        print(inputs[2],"checked",flush=True)
    require(len(rows)==43*2*3*3 and sum(r["as_recorded"] for r in rows)==86,"incomplete coverage")
    for key,table in (("areas",rows),("balance",balances),("contrasts",contrasts(rows)),
                      ("grid_changes",grid_change(rows))):
        write_table(out/(key+".csv"),table)
    summary = dict(context(__file__,PLAN,archive.__file__,tables.__file__,archive.ARCHIVE,
                   PEER/"SHA256SUMS",SHORT/"sha256.json",LONG/"sha256.json"),
        verified_input_files=checked,scipy=scipy.__version__,simulations_executed=0,
        cases=43,archived_projection_windows=86,rows=len(rows),
        peak_units="nS",area_units="nS ms",surrogate_rate_initial_nS_per_ms=RATE,
        max_recorded_scaled_error=max(r["max_recorded_error"] for r in rows if r["as_recorded"]),
        max_balance_scaled_error=max(r["scaled_error"] for r in balances),
        max_matrix_scaled_error=max(r["scaled_error"] for r in tests),
        scope="All alternative modes and refinements use frozen graph contacts. No neural feedback recomputation.",
        readout_verified=True,trajectory_convergence_verified=False)
    save(out/"receipt.json",summary)
    index(out)
    print("rows",len(rows),"errors",[(k,v) for k,v in summary.items() if k.startswith("max_")])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    run(fresh(parser.parse_args().output))
