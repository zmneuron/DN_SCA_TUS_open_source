"""Counterfactual terminal replay from a completed development trial; no offline trace enters the live controller."""
import argparse
import ctypes as ct
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from model.run import ROOT, dump, file_sha
from model.body import Body
from model.neural import NeuralCircuit, PORTS
from model.protocol import ContactTracker, LocomotorRhythm, base_speed, displacement
from .metrics import load_json, read_cells


def schedule(donor,kind,rng,dt=.1):
    """Return per-source offsets on 0.1-ms ticks; 120-ms intervention with guard intervals."""
    if kind=='identity':
        return donor
    first=round(3/dt)+1
    coarse=round(20/dt)
    packets={g:t[(t>=first)&(t<first+5*coarse)] for g,t in donor.items()}
    if kind=='common_delay':
        return {g:t+round(12/dt) for g,t in packets.items()}
    if kind=='disperse':
        output={}
        for g,t in packets.items():
            for _ in range(1000):
                trial=t.copy()
                for j in range(5):
                    low=first+j*coarse; high=low+coarse-1
                    ix=(t>=low)&(t<=high)
                    if np.any(ix):
                        trial[ix]+=rng.integers(low-t[ix].min(),high-t[ix].max()+1)
                if np.all(np.diff(trial)>=round(2/dt)):
                    break
            else:
                trial=t.copy()
            if not np.array_equal((trial-first)//coarse,(t-first)//coarse):
                raise AssertionError('Coarse-bin counts changed')
            output[g]=trial
        return output
    if kind!='packet':
        raise ValueError(kind)
    return packets


def replay(arg):
    directory,kind=arg
    cfg=load_json(directory/'config_used.json')
    params=cfg['protocol']
    baseline=load_json(directory/'raw/events.json')
    start=baseline['td0']['confirm_ms']
    dt=cfg['neural_ms']; ex=cfg['exchange_ms']; step=round(ex/dt)
    trigger=round(start/dt); horizon=round(120/dt)
    cells=read_cells(directory)
    candidates=[int(c['gid']) for c in cells if c['candidate_Lat_to_VL']=='1']
    with np.load(directory/'raw/signals.npz') as z:
        times=z['spike_time_ms']; a,b=np.searchsorted(times,[start,start+120],side='right')
        offset=np.rint((times[a:b]-start)/dt).astype(int); ids=z['spike_gid'][a:b]
        native={g:offset[ids==g] for g in candidates}
        original_x=z['x_mm'][:9001,0]
        original_counts=z['applied_counts'][:round(18000/ex)]
    net=NeuralCircuit(seed=cfg['seed'],mode='MP',dt_ms=dt,exchange_ms=ex)
    lib=net._lib
    lib.neural_inject.argtypes=[ct.c_void_p,ct.c_int,ct.c_int,ct.c_int,ct.c_double]
    path=next(p for p in net.pathways if p['name']=='Lat_to_VL')
    pid=path['path_id']; peak=path['peak_nS']
    delay=round(path['delay_ms']/dt)
    port=PORTS.index('LATIN'); edges=net.edges[net.edges[:,2]==pid]
    route={g:edges[edges[:,0]==g,1] for g in candidates}
    src=schedule(native,kind,np.random.default_rng(cfg['seed']),dt)
    expected=native if kind=='identity' else schedule(native,'packet',None,dt)
    assert all(len(src[g])==len(expected[g]) and np.all(np.diff(src[g])>=round(2/dt)-1) for g in candidates)
    lookup={}
    for g,times in src.items():
        for local in times:
            i=(local-1)//step
            lookup.setdefault(int(i),[]).append((int(local)-i*step,g))
    bins=np.bincount(np.concatenate(list(src.values())),minlength=horizon+1)
    coincident=int(np.sum(bins*(bins-1)//2))
    body=Body(cfg['physics_ms']); obs=body.observe()
    tracker=ContactTracker(params,ex); rhythm=LocomotorRhythm(params,ex)
    previous=np.zeros((4,4),np.int32); nxt=None; recorded=False
    emg=[]; xerr=0.; counterr=0
    for i in range(round(18000/ex)):
        nt=i*step;t=i*ex
        if nt==trigger:
            assert tracker.confirmed[-1]['confirm_ms']==start
            net._paths[pid,0]=0.
        if trigger<=nt<trigger+horizon:
            rel=(nt-trigger)//step
            for ahead,g in lookup.get(rel,()):
                for target in route[g]:
                    if not lib.neural_inject(net._ctx,int(target),ahead+delay,port,peak):
                        raise RuntimeError('Rejected routed event')
        if nt==trigger+horizon:
            net._paths[pid,0]=peak
        en=base_speed(t,params)/params['nominal_speed_mm_s']
        counts=net.advance(rhythm.angle,en,obs['spindle'],obs['load'],obs['shear'])
        cmd=base_speed(t+ex/2,params)
        if t>=start:
            d=displacement(t-start+ex,cfg['amplitude_mm'],100)-displacement(t-start,cfg['amplitude_mm'],100)
            cmd-=1000*d/ex
        rhythm.advance(i,obs['contact'],en,True,rung_id=obs['rung_id'])
        counterr+=int(np.any(previous!=original_counts[i]))
        obs=body.advance(ex,previous,cmd);previous=counts.copy()
        event=tracker.update(i+1,obs)
        if event and event['confirm_ms']>start and event['confirm_ms']<=start+1000 and nxt is None:nxt=event
        if (i+1)%round(2/ex)==0:
            xerr=max(xerr,abs(obs['x_mm'][0]-original_x[(i+1)//round(2/ex)]))
            if start+35<=(i+1)*ex<start+150:
                emg.append(obs['emg'][0,2:4].tolist())
    st,gid=net.spikes()
    groups=np.array([c['population'] for c in cells])
    v=(st>=start)&(st<start+150)
    vl=np.histogram(st[v][groups[gid[v]]=='VL_R']-start,np.arange(0,151,5))[0]
    err=(nxt['x_mm']-nxt['wheel_mm']-baseline['target_rung']*params['rung_pitch_mm']) if nxt else None
    if kind=='identity':
        assert counterr==0 and xerr<2e-5 and nxt==baseline['td1'], (counterr,xerr,nxt)
    return dict(seed=cfg['seed'],run=directory.name,donor_raw_sha256=file_sha(directory/'raw/signals.npz'),
                condition=kind,native_dt_ms=dt,source_ticks={str(g):ts.tolist() for g,ts in src.items()},
                source_count=sum(map(len,src.values())),coincident_pairs_exact_tick=coincident,
                received_peak_sum_nS=sum(len(ts)*len(route[g])*peak for g,ts in src.items()),
                vl_5ms_counts=vl.tolist(),emg_window=emg,td1=nxt,error_mm=err,
                native_mismatched_motor_blocks=counterr,max_x_diff_native_mm=xerr)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--jobs',type=int,default=4)
    p.add_argument('--results',type=Path,default=ROOT/'results')
    p.add_argument('--output',type=Path,default=ROOT/'results/timing_replay.json')
    args=p.parse_args()
    cases=[(args.results/f's{s}_MP_pos2_base',k) for s in (101,102,103) for k in ('identity','packet','common_delay','disperse')]
    with ProcessPoolExecutor(args.jobs) as pool:
        rows=list(pool.map(replay,cases))
    dump(args.output,dict(protocol='development-only 120 ms terminal replacement; exact source count; common +12 ms delay or five 20 ms bins within 100 ms with source-specific shifts',cases=rows))

if __name__=='__main__':main()
