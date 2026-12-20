"""Cross-step complete-case checks with fixed GID rosters; no active model execution."""
from recompute import (CACHE,OUT,groups,graph_checks,paths,load,params,read,table,write,
                       tagged,spike_endpoints,trains,n,STATES,S0,LAT,sha,avg,calc,check)
import numpy as np
import math

def bounded_q(by_gid,r):
    # For a train of nonnegative unit-peak alpha kernels with spacing >= d, sum
    # at any time <= 1 + e*tau/d. Proof: count spikes in each superlevel interval,
    # then integrate the count over the level in [0,1]. One observed spike has bound 1.
    h=r['dt_ms']
    bound=np.zeros(n)
    reciprocal=np.zeros(n)
    nonempty=np.zeros(n)
    for g,t in enumerate(by_gid):
        if len(t):nonempty[g]=1.
        if len(t)>1:reciprocal[g]=1./(np.diff(t).min()*h)
    for p in paths:
        pre=p['pre']
        a=r['overrides']['pathways'].get(p['name'],p['peak'])
        tau=params['populations'][p['tgt']][8+p['port']]
        contribution=a*(nonempty[pre]+math.e*tau*reciprocal[pre])
        np.add.at(bound,p['post'],contribution)
    if r['tus_gain_nS_per_pa']:
        tau=params['populations'][LAT][8]
        bound[groups[LAT]]+=500*r['tus_gain_nS_per_pa']*h/.5*(1+math.e*tau/h)
    q=np.zeros(n)
    for pop,idx in groups.items():
        if pop in ('Ia','Skin','total'):continue
        C,leak=params['populations'][pop][1:3]
        q[idx]=h*(leak+bound[idx])/C
    return dict(max_hG_over_C_upper=float(q.max()),gid_at_bound=int(np.argmax(q)),
                membrane_cells_bound_ge_one=int((q>=1).sum()))

def main():
    graph_checks()
    rows=[];bounds=[]
    for seed in (S0,S0+1,S0+2):
        grids=(.1,.05,.025,.0125) if seed==S0 else (.1,.05,.025)
        per_state={}
        for h in grids:
            for s in STATES:
                key=tagged(seed,h)+'-'+s
                t,g,_,r=load(key)
                by=trains(t,g)
                per_state[h,s]=spike_endpoints(by,h,round(100/h),round(500/h))
                bounds.append(dict(case=key,**bounded_q(by,r)))
        for pop in (LAT,'VL_R','total','PC_L'):
            for metric in ('spike_count','firing_rate_hz','isi_cv','cv2','long_pause_fraction','long_pause_time_fraction'):
                valid=np.all([np.isfinite(v[metric]) for v in per_state.values()],axis=0)
                idx=groups[pop]; idx=idx[valid[idx]]
                for h in grids:
                    vals={s:avg(metric,per_state[h,s][metric][idx]) for s in STATES}
                    rows.append(dict(seed=seed,dt_ms=h,population=pop,metric=metric,
                       n_across_all_grids_and_states=len(idx),gid_sha256=sha(idx.astype('<i4').tobytes()),
                       **vals,**calc(vals)))
    for key in sorted(CACHE.glob('*.npz')):
        if key.stem=='graph' or key.stem.endswith(STATES): continue
        t,g,_,r=load(key.stem)
        bounds.append(dict(case=key.stem,**bounded_q(trains(t,g),r)))
    table('fixed_roster.csv',rows)
    table('conductance_bound.csv',bounds)
    print('Bound summary',len(bounds),max(x['max_hG_over_C_upper'] for x in bounds))
if __name__=='__main__': main()
