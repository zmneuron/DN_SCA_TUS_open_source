"""Compare recorded discrete alphas to a cold-receptor continuous rate reference.

Read-only, linear pre-arrival probe. No network stepping and no dose model.
Units throughout: ms, nS, nS/ms, and nS ms.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import json
import math
from pathlib import Path

import numpy as np
import scipy
from scipy.integrate import solve_ivp
from scipy.special import gammainc

from scripts.research import network_rescore as history, network_spike_support as tables
from scripts.research.network_artifacts import RESEARCH, SOURCE, context, fresh, index, save
from scripts.research.network_spike_support import require, write_table

PLAN = RESEARCH / "cycle_11/rate_protocol.md"
RAW = RESEARCH / "cycle_08/clock_01"
CHECKED = RESEARCH / "cycle_08/clock_check_01"
RAW_HASH = "6b2aa56814604e0b1336820e1ac9a4a3a5ab6f7031fe547e843b1ba0016ab58f"
GRID_HASH = "fa82e3ba177e32c172034ff4e64a051a5629db7dd0261bec88fe693d5651fec0"
HORIZON = 1.5
STEPS = tuple(1/(10*2**i) for i in range(7))
MODES = ("M0", "MR", "MP")


@dataclass(frozen=True)
class Drive:
    rate: float
    lam: float
    tau: float
    until: float
    right: bool

    def __post_init__(self):
        if not (all(math.isfinite(x) for x in (self.rate, self.lam, self.tau, self.until))
                and self.rate >= 0 and self.tau > 0 and 0 <= self.lam < 1/self.tau
                and 0 < self.until <= HORIZON):
            raise ValueError("reference supports nonnegative, slowly varying finite input only")


DRIVES = {"M0": Drive(46.08, 0., 1., 1.5, False),
          "MR": Drive(46.08, .01, 1., 1.5, False),
          "MP": Drive(0., 0., 1., 1.5, False),
          "Lat_gate_per_target": Drive(.01, 0., 1.2, 1., True)}


def integral_exp(t, lam):
    return np.asarray(t) if lam == 0 else -np.expm1(-lam*t)/lam


def continuous(t, drive):
    """Return the conductance and its cumulative time integral for t >= 0."""
    t = np.asarray(t, dtype=float)
    require(np.all(np.isfinite(t)) and np.all(t >= 0), "invalid time")
    r, lam, tau = drive.rate, drive.lam, drive.tau
    a = 1/tau-lam

    def uncut(x):
        j = gammainc(2., a*x)/(a*a)  # integral of u exp(-a u)
        y = np.exp(-lam*x)
        g = math.e / tau * y*j
        area = math.e*tau * (integral_exp(x, lam) - y*(integral_exp(x, a) + j/tau))
        return g, area

    g, area = uncut(t)
    tail_g, tail_area = uncut(np.maximum(0., t-drive.until))
    tail_rate = r*math.exp(-lam*drive.until)
    return r*g-tail_rate*tail_g, r*area-tail_rate*tail_area


def integrate_ode(drive):
    """Independent cascade with continuous states. Split at the on/off transition."""
    def rhs(_time, state):
        r, x, g, _ = state
        return (-drive.lam*r, math.e*r-x/drive.tau, (x-g)/drive.tau, g)

    y = np.array([drive.rate, 0., 0., 0.])
    nodes = sorted({0., 1., drive.until, HORIZON})
    samples = {0.: y.copy()}
    for a, b in zip(nodes, nodes[1:]):
        if a >= drive.until:
            y[0] = 0.
        sol = solve_ivp(rhs, (a,b), y, method="DOP853", rtol=2e-13, atol=1e-15, max_step=.035)
        require(sol.success and sol.t[-1] == b, "ODE did not reach the boundary")
        y = sol.y[:, -1].copy()
        samples[b] = y.copy()
    return samples


def kernel_integral(u, tau):
    return math.e*tau*gammainc(2., np.maximum(u, 0.)/tau)


def exact_impulses(at, peak, tau, start, end):
    """Integrate over the full causal tail, including emissions before start."""
    return float(peak @ (kernel_integral(end-at, tau) - kernel_integral(start-at, tau)))


def decompose(drive, step, start):
    n = round(HORIZON/step)
    onset = round(start/step)
    bins = round(drive.until/step)
    require(0 <= onset < n and all(math.isclose(k*step,t,abs_tol=1e-13,rel_tol=0.)
            for k,t in ((n,HORIZON),(onset,start),(bins,drive.until))), "off-grid gate or window")
    ticks = np.arange(bins)
    times = (ticks + int(drive.right))*step
    exact = drive.rate*np.exp(-drive.lam*ticks*step)*integral_exp(step,drive.lam)
    sampled = drive.rate*step*np.exp(-drive.lam*(ticks+1)*step)
    mass = float(sampled[(ticks+int(drive.right) >= onset) & (ticks+int(drive.right) < n)].sum())
    x = np.arange(onset+1,n+1)*step
    _, integral = continuous(np.array([start,HORIZON]),drive)
    a0 = float(integral[1]-integral[0])
    a1 = exact_impulses(times, exact, drive.tau, start, HORIZON)
    a2 = exact_impulses(times, sampled, drive.tau, start, HORIZON)
    mid = exact_impulses((ticks+.5)*step, exact, drive.tau, start, HORIZON)

    # For ordered equal-step masses, evaluate the kernel sum at every grid point.
    age = np.arange(n+1)*step/drive.tau
    kernel = age*np.exp(1-age)
    ix = slice(onset+1-int(drive.right),n+1-int(drive.right))
    a3 = step*float(np.convolve(sampled,kernel)[ix].sum())
    b1 = step*float(continuous(x,drive)[0].sum())
    b2 = step*float(np.convolve(exact,kernel)[ix].sum())
    return dict(continuous=a0, placed_exact_mass=a1, integrated_sampled_mass=a2,
                native_right=a3, sampled_window_peak_nS=mass, continuous_right=b1,
                right_exact_mass=b2, midpoint_exact_mass=mid,
                placement=a1-a0, mass=a2-a1, observation=a3-a2, error=a3-a0,
                observation_first=b1-a0, placement_second=b2-b1, mass_last=a3-b2,
                midpoint_error=mid-a0, relative_error=None if a0 == 0 else (a3-a0)/a0)


def classify(values, ref):
    orders = []
    ratios = []
    floor = 1e-12*max(1.,abs(ref))
    for a,b in zip(values[-3:],values[-2:]):
        ratio = None if min(abs(a),abs(b)) <= floor else abs(a/b)
        ratios.append(ratio)
        orders.append(None if ratio is None else math.log2(ratio))
    label = "unclassified"
    for p in (1,2):
        if all(x is not None and p-.2 <= x <= p+.2 for x in orders):
            label = f"order_{p}"
    return dict(ratio_1=ratios[0], ratio_2=ratios[1], order_1=orders[0],
                order_2=orders[1], classification=label)

def match(checks, key, actual, reference):
    a = np.asarray(actual)
    require(a.size > 0 and np.all(np.isfinite(a)) and math.isfinite(reference), key)
    delta = float(np.max(np.abs(a-reference)))
    err = delta/max(1.,abs(reference))
    checks.append(dict(key=key, values=a.size, reference=reference, max_abs=delta, max_scaled=err,
                       matched=(delta==0. if reference==0. else err<=1e-10)))


def compare_archived(checks, cases, groups, graph):
    with (CHECKED/"grid.csv").open() as f:
        previous = {(r["mode"],float(r["step_ms"])):r for r in csv.DictReader(f)}
    require(set(previous) == {(m,h) for m in MODES for h in STEPS[:3]}, "missing historical case")
    for (mode,h), r in previous.items():
        tag = f"{mode}-{round(h*1000)}us"
        rec = json.loads((RAW/(tag+".json")).read_bytes())
        require((rec["mode"],rec["dt_ms"],rec["seed"],rec["condition"],rec["duration_ms"],
                 rec["disease_status"],rec["graph"]["topology_sha256"]) ==
                (mode,h,321082,"D_TUS",HORIZON,"unparameterized_neutral",graph), tag+" inputs")
        require(rec["terminal_window_ms"]==[1.,1.5] and rec["behavior"]["incomplete"]
                and rec["behavior"]["valid_steps"] == rec["animal_count"] == 0
                and not rec["biological_validation"], tag+" scope")
        for a,key in ((1.,"terminal_window"),(0.,"terminal_dose")):
            q = cases[mode,h,a]
            value = rec[key]
            for field,expected in (("native_arrived_peak_sum_nS",0.),
                                   ("delivered_peak_sum_nS",q["sampled_window_peak_nS"]),
                                   ("delivered_alpha_area_nS_ms",q["native_right"])):
                match(checks, f"{tag}.{key}.{field}", value[field], expected)
        vl = cases[mode,h,1.]
        lat = cases["Lat_gate_per_target",h,1.]
        match(checks, tag+".grid.VL", float(r["actual_vl_area_nS_ms"]), vl["native_right"])
        match(checks, tag+".grid.Lat",float(r["actual_target_tail_nS_ms"]),lat["native_right"])
        with np.load(RAW/(tag+".npz"),allow_pickle=False) as arc:
            require(np.array_equal(arc["lat"], groups["Lat_E_L"]) and
                    np.array_equal(arc["vl"],groups["VL_R"]), tag+" GIDs")
            match(checks,tag+".arrivals",arc["vl_arrivals"][0,:,3],0.)
            for key,arr,scale,ref in (("VL",arc["vl_sources"][2,:,0],64,vl),
                                      ("Lat",arc["lat_injected"][:,0],1,lat)):
                require(arr.shape == (64 if key=="VL" else 225, 7), tag+" port")
                match(checks,tag+"."+key+".mass",arr[:,1],ref["sampled_window_peak_nS"]/scale)
                match(checks,tag+"."+key+".area",arr[:,2],ref["native_right"]/scale)


def audit(out):
    files = [history.verify_inputs(folder,digest) for folder,digest in
             ((RAW,RAW_HASH),(CHECKED,GRID_HASH))]
    graph, groups, links, _, _ = history.read_graph()
    p = json.loads((SOURCE/"backend/neural_parameters.json").read_bytes())
    require(p["rate_filter_initial_Hz"]==60 and p["slow_rate_tau_ms"]==100 and
            p["populations"]["Lat_E_L"][8]==1.2 and p["populations"]["VL_R"][8]==1. and
            np.all(np.bincount(links[:,1])[groups["VL_R"]]==12), "drive inputs")
    rows, orders, checks, cases = [], [], [], {}
    for mode,d in DRIVES.items():
        ode = integrate_ode(d)
        for t, vals in ode.items():
            g, f = continuous(t,d)
            match(checks,f"{mode}.{t}.g",vals[2],float(g))
            match(checks,f"{mode}.{t}.area",vals[3],float(f))
        for start in (1.,0.):
            seq = []
            for h in STEPS:
                key = f"{mode}.{start}.{h}"
                m = decompose(d,h,start)
                cases[mode,h,start] = m
                seq.append(m)
                match(checks,key+".ODE",ode[HORIZON][3]-ode[start][3],m["continuous"])
                for order,ks in (("mass_then_readout",("placement","mass","observation")),
                                 ("readout_then_mass",("observation_first","placement_second","mass_last"))):
                    match(checks,key+"."+order,m["continuous"]+sum(m[k] for k in ks),m["native_right"])
                if mode=="MP":
                    match(checks,key+".no_drive",[v for v in m.values() if v is not None],0.)
                rows.append(dict(source=mode,start_ms=start,stop_ms=HORIZON,step_ms=h,
                                 archive_match_applicable=h in STEPS[:3], **m))
            for name in ("error","placement","mass","observation","observation_first",
                         "placement_second","mass_last","midpoint_error"):
                orders.append(dict(source=mode,start_ms=start,quantity=name,**classify(
                    [v[name] for v in seq],seq[0]["continuous"])))
            first = seq[0]
            print(mode,start,"continuous",first["continuous"],"0.1ms",first["native_right"],
                  "placement/mass/observation",*(first[k] for k in ("placement","mass","observation")))
    compare_archived(checks,cases,groups,graph)
    for name,table in (("reference",rows),("orders",orders),("checks",checks)):
        write_table(out/(name+".csv"),table)
    failed = [c["key"] for c in checks if not c["matched"]]
    save(out/"receipt.json",dict(context(__file__,PLAN,RAW/"sha256.json",CHECKED/"sha256.json",
        history.__file__,tables.__file__,history.ARCHIVE),scipy=scipy.__version__,input_files=files,
        archived_cases=9, archived_seed=321082, simulations_executed=0,
        values=sum(c["values"] for c in checks), comparisons=len(checks), failed=failed,
        max_scaled_error=max(c["max_scaled"] for c in checks), numerical_checks_passed=not failed,
        continuous_definition="Rate history from 0 ms, no alpha prehistory. Real graph arrivals absent.",
        area_units="nS ms, summed VL or one external Lat_E_L target", step_units="ms",
        trajectory_convergence_verified=False, dose_inference=False))
    index(out)
    print("checks",len(checks),"failed",failed)
    require(not failed,"pre-arrival discrepancy")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    audit(fresh(parser.parse_args().output))


if __name__=="__main__":
    main()
