"""Synthetic left-held samples and offsets on a separately constructed integer clock."""
import argparse
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path

import numpy as np
from dn_sca_tus.full_network import CurrentDrive, make_synthetic_waveform, replay_current
from dn_sca_tus.full_network.replay import _ps
from network_artifacts import RESEARCH, context, fresh, index, save
from network_spike_support import write_table
from network_rescore import verify_inputs

BASE=RESEARCH/"cycle_13"
PS=10**9
STEP=PS//10


def ms(count):
    return float(Q(count,PS))


def replay(t0,offset,x,period):
    w=make_synthetic_waveform(x,start_ms=ms(t0),sample_interval_ms=ms(period),
                              receptor="EPSC",holding_mV=-60.)
    return replay_current(w,dt_ms=.1,start_ms=ms(t0+offset),duration_ms=.1)


def trial(origin,k):
    t=origin*PS
    expected=Q(-10)+Q(20*k,STEP)
    x=dict(origin_ms=origin,offset_ps=k,clock_error_ps=None,
           positive_future_pA=None,negative_future_pA=None,regular_grid_future_pA=None,
           mixed_pA=None,mixed_reference_pA=float(expected),mixed_charge_error_pA_ms=None)
    errors=[]
    try:
        x["clock_error_ps"]=_ps(ms(t+k),"origin")-t-k
    except ValueError as exc:
        errors.append(str(exc))
    for name,v in (("positive_future_pA",100.),("negative_future_pA",-100.)):
        try:
            r=replay(t,k,[0.,v],STEP+k)
            x[name]=float(r.mean_current_pA[0])
            if r.mean_current_pA.tobytes()!=np.zeros(1,dtype="<f8").tobytes() or r.charge_pA_ms!=0.:
                errors.append("future sample leakage")
        except (ArithmeticError,ValueError) as exc:
            errors.append(str(exc))
    try:
        regular=replay(t+k,20_000_000,[0.,0.,0.,0.,100.],30_000_000)
        x["regular_grid_future_pA"]=float(regular.mean_current_pA[0])
        if regular.charge_pA_ms!=0. or x["regular_grid_future_pA"]!=0.:
            errors.append("regular future sample leakage")
    except (ArithmeticError,ValueError) as exc:
        errors.append(str(exc))
    try:
        mixed=replay(t,k,[-10.,10.,-10.],STEP)
        x["mixed_pA"]=float(mixed.mean_current_pA[0])
        diff=abs(Q(mixed.charge_pA_ms)-expected/10)
        x["mixed_charge_error_pA_ms"]=float(diff)
        if x["mixed_pA"]!=float(expected) or diff>Q(1,PS):
            errors.append("partial sample mismatch")
    except (ArithmeticError,ValueError) as exc:
        errors.append(str(exc))
    return {**x,"error":"|".join(sorted(set(errors))),"passed":not errors and x["clock_error_ps"]==0}


def cached_commands():
    pin="5734801daf1e1e6e7a46d98dbdfd285dd361fd65c88f4c33cab6f3ad59bded7b"
    p=BASE/"native_01"
    verify_inputs(p,pin)
    import json
    from types import SimpleNamespace
    backend=SimpleNamespace(dt_ms=.1,population_gids=lambda p:[1582])
    matches={}
    for k,row in json.loads((p/"receipt.json").read_text())["native"].items():
        with np.load(p/k/"capture.npz",allow_pickle=False) as a:
            w=make_synthetic_waveform(a["source"],sample_interval_ms=row["source_us"]/1000,
                                      receptor="IPSC",holding_mV=5.)
            r=replay_current(w,dt_ms=.1,duration_ms=row["span_us"]/1000)
            _,command,info=CurrentDrive(r,"Lat_E_L",0).plan(backend,"D_sham",row["ticks"]/10)
            matches[k]=(command.tobytes()==a["received"].tobytes() and
                        sha256(a["received"]).hexdigest()==info["command_sha256"])
    return dict(source_sha256=pin,identical=matches)


def main(out):
    clocks=[0,100000,-100000,2100000,-2100000,4200000,-4200000,8000000,-8000000]
    rows=[trial(t,k) for t in clocks for k in range(33)]
    write_table(out/"windows.csv",rows)
    aliases=[]
    for base in [8388608,-8388608,10**8,-10**8]:
        for i in range(-5,6):
            tick=base*PS+i
            v=ms(tick)
            ambiguous=ms(tick-1)==v or ms(tick+1)==v
            try:
                actual=_ps(v,"origin")
            except ValueError:
                actual=None
            aliases.append(dict(base=base,offset_ps=i,ambiguous=ambiguous,received_ps=actual,
                                passed=(actual is None if ambiguous else actual==tick)))
    write_table(out/"aliases.csv",aliases)
    cache=cached_commands()
    counts=dict(windows=len(rows),failures=sum(not r["passed"] for r in rows),
                clock_drift=sum(r["clock_error_ps"]!=0 for r in rows),
                leaks=sum("future" in r["error"] for r in rows),
                regular_leaks=sum("regular future" in r["error"] for r in rows),
                aliased_checks=len(aliases),alias_failures=sum(not r["passed"] for r in aliases),
                unchanged_commands=sum(cache["identical"].values()))
    passed=not counts["failures"] and not counts["alias_failures"] and counts["unchanged_commands"]==11
    save(out/"receipt.json",dict(context(__file__,BASE/"clock_precision_protocol.md",
         Path(__file__).with_name("network_rescore.py"),Path(__file__).with_name("network_spike_support.py")),
         passed=passed,summary=counts,prior=cache,scope="synthetic clock only, no neural execution"))
    index(out)
    print(counts)
    return int(not passed)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    raise SystemExit(main(fresh(p.parse_args().output)))
