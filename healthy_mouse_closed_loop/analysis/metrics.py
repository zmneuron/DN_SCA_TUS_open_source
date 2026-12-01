"""Measurements from stored trials. Source spikes and confirmed contacts use their native clocks."""
import csv
import json
from pathlib import Path
import numpy as np


def load_json(p):
    return json.loads(Path(p).read_text())


def read_cells(trial):
    g=trial/load_json(trial/'run.json')['graph']
    with (g/'cells.csv').open() as f:
        return list(csv.DictReader(f))


def support_durations(contacts,dt):
    """Merge brief losses <8 ms; retain complete supported bouts with >=2 ms evidence."""
    cycles=[]; stances=[]
    for limb in contacts.T:
        edges=np.diff(np.r_[False,limb,False].astype(int))
        on=np.flatnonzero(edges==1); off=np.flatnonzero(edges==-1)
        bouts=[]
        for a,b in zip(on,off):
            if bouts and (a-bouts[-1][1])*dt<8:
                bouts[-1][1]=b
            else:
                bouts.append([a,b])
        bounds=np.array([[a,b] for a,b in bouts if a>0 and b<len(limb) and (b-a)*dt>=2],int).reshape(-1,2)
        cycles.append(float(np.median(np.diff(bounds[:,0]))*dt) if len(bounds)>1 else None)
        stances.append(float(np.median(bounds[:,1]-bounds[:,0])*dt) if len(bounds) else None)
    return cycles,stances


def summarize(trial):
    cfg=load_json(trial/'config_used.json')
    e=load_json(trial/'raw/events.json')
    td0,td1=e['td0'],e['td1']
    event=None if td0 is None else td0['confirm_ms']
    pitch=cfg['protocol']['rung_pitch_mm']
    error=within=offset=None
    if td1:
        within=td1['x_mm']-td1['wheel_mm']-pitch*td1['rung']
        offset=(td1['rung']-e['target_rung'])*pitch
        error=td1['x_mm']-(td1['wheel_mm']+pitch*e['target_rung'])
        if abs(error-within-offset)>1e-8:raise ValueError('Endpoint decomposition failed')
    cells=read_cells(trial)
    gid=np.array([int(x['gid']) for x in cells])
    if not np.array_equal(gid,np.arange(len(cells))):raise ValueError('Unexpected GID ordering')
    names=np.array([x['population'] for x in cells])
    with np.load(trial/'raw/signals.npz') as z:
        t=z['t_ms'];dt=t[1]-t[0]
        stable=(t>=11000)&(t<15000)
        cycles,stances=support_durations(z['contact'][stable],dt)
        times=z['spike_time_ms']; ids=z['spike_gid']
        if times.shape!=ids.shape or np.any(np.diff(times)<0):raise ValueError('Invalid spike record')
        def bincount(a,b):
            left,right=np.searchsorted(times,[a,b],side='left')
            return np.bincount(ids[left:right],minlength=len(cells))
        counts=bincount(event,event+100) if event is not None else None
        stable_counts=bincount(11000,15000)
        quiet_counts=bincount(2000,6000)
        vl=names=='VL_R'
        if event is not None:
            ix=np.flatnonzero((t>=event)&(t<=event+200))
            # Paired windows use each run's identical assignment for its common prehistory.
            window=dict(t=t[ix]-event,wheel=z['wheel_mm'][ix].astype(float),
                        load=z['load_N'][ix,0],emg=z['emg'][ix,0,2:4],x=z['x_mm'][ix,0])
        else: window=None
    terminal=load_json(trial/'raw/terminal.json')['post_100ms']
    activity={k:(round(float(quiet_counts[names==k].sum()/sum(names==k)/4),5),
                 round(float(stable_counts[names==k].sum()/sum(names==k)/4),5)) for k in np.unique(names)}
    return dict(directory=trial,run_id=trial.name,seed=cfg['seed'],mode=cfg['mode'],amp=cfg['amplitude_mm'],
                grid=cfg['clock_grid'],control=cfg['control'],td0_ms=event,td1_ms=td1['touch_ms'] if td1 else None,
                target_rung=e['target_rung'],hit_rung=td1['rung'] if td1 else None,error_mm=error,
                within_mm=within,offset_mm=offset,loaded=td1 is not None,on_target=offset==0 if td1 else None,
                vl_fraction=float(np.mean(counts[vl]>0)) if counts is not None else None,
                vl_count=int(counts[vl].sum()) if counts is not None else None,
                dose_nS_ms=terminal['delivered_alpha_area_nS_ms'] if terminal else None,
                n_contacts=len(e['contacts']),n_brief_touches=len(e['touches'])-len(e['contacts']),
                cycle_ms=cycles,stance_ms=stances,activity=activity,window=window)


def add_pairs(rows):
    lookup={(r['seed'],r['mode'],r['grid']):r for r in rows if r['amp']==0 and r['control']=='live'}
    for r in rows:
        b=lookup[(r['seed'],r['mode'],r['grid'])]
        if r['td0_ms']!=b['td0_ms']:raise ValueError('Paired runs diverged before assignment')
        for key in ('error_mm','vl_fraction','vl_count','dose_nS_ms'):
            r['delta_'+key]=r[key]-b[key] if r[key] is not None and b[key] is not None else None
        r['physical_onset_ms']=r['late_emg_rms']=r['first_emg_difference_ms']=None
        if r['window'] is None:continue
        w=r['window']; ref=b['window']
        if not np.array_equal(w['t'],ref['t']):raise ValueError('Paired sampling grid mismatch')
        difference=w['emg']-ref['emg']
        delivered=w['wheel']-ref['wheel']
        reached=np.flatnonzero(np.abs(delivered)>=.05)
        r['physical_onset_ms']=float(w['t'][reached[0]]) if reached.size else None
        late=(w['t']>=35)&(w['t']<150)
        r['late_emg_rms']=float(np.sqrt(np.mean(np.square(difference[late]))))
        # First divergence above numerical floor, persistent for 3 samples. Not a clinical EMG onset estimator.
        above=np.max(np.abs(difference),axis=1)>.01
        first=np.flatnonzero(above[:-2]&above[1:-1]&above[2:])
        r['first_emg_difference_ms']=float(w['t'][first[0]]) if first.size else None
        r['delivered_100ms']=float(delivered[np.argmin(abs(w['t']-100))])
