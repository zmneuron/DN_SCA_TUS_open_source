"""A8 recompute the registered DN_E summary for all 270 archived comparisons plus v17."""
from pathlib import Path
import numpy as np,pandas as pd,h5py,json,sys,hashlib
A=Path(__file__).resolve().parents[2];B=A/'snapshot';T=B/'tus';F=B/'pc_off'
out=Path(sys.argv[1]) if len(sys.argv)>1 else A/'tests/main/results';out.mkdir(exist_ok=True,parents=True)
def rd(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(n,d):d.to_csv(out/(n+'.csv'),index=False,float_format='%.12g')
def check(a,b):np.testing.assert_allclose(a,b,atol=1e-7,rtol=0)
def ci(v,seed=26072899):
    v=np.asarray(v); n=len(v);rng=np.random.default_rng(seed)
    return np.percentile(v[rng.integers(0,n,size=(10000,n))].mean(axis=1),[2.5,97.5])
pop='dn_excitatory_glutamatergic'
manifest=rd(T/'open_data_n10_paired_run_manifest.json')['runs']
def dn(p):
    with h5py.File(p) as f:
        k,=[x for x in f['recorders'] if pop in x and 'spike_recorder' in x]
        group=f['recorders'][k]
        t=np.array(group['times'],dtype='float64');ids=np.array(group['senders'],dtype='int64')
        assert len(np.unique(ids))==225
        return t,ids
def medrate(p):
    t,ids=dn(p);ix=(t>=500)&(t<4000)
    return np.median(np.bincount(np.unique(ids,return_inverse=True)[1][ix],minlength=225))/3.5
allruns={p.parent for p in T.glob('runs/*/*/*/worker_config.json')}
rows=[];paths=set();wins={}
for rec in manifest:
    prot,arm=rec['protocol'],rec['condition'];folder=T/'runs'/prot/arm/Path(rec['run_dir']).name
    paths.add(folder); assert rec['status']=='completed' and rec['n_runs']==10
    file=B/'tus_inputs'/prot/(arm+'.json');assert sha(file)==rec['protocol_sha256'],file
    w=rd(folder/'worker_config.json');assert not w['dry_run'] and w['dn_tus_evidence_mode']=='hypothesis_only'
    win=w['dn_tus_windows_ms']
    assert w['seed_base']==rec['seed_base']==26072800 and w['sim_duration']>=win['post'][1]
    if prot not in wins:wins[prot]=win
    assert wins[prot]==win
    result=rd(folder/'worker_result.json')
    assert result['ok'] and len(result['results'])==10
    csv=pd.read_csv(folder/'metrics/dn_tus_effects.csv').query('population==@pop').set_index('file')
    assert len(csv)==10
    for sub in result['results']:
        ix=sub['run_index'];python=26072800+2*(ix-1);assert [sub['seed_python'],sub['seed_nest']]==[python,python+1]
        p=folder/'data/repeats'/Path(sub['output_h5']).name
        t,ids=dn(p)
        u={}
        for name in ('pre','during','post'):
            a,b=win[name]
            u[name]=np.count_nonzero((a<=t)&(t<b))*1000/(b-a)/225
            check(u[name],csv.loc[p.name,name+'_rate_hz'])
        rows.append(dict(protocol=prot,condition=arm,run=ix,seed=python+1,**u,sha=sha(p),source=str(p.relative_to(T))))
assert len(paths)==len(manifest)==27 and len(rows)==270
tab=pd.DataFrame(rows).sort_values(['protocol','condition','seed'])
assert not tab.duplicated(['protocol','condition','seed']).any()
(unlisted:=out/'tus_unlisted.txt').write_text('\n'.join(str(x.relative_to(T))+' n_h5='+str(len(list(x.rglob('*.h5'))))+' worker_result='+str((x/'worker_result.json').exists()) for x in sorted(allruns-paths))+'\n')
print('Windows',wins,'raw files',len(tab),'unlisted',unlisted.read_text())
refs=pd.read_csv(T/'open_data_n10_mechanism_summary.csv').query('population==@pop').set_index(['protocol','condition'])
r=[]
for (prot,arm),f in tab.groupby(['protocol','condition']):
    base=tab[(tab.protocol==prot)&(tab.condition=='all-off')].set_index('seed')
    u=dict(protocol=prot,condition=arm)
    for phase in ['during','post']:
        diff=(f[phase]-f.pre).to_numpy()-(base[phase]-base.pre).reindex(f.seed).to_numpy()
        assert len(diff)==10
        tab.loc[f.index,phase+'_effect']=diff
        u[phase]=np.mean(diff);u[phase+'_lo'],u[phase+'_hi']=ci(diff)
        for v,k in [(u[phase],f'mean_paired_{phase}_effect_hz'),(u[phase+'_lo'],f'{phase}_ci95_lower_hz'),(u[phase+'_hi'],f'{phase}_ci95_upper_hz')]:
            check(v,refs.loc[(prot,arm),k])
    r.append(u)
save('tus_all',tab);summ=pd.DataFrame(r);save('tus_summary',summ)
print(summ[summ.condition.isin(['direct-only','sensory-only','direct-plus-sensory'])].round(4).to_string(index=False))
x=summ.set_index(['protocol','condition'])
for prot in sorted(wins):
    ratio=abs(x.loc[(prot,'sensory-only'),'during']/x.loc[(prot,'direct-only'),'during'])
    print(prot,'|sensory| / |direct|',ratio)
for k,arm,phase in [('enhancement','fast-mechano-excitation-off','during'),('suppression','tonic-GABA-off','during'),('biphasic','fast-mechano-excitation-off','during'),('biphasic','potassium-AHP-off','post')]:
    print(k,arm,'signed reduction',1-x.loc[(k,arm),phase]/x.loc[(k,'direct-only'),phase])
# v17 baseline and frozen cut
v=[]
for r in pd.read_csv(F/'analysis/source_silencing_seed_metrics.csv').itertuples():
    a=T/r.baseline_file.split('n10_paired/')[-1];b=F/r.source_silenced_file.split('pc_dn_source_silencing_v1/')[-1]
    c,d=[rd(item.parents[2]/'worker_config.json') for item in [a,b]]
    assert not c['sim_param_overrides'] and d['sim_param_overrides']=={'w__purkinje_to_dn_excitatory_glutamatergic':0}
    for fld in ['sim_duration','seed_base','dn_tus_windows_ms']:assert c[fld]==d[fld]
    aa,bb=medrate(a),medrate(b)
    check([aa,bb,bb-aa],[r.baseline_rate_hz,r.source_silenced_rate_hz,r.delta_rate_hz])
    v.append(dict(run=r.run_index,base=aa,cut=bb,diff=bb-aa,base_sha=sha(a),cut_sha=sha(b)))
z=pd.DataFrame(v);save('pc_v17',z)
print('v17 mean Hz',z['diff'].mean(),'CI',ci(z['diff'],26073121),'positive',(z['diff']>0).sum())
