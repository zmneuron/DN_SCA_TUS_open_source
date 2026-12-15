"""A13-A14: independent archival cohort audit. Read-only sparse extract for the registered fields only."""
import csv,json,hashlib,ast,base64,sys,math,re,itertools
from pathlib import Path
import numpy as np
import pandas as pd
import h5py,openpyxl
from scipy.stats import false_discovery_control
if not __debug__:raise RuntimeError('must enable assertions')
T=Path(__file__).resolve().parent; A=T.parents[1]; B=T/'input/research'
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=False)
def sole(pat):
    f,=B.glob(pat);return f
def read(pat):return json.loads(sole(pat).read_text())
def tbl(pat):return pd.read_csv(sole(pat),dtype={'batch':str},float_precision='round_trip')
def save(name,df):df.to_csv(out/(name+'.csv'),index=False,float_format='%.14g')
def like(x,y):np.testing.assert_allclose(x,y,rtol=0,atol=1.e-7,equal_nan=True)
def same(x,y,keys,nums,words=()):
    x=x.set_index(keys).sort_index(); y=y.set_index(keys).sort_index()
    assert x.index.is_unique and y.index.is_unique and x.index.equals(y.index),(keys,len(x),len(y),x.index.symmetric_difference(y.index)[:6])
    for col in nums:like(x[col].to_numpy(),y[col].to_numpy())
    for col in words:assert np.array_equal(x[col].to_numpy(),y[col].to_numpy()),col
    print('matched',len(x),keys,flush=True)
def cell(pat):return 'open_data_v'+pat
H=sole(cell('25*/raw/*.h5ad'));info=read(cell('28*/derived/*evidence.json'))
h_record={k:h for h,k in (s.split('  ',1) for s in (T/'inputs.sha256').read_text().splitlines())}
assert h_record[str(H.relative_to(B.parent))]==info['source']['h5ad_sha256']
obj=read(cell('30*/metadata/*notebook*json'));raw=base64.b64decode(obj['content'])
assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\x00'+raw).hexdigest()==obj['sha']==json.loads((A/'record/author_github.json').read_text())['sha']
# No execution of any author code. Read explicit string-list assignments only.
nb=json.loads(raw); texts=[''.join(c['source']) for c in nb['cells'] if c['cell_type']=='code']
block,=[x for x in texts if '58231' in x and '5822' in x]
labels={}
for node in ast.parse(block).body:
    if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id in ['WT','SCA1']:
        for token in ast.literal_eval(node.value):
            assert token not in labels; labels[token]=node.targets[0].id
assert len(labels)==30 and any("fname='211027_mouse.h5ad'" in s for s in texts)
wb=sole(cell('25*/raw/*.xlsx'));tissue=pd.read_excel(wb,sheet_name='mouse_tissue_snRNA-seq')
s1={str(k):('WT' if v=='WT' else 'SCA1',str(a)+'wk',int(n)) for k,v,a,n in tissue[['sample ID','genotype','age (weeks)','# of nuclei']].values}
soft=sole(cell('12*/metadata/*.soft')).read_text()
geo={}
for part in soft.split('^SAMPLE = ')[1:]:
    u=re.search(r'^!Sample_description = (\d+)\s*$',part,re.M)
    if not u or u[1] not in labels:continue
    k=u[1]; assert k not in geo
    genotype=re.search(r'^!Sample_characteristics_ch1 = genotype: (.*)$',part,re.M)[1]
    age=re.search(r'^!Sample_characteristics_ch1 = age: (\d+) weeks',part,re.M)[1]
    geo[k]=(part.splitlines()[0].strip(),'WT' if genotype=='Wild-type' else 'SCA1',age+'wk')
assert set(labels)==set(s1)==set(geo)
c31=read(cell('31*/derived/*contract*'));groups=c31['marker_groups']; markers=sum(groups.values(),[])
fams=read(cell('26*/derived/*contract*'))['prespecified_gene_families']
genes=sum(fams.values(),[]);assert len(set(genes))==34
selected=list(dict.fromkeys(genes+markers)); ages=['5wk','12wk','18wk','24wk','30wk']
with h5py.File(H,'r') as f:
    def obs(key):
        pp=f['obs/'+key]; codes=pp[:].astype(int)
        cats=f[pp.attrs['categories']].asstr()[:]
        assert codes.min()>=0 and codes.max()<len(cats)
        return cats[codes]
    meta=pd.DataFrame({k:obs(k) for k in ['batch','genotype','timepoint','sub4']})
    meta['author']=meta.batch.map(labels)
    assert meta.author.notna().all()
    batches=[]
    for b,g in meta.groupby('batch'):
        h5geno,=g.genotype.unique();t,=g.timepoint.unique()
        assert s1[b][0]==geo[b][1]==labels[b] and s1[b][1]==geo[b][2]==t
        batches.append(dict(batch=b,gsm=geo[b][0],timepoint=t,h5=h5geno,notebook=labels[b],S1=s1[b][0],GEO=geo[b][1],h5_disagrees=h5geno!=labels[b],
               all_nuclei=len(g),S1_nuclei=s1[b][2],dcn=(g.sub4=='DCN').sum()))
    batches=pd.DataFrame(batches); save('batch',batches)
    print('input metadata',len(meta),len(batches),int(sum(batches.all_nuclei!=batches.S1_nuclei)))
    print(batches[batches.h5_disagrees].to_string(index=False))
    old=tbl(cell('30*/derived/*sample*csv')).set_index('batch')
    for b in batches.itertuples():assert old.loc[b.batch,'h5_genotype']==b.h5 and old.loc[b.batch,'table_genotype']==b.notebook
    clusters=pd.read_excel(wb,sheet_name='#_per_cluster_per_genotype',skiprows=2,header=None).iloc[:,:3].dropna()
    rs=[]
    for cl,c0,c1 in clusters.values:
        g=meta[meta.sub4==cl];v={'cluster':cl,'S1_WT':c0,'S1_SCA1':c1}
        for key in ['genotype','author']:
            u=int((g[key]=='WT').sum());w=len(g)-u
            v[key+'_WT']=u;v[key+'_SCA1']=w
            v[key+'_raw_error']=abs(u-c0)+abs(w-c1);v[key+'_reverse_error']=abs(u-c1)+abs(w-c0)
        rs.append(v)
    clus=pd.DataFrame(rs);save('clusters',clus)
    print('clusters',len(clus),'exact reversal after correction',sum(clus.author_reverse_error==0),flush=True)
    print(clus[clus.cluster=='DCN'].to_string(index=False),flush=True)
    di=meta[meta.sub4=='DCN'].copy()
    ids=f['raw/var/_index'].asstr()[:]
    assert len(set(ids))==len(ids)
    where={k:i for i,k in enumerate(ids) if k in selected};assert len(where)==len(selected)
    ii=[where[k] for k in selected];m=f['raw/X']
    ptr=m['indptr'][:]; sel=np.empty((len(di),len(ii)),dtype='int64'); size=np.empty(len(di),dtype='int64')
    for row,idx in enumerate(di.index):
        lo,hi=ptr[idx:idx+2];j=m['indices'][lo:hi];z=m['data'][lo:hi]
        assert (z>=0).all() and (z==np.rint(z)).all()
        z=np.bincount(j,weights=z,minlength=len(ids))
        size[row]=int(z.sum());sel[row]=z[ii]
di['total']=size
di=pd.concat((di,pd.DataFrame(sel,index=di.index,columns=selected)),axis=1)
assert (di.total>0).all()
for k,gn in groups.items():di[k]=di[gn].sum(axis=1)>0
cats=['marker_undetected','coarse_excitatory_compatible','coarse_inhibitory_compatible','mixed_marker']
di['coarse_category']=np.take(cats,di.glutamatergic_positive.astype(int)+di.gabaergic_positive.astype(int)*2)
di['nucleus_index']=di.index
v31n=tbl(cell('31*/derived/*nucleus_coarse*csv'))
d=di.rename(columns={**{k:'raw_'+k for k in markers},'total':'raw_total_umi','pan_neuronal_quality':'pan_neuronal_positive'})
same(d,v31n,['nucleus_index'],['raw_total_umi']+['raw_'+k for k in markers],['batch','genotype','timepoint','coarse_category','glutamatergic_positive','gabaergic_positive','glycinergic_positive','pan_neuronal_positive'])
print('DCN categories',di.coarse_category.value_counts().to_dict())
agg=[];marker=[]
for b,g in di.groupby('batch'):
    key=dict(batch=b,genotype=g.genotype.iloc[0],author=labels[b],timepoint=g.timepoint.iloc[0])
    for gn in genes:
        count=g[gn].sum()
        agg.append(dict(**key,dcn_nuclei=len(g),dcn_raw_library_size=g.total.sum(),gene=gn,raw_count=count,log2_cpm_plus_1=math.log2(1+1.e6*count/g.total.sum())))
    def push(f,o,val,n):
        marker.append(dict(**key,outcome_family=f,outcome=o,value=val,category_nuclei=n,total_dcn_nuclei=len(g)))
    for sub in cats:
        n=int((g.coarse_category==sub).sum());push('category_fraction',sub,n/len(g),n)
    inh=g[g.coarse_category==cats[2]]; gl=int(inh.glycinergic_positive.sum())
    for sub,n in [('glycinergic_inhibitory_compatible',gl),('non_glycinergic_inhibitory_compatible',len(inh)-gl)]:
        push('inhibitory_subcategory_fraction',sub,n/max(1,len(inh)),len(inh))
    for name,u in [('all_dcn',g),('within_coarse_excitatory',g[g.coarse_category==cats[1]]),('within_coarse_inhibitory',inh)]:
        for o,glist in groups.items():push('marker_cpm_'+name,o,1.e6*u[glist].to_numpy().sum()/max(1,u.total.sum()),len(u))
agg=pd.DataFrame(agg);marker=pd.DataFrame(marker)
same(agg,tbl(cell('28*/derived/*gene_pseudobulk.csv')),['batch','gene'],['dcn_nuclei','dcn_raw_library_size','raw_count','log2_cpm_plus_1'])
same(marker,tbl(cell('31*/derived/*coarse_marker_outcomes.csv')),['batch','outcome_family','outcome'],['value','category_nuclei','total_dcn_nuclei'],['genotype','timepoint'])
def compare(g,label,metric,minimum):
    x=g.loc[g[label]=='WT',metric].to_numpy();y=g.loc[g[label]=='SCA1',metric].to_numpy()
    nx=len(x);ny=len(y);ans=dict(wt_animal_count=nx,sca1_animal_count=ny)
    if min(nx,ny)<2:return ans
    diff=float(y.mean()-x.mean());d=np.sign(diff)
    z=np.r_[x,y];ids=list(itertools.combinations(range(len(z)),ny))
    vals=np.array([abs(z[list(j)].mean()-np.delete(z,j).mean()) for j in ids])
    p=float(np.mean(vals>=abs(diff)-1e-12))
    loox=np.array([np.delete(x,k).mean() for k in range(nx)])
    looy=np.array([np.delete(y,k).mean() for k in range(ny)])
    robust=bool(d!=0 and min(nx,ny)>=minimum and np.all(np.sign(looy[:,None]-loox)==d))
    single=bool(d!=0 and np.all(np.sign(y.mean()-loox)==d) and np.all(np.sign(looy-x.mean())==d))
    return dict(**ans,mean_wt=x.mean(),mean_sca1=y.mean(),delta=diff,p=p,possible_min=(2 if nx==ny else 1)/len(ids),robust=robust,one_total=single,
                large=bool(robust and abs(diff)>=math.log2(1.5)))
def adj(d,cols):
    d['q']=np.nan
    for _,ix in d[d.p.notna()].groupby(cols).groups.items():d.loc[ix,'q']=false_discovery_control(d.loc[ix,'p'].values,method='bh')
    return d
bulk=[];coarse=[]
for token,col in [('h5','genotype'),('table','author')]:
    for (gene,t),g in agg.groupby(['gene','timepoint']):
        for sens in (False,True):
            sub=g[g.dcn_nuclei>=20] if sens else g
            st=compare(sub,col,'log2_cpm_plus_1',2)
            bulk.append(dict(metadata_mapping=token,low_nucleus_exclusion=sens,gene=gene,timepoint=t,**st))
    for (f,o,t),g in marker.groupby(['outcome_family','outcome','timepoint']):
        for variant in (['original','denominator'] if f=='category_fraction' else ['original']):
            sub=g[g.category_nuclei>=5] if variant=='original' else g[g.total_dcn_nuclei>=5]
            d=compare(sub,col,'value',3)
            coarse.append(dict(mapping=token,filter=variant,outcome_family=f,outcome=o,timepoint=t,**d))
bulk=adj(pd.DataFrame(bulk),['metadata_mapping','low_nucleus_exclusion'])
coarse=adj(pd.DataFrame(coarse),['mapping','filter','outcome_family'])
save('pseudobulk',bulk);save('markers',coarse)
same(bulk[bulk.p.notna()].rename(columns={'delta':'effect_sca1_minus_wt_log2','p':'exact_permutation_p','q':'bh_q','robust':'leave_one_out_direction_robust','large':'large_robust_trend'}),
     tbl(cell('28*/derived/*pseudobulk_effects.csv')),['metadata_mapping','low_nucleus_exclusion','gene','timepoint'],['wt_animal_count','sca1_animal_count','effect_sca1_minus_wt_log2','exact_permutation_p','bh_q'],['leave_one_out_direction_robust','large_robust_trend'])
same(coarse[(coarse.mapping=='h5') & (coarse['filter']=='original')&coarse.p.notna()].rename(columns={'delta':'effect_sca1_minus_wt','q':'bh_q_within_family','p':'exact_permutation_p','robust':'leave_one_out_direction_robust'}),
     tbl(cell('31*/derived/*marker_animal_comparisons.csv')),['outcome_family','outcome','timepoint'],['wt_animal_count','sca1_animal_count','mean_wt','mean_sca1','effect_sca1_minus_wt','exact_permutation_p','bh_q_within_family'],['leave_one_out_direction_robust'])
def changed(df,column,keys,old,new,title):
    a=df[df[column]==old].set_index(keys);b=df[df[column]==new].set_index(keys)
    a=a[['wt_animal_count','sca1_animal_count','delta','robust','p','q']];b=b[a.columns]
    a=a.add_prefix('original_');b=b.add_prefix('other_')
    data=a.join(b,how='outer').reset_index()
    x,y=data.original_delta,data.other_delta
    data['comparable']=x.notna()&y.notna();data['strict_sign_change']=x*y<0;data['zero_transition']=data.comparable&((x==0)^(y==0))
    data['changed_value']=data.comparable&((x-y).abs()>1.e-7)
    print(title,'all paired reversed zero_changed magnitude_changed original_est other_est',len(data),data.comparable.sum(),data.strict_sign_change.sum(),data.zero_transition.sum(),data.changed_value.sum(),x.notna().sum(),y.notna().sum())
    save(title,data);return data
for sens in (False,True):
    h=bulk[(bulk.low_nucleus_exclusion==sens)&(bulk.timepoint=='30wk')]
    changed(h,'metadata_mapping',['gene','timepoint'],'h5','table','gene30_'+('filtered' if sens else 'all'))
ma=coarse[coarse['filter']=='original']
changed(ma[ma.timepoint=='30wk'],'mapping',['outcome_family','outcome','timepoint'],'h5','table','marker30')
for assignment in ['h5','table']:
    a=bulk[(bulk.metadata_mapping==assignment) & ~bulk.low_nucleus_exclusion]
    b=ma[(ma.mapping==assignment)&ma.p.notna()]
    print(assignment,'bulk n/large/robust/min_p/min_q',len(a),sum(a.large),sum(a.robust),a.p.min(),a.q.min(),'markers n/min_p/min_q',len(b),b.p.min(),b.q.min())
    print('robust_not_same_as_drop_one_in_total',sum(a.robust!=a.one_total),sum(b.robust!=b.one_total))
    print('algebraic zeros',len(b[((b.outcome_family=='marker_cpm_within_coarse_inhibitory')&(b.outcome=='glutamatergic_positive'))|((b.outcome_family=='marker_cpm_within_coarse_excitatory')&(b.outcome=='gabaergic_positive'))]))
    changed(coarse[(coarse.mapping==assignment)&(coarse.outcome_family=='category_fraction')],'filter',['outcome','timepoint'],'original','denominator','category_sensitivity_'+assignment)
f1,f2=[pd.read_excel(A/f'literature/main/elife-91483-fig{i}-data1.xlsx') for i in (1,2)]
common=['CV2','Skewness','ISI_25'];xx,yy=[q[q.Group=='Control'][common].to_numpy() for q in (f1,f2)]
match=np.all(abs(xx[:,None,:]-yy[None,:,:])<=1.e-10,axis=2)
print('eLife controls sizes and exact triple matches',len(xx),len(yy),match.sum())
save('eLife_overlaps',pd.DataFrame(np.argwhere(match),columns=['fig1_control_zero_index','fig2_control_zero_index']))
book=openpyxl.load_workbook(sole(cell('26*/raw/*S4*.xlsx')),read_only=True,data_only=True)
pub=[]
for direction in ['up','down']:
    tab=book['mouse_nonimp_DCN_'+direction]
    it=tab.iter_rows(values_only=True);h1=next(it);h2=next(it)
    for row in it:
        for i in range(0,40,8):
            gene,p,q,fc,emd,cluster,t=row[i:i+7]
            if gene in genes:
                assert t+'s'==h1[i] and cluster=='DCN' and h2[i+3]=='log2FC'
                pub.append(dict(gene=gene,timepoint=t,source_direction=direction,log2_fold_change_sca1_vs_wt=fc,emd_sca1_vs_wt=emd,source_p_value=p,source_corrected_p_value=q,strict_publisher_style_signal=bool(q is not None and q<.01 and abs(emd)>=.1)))
pub=pd.DataFrame(pub);earlier=tbl(cell('26*/derived/*gene_age_trends.csv'));earlier['timepoint']=earlier.age_weeks.astype(str)+'wk'
for c in ["log2_fold_change_sca1_vs_wt","emd_sca1_vs_wt","source_p_value","source_corrected_p_value"]:
    print("numeric typing",c,pub[c].dtype,"non-numeric",sorted(set(str(x) for x in pub[c] if pd.isna(pd.to_numeric(x,errors="coerce")))))
    if c=="log2_fold_change_sca1_vs_wt": save('non_numeric_S4',pub.loc[~np.isfinite(pd.to_numeric(pub[c],errors='coerce')),['gene','timepoint','source_direction',c]])
    pub[c]=pd.to_numeric(pub[c].replace({"NA":np.nan,"NaN":np.nan,"#NAME?":np.nan}),errors="raise").replace([np.inf,-np.inf],np.nan)
same(pub,earlier,['gene','timepoint'],['log2_fold_change_sca1_vs_wt','emd_sca1_vs_wt','source_p_value','source_corrected_p_value'],['source_direction','strict_publisher_style_signal'])
for m in ('h5','table'):
    a=bulk[(bulk.metadata_mapping==m)&~bulk.low_nucleus_exclusion]
    pub=pub.merge(a[['gene','timepoint','delta','robust','large']].rename(columns={k:m+'_'+k for k in ['delta','robust','large']}),how='left',on=['gene','timepoint'],validate='1:1')
    agree=pub[m+'_agree']=np.sign(pub.log2_fold_change_sca1_vs_wt)==np.sign(pub[m+'_delta'])
    strict=pub.strict_publisher_style_signal
    both=pub.log2_fold_change_sca1_vs_wt.notna()&pub[m+'_delta'].notna()
    print(m,'both numeric matches/n',agree[both].sum(),both.sum(),flush=True)
    pub[m+'_estimable']=both
    print(m,'S4 archive-algorithm all matched/all and strict matched/strict',sum(agree),len(agree),agree[strict].sum(),strict.sum(),'robust aligned/n',sum(agree & pub[m+'_robust']),sum(pub[m+'_robust']))
save('concordance',pub)
print(pub[pub.strict_publisher_style_signal][['gene','timepoint','h5_delta','table_delta','h5_agree','table_agree']].to_string(index=False))
