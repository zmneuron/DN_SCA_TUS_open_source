"""A17. Feasibility of a pure two-batch deletion explanation for aggregate counts."""
from pathlib import Path
import sys, csv, openpyxl, pandas as pd, numpy as np
A=Path(__file__).resolve().parents[2]
D=Path(sys.argv[1]);D.mkdir(exist_ok=False)
I=Path(sys.argv[2])
samples=pd.read_csv(I/'membership.csv',dtype={'batch':str}).set_index('batch')
clusters=pd.read_csv(I/'clusters.csv').set_index('cluster')
labels=['WT','SCA1']
sheet,=(A/'tests/disease/input/research').glob('open_data_v25*/raw/*.xlsx')
wb=openpyxl.load_workbook(sheet,data_only=False,read_only=True)
ms,cs=wb['mouse_tissue_snRNA-seq'],wb['#_per_cluster_per_genotype']
assert tuple(list(cs.values)[1][1:3])==tuple(labels)
literal=[]
for r in list(ms.rows)[1:]:
    b=str(r[1].value);key=r[6]
    assert key.data_type=='n' and int(key.value)==samples.loc[b,'S1_nuclei']
    literal.append((ms.title,key.coordinate,b,key.value,key.data_type))
for r in list(cs.rows)[2:]:
    for g,key in zip(labels,r[1:3]):
        assert key.data_type=='n' and int(key.value)==clusters.loc[r[0].value,'S1_'+g]
        literal.append((cs.title,key.coordinate,r[0].value+'_'+g,key.value,key.data_type))
assert len(literal)==58
pd.DataFrame(literal,columns=['sheet','address','id','value','cell_type']).to_csv(D/'s1_cells.csv',index=False)
assert len(samples)==30 and len(clusters)==14 and (samples[clusters.index].sum(axis=1)==samples.all_nuclei).all()
a,b='65731','65732'
drop=samples.all_nuclei-samples.S1_nuclei
assert drop[drop!=0].to_dict()=={a:1,b:4864}
assert samples.loc[[a,b],['h5','notebook','S1']].eq('SCA1').all().all()
avail=samples.loc[[a,b],clusters.index].astype('int64')
sup=samples.groupby('S1')['S1_nuclei'].sum()
print('S1 animal sheet totals',sup.to_dict(),'cluster sheet totals',clusters[['S1_'+g for g in labels]].sum().to_dict(),flush=True)
def feasible(d):
    # d_j deletions in cluster j, x_j from 65731, d_j-x_j from 65732.
    lo=(d-avail.loc[b]).clip(lower=0); hi=np.minimum(d,avail.loc[a])
    ok=bool(d.sum()==drop.sum() and (lo<=hi).all() and lo.sum()<=drop[a]<=hi.sum())
    # Exhaustive independent check since this batch loses exactly one nucleus.
    valid=[]
    for k in d.index:
        if avail.loc[a,k]<1:continue
        remainder=d.copy();remainder[k]-=1
        if (remainder>=0).all() and (remainder<=avail.loc[b]).all() and remainder.sum()==drop[b]:valid.append(k)
    assert ok==bool(valid)
    return lo,hi,ok,valid
pooled=samples[clusters.index].sum()-clusters.S1_WT-clusters.S1_SCA1
lo,hi,poolok,valid=feasible(pooled)
pt=avail.T.copy();pt['pooled_excess']=pooled;pt['min_from_65731']=lo;pt['max_from_65731']=hi;pt['can_supply_one']=pt.index.isin(valid)
pt.to_csv(D/'pooled_feasibility.csv')
print('pooled, feasible and possible bins for one dropout in 65731',poolok,len(valid),flush=True)
def differences(n):return n.clip(lower=0).sum(),-n.clip(upper=0).sum()
totals=[];details=[]
for field,prefix in [('h5','genotype'),('notebook','author')]:
    counts=samples.groupby(field)[clusters.index].sum()
    for reverse in (False,True):
        rows=[]
        for g,expected in zip(labels,labels[::-1] if reverse else labels):
            target=clusters['S1_'+expected]
            observed=counts.loc[g]
            assert observed.equals(clusters[prefix+'_'+g])
            allowed=drop[samples[field]==g].sum()
            delta=observed-target
            extra,lack=differences(delta)
            ok=bool((delta==0).all()) if g=='WT' else feasible(delta)[2]
            n=int(observed.sum()-allowed)
            rows.append(dict(mapping=field,swap_S1_cluster_headers=reverse,group=g,H5AD_n=int(observed.sum()),allowed_deletions=allowed,
                after_deletion=n,S1_sample_n=sup[g],S1_cluster_n=target.sum(),sample_vs_cluster_n=sup[g]-target.sum(),
                after_vs_cluster_n=n-target.sum(),initial_surplus=extra,initial_deficit=lack,cluster_counts_different=int((delta!=0).sum()),
                can_reach_cluster_counts_by_deletion=ok,all_margins_match=ok and n==sup[g]))
            for q in delta.index:
                details.append(dict(mapping=field,swap_S1_cluster_headers=reverse,group=g,cluster=q,H5AD=observed[q],S1_cluster=target[q],difference=delta[q]))
        for r in rows:r['joint_possible']=all(z['all_margins_match'] for z in rows)
        totals.extend(rows)
z=pd.DataFrame(totals);print(z.to_string(index=False));z.to_csv(D/'s1_margins.csv',index=False)
pd.DataFrame(details).to_csv(D/'s1_contrasts.csv',index=False)
