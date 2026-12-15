"""A4 & A5: pre-existing public mouse observations and timing-arm identities."""
from pathlib import Path
import json,sys,hashlib,csv
import pandas as pd
import numpy as np
A=Path(__file__).resolve().parents[2];S=A/'snapshot/spindle_length';L=A/'snapshot/loco';N=S/'nominal_target'
out=Path(sys.argv[1]) if len(sys.argv)>1 else A/'tests/main/results'
out.mkdir(exist_ok=True,parents=True)
def read(p):return json.loads(p.read_text())
def df(p):return pd.read_csv(p,float_precision='round_trip')
def save(name,d):d.to_csv(out/(name+'.csv'),index=False,float_format='%.12g')
def ck(u,v):np.testing.assert_allclose(u,v,rtol=0,atol=1e-7,equal_nan=True)
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
# No fresh held-out inputs, only aggregate tables for historically opened trials.
tr=df(L/'tables/transitions.csv');fr=df(L/'tables/exposures.csv')
assert not tr.duplicated(['trial','window','tol_mm','from_frame','to_frame']).any()
view=[]
for radius,allsteps in tr.groupby('tol_mm'):
    for sel,x in [('all',allsteps),*list(allsteps.groupby('split'))]:
        for cond,frame in [('all_windows',x),('steady_and_between_speed',x[x.window.isin(['steady','legacy_steady']) & x.speed_matched])]:
            cnt=frame.category.value_counts()
            visible=frame[frame.category!='unknown']
            assert (visible.delta_rungs==visible.to_rung-visible.from_rung).all()
            assert set(visible[visible.category=='other'].delta_rungs)<=set([3.,4.,-1.])
            k=cnt.get('two',0);miss=cnt.get('unknown',0)
            view.append(dict(radius=radius,split=sel,condition=cond,mice=frame.animal.nunique(),ntrials=frame.trial.nunique(),n=len(frame),defined=len(visible),unknown=miss,same=cnt.get('same',0),one=cnt.get('one',0),two=k,other=cnt.get('other',0),other_rungs='|'.join(map(str,sorted(visible[visible.category=='other'].delta_rungs.unique()))),low_two=k/max(1,len(frame)),high_two=(k+miss)/max(1,len(frame))))
dist=pd.DataFrame(view);save('loco_counts',dist)
print(dist[dist.radius==3].to_string(index=False))
# Validate instrument files and reconstructed position readouts at each optical sample.
cal=read(L/'calibration.json');n=cal['counts_per_turn'];step=cal['model_mm_per_turn']/n
speed=read(S/'data/task_protocol.json')['nominal_speed_mm_s']
design=read(N/'animal/receipt.json')
source_checks=[]
for rel,sha in design['sources'].items():
    f=L/rel.split('/locoreach/')[-1] if '/locoreach/' in rel else (L/'calibration.json' if '/cue_coordinates/' in rel else S/rel.split('/spindle_length/')[-1])
    assert f.is_file() and h(f)==sha,(f,rel)
    source_checks.append(dict(path=rel,sha=sha))
save('encoder_inputs',pd.DataFrame(source_checks))
series=[]
for part in ['development','historical']:
    for d in sorted((L/part).glob('*')):
        if not d.is_dir() or (part=='historical' and d.name!='220507_m81'):continue
        if not (d/'instruments.npz').is_file():continue
        window='steady' if part=='development' else 'legacy_steady'
        trial=read(d/'instruments.json')['trial']
        series.append((d,window,tr.loc[(tr.trial==trial)&(tr.split==part)],fr.loc[(fr.trial==trial)&(fr.split==part)]))
for sample in df(S/'natural_records/trials.csv').itertuples():
    d=S/'natural_records'/sample.tag/'development'/sample.mouse
    series.append((d,'steady',df(d/'transitions.csv'),df(d/'scored_exposures.csv')))
assert len(series)==9
intervals=[]
for d,window,ev,ob in series:
    meta=read(d/'instruments.json');trial=meta['trial']
    ob=ob[ob.window==window].sort_values('frame').reset_index(drop=True)
    assert ob.trial.unique().tolist()==[trial] and not ob.frame.duplicated().any()
    with np.load(d/'instruments.npz') as z:
        edges=z['wheel_edge_daq_s'];delta=z['wheel_delta_count']
    assert np.all(np.diff(edges)>0) and np.isin(delta,[-1,1]).all()
    prefix=np.cumsum(np.r_[0,delta.astype(int)])
    ck(prefix[np.searchsorted(edges,ob.exposure_mid_s,'right')]*cal['author_mm_per_turn']/n,ob.wheel_world_travel_mm)
    def arc(a,b):
        return step*delta[(edges>a)&(edges<=b)].sum(dtype=np.int64)
    def confirm(k):
        i,=np.where(ob.frame.values==k)[0]
        a,b=ob.iloc[i],ob.iloc[i+1]
        assert a.nearest_rung_id==b.nearest_rung_id and 0<b.exposure_mid_s-a.exposure_mid_s<=.055
        assert all(bool(q.visible) and bool(q.rung_registration) and abs(q.signed_paw_minus_nearest_mm)<=3 for q in (a,b))
        return b.exposure_end_s
    for e in ev[(ev.tol_mm==3)&(ev.window==window)].itertuples():
        a,b=confirm(e.from_frame),confirm(e.to_frame);past=2*arc(a-.5,a)
        eligible=bool(meta['windows'][window][2]) and abs(past/speed-1)<=.10
        fits=(a+.25<=b+1e-10)
        measured=arc(a,a+.25) if fits else np.nan
        intervals.append(dict(animal=d.name,trial=trial,origin_first_frame=e.from_frame,confirm_daq_s=a,next_confirm_daq_s=b,actual_arc_mm=measured,eligible_speed=eligible,within_interval=fits,nominal_error_mm=speed/4-measured,pre500_error_mm=past/4-measured))
keys=['animal','trial','origin_first_frame']
ints=pd.DataFrame(intervals).sort_values(keys).reset_index(drop=True)
ref=df(N/'animal/intervals.csv').query("window=='250ms'").sort_values(keys).reset_index(drop=True)
assert ints[keys].equals(ref[keys])
for k in ints:
    if k not in keys:ck(ints[k],ref[k])
save('encoder_250',ints)
elig=ints[ints.eligible_speed&ints.within_interval]
by=ints.groupby('animal').agg(all_intervals=('animal','size'),speed_eligible=('eligible_speed','sum'))
by['scored']=elig.groupby('animal').size().reindex(by.index,fill_value=0)
for k in ('nominal','pre500'):
    by[k+'_med_abs_mm']=elig[k+'_error_mm'].abs().groupby(elig.animal).median()
save('encoder_by_mouse',by.reset_index())
print('Encoder inputs, records, total, eligible, mice, nominal/pre500 passing',len(source_checks),len(series),len(ints),len(elig),elig.animal.nunique(),*(sum(by[k+'_med_abs_mm']<=1.5) for k in ['nominal','pre500']))
K=S/'kirk_walking';q=df(K/'model_cycles.csv').query("muscle=='biceps'")
print('Cycles',len(q),q.decision.value_counts().to_dict())
def count(frame,col):
    return dict(n=len(frame),earlier=int((frame[col]<0).sum()),earlier_tol=int((frame[col]<-1e-12).sum()),numerical_ties=int((abs(frame[col])<=1e-12).sum()),median=frame[col].median())
animal=df(K/'animal_velocity_peaks.csv');orig=df(K/'model_velocity_peaks.csv')
acq=df(K/'emg_acquisition/steps.csv').query("muscle=='biceps'")
emgs=[]
for label,table,col in [('animal_fig1c',animal,'flexor_minus_velocity_cycles'),('original',orig.query('filter_sigma_ms==10'),'flexor_minus_velocity_cycles'),*[(f'hp{hp}_order{o}',f,'emg_minus_velocity_cycles') for (hp,o),f in acq.groupby(['hp_Hz','butterworth_order'])]]:
    if len(table)!=len(animal):
        names=['grid','seed','cycle']
        assert set(map(tuple,table[names].values))==set(map(tuple,q[q.accepted][names].values))
    emgs.append(dict(version=label,**count(table,col)))
save('emg',pd.DataFrame(emgs));print(pd.DataFrame(emgs).to_string(index=False))
# Distinguish assignment changes from post-assignment gain changes.
def keyed(p):return df(p).set_index(['grid','seed','amplitude_mm']).sort_index()
parent=keyed(A/'snapshot/parent/trials.csv');current=keyed(S/'results/batch/trials.csv')
acute=keyed(S/'matched/trials.csv');expo=keyed(S/'matched_exposure.csv')
assert len(current)==12 and all(t.index.equals(current.index) for t in [parent,acute,expo])
ans=pd.DataFrame(index=current.index)
for name,data in [('parent',parent),('frozen',current)]:
    assert (data.td0_rung+2==data.target_rung).all() and (data.hit==(data.td1_rung==data.target_rung)).all()
    ck(data.td1_paw_x_mm-data.td1_target_x_mm,data.error_mm)
    for field in ['td0_t_ms','td0_rung','target_rung','td1_rung','td1_t_ms','td1_paw_x_mm','hit','advance']:ans[name+'_'+field]=data[field]
assert (acute.origin==parent.td0_rung).all() and (acute.parent_rung==parent.td1_rung).all()
ans['target_changed']=parent.target_rung!=current.target_rung
ans['same_first']=parent.td1_rung==current.td1_rung
ans['gain']=~parent.hit&current.hit;ans['loss']=parent.hit&~current.hit
ans['acute_first']=acute.acute_rung;ans['acute_changed']=acute.parent_rung!=acute.acute_rung
ans['acute_delivery']=expo.direct_arrival_before_both
save('start_target_pairs',ans.reset_index())
print('Transitions',ans.select_dtypes('bool').sum().to_dict(),'same absolute first among gains',ans.loc[ans.gain,'same_first'].sum())
print('gain histories',ans.loc[ans.gain].index.tolist())
t=df(out/'timing.csv')
t['earliest_L5_plus_9']=t.first_l5+9;t['flex_before_possible_L5']=t.flex<t.earliest_L5_plus_9
save('latency_bound',t)
print('Flex first earlier than first actually different population L5 spike + 9 ms',t.flex_before_possible_L5.sum(),len(t))
