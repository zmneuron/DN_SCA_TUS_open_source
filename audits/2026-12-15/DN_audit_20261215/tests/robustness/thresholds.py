"""A18. Reconstruct a paired flexor EMG numerically from motor spikes, never simulate the model."""
import csv,sys,json,itertools
from pathlib import Path
import numpy as np,pandas as pd
A=Path(__file__).resolve().parents[2];S=A/'snapshot/spindle_length';N=S/'nominal_target/record'
out=Path(sys.argv[1]);base=Path(sys.argv[2])
a=pd.read_csv(base/'joint_bounds.csv').set_index(['grid','seed','cmd'])
param=json.loads((S/'parent_source/parent_source/inherited/inputs/model/body_parameters.json').read_text())['values']
tf=param['emg_fast_tau_s']*1e3;ts=param['emg_slow_tau_s']*1e3;units=param['units_per_pool']
delay=param['nm_delay_ms']
assert tf==1.0 and ts==3.5 and units==8 and delay==2.0
unit=(1-tf/ts)/units
def load(folder):
    meta=json.loads((folder/'trial.json').read_text())
    with np.load(folder/'trace.npz') as z:
        d=dict(zip(z['fields'].tolist(),z['values'].T))
    with np.load(folder/'spikes.npz') as z:
        tick=z['tick'].astype('i8');gid=z['gid'].astype('i8')
        assert gid.max()<100000
    return d,meta,tick,gid
def by_group(t,g,ids):
    keep=np.isin(g,ids)
    tg=t[keep]*100000+g[keep]
    assert len(tg)==len(np.unique(tg))
    return tg
def firstdiff(t,g,tt,gg,ids,step,zero):
    diff=np.setxor1d(by_group(t,g,ids),by_group(tt,gg,ids),assume_unique=True)
    return (int(diff.min())//100000*step-zero)*1e-6 if len(diff) else np.inf
def hit(mask,time,span):
    v=np.flatnonzero(np.r_[True,mask[1:]!=mask[:-1],True])
    for l,r in zip(v[:-1],v[1:]):
        if mask[l] and time[r-1]-time[l]>=span:
            return time[np.searchsorted(time,time[l]+span)]/1.e6
    return np.nan
summary=[];sensitivity=[]
for grid,seed in itertools.product(['base','fine'],[18041,18042]):
    folder=N/f'{grid}_{seed}'
    gpath,=(S/'task'/grid/'graphs').glob(f's{seed}_*')
    c=pd.read_csv(gpath/'cells.csv',keep_default_na=False).set_index('gid')
    e=pd.read_csv(gpath/'edges.csv.gz',usecols=['path_id','source_gid','target_gid','delay_ms'])
    assert set(e[e.path_id==38].delay_ms)=={6.}
    assert all(e.loc[e.path_id==k,'delay_ms'].eq(d).all() for k,d in [(23,3),(26,2),(41,1)])
    pout=np.unique(e.loc[e.path_id==38,'source_gid'])
    assert c.loc[pout].population.eq('CFA_L5ET_R').all()
    motor=c[(c.population=='MN')&(c.muscle=='flex')&(c.limb=='LF')].index.values
    assert len(motor)==8
    sham,mref,tu,gu=load(folder/'native_+0')
    for amp in [-1.5,1.5]:
        x,m,t,g=load(folder/f'native_{amp:+g}')
        assert np.array_equal(x['t_ms'],sham['t_ms']) and m['dt_ms']==mref['dt_ms']
        time=np.rint(x['t_ms']*1.e6).astype('i8');step=round(m['dt_ms']*1.e6)
        origin=time[np.flatnonzero(x['encoder_mm']!=sham['encoder_mm'])[0]]
        rel=time-origin
        ref=a.loc[(grid,seed,amp)]
        # Original bound and the earliest difference among actual cortical outputs.
        projected=firstdiff(t,g,tu,gu,pout,step,origin)
        old=float(ref.combined_bound);tight=max(old,ref.first_vl+11,projected+9)
        def bypool(t,g):
            u,counts=np.unique(t[np.isin(g,motor)],return_counts=True)
            return dict(zip(u,counts))
        left,right=bypool(t,g),bypool(tu,gu)
        v=np.zeros_like(time,dtype=np.float64)
        first=np.inf
        events=0
        for k in sorted(set(left)|set(right)):
            n=left.get(k,0)-right.get(k,0)
            if n:
                arrive=k*step+int(delay*1.e6)
                earliest=(arrive-origin)*1.e-6
                first=min(first,earliest)
                j=np.searchsorted(time,arrive,side='right')
                if j==len(v):continue
                age=(time[j:]-arrive)*1.e-6
                v[j:]+=n/units*(np.exp(-age/tf)-tf/ts*np.exp(-age/ts))
                events+=1
        diff=x['flex_raw']-sham['flex_raw']
        err=np.max(abs(diff-v))
        firstt=hit(abs(v)>1e-12,rel,0)
        ok=err<=1.e-10 and firstt==ref.flex
        key=dict(grid=grid,seed=seed,cmd=amp)
        b0=round(old*1.e6);b1=round(tight*1.e6) if np.isfinite(tight) else np.inf
        summary.append(dict(**key,n_samples=len(rel),different_motor_event_ticks=events,unit_peak=unit,reconstruction_max_abs_error=err,confirmed=ok,
            mn_first_different_arrival_ms=first,first_sample_ms=firstt,original_bound_ms=old,projecting_L5_n=len(pout),projecting_L5_first_ms=projected,
            VL_bound_ms=ref.first_vl+11,refined_bound_ms=tight,margin_refined_ms=tight-firstt,
            peak_before_original_unit=np.max(abs(diff[rel<b0]))/unit,peak_before_refined_unit=np.max(abs(diff[rel<b1]))/unit))
        for frac,span in itertools.product([.01,.1,.5,1.],[0,1]):
            s=hit(abs(diff)>=frac*unit,rel,span*1000000)
            sensitivity.append(dict(**key,unit_fraction=frac,span_ms=span,first_met_ms=s,detected=np.isfinite(s),
                before_original=bool(s*1e6<b0),before_refined=bool(s*1e6<b1),original_ms=old,refined_ms=tight))
s=pd.DataFrame(summary)
s.to_csv(out/'mn_emg.csv',index=False,float_format='%.15g')
print(s.to_string(index=False))
assert len(s)==8 and s.confirmed.all()
ss=pd.DataFrame(sensitivity)
assert len(ss)==64
ss.to_csv(out/'thresholds.csv',index=False,float_format='%.15g')
z=ss.groupby(['unit_fraction','span_ms']).agg(total=('seed','size'),detected=('detected','sum'),before_original=('before_original','sum'),before_refined=('before_refined','sum'))
print(z.to_string())
z.to_csv(out/'threshold_counts.csv')
