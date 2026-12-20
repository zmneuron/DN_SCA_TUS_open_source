"""Isolated, predeclared numerical controls. No stimulus, fitted disease profile or animals."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import math
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp

from dn_sca_tus.full_network import (build_default_manifest, DiseaseProfile, FullNetworkRunner,
                                     four_network_exchange_raw, NetworkState)
from dn_sca_tus.full_network.backend.neural import MonotonicityError
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, npz, save

BASE = RESEARCH / "cycle_07"
PLAN = BASE / "protocol.md"
SEED = 20261219
DT = (.1, .05, .025, .0125)
MID = "exponential_midpoint"
PC_EX = "purkinje_to_dn_excitatory_glutamatergic"
PC_NO = "purkinje_to_dn_inhibitory_nucleo_olivary"
NO = "Lat_I_NO_L"
ZERO = (np.zeros(4), 0., np.zeros((4,4)), np.zeros(4))


def isolated_voltage(m, h, solver):
    """Single-cell 1750 nS alpha, arriving at tick 1, with rest of network uncoupled."""
    net = FullNetworkRunner(m, dt_ms=h, exchange_ms=h, seed=SEED, membrane_solver=solver)._backend(
        {p.backend_name: 0. for p in m.pathways}, {NO: {"init_mV": -50., "bias_pA": 0.}})
    gid = net.inject(NO, 0, 1, 1, 1750.)
    voltage = [-50.]
    conductance = [0.]
    try:
        for _ in range(round(10/h)):
            net.advance(*ZERO)
            state = net.state(gid)
            voltage.append(state["V_mV"])
            conductance.append(state["g_in_nS"])
        diagnostic = net.numerical_status()
        failed_at = None
    except MonotonicityError as exc:
        diagnostic = exc.diagnostics
        failed_at = str(exc)
    finally:
        net.close()
    times = np.arange(len(voltage)) * h
    # Solve separately before the impulse. No sampled conductances or observed voltages
    # enter the RHS. A DOP853 reference also covers the accepted prefix of a rejected run.
    reference = -40. - 10. * np.exp(-times/56.)
    age = times[2:] - h
    def rhs(t, voltage):
        g = 1750. * (t/1.14) * math.exp(1.-t/1.14)
        return ((-40.-voltage) + g*(-80.-voltage)) / 56.
    if len(age):
        sol = solve_ivp(rhs, (0., age[-1]), [reference[1]], t_eval=age, method="DOP853",
                        atol=1e-13, rtol=1e-12, max_step=.025)
        if not sol.success:
            raise ArithmeticError(sol.message)
        reference[2:] = sol.y[0]
    z = np.maximum(times - h, 0.) / 1.14
    exact_g = 1750. * z * np.exp(1.-z)
    actual = np.asarray(voltage)
    expected_failure = solver == "euler" and h >= .05
    return dict(dt_ms=h, solver=solver, stopped=failed_at, expected_failure=expected_failure,
                diagnostics=diagnostic, completed_ticks=len(voltage)-1,
                max_error_mV=float(np.max(np.abs(actual-reference))),
                max_error_nS=float(np.max(np.abs(conductance-exact_g))),
                min_mV=float(min(voltage)), max_mV=float(max(voltage)),
                bound_pass=bool(min(voltage) >= -80. and max(voltage) <= -40.),
                guard_pass=(failed_at is not None) == expected_failure), dict(
        t_ms=times, V_mV=actual, reference_mV=reference, g_nS=conductance, exact_g_nS=exact_g)


def pressure(folder):
    m = build_default_manifest()
    old = json.loads((BASE/"solver_peer/evidence/inhibition.json").read_bytes())
    tests, rows, network = {}, [], []
    for solver in ("euler", MID):
        for h in DT:
            name = f"{solver}_{round(h*10000)}"
            row, traces = isolated_voltage(m, h, solver)
            rows.append(row)
            npz(folder/f"isolated_{name}.npz", **traces)
            save(folder/f"isolated_{name}.json", row)
            tests[name+"_scalar"] = row["bound_pass"] and row["guard_pass"] and row["max_error_nS"] < 1.e-9
            prior = next(x for x in old["results"] if x["dt_ms"] == h)
            for key, w in (("DD", .15), ("UD", 100.)):
                tag = name+"_"+key
                weights = {p.backend_name: 0. for p in m.pathways if p.target == NO}
                weights[PC_NO] = w
                profile = DiseaseProfile("inhibition_control", weights, "hypothesis",
                                         {"PC_L":{"init_mV":-50.01}, NO:{"init_mV":-50.,"bias_pA":0.}})
                runner = FullNetworkRunner(m, seed=SEED, dt_ms=h, membrane_solver=solver,
                                           disease_profiles={"SCA_unspecified":profile})
                expected_stop = w==100. and solver=="euler" and h>=.05
                try:
                    receipt, raw = runner.run_raw("D_sham", duration_ms=10., record_inputs=True)
                except MonotonicityError as exc:
                    status = dict(case=tag, expected_stop=expected_stop, reason=str(exc),
                                  diagnostics=exc.diagnostics, outcome=None)
                    save(folder/f"{tag}_rejected.json", status)
                    tests[tag] = expected_stop and exc.diagnostics["max_hG_over_C"]>1.
                else:
                    save(folder/f"{tag}.json", asdict(receipt))
                    events = np.column_stack((np.rint(raw["spike_times"]/h),raw["spike_ids"])).astype("<i4")
                    ids = raw["population_gids"][NO]
                    stats = raw["port_stats"][ids]
                    npz(folder/f"{tag}.npz", events=events, ports=stats)
                    n = receipt.population_spike_counts[NO]
                    exact = solver!="euler" or receipt.spike_sha256 == prior[key]["spike_sha256"]
                    pure = np.all(stats[:,(0,2),:]==0.) and np.allclose(stats[:,1,1],35*.5*w,atol=1e-10,rtol=0.)
                    tests[tag] = bool(not expected_stop and not n and exact and pure)
                    status = dict(case=tag, expected_stop=expected_stop, reason=None, diagnostics=receipt.numerics,
                                  outcome=n, old_euler_n=prior[key]["simulated_spikes"], pure=bool(pure))
                network.append(status)
                print(tag, status["outcome"], status["reason"], "required_check", tests[tag], flush=True)
    errors = [r["max_error_mV"] for r in rows if r["solver"]==MID]
    tests["midpoint_convergence"] = all(a>b for a,b in zip(errors, errors[1:])) and errors[-1]<.1
    receipt = dict(context(__file__, PLAN, BASE/"solver_peer/evidence/inhibition.json"),
                   seed=SEED, dt_ms=DT, network=network, scalar=rows,
                   error_ratios=[b/a for a,b in zip(errors,errors[1:])], tests=tests,
                   engineering_checks=all(tests.values()), failures=[k for k,v in tests.items() if not v])
    save(folder/"receipt.json", receipt)
    index(folder)
    print("errors_mV", errors, "failures", receipt["failures"])
    return int(not all(tests.values()))


def exchange(folder):
    m=build_default_manifest()
    cases=[]
    for seed in range(SEED,SEED+3):
        for h in (DT if seed==SEED else DT[:3]):
            # New native window counters on one matching arm; the rest of the original
            # Euler sensitivity analysis is recovered from the archived event lists.
            for method in ((MID,"euler") if seed==SEED and h==.1 else (MID,)):
                name=f"{method}_{seed}_{round(h*10000)}"
                result,raw=four_network_exchange_raw(m,seed=seed,dt_ms=h,exchange_ms=.5,
                    start_ms=100.,duration_ms=500.,membrane_solver=method,metric="firing_rate_hz",
                    disease_input=NetworkState("D",{PC_EX:1.1},{}),tus_input=NetworkState("U",{PC_EX:.9},{}),
                    disease_intrinsic={"Lat_E_L":{"bias_pA":185.}},tus_intrinsic={"Lat_E_L":{"bias_pA":190.}})
                save(folder/f"{name}.json",result.to_dict())
                for k,state in raw.items():
                    events=np.column_stack((np.rint(state["spike_times"]/h),state["spike_ids"])).astype("<i4")
                    npz(folder/f"{name}_{k}.npz", events=events, stats=state["port_stats"])
                item=dict(key=name,seed=seed,dt_ms=h,solver=method,
                          counts=result.decompositions["total"]["spike_count"]["common"],
                          max_q=max(s["numerics"]["max_hG_over_C"] for s in result.state_receipts.values()))
                cases.append(item)
                print(name,"input",item["counts"]["delta_input"],"interaction",item["counts"]["interaction"],
                      "maximum q",item["max_q"],flush=True)
    save(folder/"receipt.json",dict(context(__file__,PLAN),cases=cases, model_arms="synthetic PC weight and Lat bias",
         animal_inference=False, calibrated_intervention=False, independently_checked=False))
    index(folder)
    return 0


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assay",choices=["pressure","exchange"])
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    raise SystemExit((pressure if args.assay=="pressure" else exchange)(fresh(args.output)))
