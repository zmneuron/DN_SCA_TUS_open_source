"""A4, A6, A7. Re-read the timing arrays, eLife spreadsheets and actually recorded H5."""
import hashlib,json,csv,sys
import numpy as np, pandas as pd,h5py
from pathlib import Path
A=Path(__file__).resolve().parents[2];B=A/'snapshot'
out=Path(sys.argv[1]) if len(sys.argv)>1 else A/'tests/main/results';out.mkdir(exist_ok=True,parents=True)
def rd(p):return json.loads(p.read_text())
def df(p):return pd.read_csv(p,float_precision='round_trip')
def save(n,tab):tab.to_csv(out/(n+'.csv'),index=False,float_format='%.14g')
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(2**20),b''):h.update(chunk)
    return h.hexdigest()
def check(a,b):np.testing.assert_allclose(a,b,rtol=0,atol=1e-7,equal_nan=True)
D=B/'ataxia';H=B/'hypothesis';Q=B/'sca';T=B/'G2'
for k,v in rd(D/'derived/ataxia_cn_state_constraints.json')['source_hashes'].items():
    assert sha(D/k.split('ataxia_cn_signatures/')[-1])==v,k
def S6(m,r):return 2*(m-r)/(m+r)
data1,data2=[pd.read_excel(D/f'raw/source_data/elife-91483-fig{j}-data1.xlsx') for j in [1,2]]
data1['eq6']=S6(data1['Median ISI^-1'],data1['Firing Rate'])
check(data1.eq6,data1.Skewness)
print('Fig1',len(data1),data1.MouseID.nunique(),'max Eq6 discrepancy',abs(data1.eq6-data1.Skewness).max())
save('figure1_formula',data1[['Group','MouseID','Firing Rate','Median ISI^-1','Skewness','eq6']])
a1=data1.groupby(['Group','MouseID']).median(numeric_only=True).reset_index()
a1g=a1.groupby('Group').median(numeric_only=True)
a1g['mice']=a1.groupby('Group').size();a1g['cells']=data1.groupby('Group').size()
a2g=data2.groupby('Group').median(numeric_only=True);a2g['cells']=data2.groupby('Group').size()
assert 'MouseID' not in data2
save('figure1_animals',a1g.reset_index()); save('figure2_cells',a2g.reset_index())
print(a1g[['mice','cells','CV2','eq6','ISI_25','RI']].round(5).to_string(),a2g.round(5).to_string(),sep='\n')
for r in df(D/'derived/ataxia_cn_animal_level_comparison.csv').itertuples():
    check([r.ataxia_median,r.control_median],[a1g.loc[g,r.metric] for g in ['Ataxia','Control']])
for r in df(D/'derived/sca1_cn_cell_level_descriptive.csv').itertuples():
    check([r.cell_count,r.skewness_median,r.cv2_median,r.isi_25_median],a2g.loc[r.group,['cells','Skewness','CV2','ISI_25']].values)
# Historical timing experiment
cases=[]
for r in df(T/'timing_summary.csv').itertuples():
    f=T/r.raw_response.split('normal_physiology_v2/')[-1];meta=rd(f.with_suffix('.json'))
    with np.load(f) as z:
        times=z['spikes_ms']; ctr=z['event_centers_ms']+2.1
        assert len(ctr)==6 and (np.bincount(z['pc_input_indices'].astype(int))==400).all()
        check(ctr,[x['arrival_reference_ms'] for x in meta['event_windows']])
        assert np.all(np.diff(times)>0)
        edges=ctr[:,None]+np.array([-50,0,50,100])
        b,u,v=np.diff(np.searchsorted(times,edges),axis=1).sum(0)/.30
        check([b,u,v,u-b],[r.baseline_rate_hz,r.during_rate_hz,r.post_rate_hz,r.during_minus_baseline_hz])
        cases.append(dict(seed=r.seed,common_mf=r.common_mf,condition=('cut' if r.connection_off else r.condition),baseline=b,during=u,after=v,delta=u-b,raw=sha(f)))
tc=pd.DataFrame(cases);save('g2_windows',tc)
tg=tc.pivot(index=['seed','common_mf'],columns='condition',values='delta')
for k in ['no_pause','time_shuffled','cut']:tg['pause_minus_'+k]=tg.shared_pause-tg[k]
save('g2_effects',tg.reset_index())
ref=df(T/'paired_timing_contrasts.csv').set_index(['seed','common_mf']).sort_index()
check(tg[['pause_minus_no_pause','pause_minus_time_shuffled','pause_minus_cut','cut']].values,ref[['pause_minus_no_pause_hz','pause_minus_time_shuffled_hz','pause_minus_source_cut_hz','source_cut_window_change_hz']].values)
print('G2',len(tc),tg.round(4).to_string())
# H5 cell-level and run-level reanalysis of both SCA audits
old=rd(Q/'sca_state_open_data_audit.json')
metrics=['firing_rate_hz','cv2','skewness','isi_25_percent']
allruns=[];allcells=[];manifest=[]
for pack in [Q,H]:
    refs=df(pack/('sca_state_run_summary.csv' if pack==Q else 'run_summary.csv')).rename(columns={'model_id':'condition'}).set_index(['condition','run_index'])
    cellref=df(pack/('sca_state_cell_metrics.csv' if pack==Q else 'cell_metrics.csv')).set_index(['condition','run_index','cell_id'])
    for folder in sorted(pack.glob('*/*/worker_result.json')):
        root=folder.parent;results=rd(folder)
        assert results['ok'] and len(results['results'])==5
        with h5py.File(root/'data/input_scaffold.hdf5','r') as f:
            n=sum(json.loads(f['placement/dn_excitatory_glutamatergic'].attrs['chunks']).values())
        for w in results['results']:
            seed=w['seed_nest'];run=w['run_index']
            assert w['seed_base']==26073000 and w['seed_python']==seed-1 and seed==26072999+2*run
            assert not w['tus_enabled'] and not w['network_calibration_overlay_enabled']
            state=root.parent.name if pack==Q else w['run_id'].split(':')[1]
            p,=(root/'data/repeats').glob(f'*run{run:03}.h5')
            assert Path(w['output_h5']).name==p.name
            h=sha(p)
            if pack==Q:assert old['source_hashes']['results/sca_state_audit_v1/'+str(p.relative_to(Q))]==h
            with h5py.File(p) as f:
                key,=[j for j in f['recorders'] if 'dn_excitatory_glutamatergic' in j and 'spike_recorder' in j]
                z=f['recorders'][key]
                times=np.asarray(z['times'],dtype=float); ids=np.asarray(z['senders'],dtype=np.int64)
            roster=np.unique(ids)
            assert len(roster)==n,(p,len(roster),n)
            # Absolute GID numbers may differ. Hash sorted spike matrices using ordinal cell and time.
            z=np.stack([np.searchsorted(roster,ids),times],axis=1)
            spe=hashlib.sha256(z[np.lexsort((times,ids))].astype('<f8').tobytes()).hexdigest()
            cells=[]
            for gid in roster:
                t=np.sort(times[(ids==gid)&(times>=200)&(times<1500)])
                r=len(t)/1.3
                isi=np.diff(t)
                assert np.all(isi>0)
                cv=np.mean(2*abs(np.diff(isi))/(isi[:-1]+isi[1:])) if len(isi)>1 else np.nan
                inst=1000/isi
                if len(isi):
                    med=np.median(inst);sk=np.mean(((inst-inst.mean())/inst.std())**3) if inst.std()>0 else 0.
                    eq=S6(med,r);long=100*np.mean(isi>25)
                else:med=sk=eq=long=np.nan
                cells.append(dict(cell_id=gid,firing_rate_hz=r,cv2=cv,skewness=sk,isi_25_percent=long,eq6=eq))
            c=pd.DataFrame(cells).set_index('cell_id').sort_index()
            expected=cellref.loc[(state,run)].sort_index()
            assert c.index.tolist()==expected.index.tolist()
            check(c[metrics].values,expected[metrics].values)
            med=c.median()
            check(med[metrics].values,refs.loc[(state,run),metrics].values)
            allruns.append(dict(pack=pack.name,state=state,run=run,seed=seed,n=n,silent=int((c.firing_rate_hz==0).sum()),missing_eq6=c.eq6.isna().sum(),**med.to_dict()))
            allcells.append(c.assign(pack=pack.name,state=state,run=run,seed=seed).reset_index())
            manifest.append(dict(pack=pack.name,state=state,seed=seed,h5=str(p.relative_to(pack)),hash=h,full_events=spe))
m=pd.DataFrame(manifest);agg=pd.DataFrame(allruns);cells=pd.concat(allcells)
assert len(agg)==25
save('sca_raw',m);save('sca_cells',cells);save('sca_runs',agg)
print('outputs total, unique full DN_E trains, silent, missing Eq6',len(m),m.full_events.nunique(),agg.silent.sum(),agg.missing_eq6.sum())
analysis=[];pairs=[]
for pack,tab in agg.groupby('pack'):
    baseline=tab[tab.state.isin(['normal','mainline.normal'])].set_index('seed')
    for state,sub in tab[~tab.state.isin(baseline.state.unique())].groupby('state'):
        x=sub.set_index('seed');cols=metrics+['eq6'];pair=x[cols]-baseline[cols]
        assert len(pair)==5 and not pair.isna().any().any()
        pairs.append(pair.assign(pack=pack,state=state).reset_index())
        med=pair.median()
        for met in cols:
            analysis.append(dict(pack=pack,state=state,metric=met,normal_med=baseline[met].median(),sca_med=x[met].median(),delta_med=med[met],decreases=int((pair[met]<0).sum()),increases=int((pair[met]>0).sum())))
        print(state,'gates old and Eq6',[(k, bool(med.cv2<0 and med[k]<0 and med.isi_25_percent<=0),bool(med.cv2>=0 and med.isi_25_percent>0)) for k in ['skewness','eq6']])
contrasts=pd.DataFrame(analysis)
save('sca_delta',contrasts);save('sca_by_seed',pd.concat(pairs,ignore_index=True))
print(contrasts.round(7).to_string(index=False))
