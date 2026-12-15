"""A15. Reconstruct figure-source statistics. Never run a simulation."""
import sys,json,hashlib,math
from pathlib import Path
import numpy as np, pandas as pd, h5py
root=Path(__file__).resolve().parent
I=root/'input'
D=Path(sys.argv[1]) if len(sys.argv)>1 else root/'derived'
D.mkdir(exist_ok=True,parents=True)
def save(name,rows):
    pd.DataFrame(rows).to_csv(D/f'{name}.csv',index=False,float_format='%.14g')
def load(p):return json.loads(p.read_text())
def ref(ident):return load(next((I/'assets/reference').glob(ident+'*.json')))
def verify(a,b):np.testing.assert_allclose(a,b,rtol=0,atol=1e-7)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
O=I/'outputs'
S=O/'organized_result_figures_20260715/source_data'
C=O/'dn_tus_complete_model_20260716'
Q=O/'dn_tus_final_results_20260716'
d=pd.read_csv(S/'fig01_dn26_n10_per_run.csv')
b=pd.read_csv(S/'fig01_dn26_n10_endpoint_summary.csv').set_index('cell_type')
r=ref('dn26_n10')
assert len(d)==90 and d.source_h5.nunique()==30 and set(d.source_h5)==set(r['normal_h5s']+r['baseline_h5s']+r['tus_h5s'])
assert not d.duplicated(['condition','cell_type','run_index']).any()
assert not ref('dn25')['endpoint_pass']
print('DN26 n, pass, required',[(x['n_runs'],x['replicate_pass_count'],x['replicate_required_pass_count']) for x in [ref('dn26_n6'),r]])
groups=['normal_reconstruction_reference','sca_paired_baseline','sca_tus_stim_only']
rows=[]
for cell,orig in b.iterrows():
    u=d[d.cell_type==cell].pivot(index='run_index',columns='condition')
    for a,z in [('endpoint_median_hz','endpoint_median_hz'),('population_mean_hz','population_mean_hz'),('active_neuron_median_hz','active_median_hz'),('active_fraction','active_fraction')]:
        m=u[a][groups]
        assert m.notna().all().all() and len(m)==10
        med=m.median().values;avg=m.mean().values
        verify(med,[orig[g+'_'+z] for g in ('normal','sca','tus')])
        distance=abs(med[1]-med[0])-abs(med[2]-med[0])
        x,y,t=m.values.T
        gap=np.abs(y-x)-np.abs(t-x)
        rows.append(dict(cell=cell,metric=a,normal=med[0],sca=med[1],stim=med[2],strict_distance_gain=distance,strict_gain=distance>0,reported_closer=orig.endpoint_closer_to_normal if z=='endpoint_median_hz' else None,
                         pairs_closer=sum(gap>1e-12),pairs_tied=sum(abs(gap)<=1e-12),pairs_farther=sum(gap< -1e-12),mean_vs_median_max=np.max(abs(avg-med))))
save('dn26',rows);print(pd.DataFrame(rows).query('metric=="endpoint_median_hz"').to_string(index=False))
g=ref('dn30')
o=pd.DataFrame(g['full_gate_table']).set_index('scenario_id')
a=pd.read_csv(S/'fig02_dn30_proxy_landscape.csv')
assert len(a)==g['summary_rows'] and not o.index.duplicated().any() and set(o.index)==set(a.scenario_id)
sc=[]; numeric=[]
def numeric_pair(key,field,orig,derived):
    numeric.append(dict(scenario=key,field=field,json_value=orig,plot_source=derived,abs_diff=abs(orig-derived),strict=abs(orig-derived)<=1e-7,explained_by_8g=(float(format(orig,'.8g'))==derived)))
for key,v in a.groupby('scenario_id'):
    a1=v.set_index('network_state')
    assert len(a1)==4 and a1.index.nunique()==4 and v.seed.nunique()==1
    norm=a1.loc['Normal'];hi=a1.loc['SCA_DN_I_high'];dis=a1.drop(index='Normal')
    row=o.loc[key]
    for p,record in [('normal',norm),('sca_high',hi)]:
        for k in ['dn_e_rate_hz','dn_i_local_rate_hz','dn_i_no_rate_hz']:numeric_pair(key,p+'_'+k,row[p+'_'+k],record[k])
    for label,measure in [('sca_variant_min_toward_normal_score',dis.toward_normal_score.min()),('sca_variant_max_worsening_score',dis.worsening_score.max()),('normal_healthy_cost_score',norm.healthy_cost_score)]:numeric_pair(key,label,row[label],measure)
    robust=dis.accepted_suppressive_window.all()
    health=norm.healthy_cost_pass
    target=v.off_target_pass.all()
    full=robust and health and target
    stress=v.rejection_reasons.fillna('').str.contains('negative_or_stress')
    assert (robust,health,target,full)==(row.robust_sca_gate_pass,row.healthy_cost_pass,row.off_target_pass,row.full_gate_pass)
    assert v.full_gate_pass.sum()==int(full) and hi.full_gate_pass==full
    assert stress.nunique()==1 and stress.any()==('negative_or_stress' in row.rejection_reasons)
    sc.append(dict(scenario=key,seed=norm.seed,condition=norm.condition,accepted_disease_rows=dis.accepted_suppressive_window.sum(),robust=robust,healthy_cost_pass=health,off_target_pass=target,full=full,negative=stress.any(),negative_plot_rows=stress.sum(),other_plot_rows=(~(v.full_gate_pass|stress)).sum(),full_plot_rows=v.full_gate_pass.sum()))
z=pd.DataFrame(sc)
print('DN30 scenarios,seeds,accepted,negative',len(z),z.seed.nunique(),z.full.sum(),z.negative.sum(),'overlap',(z.full&z.negative).sum())
print(z[['robust','healthy_cost_pass','off_target_pass','full','negative_plot_rows','other_plot_rows','full_plot_rows']].sum())
assert z.full.sum()==g['full_gate_accepted_count'] and z.negative.sum()==g['negative_or_stress_count']
assert not ref('dn31')['all_required_mechanism_gates_pass']
assert ref('dn31')['full_real_channel_dn_direct_tus_window_count']==0
save('dn30',sc)
save('dn30_precision',numeric); print('numeric',len(numeric),pd.DataFrame(numeric).agg(dict(strict='sum',explained_by_8g='sum',abs_diff='max')).to_dict())
h=pd.read_csv(S/'fig03_mechanism_admission_summary.csv')
for rec,metric in zip(h.itertuples(),['readiness','input_audit','compliance','adapter_audit']):
    k=ref(rec.stage.split()[0].lower())
    assert (rec.passed,rec.blocked,rec.mechanism_calibrated_accepted_count)==(k[metric+'_pass_count'],k[metric+'_blocked_count'],k['mechanism_calibrated_accepted_count'])
print('DN56-59 actual accepted',h.mechanism_calibrated_accepted_count.tolist())
# Original resolution comparisons and field identity
f=pd.read_csv(Q/'ratlas_lh_2d_convergence.csv')
ctrl=load(Q/'ratlas_lh_2d_convergence_report.json')
changes=[]
for i,check in enumerate(ctrl['comparisons']):
    b0,b1=f.iloc[i],f.iloc[i+1]
    change=lambda col:100*abs(b0[col]-b1[col])/b0[col]
    u=dict(target_pressure_change_pct=change('target_pressure_kpa'),brain_p50_change_pct=change('brain_pressure_p50_kpa'),brain_p95_change_pct=change('brain_pressure_p95_kpa'),minus6db_area_change_pct=change('minus6db_area_mm2'),focus_centroid_shift_mm=math.hypot(b1.focus_centroid_ml_mm-b0.focus_centroid_ml_mm,b1.focus_centroid_dv_mm-b0.focus_centroid_dv_mm))
    for k,val in u.items():verify(val,check[k])
    changes.append(dict(coarse=b0.spacing_mm,fine=b1.spacing_mm,**u))
save('grid2d',changes)
F=I/'research/kwave_runtime/ratlas_lh_3d/ratlas_lh_3d_kwave_factor12_v2.h5'
summary=load(F.with_suffix('.report.json'))
assert sha(F)==summary['output_sha256']
A=I/'assets/acoustic/dn_target_field_3d_hypothesis.h5'
runtime=load(A.with_suffix('.runtime_report.json'))
assert sha(A)==runtime['sha256'] and sha(F)!=sha(A)
source=pd.read_csv(C/'source_data_acoustic.csv').set_index('field')
arr=[]
with h5py.File(F) as hf:
    p=hf['pressure_peak_kpa'][:].astype(float)
    masks={x:v[:].astype(bool) for x,v in hf['masks'].items()}
    center=np.argwhere(masks['dn_proxy']).mean(axis=0)
    linear=np.array(json.loads(hf.attrs['affine_mm_json']))[:3,:3]
    dn=np.median(p[masks['dn_proxy']]);pc=np.percentile(p[masks['pc_proxy']],95)
    for name,mask in [('domain',np.ones(p.shape,bool)),('brain',masks['brain']),('dn_proxy',masks['dn_proxy'])]:
        peak=np.max(p[mask]);coordinates=np.argwhere((p==peak)&mask)
        ix=coordinates[0];err=np.linalg.norm(linear@(ix-center))
        arr.append(dict(search=name,peak_kpa=peak,number_of_maxima=len(coordinates),first_ix=','.join(map(str,ix)),distance_to_dn_center_mm=err,mask='|'.join(k for k,m in masks.items() if m[tuple(ix)]),dn_p50=dn,pc_p95=pc,ratio=pc/dn))
    verify([dn,pc,pc/dn,arr[0]['distance_to_dn_center_mm'],p.max()/1000/np.sqrt(hf.attrs['carrier_freq_hz']/1e6)],source.loc['real_kwave_research',['dn_p50_kpa','pc_p95_kpa','pc_to_dn_ratio','focus_error_mm','mechanical_index']].values.astype(float))
save('field',arr);print(pd.DataFrame(arr).to_string(index=False))
fx=source.loc['hypothesis_runtime_fixture']
verify(fx.pc_p95_kpa/fx.dn_p50_kpa,fx.pc_to_dn_ratio)
verify(fx.dn_p50_kpa,runtime['audit']['audit']['dn_pressure_p50_kpa'])
verify(fx.pc_p95_kpa,runtime['audit']['audit']['pc_pressure_p95_kpa'])
with h5py.File(A) as hf:
    print('fixture',str(hf.attrs['simulation_kind']),'actual freq',hf.attrs['carrier_freq_hz'],'max',hf['pressure_peak_kpa'][:].max())
    verify(fx.mechanical_index,float(hf['pressure_peak_kpa'][:].max())/1000/np.sqrt(hf.attrs['carrier_freq_hz']/1e6))
# DN26 predicate (current archived code) and checks that do not require the missing biological event files.
layer=[]
for j,v in d.groupby('run_index'):
    def row(cell,m):return v[v.cell_type==cell].set_index('condition').loc[groups,m].to_numpy()
    pc=row('Purkinje Cell','endpoint_median_hz');e=row('DN Excitatory','endpoint_median_hz')
    closer=lambda w:abs(w[2]-w[0])<=abs(w[1]-w[0])
    di=[row('DN Inhibitory',m) for m in ('endpoint_median_hz','population_mean_hz','active_neuron_median_hz','active_fraction')]
    signs=[0 if abs(w[2]-w[1])<=lim else np.sign(w[2]-w[1]) for w,lim in zip(di,[2.5,0,2.5])]
    conflict=len(set(signs)-{0})>1
    a,b,c,vv=di
    envelope=lambda v,t=0: min(v[0],v[1])-t<=v[2]<=max(v[0],v[1])+t
    # Conditional on denominator n=143 from the referenced formula. No H5 to check it.
    med=np.median(vv);tol=np.sqrt(med*(1-med)/143)+1/143
    layer.append(dict(index=j,pc_not_farther=closer(pc),dne_not_farther=closer(e),dni_endpoint_envelope=envelope(a),dni_mean_envelope=envelope(b),dni_active_envelope=envelope(c,2.5),
        fraction_compatible_143=np.max(abs(143*vv-np.rint(143*vv)))<1e-7,fraction_conditional_envelope=envelope(vv,tol),no_conflict=not conflict,strict_dni=abs(a[2]-a[0])<abs(a[1]-a[0])))
save('dn26_pairs',layer)
print('DN26 paired sum conditional',pd.DataFrame(layer).sum().to_dict())
# July 16 network readout
pop={'io':'IO_','purkinje_cell':'Purkinje_','mossy_fibers':'Mossy_','dn_excitatory_glutamatergic':'dn_excitatory_glutamatergic_','dn_inhibitory_nucleo_olivary':'dn_inhibitory_nucleo_olivary_','dn_inhibitory_local':'dn_inhibitory_local_'}
E='dn_excitatory_glutamatergic'
network=pd.read_csv(C/'source_data_network.csv').set_index(['protocol','population'])
raw=[]; roster=[]; comp=[]; log={}
def sorted_events(g):
    t=g['times'][:];ids=g['senders'][:]
    order=np.lexsort([t,ids])
    return t[order],ids[order]
def values(t,a,b,n):return ((t>=a)&(t<b)).sum()*1000/(b-a)/n
for w in sorted((I/'runs').glob('*/*/worker_config.json')):
    folder=w.parent;cfg=load(w);name=folder.parent.name;rec=load(w.with_name('worker_result.json'))
    hlist=list((folder/'data').glob('*.h5'))
    s=dict(folder=name,ok=rec['ok'],dry=cfg['dry_run'],seed=cfg['seed_base'],files=len(hlist))
    roster.append(s)
    if not hlist:continue
    f,=hlist
    with h5py.File(f) as h:
        m=h['metadata'].attrs
        s.update(duration_ms=m['duration_ms'],seed_nest=m['seed_nest'],params_sha=m['params_source_sha256'])
        if 'full' not in name and 'sham' not in name:continue
        mode='sham' if 'sham' in name else ('enhancement' if 'enhancement' in name else 'suppression')
        if mode!='sham':assert cfg['acoustic_field']['sha256']==sha(A)
        with h5py.File(f.with_name('input_scaffold.hdf5')) as sca:
            counts={k:sum(len(d['position']) for d in x.values()) for k,x in sca['placement'].items()}
            conf,=[json.loads(q[()]) for q in sca['files'].values() if 'encoding' in q.attrs]
            c=conf['simulations']['nest_basal_activity']
            stops={k:d['stop'] for k,d in c['devices'].items() if 'stop' in d}
            assert len(stops)==3 and set(stops.values())=={1500.}
            s['source_stop_ms']=1500
            s['extended_source_log']='Extended simulation and baseline sources' in (folder/'logs/simulation.log').read_text()
        for grp,prefix in pop.items():
            match=[k for k in h['recorders'] if k.startswith(prefix) and k.endswith('spike_recorder')]
            t,ids=sorted_events(h['recorders'][match[0]])
            for key in match[1:]:
                ti,ii=sorted_events(h['recorders'][key]);assert np.array_equal(t,ti) and np.array_equal(ids,ii)
            n=counts[grp]
            log[mode,grp]=(t,ids,n)
            vals=dict(mode=mode,group=grp,recorder_count=len(match),cells=n,events=len(t),last_ms=t.max(),events_from1500=sum(t>=1500),
                      first_1s=values(t,0,1000,n),first_halfsecond_from1000=values(t,1000,1500,n))
            if mode!='sham':
                for window,(a,b) in cfg['dn_tus_windows_ms'].items():vals[window+'_rate_hz']=values(t,a,b,n)
                vals['during_delta_hz']=vals['during_rate_hz']-vals['pre_rate_hz']
                vals['post_delta_hz']=vals['post_rate_hz']-vals['pre_rate_hz']
                if grp!='mossy_fibers':
                    refrow=network.loc[mode,grp]
                    for col in ['pre_rate_hz','during_rate_hz','post_rate_hz','during_delta_hz','post_delta_hz']:verify(vals[col],refrow[col])
                vals['second_halfsecond_from1000']=values(t,1500,2000,n)
            raw.append(vals)
save('network',raw);save('runs',roster)
print('July16 network source table matched',len(network))
print(pd.DataFrame(raw).query('group in ["mossy_fibers","dn_excitatory_glutamatergic"]')[['mode','group','last_ms','first_1s','first_halfsecond_from1000','second_halfsecond_from1000','during_delta_hz','post_delta_hz']].to_string(index=False))
for mode in ['enhancement','suppression']:
    for grp in pop:
        t,ids,n=log[mode,grp];u,ix,nu=log['sham',grp];assert nu==n
        equal=np.array_equal(t[t<1000],u[u<1000]) and np.array_equal(ids[t<1000],ix[u<1000])
        comp.append(dict(mode=mode,group=grp,identical_pre=equal,nominal_seed_match=(mode=='enhancement'),complete_sham_during=(mode=='enhancement'),complete_sham_post=False))
save('sham',comp);print('pre-sham event equal',pd.DataFrame(comp).groupby('mode').identical_pre.sum().to_dict())
# Response surfaces used by plot. These coefficients were specified, not estimated in the network.
emg=pd.read_csv(C/'emg_hypothesis_predictions.csv').set_index('protocol')
pred=[]
for mode in emg.index:
    rates=next(x for x in raw if x['mode']==mode and x['group']==E)
    surf=pd.read_csv(I/f'assets/calibration/dn_tus/hypothesis/{E}_{mode}_response_surface.csv')
    assert (np.diff(surf.pressure_peak_kpa)>0).all()
    features=[rates['during_rate_hz']]+[np.interp(fx.dn_p50_kpa,surf.pressure_peak_kpa,surf[feature]) for feature in ['burst_fraction','locking_value','rebound_peak_hz']]
    verify(features,[emg.loc[mode,name] for name in ['dn_e_rate_hz','dn_e_burst_fraction','dn_e_locking_value','dn_e_rebound_peak_hz']])
    features=(np.array(features)-[50,.1,.2,60])/[20,.1,.2,25]
    for m,base,coef in [('emg_event_probability',-1.25,[.7,.35,.4,.25]),('emg_amplitude_au',0,[.18,.20,.1,.12]),('emg_latency_ms',3.4,[-.15,-.05,-.08,-.1])]:
        terms=features*coef;x=base+terms.sum()
        val=1/(1+math.exp(-x)) if 'event' in m else math.exp(x)
        verify(val,emg.loc[mode,m])
        pred.append(dict(mode=mode,metric=m,constant=base,rate=terms[0],burst=terms[1],locking=terms[2],rebound=terms[3],output=val))
save('emg',pred); print(pd.DataFrame(pred).to_string(index=False))
T=I.parents[2]/'snapshot/tus'
inputs=pd.read_csv((Path(sys.argv[2]) if len(sys.argv)>2 else root.parent/'main/results')/'tus_all.csv')
mos=[]
for r in inputs.itertuples(index=False):
    with h5py.File(T/r.source) as f:
        label,=[k for k in f['recorders'] if k.startswith('Mossy_') and k.endswith('spike_recorder')]
        t,ids=sorted_events(f['recorders'][label])
        win=load((T/r.source).parents[2]/'worker_config.json')['dn_tus_windows_ms']
        stop=win['post'][1]
        mos.append(dict(protocol=r.protocol,condition=r.condition,seed=r.seed,late_events=(t>=1500).sum(),
                        during=sum((t>=win['during'][0])&(t<win['during'][1])),post=sum((t>=win['post'][0])&(t<stop)),
                        last_ms=t.max(),last_gap_ms=stop-t.max(),digest=hashlib.sha256(t.tobytes()+ids.tobytes()).hexdigest()))
m=pd.DataFrame(mos); group=m.groupby(['protocol','seed']).digest.nunique()
print('July28 MF files, after1500, post, max_last_gap_ms, unique train counts',len(m),(m.late_events>0).sum(),(m.post>0).sum(),m.last_gap_ms.max(),group.value_counts().to_dict())
save('mf',mos)
# A15g: common-clock and event identity audit
pre=pd.DataFrame(comp)
assert pre.query("mode=='enhancement'").identical_pre.all()
en=[]
for grp in pop:
    a=next(v for v in raw if v['mode']=='enhancement' and v['group']==grp)
    b=next(v for v in raw if v['mode']=='sham' and v['group']==grp)
    x=a['first_halfsecond_from1000']-a['first_1s']
    y=b['first_halfsecond_from1000']-b['first_1s']
    en.append(dict(group=grp,stim_change=x,sham_change=y,adjusted=x-y))
save('enhancement_vs_sham',en);print(pd.DataFrame(en).to_string(index=False))
hist=[]
for r in inputs.itertuples(index=False):
    win=load((T/r.source).parents[2]/'worker_config.json')['dn_tus_windows_ms']
    with h5py.File(T/r.source) as f:
        h=dict(protocol=r.protocol,condition=r.condition,seed=r.seed)
        for group,prefix in pop.items():
            matches=sorted(k for k in f['recorders'] if k.startswith(prefix) and k.endswith('spike_recorder'))
            t,ids=sorted_events(f['recorders'][matches[0]])
            for key in matches[1:]:
                ti,ii=sorted_events(f['recorders'][key])
                assert np.array_equal(t,ti) and np.array_equal(ids,ii)
            def token(a,b):
                ix=(t>=a)&(t<b)
                return hashlib.sha256(ids[ix].tobytes()+t[ix].tobytes()).hexdigest()
            # Include the burn-in before pre in the prehistory comparison.
            h[group+'_history']=token(0,win['during'][0])
            if group=='mossy_fibers':
                for w,(s,e) in win.items():
                    h[w+'_token']=token(s,e);h[w+'_count']=sum((t>=s)&(t<e))
        hist.append(h)
save('source_signatures',hist)
hh=pd.DataFrame(hist).set_index(['condition','protocol','seed'])
cs=[]
for (arm,protocol,seed),v in hh.iterrows():
    comparisons=(['all-off'] if arm!='all-off' else [])+({'sensory-all-off':['direct-only'],'direct-plus-sensory':['sensory-only']}.get(arm,[]))
    for other in comparisons:
        base=hh.loc[(other,protocol,seed)]
        row=dict(protocol=protocol,arm=arm,reference=other,seed=seed,identical_all_histories=all(v[x+'_history']==base[x+'_history'] for x in pop))
        for w in ['pre','during','post']:
            row[w+'_mf_same']=(v[w+'_token']==base[w+'_token'])
            row[w+'_mf_count_same']=(v[w+'_count']==base[w+'_count'])
            row[w+'_mf_count_diff']=v[w+'_count']-base[w+'_count']
        cs.append(row)
cc=pd.DataFrame(cs);save('source_pairs',cc)
gg=cc.groupby(['protocol','arm','reference']).agg({'seed':'size','identical_all_histories':'sum','pre_mf_same':'sum','during_mf_same':'sum','during_mf_count_same':'sum','post_mf_same':'sum','post_mf_count_same':'sum'}).reset_index()
save('source_check',gg);print(gg[gg.arm.isin(['direct-only','direct-plus-sensory','sensory-all-off'])].to_string(index=False))
