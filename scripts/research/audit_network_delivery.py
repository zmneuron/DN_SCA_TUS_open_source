"""Independent rational interval enumeration against actual conductance calls."""
from __future__ import annotations
import argparse
from collections import defaultdict
from dataclasses import asdict
from fractions import Fraction as Q
import hashlib
import json
import math
from pathlib import Path
from unittest.mock import patch

import numpy as np
from dn_sca_tus.full_network import AcousticExposure, FullNetworkRunner, build_default_manifest
from dn_sca_tus.full_network.backend import NeuralCircuit

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/dn_sca_tus/full_network"
REFERENCE = Q(1, 2)
SEED = 20261219


def expected(duration, dt, exp, gain):
    """Explicit intersections of all pulses with a right-open simulation grid."""
    end, step, period = Q(str(duration)), Q(str(dt)), Q(1000) / Q(str(exp.pulse_repetition_hz))
    width = period * Q(str(exp.duty_cycle))
    peak = Q(str(exp.pressure_pa)) * Q(str(gain))
    events = defaultdict(Q)
    start = Q(str(exp.onset_ms))
    if exp.stop_ms is not None:
        end = min(end, Q(str(exp.stop_ms)))
    while start < end:
        stop = min(end, start + width)
        for tick in range(int(start // step) + 1, math.ceil(stop / step) + 1):
            area = min(stop, tick * step) - max(start, (tick - 1) * step)
            if area > 0 and peak:
                events[tick] += peak * area / REFERENCE
        start += period
    return {t: float(v) for t,v in events.items()}


def trial(exchange, exp, gain, duration=10., dt=.1):
    manifest = build_default_manifest()
    runner = FullNetworkRunner(manifest, seed=SEED, dt_ms=dt, exchange_ms=exchange, strict=True)
    observed = defaultdict(list)
    target = exp.target_population
    wrong = []
    captures = {}
    orig, read = NeuralCircuit.inject, NeuralCircuit.spikes

    def record(net, population, local_id, ticks_ahead, receptor, weight):
        gid = orig(net, population, local_id, ticks_ahead, receptor, weight)
        if population != target or receptor != 0:
            wrong.append([population, receptor])
        observed[int(local_id)].append((int(net._tick + ticks_ahead), float(weight)))
        return gid

    def capture(net):
        times, gids = read(net)
        events = np.column_stack((np.rint(times/dt), gids)).astype("<i4")
        captures["spikes_sha256"] = hashlib.sha256(events.tobytes()).hexdigest()
        return times, gids

    with patch.object(NeuralCircuit,"inject",record), patch.object(NeuralCircuit,"spikes",capture):
        receipt = runner.run(
            "H_TUS", exposure=exp, duration_ms=duration,
            tus_gain_nS_per_pa=gain, synthetic_opt_in=True,
        )
    actual = observed.get(0, [])
    expected_calls = expected(duration, dt, exp, gain)
    cells = manifest.population_counts[target]
    uniform = all(observed.get(g, []) == actual for g in range(cells))
    ids_ok = set(observed) == (set(range(cells)) if expected_calls else set())
    tick_ok = [t for t,_ in actual] == sorted(expected_calls)
    error = max((abs(w-expected_calls.get(t,0.)) for t,w in actual), default=0.)
    area_difference = math.fsum(w for _,w in actual) - math.fsum(expected_calls.values())
    last = int(round(duration/dt))
    return dict(exchange_ms=exchange,dt_ms=dt,duration_ms=duration,exposure=asdict(exp),gain=gain,
                observed_gid0=actual,expected_per_cell=sorted(expected_calls.items()),
                coverage_ok=uniform and ids_ok and not wrong, ticks_match=tick_ok,
                peak_sum_difference_nS_per_cell=area_difference,
                max_abs_peak_difference_at_actual_calls_nS=error,
                pending_nS_per_cell=math.fsum(w for t,w in actual if t>=last),
                readout=receipt.terminal_dose, **captures,
                passed=bool(tick_ok and uniform and ids_ok and not wrong and error<=1e-10
                            and abs(area_difference)<=1e-10))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    rows=[]
    for prf,duty,pressure,gain in ((1000,.5,500.,1e-5),(370,.01,500.,1e-5),(1370,.3,500.,1e-5),
                                   (1000,1.,500.,1e-5),(1000,.5,0.,1e-5),(1000,.5,500.,0.)):
        exp=AcousticExposure("direct_lcn",pressure,480.,prf,duty,"Lat_E_L")
        cases=[trial(ex,exp,gain) for ex in (.1,.5,1.,2.)]
        invariant=all(all(r[k]==cases[0][k] for k in ("spikes_sha256","readout","observed_gid0"))
                      for r in cases)
        rows.append(dict(cases=cases,invariant=invariant,passed=invariant and all(r["passed"] for r in cases)))
    paths=[Path(__file__),ROOT/"research/full_network_rebuild_20261219/cycle_02/timing_contract.md",
           *SOURCE.rglob("*.py"),SOURCE/"backend/neural_kernel.c",SOURCE/"manifest_v2.json"]
    result=dict(evidence_label="engineering",biological_validation=False,seed=SEED,reference_ms=.5,
                case_groups=rows,passed=all(group['passed'] for group in rows),
                sha256={str(p.resolve().relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in paths})
    with args.output.open("x") as out:
        json.dump(result,out,indent=2,allow_nan=False)
        out.write("\n")
    for row in rows:
        print("invariant",row["invariant"],"passed",row["passed"],"delta_nS",
              [round(r["peak_sum_difference_nS_per_cell"],8) for r in row["cases"]])
    return 0 if result["passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
