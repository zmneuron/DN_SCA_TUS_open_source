"""Paired external commands, per-GID motor verification, analytic pulses and joint delivery."""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from dn_sca_tus.full_network import (
    AcousticExposure, CurrentDrive, FullNetworkRunner, build_default_manifest, make_synthetic_waveform,
    replay_current,
)
from dn_sca_tus.full_network.motor import causal_motor_handoff
from scripts.research.network_artifacts import RESEARCH, context, fresh, index, npz, save

PROTOCOL = RESEARCH/"cycle_06/protocol.md"
HISTORICAL = RESEARCH/"cycle_04/drive_peer2/run_01"
DT = (.1,.05,.025)
EXCHANGES = (.1,.5,1.,2.)
SEED = 20261219
DURATION = 40.


def command(t):
    # piecewise constant waveform known in advance, no neural or body output used
    on = float(100 <= round(t*1000)%1000 < 400)
    return np.zeros(4), on, np.full((4,4),on), np.full(4,on)


def expected(dt,span):
    # Direct construction from the pulse bounds on the neural grid, independent of callbacks.
    values=np.zeros((round(DURATION/dt),29),dtype="<f8")
    for ms in range(40):
        values[round((ms+.1)/dt):round((ms+.4)/dt),4:24]=1.
    values[:,28]=values[:,4]
    return np.repeat(values[::span],span,axis=0)


def run(folder,m,dt,exchange,kind):
    runner=FullNetworkRunner(m,seed=SEED,dt_ms=dt,exchange_ms=exchange)
    paired=kind=="joint"
    legacy=kind=="exchange_hold"
    exp=AcousticExposure("direct_lcn",500.,480.,370. if paired else 1000.,.137 if paired else .5,
                         "Lat_E_L",5.133 if paired else 5.,30.011 if paired else 30.)
    drive=None
    if paired:
        x=make_synthetic_waveform(np.tile([-10.,-5.,0.,-3.],50),sample_interval_ms=.1,
                                  receptor="EPSC",holding_mV=-60.)
        drive=CurrentDrive(replay_current(x,dt_ms=dt,duration_ms=20.),"Lat_E_L",0,onset_ms=1.)
    r,raw=runner.run_raw("D_TUS",duration_ms=DURATION,record_motor=True,record_inputs=True,
                 exposure=exp,tus_gain_nS_per_pa=1e-5,synthetic_opt_in=True,
                 input_provider=command,current_drive=drive,
                 **({"input_sampling":"exchange_hold"} if legacy else {}))
    ev=np.column_stack((np.rint(raw["spike_times"]/dt),raw["spike_ids"])).astype("<i4")
    identifier=f"{kind}_{round(dt*1000)}us_{round(exchange*1000)}us"
    x=expected(dt,round(exchange/dt) if legacy else 1)
    units=raw["motor_units"]
    handoff,tail=causal_motor_handoff(units,block_ms=exchange,additional_delay_ms=0.)
    npz(folder/(identifier+".npz"),events=ev,ports=raw["port_stats"],units=units,
        handed_off=handoff,pending=tail,expected_commands=x)
    save(folder/(identifier+".json"),asdict(r))
    return identifier,r,ev,raw["port_stats"],units,x,handoff,tail


def audit(folder):
    folder=fresh(folder)
    m=build_default_manifest()
    tests={}
    rows=[]
    # Table reconstructed by contiguous GIDs and block end times only.
    mn0=sum(p.count for p in m.populations[:[p.name for p in m.populations].index("MN")])
    for dt in DT:
        for kind in ("neural_step","exchange_hold","joint"):
            for exchange in EXCHANGES:
                identifier,r,ev,ports,units,x,stream,tail=run(folder,m,dt,exchange,kind)
                expected_ms=0 if kind=="exchange_hold" and exchange>.1 else 12.
                same=lambda a,b: bool(np.array_equal(a,b))
                check={
                    "command":sha256(x.tobytes()).hexdigest()==r.command_clock["expanded_sha256"],
                    "duration":abs(r.command_clock["engagement_integral_ms"]-expected_ms)<1e-10,
                    "roster":r.disease_status=="unparameterized_neutral" and r.behavior["incomplete"]
                              and r.behavior["valid_steps"]==0 and not r.biological_validation,
                    "transfer":not stream[0].any() and same(stream[1:],units[:-1]) and same(tail,units[-1:]),
                    "per_gid":same(stream.sum(axis=0)+tail.sum(axis=0),units.sum(axis=0)),
                }
                expected_units=np.zeros_like(units)
                for t,gid in ev:
                    if mn0<=gid<mn0+128:
                        limb,rem=divmod(int(gid-mn0),32)
                        muscle,cell=divmod(rem,8)
                        when=(int(t)-1)//round(exchange/dt)
                        expected_units[when,limb,muscle,cell]+=1
                check["units"]=same(expected_units,units)
                if exchange==.1:
                    base=(r,ev,ports,units)
                if expected_ms==12.:
                    b,b_ev,b_port,b_units=base
                    ratio=round(exchange/.1)
                    check.update(same_raster=same(b_ev,ev),same_ports=same(b_port,ports),
                                 same_terminal=b.terminal_dose==r.terminal_dose,
                                 same_waveform=b.waveform_drive==r.waveform_drive,
                                 same_spatial_dosing=b.exposure_delivery["scheduled_spatial_tick_peak_sha256"]
                                               ==r.exposure_delivery["scheduled_spatial_tick_peak_sha256"],
                                 same_counts=same(b_units.reshape(len(units),ratio,4,4,8).sum(axis=1),units))
                if dt==.1 and kind!="joint":
                    name="moving_exchange_tenth" if expected_ms else "moving_exchange_half"
                    with np.load(HISTORICAL/(name+".npz"),allow_pickle=False) as old:
                        check.update(peer_raster=same(old["events"],ev),peer_ports=same(old["ports"],ports))
                if kind=="joint":
                    check["charge"]=abs(r.waveform_drive["charge_balance_residual_pA_ms"])<1e-10
                rows.append(dict(case=identifier,dt_ms=dt,exchange_ms=exchange,mode=kind,
                    input_on_ms=r.command_clock["engagement_integral_ms"],spikes=r.n_spikes,
                    motor_spikes=int(units.sum()),motor_handoff=int(stream.sum()),pending=int(tail.sum()),
                    expected_input_sha256=sha256(x.tobytes()).hexdigest(),event_sha256=r.spike_sha256,
                    first_spike_tick=int(ev[0,0]) if len(ev) else None,all_checks=all(check.values())))
                tests.update({identifier+"."+k:bool(v) for k,v in check.items()})
                print(identifier,r.n_spikes,"MN",int(units.sum()),"unmet",[k for k,v in check.items() if not v],flush=True)
    with (folder/"summary.csv").open("x",newline="") as handle:
        writer=csv.DictWriter(handle,fieldnames=tuple(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    failed=[k for k,v in tests.items() if not v]
    save(folder/"receipt.json",dict(context(__file__,PROTOCOL,*HISTORICAL.glob("moving_exchange*.npz")),
        seed=SEED,duration_ms=DURATION,dt_ms=DT,exchange_ms=EXCHANGES,
        command="synthetic 100-400 microseconds in each millisecond",input_units="normalized",
        drive_origin="synthetic",prediction=False,closed_loop=False,
        additional_delay_ms=0., assumed_neuromuscular_delay=False,tests=tests,
        failures=failed,engineering_checks=not failed))
    index(folder)
    print(len(tests),"checks",len(failed),"failed")
    return int(bool(failed))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    raise SystemExit(audit(parser.parse_args().output))
