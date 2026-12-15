"""A17b. Check alternative pre-existing cluster labels, without relabeling."""
from pathlib import Path
import sys,h5py,numpy as np,pandas as pd
A=Path(__file__).resolve().parents[2];D=Path(sys.argv[1]);I=Path(sys.argv[2])
s=pd.read_csv(I/'batch.csv',dtype={'batch':str}).set_index('batch')
c=pd.read_csv(I/'clusters.csv').set_index('cluster')
h,=(A/'tests/disease/input/research').glob('open_data_v25*/raw/*.h5ad')
def feasible(d,x,y):
    return d.sum()==4865 and np.all(d>=0) and np.all(d<=x+y) and np.maximum(0,d-y).sum()<=1<=np.minimum(d,x).sum()
results=[];counts=[]
with h5py.File(h) as f:
    def values(name):
        v=f['obs/'+name];tags=f[v.attrs['categories']].asstr()[:];ix=v[:]
        return np.r_[tags,np.array(['__unassigned__'],dtype=object)][ix.astype(int)]
    batch=values('batch');geno=pd.Series(batch).map(s.notebook);ref=values('sub4')
    assert len(geno)==318312 and not geno.isna().any()
    for field in ['ctype','stored_ctype','louvain','sub1','sub2','sub3','sub4']:
        cell=values(field);tab=pd.crosstab(pd.Series(cell),geno);bybatch=pd.crosstab(pd.Series(cell),batch)
        assert tab.to_numpy().sum()==len(geno)
        same=set(c.index)==set(tab.index)
        comp=dict(field=field,observed_categories=len(tab),missing=int(sum(cell=='__unassigned__')),
            labels_match=same,WT_multiset_match=bool(sorted(tab.WT)==sorted(c.S1_SCA1)),
            WT_exact=None,WT_equal_clusters=None,WT_minimum_reassign=None,SCA1_feasible=None,joint_possible=None,
            same_as_sub4=int((cell==ref).sum()),DCN_count=int(sum(cell=='DCN')) if 'DCN' in tab.index else None,
            DCN_shared_with_sub4=int(sum((cell=='DCN')&(ref=='DCN'))) if 'DCN' in tab.index else None)
        if same:
            wt=tab.WT-c.S1_SCA1;d=tab.SCA1-c.S1_WT
            exact=bool(wt.eq(0).all());possible=bool(feasible(d,bybatch['65731'],bybatch['65732']))
            comp.update(WT_exact=exact,WT_equal_clusters=int(wt.eq(0).sum()),WT_minimum_reassign=int(wt.clip(lower=0).sum()),SCA1_feasible=possible,joint_possible=exact and possible)
        for k in tab.index:counts.append(dict(field=field,name=k,WT=tab.loc[k,'WT'],SCA1=tab.loc[k,'SCA1']))
        results.append(comp)
r=pd.DataFrame(results);print(r.to_string(index=False));r.to_csv(D/'alternative_labels.csv',index=False,float_format='%g')
pd.DataFrame(counts).to_csv(D/'alternative_totals.csv',index=False)
