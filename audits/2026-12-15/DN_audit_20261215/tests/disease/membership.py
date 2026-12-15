"""After A14a. Metadata sizes only; cannot determine article-level membership."""
import json,sys,hashlib,base64,h5py,pandas as pd,numpy as np
from pathlib import Path
T=Path(__file__).resolve().parent;B=T/'input/research';output=Path(sys.argv[1])
tab=pd.read_csv(output/'batch.csv',dtype={'batch':str}).set_index('batch')
cl=pd.read_csv(output/'clusters.csv')
with h5py.File(next(B.glob('open_data_v25*/raw/*h5ad')),'r') as f:
    def col(n):
        p=f['obs/'+n]
        if 'categories' in p.attrs:return f[p.attrs['categories']].asstr()[:][p[:]]
        if p.dtype.kind=='O':return p.asstr()[:]
        return p[:]
    keys=['batch','_index','n_genes_by_counts','pmito','sub4']
    meta=pd.DataFrame({k:col(k) for k in keys})
    print('fields',[(k,str(meta[k].dtype)) for k in keys])
    print('n unique total/index/batch_and_index',len(meta),meta._index.nunique(),len(meta[['batch','_index']].drop_duplicates()))
    print('n_genes_by_counts (min,max)',meta.n_genes_by_counts.min(),meta.n_genes_by_counts.max(),'pmito (min,max)',meta.pmito.min(),meta.pmito.max())
    print('missing',meta.isna().sum().to_dict())
g=meta.groupby('batch')
tab['duplicate_obs_index_excess']=g._index.size()-g._index.nunique()
tab['difference']=tab.all_nuclei-tab.S1_nuclei
tab['under200']=g.n_genes_by_counts.apply(lambda x:(x<200).sum())
tab['over10pct']=g.pmito.apply(lambda x:(x>10).sum())
tab["over0_1"]=g.pmito.apply(lambda x:(x>0.1).sum())
print("pmito >0.1",tab.over0_1.sum())
tab['either_qcflag']=((meta.n_genes_by_counts<200)|(meta.pmito>10)).groupby(meta.batch).sum()
print(tab.loc[tab.difference!=0,['difference','duplicate_obs_index_excess','under200','over10pct','either_qcflag']].to_string())
print('all vs S1 sample level, S1 cluster level and QC flags',tab.all_nuclei.sum(),tab.S1_nuclei.sum(),cl.S1_WT.sum()+cl.S1_SCA1.sum(),tab.either_qcflag.sum())
print('total DCN H5 vs S1',tab.dcn.sum(),int(cl.loc[cl.cluster=='DCN',['S1_WT','S1_SCA1']].to_numpy().sum()))
print('mapped animals',tab.groupby(['timepoint','notebook']).size().to_dict())
a=json.load(open(next(B.glob('open_data_v30*/metadata/*notebook*json'))))
outputs=json.loads(base64.b64decode(a['content']))['cells'][6]['outputs']
print('author genotype code cell n_obs:',[s.strip() for z in outputs for s in z.get('text',[]) if 'n_obs' in s])
tab.join(pd.crosstab(meta.batch,meta.sub4)).to_csv(output/'membership.csv',mode='x')
