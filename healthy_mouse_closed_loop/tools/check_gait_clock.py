"""Development-only seed 101 comparison of one/two rung periods and a mechanical replay."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from model.body import Body, LIMBS
from model.neural import NeuralCircuit
from model.protocol import base_speed, LocomotorRhythm


def describe(contact, load_N, wheel_speed, step_ms):
    rows = {}
    for limb, name in enumerate(LIMBS):
        c = contact[:,limb]
        edge = np.diff(np.r_[False,c,False].astype(int))
        segments = []
        onsets = np.flatnonzero(edge==1)
        for start, end in zip(onsets,np.flatnonzero(edge==-1)):
            # Inclusive samples span (n-1) intervals. Censor at either observation boundary.
            if (end-start-1)*step_ms < 2:
                continue
            if segments and (start-segments[-1][1])*step_ms < 8:
                segments[-1][1] = end
            else:
                segments.append([start,end])
        segments = np.array([s for s in segments if s[0]>0 and s[1]<len(c)],dtype=int)
        if len(segments)<2:
            raise ValueError(f"Insufficient complete load cycles for {name}")
        start,end=segments.T
        rows[name] = dict(raw_onsets_observed=int(len(onsets)-c[0]),
                          qualified_complete_load_periods=len(start),
                          median_touch_interval_ms=float(np.median(np.diff(start))*step_ms),
                          median_load_segment_ms=float(np.median(end-start)*step_ms),
                          median_unloaded_gap_ms=float(np.median(start[1:]-end[:-1])*step_ms),
                          loaded_fraction=float(c.mean()), max_upward_load_N=float(load_N[:,limb].max()))
    return dict(per_paw=rows,mean_surface_velocity_mm_s=float(np.mean(wheel_speed)))


def run(cfg, cadence_rungs, replay=None, mechanical_override=None):
    cfg = dict(cfg,cadence_rungs=cadence_rungs)
    b = Body(cfg['physics_ms'],mechanical_override)
    net = NeuralCircuit(seed=101,mode="MP",dt_ms=cfg['neural_ms'],exchange_ms=cfg['exchange_ms']) if replay is None else None
    exchange = cfg["exchange_ms"]
    phase = LocomotorRhythm(cfg, exchange)
    n = round(18000/exchange)
    applied = np.zeros((n,4,4),dtype=np.uint8)
    obs = b.observe()
    previous = np.zeros((4,4),dtype=np.int32)
    contact = []
    force = []
    velocity = []
    for tick in range(n):
        speed = base_speed(tick*exchange,cfg)
        engage = speed/cfg["nominal_speed_mm_s"]
        if net is None:
            applied[tick] = replay[tick]
        else:
            new = net.advance(phase.angle,engage,obs['spindle'],obs['load'],obs['shear'])
            phase.advance(tick,obs['contact'],engage)
            applied[tick] = previous
            previous = new
        obs = b.advance(exchange,applied[tick],speed)
        if 11000 < obs['time_ms'] <= 18000:
            contact.append(obs['contact'])
            force.append(obs['load_N'])
            velocity.append(obs['wheel_v_mm_s'])
    if net is not None:
        net.close()
    report = describe(np.array(contact),np.array(force),velocity,exchange)
    report.update(cadence_rungs=cadence_rungs,mechanical_override=mechanical_override,
                  applied_MN_counts_sha256=hashlib.sha256(applied.tobytes()).hexdigest())
    return report,applied


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    cfg = json.loads((ROOT/'model/config/model.json').read_text())
    one,_ = run(cfg,1)
    two,train = run(cfg,2)
    reduced_k = dict(swing_stiffness_Nm_rad=Body().parameters["swing_stiffness_Nm_rad"]/2)
    replay,_ = run(cfg,2,train,reduced_k)
    assert replay['applied_MN_counts_sha256'] == two['applied_MN_counts_sha256']
    files = ['model/body.py','model/body_kernel.c','model/body_parameters.json',
             'model/neural.py','model/neural_kernel.c','model/neural_parameters.json','model/scaffold_edges.npz',
             'model/protocol.py','model/config/model.json','tools/check_gait_clock.py']
    result = dict(seed=101,mode='MP',window_ms='(11000,18000]',neural_mode_before_and_after='MP',
                  nominal_durations_ms=[0,18000],mechanical_check='half swing stiffness under identical two-rung MN replay',
                  description='Open development sensitivity. Durations describe load-defined bouts under 2ms-on/8ms-off, not video stance and swing.',
                  source_sha256={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in files},
                  comparisons=dict(one_rung=one,two_rungs=two,two_rung_fixed_MN_half_stiffness=replay))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')


if __name__ == '__main__':
    main()
