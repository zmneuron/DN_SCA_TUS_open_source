"""A10. Historical task events, isolated cortical column, baseline identity, revision impact."""
from pathlib import Path
import sys,hashlib,csv,json,collections,itertools
import numpy as np,pandas as pd,h5py,yaml
A=Path(__file__).resolve().parents[2];B=A/'snapshot';R=B/'old'
out=Path(sys.argv[1]) if len(sys.argv)>1 else A/'tests/main/results';out.mkdir(exist_ok=True,parents=True)
def read(p):return json.loads(p.read_text())
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
def close(a,b):
    assert abs(float(a)-float(b))<=1e-7,(a,b)
def save(n,rows):
    if not isinstance(rows,pd.DataFrame):rows=pd.DataFrame(rows)
    rows.to_csv(out/(n+'.csv'),index=False,float_format='%.13g')
def csvrows(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
counts=[];events=[];grids=[]
for version,q,thresh in [('standard',R/'healthy_mouse_closed_loop',700),('precise',R/'healthy_mouse_closed_loop_precise',900)]:
    ref=csvrows(q/'analysis/output/tables/summary.csv');assert set(x.name for x in (q/'results').iterdir())==set(x['run_id'] for x in ref)
    for row in ref:
        f=q/'results'/row['run_id'];cfg=read(f/'config_used.json');info=read(f/'run.json')
        assert info['raw_sha256']['raw/events.json']==digest(f/'raw/events.json') and info['config_sha256']==digest(f/'config_used.json')
        assert cfg['seed']==int(row['seed']) and cfg['mode']==row['mode'] and cfg['amplitude_mm']==float(row['amp']) and cfg['duration_s']==60
        log=read(f/'raw/events.json');first=log['td0'];end=log['td1'];assert first
        goal=first['rung']+cfg['protocol']['target_stride_rungs']
        assert int(row['target_rung'])==goal==log['target_rung'] and (end is not None)==(row['loaded']=='True')
        t0=first['confirm_ms'];close(t0,row['td0_ms'])
        if end:
            k=end['rung'];t1=end['touch_ms'];e=end['x_mm']-end['wheel_mm']-cfg['protocol']['rung_pitch_mm']*goal
            close(e,row['error_mm']);close(t1,row['td1_ms']);assert (k==goal)==(row['on_target']=='True') and k==int(row['hit_rung'])
        else:e=k=t1=None
        events.append(dict(version=version,run=row['run_id'],main=row['grid']=='base' and row['control']=='live',previous_new_seed=cfg['seed']>=thresh,
            grid=row['grid'],mode=cfg['mode'],seed=cfg['seed'],amp=cfg['amplitude_mm'],control=row['control'],assigned=first is not None,loaded=end is not None,hit=k==goal,
            target=goal,land=k,err=e,td0_ms=t0,confirm_latency_ms=end['confirm_ms']-t0 if end else None,dt_ms=t1-t0 if end else None,raw=digest(f/'raw/events.json')))
    frame=pd.DataFrame([r for r in events if r['version']==version])
    for n,sel in [('all',frame),('main',frame[frame.main]),('main_new',frame[frame.main & frame.previous_new_seed]),('main_MP',frame[frame.main&(frame['mode']=='MP')])]:
        counts.append(dict(version=version,selection=n,n=len(sel),seeds=sel.seed.nunique(),assigned=sel.assigned.sum(),loaded=sel.loaded.sum(),hit=sel.hit.sum(),no_error=sel.err.isna().sum()))
    if version=='precise':
        for j in csvrows(q/'analysis/output/tables/grid_acceptance.csv'):
            d=frame[(frame.seed==int(j['seed']))&(frame.amp==float(j['command_mm']))&(frame.control=='live')&(frame['mode']=='MP')]
            if j['scope']=='five_precise':d=d[d.grid!='legacy']
            assert len(d)==int(j['n_grids']) and d.loaded.all()
            same=d.target.nunique()==d.land.nunique()==1
            de=np.ptp(d.err.values); dt=np.ptp(d.dt_ms.values);passed=same and de<=1 and dt<=10
            assert (j['passed']=='True')==passed;close(de,j['spread_error_mm']);close(dt,j['spread_time_ms'])
            grids.append(dict(seed=j['seed'],amp=j['command_mm'],scope=j['scope'],same=same,de=de,dt=dt,passed=passed))
save('old_events',events);save('old_groups',counts);save('old_precision',grids)
print(pd.DataFrame(counts).to_string(index=False))
C=R/'healthy_mouse_closed_loop_precise/scale_study/cortex'
units=read(C/'column_inputs.json')['population_parent_start_and_count'];cortex=[]
for ver,cond in itertools.product(['column','mli'],['no_MF','task']):
    meta=read(C/(ver+'_'+cond+'.json'));raw=C/meta['spike_archive'];assert digest(raw)==meta['spike_sha256']
    entity=sum(v['n'] for v in meta['rows'].values())+units['mossy_fibers'][1]+units['glomerulus'][1]
    with np.load(raw) as z:
        for pop,src in meta['rows'].items():
            gids=z[pop+'_local_id'];ticks=z[pop+'_ticks']
            assert src['n']==units[pop][1] and np.all((gids>=0)&(gids<src['n']))
            timing=ticks*meta['clock_ms'];keep=(timing>=200)&(timing<1000)
            hz=keep.sum()/.8/src['n'];close(hz,src['rate_Hz_200_1000ms'])
            cortex.append(dict(version=ver,condition=cond,N=entity,n_syn=sum(meta['connections'].values()),population=pop,n=src['n'],events_in_window=keep.sum(),Hz=hz))
save('old_column',cortex);print(pd.DataFrame(cortex).query("population=='purkinje_cell'").to_string(index=False))
def H5map(path,model):
    rows=[]
    with h5py.File(path) as h:
        for typ in ['placement','connectivity']:
            for key,g in h[typ].items():
                pin='position' if typ=='placement' else 'local_locs'
                sha=hashlib.sha256();count=0
                for cid in sorted(g if typ=='placement' else g['inc']):
                    x=g[cid] if typ=='placement' else g['inc'][cid]
                    if pin not in x:continue
                    count+=len(x[pin]);sha.update(cid.encode())
                    for k in ([pin] if typ=='placement' else ['local_locs','global_locs']):
                        a=x[k][()];sha.update(str((a.dtype,a.shape)).encode());sha.update(a.tobytes())
                    if typ=='connectivity':
                        for k in sorted(x.attrs):sha.update(k.encode());sha.update(np.asarray(x.attrs[k]).tobytes())
                if typ=='connectivity':assert sum(len(x['local_locs']) for x in g['out'].values())==count
                rows.append(dict(model=model,kind=typ,key=key,count=count,ordered_addr_hash=sha.hexdigest()))
    return rows
assets={'normal':'20260107','sca':'20260108SCA','v2':'normal_v2'}
sc={k:R/'assets/scaffolds'/('dentate_nucleus_'+v+'.hdf5') for k,v in assets.items()}
r=pd.DataFrame([row for k,p in sc.items() for row in H5map(p,k)]);save('scaffolds',r)
a=r[r.model=='normal'].merge(r[r.model=='sca'],on=['kind','key'],suffixes=['_healthy','_sca'])
a['same_ordered_hash']=a.ordered_addr_hash_healthy==a.ordered_addr_hash_sca
save('scaffold_pair',a);print(a.groupby('kind').same_ordered_hash.agg(['size','sum']))
print(a[a.key.str.contains('purkinje')][['key','count_healthy','count_sca','same_ordered_hash']].to_string(index=False))
targets=['w__purkinje_to_dn_excitatory_glutamatergic','w__purkinje_to_dn_inhibitory_gabaergic','I_e__dn_inhibitory_gabaergic']
normal=read(R/'models/mainline/frozen_parameters.json')['params'];reg=yaml.safe_load((R/'model_registry.yaml').read_text())['models']
align=[];params=[]
for name in ['mainline.normal','mainline.sca','mainline.healthy_tus','mainline.sca_tus_overlay','research.sca_state_regularized_ataxia_v1','research.sca_state_pause_prone_sca1_v1']:
    ent=reg[name];assert not ent.get('base_pathology_overrides')
    pars={**normal,**ent.get('sim_param_overrides',{})};tus=ent.get('tus',{})
    params.append(dict(id=name,scaffold=ent['scaffold'],seed=ent['default_seed_base'],on=ent['tus_enabled'],method=tus.get('tus_model'),kPa=tus.get('tus_max_pressure_kpa'),prf=tus.get('prf_hz'),duty=tus.get('duty_cycle'),**{k:pars[k] for k in targets}))
save('registered_arms',params)
for folder in ['sca','hypothesis']:
    for f in sorted((B/folder).glob('*/*/worker_config.json')):
        w=read(f);name=w['module_name'];expected=next(v for v in params if v['id']==name)
        state=next(k for k,p in sc.items() if p.name==Path(expected['scaffold']).name)
        inp=f.parent/'data/input_scaffold.hdf5'
        assert H5map(inp,state)==r[r.model==state].to_dict('records')
        runs=sorted((f.parent/'data/repeats').glob('*.h5'));assert len(runs)==5 and not w['base_pathology_overrides']
        for p in runs:
            with h5py.File(p) as h:
                m=h['metadata'].attrs; obs=json.loads(m['param_override_readback_items_json'])
                assert m['module_name']==name
                for k in targets:close(obs[k]['actual_mean'],expected[k])
                align.append(dict(set=folder,model=name,file=p.name,scaffold_match=state,seed=m['seed_nest'],**{k:obs[k]['actual_mean'] for k in targets}))
save('sca_readback',align);print('runtime SCA comparison',len(align))
index=csvrows(R/'research/modeling_revision_execution_v1/affected_runs.csv');print('Revision table',len(index),collections.Counter(q['dynamic_action'] for q in index),collections.Counter(q['analysis_action'] for q in index))
mapping={z['run'].split('/n10_paired/')[-1]:z for z in index if '/n10_paired/' in z['run']};T=B/'tus'
align=[];events=[];assets=[];byarm={};exposure=[]
with h5py.File(R/'assets/acoustic/dn_target_field_3d_hypothesis.h5') as h:
    att=h.attrs
    field=dict(simulation_kind=att['simulation_kind'],has_reference='exposure_reference' in att,
        formal_use=bool(att['formal_use_allowed']),peak=float(np.max(h['pressure_peak_kpa'][()])),
        avg_to_pulse_ratio=att['ispta_w_cm2']/att['isppa_w_cm2'])
    print('field metadata',field)

for p in read(T/'open_data_n10_paired_run_manifest.json')['runs']:
    k=p['run_dir'].split('/n10_paired/')[-1];pr,arm=p['protocol'],p['condition'];z=mapping[k]
    obs=read(B/'tus_inputs'/pr/(arm+'.json'))
    for ref in [obs['acoustic_field_asset'],*obs['mechanism_components'].values(),*obs['channel_assets'].values(),*obs['sensory_route_assets'].values()]:
        local=ref['path'].split('/DN_SCA_TUS_open_source/')[-1]
        source=R/local if local.startswith('assets/') else B/'tus_inputs/_ablation_assets'/local.split('/_ablation_assets/')[-1]
        assets.append(dict(protocol=pr,condition=arm,local=local,tier=ref['evidence_level'],match=digest(source)==ref['sha256']))
    assert int(z['h5_count'])==10
    cas={} ; digests={}
    worker=read(T/k/'worker_config.json');resolved=read(T/k/'resolved_legacy_config.json')
    stim=obs['stimulation'];duty=stim['pulse_width_ms']*stim['prf_hz']/1000
    for item in (worker,resolved):
        for name in ('prf_hz','carrier_freq_hz','duty_cycle','pulse_width_ms'):
            close(item[name],stim[name])
        if 'protocol_pressure_peak_kpa' in item:close(item['protocol_pressure_peak_kpa'],stim['pressure_peak_kpa'])

    for f in sorted((T/k/'data/repeats').glob('*.h5')):
        with h5py.File(f) as h:
            a=h['metadata'].attrs;rt=json.loads(a['mechanistic_runtime_json'])
            seed=int(a['seed_nest'])
            for native,prot in [('prf_hz','prf_hz'),('duty_cycle','duty_cycle'),('carrier_freq_hz','carrier_freq_hz')]:close(a[native],obs['stimulation'][prot])
            local=rt['pressure_summary_by_type'].get('dn_excitatory_glutamatergic',{})
            close(resolved['tus_max_pressure_kpa'],a['tus_max_pressure_kpa'])
            close(a['pressure_kpa'],a['tus_max_pressure_kpa'])
            close(a['stim_start'],obs['windows_ms']['during'][0]);close(a['stim_stop'],obs['windows_ms']['during'][1])
            exposure.append(dict(protocol=pr,condition=arm,seed=seed,protocol_kPa=stim['pressure_peak_kpa'],
                worker_protocol_kPa=worker.get('protocol_pressure_peak_kpa'),worker_generic_kPa=worker.get('tus_max_pressure_kpa'),
                generic_H5_kPa=a['tus_max_pressure_kpa'],generic_matches=abs(a['tus_max_pressure_kpa']-stim['pressure_peak_kpa'])<=1e-7,
                dn_p50_kPa=local.get('p50_kpa'),field_sha=rt['acoustic_field_sha256'],prf=stim['prf_hz'],width=stim['pulse_width_ms'],
                duty=stim['duty_cycle'],one_pulse_duty=duty,consistent_1_pulse=abs(duty-stim['duty_cycle'])<=1e-7,**field))
            assert rt['acoustic_field_sha256']==obs['acoustic_field_asset']['sha256']
            assert rt['mode']==obs['execution_mode'] and rt['protocol_id']==obs['protocol_id']
            rec,=[r for r in h['recorders'] if 'dn_excitatory_glutamatergic' in r and 'spike_recorder' in r]
            ids=h['recorders'][rec]['senders'][()].astype('<i8');times=h['recorders'][rec]['times'][()].astype('<f8');order=np.lexsort((ids,times))
            hh=hashlib.sha256(ids[order].tobytes()+times[order].tobytes()).hexdigest()
            events.append(dict(protocol=pr,condition=arm,seed=seed,h5=f.name,dn_pairs_hash=hh,effective_readback='effective_neuron_parameters' in rt))
            digests[seed]=hh;cas[seed]=rt['sensory_target']
    assert len(digests)==10
    byarm[pr,arm]=digests
    align.append(dict(protocol=pr,condition=arm,files=len(digests),effective_mode=rt['mode'],sensory_target=','.join(sorted(set(cas.values()))),action=z['dynamic_action'],cause=z['dynamic_reasons'],status=z['scientific_gate_pass']))
for q in align:
    pr,arm=q['protocol'],q['condition'];hashes=byarm[pr,arm]
    q['same_all_10_as']='|'.join(sorted(a for (p,a),v in byarm.items() if p==pr and a!=arm and hashes==v))
    for other,name in [('direct-only','same_as_direct'),('all-off','same_as_alloff')]:q[name]=sum(v==byarm[pr,other][s] for s,v in hashes.items())
summary=pd.DataFrame(align).sort_values(['protocol','condition'])
save('tus_exposure',exposure);save('tus_revision',summary);save('tus_raw_identity',events);save('tus_asset_map',assets)
print('Asset matches',sum(q['match'] for q in assets),len(assets),'runtime effective reversal readback record',sum(q['effective_readback'] for q in events),'of',len(events))
print('distinct sequences',len(set(q['dn_pairs_hash'] for q in events)))
print(pd.crosstab(summary.protocol,summary.action));print(summary[['protocol','condition','same_all_10_as']].to_string(index=False))
data=pd.read_csv(out/'tus_all.csv');interactions=[]
for pr,z in data.groupby('protocol'):
    lines=summary[(summary.protocol==pr)&summary.condition.isin(['direct-only','sensory-only','direct-plus-sensory','all-off'])]
    affected=(lines.action=='requires_selective_rerun').sum()
    for interval in ['during','post']:
        table=z.pivot(index='seed',columns='condition',values=interval+'_effect')
        contrast=(table['direct-plus-sensory']-table['direct-only']-table['sensory-only']).to_numpy()
        assert len(contrast)==10
        rng=np.random.default_rng(26072899)
        low,high=np.percentile(contrast[rng.integers(0,10,size=(10000,10))].mean(axis=1),[2.5,97.5])
        interactions.append(dict(protocol=pr,interval=interval,mean_nonadditive_hz=contrast.mean(),low=low,high=high,affected_of_four=affected))
save('tus_interaction',interactions);print(pd.DataFrame(interactions).to_string(index=False))
