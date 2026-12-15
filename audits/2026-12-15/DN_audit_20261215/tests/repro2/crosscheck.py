from extract import P,read,write,np,sha
from collections import Counter
import pandas as pd, csv,gzip,json
s=P('../repro/src')
b=s/'results/batch'
nt=s/'nominal_target/record'
out={}
p=pd.read_csv(b/'paired_parent.csv')
gain=(~p.hit_parent)&p.hit_candidate;loss=p.hit_parent&(~p.hit_candidate)
from_change=p.td0_rung_candidate!=p.td0_rung_parent
to_change=p.td1_rung_candidate!=p.td1_rung_parent
out['comparison']=dict(start_change=from_change.sum(),actual_change=to_change.sum(),gain_from_new_target_only=(gain&from_change&~to_change).sum(),gains=gain.sum(),losses=loss.sum(),net=gain.sum()-loss.sum())
x=pd.read_csv(b/'static_by_mouse.csv')
assert ((abs(x.model-x.animal)<=x.margin)==x.within).all()
const=read('../repro/live/physiology_v2/adoption_round/cadence_followup/registration.json')['static_absolute']
v=const['development_mouse_F44_mN']
ctr=np.median(v)
th=np.median([abs(np.median(v[:i]+v[i+1:])-v[i]) for i in range(4)])
out['static']={'centre':ctr,'threshold':th,'records':len(x),'distinct_mice':x.mouse.nunique(),'failed':x[~x.within][['grid','mouse','metric']].to_dict('records')}
speeds=[]
for g in ['base','fine']:
 w=x[(x.group=='B')&(x.grid==g)&(x.metric=='F44_mN')]
 assert len(w)==7 and np.isclose(w.margin,th).all()
 score=lambda z:dict(covers=int((abs(w.animal-z)<=th).sum()),med_abs=float(np.median(abs(w.animal-z))))
 out['static'][g]=dict(lower=max(w.animal)-th,upper=min(w.animal)+th,model=score(w.model),fixed=score(ctr))
 for seed in [18041,18042]:
  f=s/'task'/g/f'x64_s{seed}_MP_+0mm_49s'
  with np.load(f/'body.npz') as z:
   t=z['t_ms'];speed=-z['wheel_v_mm_s']
   speeds.append(dict(grid=g,seed=seed,encoder_at_40_s_mm_s=float(speed[t==40000][0]),mean_40_46_s_mm_s=float(speed[(t>=40000)&(t<46000)].mean())))
out['speeds']=speeds
graph=next((s/'task/fine/graphs').glob('s18042_*'))
cells=pd.read_csv(graph/'cells.csv')
edges=pd.read_csv(graph/'edges.csv.gz')
pick=edges[edges.path_id==38]
targets=cells[cells.gid.isin(pick.target_gid)]
lat=edges[edges.path_id==23]
out['graph']=dict(cells=len(cells),populations=cells.population.nunique(),edges=len(edges),Lat_sources=lat.source_gid.nunique(),Lat_VL_edges=len(lat),VL_kin=sorted(set(lat.groupby('target_gid').size())),L5_SpIN=len(pick),target_count=len(targets),target_limb=targets.limb.unique().tolist(),target_muscle=targets.muscle.unique().tolist())
dur=[]
for q in pd.read_csv(nt/'trials.csv').itertuples():
 path=nt/f'{q.grid}_{q.seed}'/f'{q.arm}_{q.amplitude_mm:+g}'/'trace.npz'
 with np.load(path) as z:y=z['values']
 c=q.td0_ms+q.latency_ms
 first=np.where(y[:,0]==c-2)[0][0]
 assert y[first,7]==q.first_rung and y[first,8]==1
 off=np.flatnonzero((y[first:,7]!=q.first_rung)|(y[first:,8]==0))
 stop=(first+off[0]-1) if len(off) else len(y)-1
 dur.append(dict(grid=q.grid,seed=q.seed,arm=q.arm,cmd=q.amplitude_mm,dwell_ms=y[stop,0]-y[first,0],censored=len(off)==0))
write('support.csv',dur)
out['support']=dict(n=len(dur),minimum=min(i['dwell_ms'] for i in dur),censored=sum(i['censored'] for i in dur))
t=pd.read_csv(b/'transport.csv');out['transport']=t[['MN_source_spikes','delivered','right_censored','delivery_mismatches']].sum().to_dict()
out['static_selector']=dict(measurements_csv_present=(b/'measurements.csv').is_file(), measurement_ref='measurements.csv' in (s/'docs/task_plan.json').read_text())
P('crosscheck.json').write_text(json.dumps(out,indent=2,ensure_ascii=False,default=lambda x:x.item()))
print(P('crosscheck.json').read_text())
rr=[]
with open('sources.csv') as f:qy=list(csv.DictReader(f))
for q in qy:
 with np.load('events/'+q['key']+'.npz') as z:ids,t=z['senders'],z['times']
 scores=[]
 for u in np.unique(ids):
  a=np.sort(t[(ids==u)&(t>=200)&(t<1500)])
  f=(len(a)-1)*1000/(a[-1]-a[0]);r=np.median(1000/np.diff(a))
  scores.append(2*(r-f)/(r+f))
 rr.append(dict(condition=q['condition'],k=q['k'],med=np.median(scores)))
df=pd.DataFrame(rr).pivot(index='k',columns='condition',values='med')
z=df['sca']-df['normal'];z2=df['research.sca_state_pause_prone_sca1_v1']-df['mainline.normal']
df['delta_hist']=z;df['delta_pause']=z2;df.to_csv('exploratory_rate.csv')
print('Sensitivity only',z.tolist(),z.median(),z2.tolist(),z2.median())
