"""A11. No model imports. No extrapolation from one topology to another."""
from pathlib import Path
import sys,hashlib,json,csv,itertools
import numpy as np,pandas as pd
A=Path(__file__).resolve().parents[2];B=A/'snapshot';O=B/'old';G=B/'G2'
out=Path(sys.argv[1]) if len(sys.argv)>1 else A/'tests/main/results';out.mkdir(exist_ok=True,parents=True)
def read(p):return json.loads(p.read_text())
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for v in iter(lambda:f.read(1<<20),b''):h.update(v)
    return h.hexdigest()
def save(n,x):
    if not isinstance(x,pd.DataFrame):x=pd.DataFrame(x)
    x.to_csv(out/(n+'.csv'),index=False,float_format='%.13g')
def comp(a,b):np.testing.assert_allclose(a,b,rtol=0,atol=1.e-7,equal_nan=True)
def stat(x):return (np.median(x),sum(x>1.e-12),sum(x< -1.e-12))
dat=pd.read_csv(out/'sca_runs.csv').query("pack=='hypothesis'")
chains=[];details=[]
for mark in ['firing_rate_hz','cv2','isi_25_percent','skewness','eq6']:
    wide=dat.pivot(index='seed',columns='state',values=mark)
    n=wide['mainline.normal'];w=wide['research.sca_state_pause_prone_sca1_v1'];sw=wide['research.sca_state_regularized_ataxia_v1']
    assert len(n)==5 and not wide.isna().any().any()
    comp((w-n)+(sw-w),sw-n)
    for label,x in [('W_minus_N',w-n),('SW_minus_W',sw-w),('SW_minus_N',sw-n)]:
        m,plus,minus=stat(x)
        chains.append(dict(metric=mark,term=label,median=m,positive=plus,negative=minus,abs_le_1e_12=5-plus-minus))
        details.extend(dict(metric=mark,term=label,seed=k,value=v) for k,v in x.items())
save('sca_pathway',chains);save('sca_pathway_seeds',details);print(pd.DataFrame(chains).to_string(index=False))
ks=[]
for row in pd.read_csv(G/'synapse_summary.csv',float_precision='round_trip').itertuples():
    f=G/row.raw_response.split('normal_physiology_v2/')[-1];info=read(f.with_suffix('.json'));assert digest(f)==info['raw_sha256']
    k=row.receptor; tau=info['runtime']['cell_synaptic_parameters']['tau_syn'+str(k)];comp(tau,row.tau_alpha_ms)
    with np.load(f) as z:
        time=z['times'];g=z[f'syn_kernel{k}__X__syn{k}_spike']
        tm=z[f'arrivals_receptor_{k}_ms']
    fitted=np.zeros_like(g);amps=[]
    for i,t0 in enumerate(tm):
        interval=(time-t0)/tau; kern=np.zeros_like(interval)
        mask=interval>0
        kern[mask]=interval[mask]*np.exp(1-interval[mask])
        fit=mask&(interval<=1)&(time<(tm[i+1] if i+1<len(tm) else np.inf))
        assert fit.any(),(f,k,i,tau)
        coefficient=np.dot((g-fitted)[fit],kern[fit])/np.dot(kern[fit],kern[fit])
        amps.append(coefficient);fitted+=coefficient*kern
    obs=info['receptor_metrics'][str(k)]
    per_event=np.max(abs(np.array(amps)-np.array(obs['all_event_amplitudes_nS'])))
    residual=np.max(abs(fitted-g));assert max(per_event,residual)<=1e-7,(row.case_id,residual,per_event)
    i=row.assay_start_index;a1=amps[i]
    ratio=amps[i+1]/a1 if row.pattern=='paired_50ms' and abs(a1)>1e-12 else np.nan
    if row.pattern=='paired_50ms':comp(ratio,row.paired_pulse_ratio)
    comp(a1,row.first_event_amplitude_nS)
    ks.append(dict(case_id=row.case_id,connection=row.connection,condition=row.pattern,dt_ms=row.dt_ms,kernel_tau_ms=tau,arrival_count=len(tm),startup_nS=amps[0],assay_nS=a1,ppr=ratio,train_final_ratio=amps[-2]/a1 if row.pattern=='train_recovery' else np.nan,recovery_ratio=amps[-1]/a1 if row.pattern=='train_recovery' else np.nan,amp_error=per_event,max_kernel_error_nS=residual))
    if row.pattern=='train_recovery':comp(ks[-1]['train_final_ratio'],row.train_last_to_first_ratio);comp(ks[-1]['recovery_ratio'],row.recovery_to_first_ratio)
assert len(ks)==40
save('g2_kernels',ks);print('G2 n,kernel error,amp error',len(ks),max(d['max_kernel_error_nS'] for d in ks),max(d['amp_error'] for d in ks))
print(pd.DataFrame(ks).query("condition=='paired_50ms'")[['connection','assay_nS','ppr']].to_string(index=False))
allrefs=[]
def add(group,q,expect):
    obs=digest(q) if q.is_file() else None
    allrefs.append(dict(group=group,path=str(q.relative_to(A)),expected=expect,actual=obs,match=obs==expect))
for r in read(B/'tus/open_data_n10_paired_run_manifest.json')['runs']:
    key=r['run_dir'].split('/n10_paired/')[-1];parent=B/'tus'/key
    p=read(parent/'provenance.json')
    for k,v in p['input_hashes'].items():
        if '_frozen_runtime/' in k:q=B/'tus_inputs'/k.split('_frozen_runtime/')[-1]
        else:q=O/k.split('/DN_SCA_TUS_open_source/')[-1]
        add(key,q,v)
    for k,v in p['output_hashes'].items():add(key,parent/k,v)
for i in [1,2]:
    name=f'elife-91483-fig{i}-data1.xlsx';add('official_eLife_Fig'+str(i),B/'ataxia/raw/source_data'/name,digest(A/'literature/main'/name))
for key,v in read(B/'parent49/raw_manifest.json').items():add('parent49',B/'parent49'/key,v)
save('provenance_check',allrefs)
result=pd.DataFrame(allrefs)
print('provenance',len(result),result.path.nunique(),result.match.value_counts().to_dict())
if not result.match.all():print(result.loc[~result.match].head().to_string(index=False))
