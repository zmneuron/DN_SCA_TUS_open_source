from extract import P,csv,sha,read,write,np
from collections import Counter
import pandas as pd
from scipy.stats import skew
def check(a,b):
 return bool(np.isclose(a,b,atol=1e-9,rtol=1e-7))
def csvrows(name):
 with open(name) as f:return list(csv.DictReader(f))
orig={}
for batch,file in [('sca','sca_state_cell_metrics.csv'),('hypothesis','cell_metrics.csv')]:
 for z in csvrows(file):
  k=(batch,z['condition'],int(z['run_index']),int(z['cell_id']))
  assert k not in orig
  orig[k]=z
allcells=[]
for f in csvrows('sources.csv'):
 assert f['scaffold_n']==f['ids']==f['window_ids']=='225'
 with np.load('events/'+f['key']+'.npz') as h:
  ti,ids=h['times'],h['senders']
 for gid in sorted(set(ids)):
  t=np.sort(ti[(ids==gid)&(ti>=200)&(ti<1500)])
  intervals=np.diff(t)
  key=(f['batch'],f['condition'],int(f['k']),int(gid))
  assert len(t)>=3 and (intervals>0).all(),key
  F=t.size/1.3
  inv=1000/intervals
  med=np.median(inv)
  eq6=2*(med-F)/(med+F)
  third=skew(inv,bias=True)
  cv2=np.average(2*np.abs(np.diff(intervals))/(intervals[:-1]+intervals[1:]))
  old=dict(skewness=third,firing_rate_hz=F,cv2=cv2,isi_25_percent=100*np.count_nonzero(intervals>25)/len(intervals))
  q=orig.pop(key)
  for field,val in old.items():assert check(val,float(q[field])),(key,field,val,q[field])
  allcells.append(dict(batch=f['batch'],condition=f['condition'],k=int(f['k']),seed_python=int(f['seed_python']),seed_nest=int(f['seed_nest']),cell=int(gid),spikes=t.size,median_rate_hz=med,skew_eq6=eq6,eq_match=check(eq6,third),**old))
assert not orig
write('rederived_cells.csv',allcells)
allrows=pd.DataFrame(allcells)
ms=['firing_rate_hz','cv2','isi_25_percent','skewness','skew_eq6']
byseed=allrows.groupby(['batch','condition','k','seed_python','seed_nest'])[ms].median().reset_index()
byseed.to_csv('rederived_runs.csv',index=False)
diffs=[];summ=[]
for batch,base,group in [('sca','normal','sca'),('hypothesis','mainline.normal','research.sca_state_regularized_ataxia_v1'),('hypothesis','mainline.normal','research.sca_state_pause_prone_sca1_v1')]:
 sub=byseed[byseed.batch==batch]
 norm=sub[sub.condition==base].set_index(['k','seed_python','seed_nest'])[ms]
 state=sub[sub.condition==group].set_index(['k','seed_python','seed_nest'])[ms]
 assert norm.index.equals(state.index) and len(norm)==5
 d=state-norm
 for k,r in d.iterrows():diffs.append(dict(batch=batch,condition=group,k=k[0],seed_python=k[1],seed_nest=k[2],**r.to_dict()))
 data=csvrows('sca_state_paired_deltas.csv' if batch=='sca' else 'paired_state_deltas.csv')
 for m in ms:
  delta=np.median(d[m])
  if m!='skew_eq6':
   rr,=[q for q in data if q.get('model_id',group)==group and q['metric']==m]
   assert check(delta,float(rr['paired_delta_median']))
  summ.append(dict(batch=batch,condition=group,metric=m,normal=np.median(norm[m]),state=np.median(state[m]),median_of_paired_deltas=delta,negative=int((d[m]<0).sum()),zero=int((d[m]==0).sum()),positive=int((d[m]>0).sum())))
write('rederived_deltas.csv',diffs);write('summary.csv',summ)
print('n=',len(allrows),'eq_matches=',int(allrows.eq_match.sum()),'minimum_spikes',allrows.spikes.min(),'spikes_total',allrows.spikes.sum())
for r in summ:
 if r['metric'] in ['skewness','skew_eq6']:print(r)
print('same canonical hashes',Counter(Counter(r['canonical_events'] for r in csvrows('sources.csv')).values()))
print('same hashes by seed')
for s in range(1,6):
 u=[r for r in csvrows('sources.csv') if int(r['k'])==s]
 print(s,[r['canonical_events'][:9] for r in u])
