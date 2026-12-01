"""Simulate a single realisation. From the project directory: python -m model.run --help."""
import argparse
from collections import deque
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile
from datetime import datetime, timezone

import numpy as np
from .body import Body
from .protocol import ContactTracker, LocomotorRhythm, base_speed, displacement, integer_steps

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT/"model/config/model.json"


def dump(path,obj):
    path.write_text(json.dumps(obj, ensure_ascii=False,indent=2,allow_nan=False)+"\n")


def file_sha(path):
    h=sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def sources():
    model=ROOT/"model"
    return {str(p.relative_to(ROOT)): file_sha(p) for p in sorted(model.rglob('*'))
            if p.is_file() and p.suffix in ('.json','.c','.py','.npz') and p.name!='module_contracts.json'}


def run_id(seed,mode,amplitude,grid,control="live"):
    wave=('neg' if amplitude<0 else 'pos')+f"{abs(amplitude):g}" if amplitude else "zero"
    return f"s{seed}_{mode}_{wave}_{grid}"+("" if control=="live" else "_"+control)


def graph_dir(net,root,seed,identity):
    base=root/'graphs'
    base.mkdir(parents=True,exist_ok=True)
    target=base/f"s{seed}_{identity[:12]}"
    with (base/'.graph.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if not target.exists():
            tmp=Path(tempfile.mkdtemp(dir=base))
            try:
                net.export_graph(tmp)
                tmp.rename(target)
            finally:
                if tmp.exists():
                    shutil.rmtree(tmp)
    return target


def run_trial(out,seed=101,mode='MP',amplitude=2,grid='base',control='live',donor=None,duration=None):
    from .neural import NeuralCircuit
    cfg=json.loads(CONFIG.read_text())
    neural_dt, physics_dt, exchange=cfg["clock_grids_ms"][grid]
    seconds=duration if duration is not None else cfg['duration_s']
    nt=integer_steps(seconds*1000,exchange)
    stride=integer_steps(cfg['trace_ms'],exchange)
    integer_steps(exchange,neural_dt)
    integer_steps(exchange,physics_dt)
    if not np.isfinite(amplitude) or abs(amplitude)>cfg['rung_pitch_mm']/2 or seconds<=0 or seconds>cfg['duration_s']:
        raise ValueError("Wave must be finite and below half a pitch; duration must be in (0,60] s")
    if mode not in cfg['mode_names'] or control not in ('live','sensory_off','motor_replay'):
        raise ValueError("Unknown mode or control")
    inputs=sources()
    signature=sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest()
    name=run_id(seed,mode,amplitude,grid,control)
    if seconds!=cfg['duration_s']:
        name+=f"_{seconds:g}s"
    out=Path(out).resolve()
    out.mkdir(exist_ok=True,parents=True)
    final=out/name
    if final.exists():
        raise FileExistsError(f"Run already exists: {final}. Use a fresh output directory.")
    with tempfile.TemporaryDirectory(prefix='.running-',dir=out) as tmp_name:
        work=Path(tmp_name)/name
        raw=work/'raw'
        raw.mkdir(parents=True)
        body=Body(dt_ms=physics_dt)
        if not np.isclose(body.parameters['pitch_m']*1000,cfg['rung_pitch_mm']):
            raise ValueError("Geometry disagrees with protocol")
        net=NeuralCircuit(seed=seed,mode='MP',dt_ms=neural_dt,exchange_ms=exchange)
        graph=graph_dir(net,out,seed,signature)
        cfg_used=dict(protocol=cfg, body=body.parameters,
                      neural=json.loads((ROOT/'model/neural_parameters.json').read_text()),
                      seed=seed,mode=mode,amplitude_mm=amplitude,clock_grid=grid,
                      neural_ms=neural_dt,physics_ms=physics_dt,exchange_ms=exchange,
                      duration_s=seconds,control=control,source_sha256=inputs)
        motor_donor=None
        if control=='motor_replay':
            if donor is None:
                raise ValueError("Motor replay requires paired zero-amplitude donor")
            donor=Path(donor).resolve()
            dc=json.loads((donor/'config_used.json').read_text())
            if any(dc[k]!=cfg_used[k] for k in ('seed','clock_grid','duration_s','mode','source_sha256')) or dc['amplitude_mm'] or dc['control']!='live':
                raise ValueError("Donor must be matching zero-amplitude live run")
            with np.load(donor/'raw/signals.npz') as f:
                motor_donor=f['applied_counts']
            cfg_used['motor_donor']={'id':donor.name,'sha256':file_sha(donor/'raw/signals.npz')}
        dump(work/'config_used.json',cfg_used)
        obs=body.observe()
        rhythm=LocomotorRhythm(cfg,exchange)
        contact=ContactTracker(cfg,exchange)
        nout=nt//stride+1
        keys=['x_mm','z_mm','contact','rung_id','load_N','shear_N','q_rad','muscle_force_N','emg','emg_raw',
              'muscle_length_mm','spindle','wheel_mm','wheel_v_mm_s']
        traces={k: np.zeros((nout,)+np.shape(obs[k]),dtype=(np.int32 if k=='rung_id' else np.bool_ if k=='contact' else np.float32)) for k in keys}
        for k in keys:
            traces[k][0]=obs[k]
        phases=np.zeros((nout,4),dtype=np.float32)
        phases[0]=rhythm.angle
        commands=np.zeros(nout,np.float32)
        applied=np.zeros((nt,4,4),dtype=np.uint8)
        prev_counts=np.zeros((4,4),dtype=np.int32)
        no_spindle=np.zeros((4,4))
        no_contact=np.zeros(4)
        speed_interval=integer_steps(500,exchange)
        recent_wheel=deque(maxlen=speed_interval+1)
        recent_wheel.append(obs['wheel_mm'])
        trigger=None
        td1=None
        target=None
        for i in range(nt):
            t=i*exchange
            en=base_speed(t,cfg)/cfg["nominal_speed_mm_s"]
            feedback=(control!='sensory_off' or trigger is None)
            counts=net.advance(rhythm.angle,en,obs['spindle'] if feedback else no_spindle,
                               obs['load'] if feedback else no_contact,obs['shear'] if feedback else no_contact)
            # New neural emissions are available only at the end of this block.
            use_counts=motor_donor[i] if motor_donor is not None else prev_counts
            applied[i]=use_counts
            cmd=base_speed(t+exchange/2,cfg)
            if trigger is not None:
                lag=t-trigger['confirm_ms']
                delta=displacement(lag+exchange,amplitude,cfg['transition_ms'])-displacement(lag,amplitude,cfg['transition_ms'])
                cmd-=1000*delta/exchange
            rhythm.advance(i,obs['contact'],en,feedback)
            obs=body.advance(exchange,use_counts,cmd)
            prev_counts=counts.copy()
            now=(i+1)*exchange
            recent_wheel.append(obs['wheel_mm'])
            event=contact.update(i+1,obs)
            if event and trigger is None and cfg['start_eligibility_ms'] <= now <= cfg['last_assignment_ms']:
                speed=-(recent_wheel[-1]-recent_wheel[0])*2
                if len(contact.confirmed)>cfg['history_contacts'] and abs(speed/cfg['nominal_speed_mm_s']-1)<=0.1:
                    trigger=event
                    target=event['rung']+cfg['target_stride_rungs']
                    net.mode=mode
            elif event and trigger is not None and td1 is None and now-trigger['confirm_ms']<=cfg['outcome_horizon_ms']:
                td1=event
            if (i+1)%stride==0:
                j=(i+1)//stride
                for k in keys:
                    traces[k][j]=obs[k]
                commands[j]=cmd
                phases[j]=rhythm.angle
        times,gids=net.spikes()
        traces.update(t_ms=np.arange(nout)*cfg['trace_ms'],phase_rad=phases,
                      commanded_tailward_mm_s=commands, applied_counts=applied,
                      spike_time_ms=np.asarray(times,dtype=np.float64), spike_gid=np.asarray(gids,dtype=np.int32))
        if not all(np.isfinite(a).all() for a in traces.values()):
            raise ArithmeticError('nonfinite trajectory')
        np.savez_compressed(raw/'signals.npz',**traces)
        events=dict(contacts=contact.confirmed,touches=contact.touches,release_ms=contact.release_times,
                    td0=trigger,target_rung=target,td1=td1)
        dump(raw/'events.json',events)
        artifacts={str(f.relative_to(work)):file_sha(f) for f in sorted(raw.iterdir())}
        command=[sys.executable,"-m","model.run","--seed",str(seed),"--mode",mode,"--amplitude",str(amplitude),"--grid",grid,"--control",control,"--duration",str(seconds)]
        if donor is not None:
            command+=['--donor',str(donor)]
        dump(work/'run.json',dict(run_id=name,status='completed',graph=os.path.relpath(graph,work.parent.parent/name),
             config_sha256=file_sha(work/'config_used.json'),source_digest=signature,raw_sha256=artifacts,
             runtime=dict(python=platform.python_version(),platform=platform.platform(),numpy=np.__version__),
             command=command,created_utc=datetime.now(timezone.utc).isoformat()))
        work.rename(final)
    return name


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,default=ROOT/'results')
    p.add_argument('--seed',type=int,default=101)
    p.add_argument('--mode',choices=['M0','MR','MP'],default='MP')
    p.add_argument('--amplitude',type=float,default=2.)
    p.add_argument('--duration',type=float)
    p.add_argument('--grid',choices=['base','neural','physics','exchange_ref','exchange_fine'],default='base')
    p.add_argument('--control',choices=['live','sensory_off','motor_replay'],default='live')
    p.add_argument('--donor',type=Path)
    a=p.parse_args()
    print(run_trial(a.output,a.seed,a.mode,a.amplitude,a.grid,a.control,a.donor,a.duration),flush=True)

if __name__=='__main__':
    main()
