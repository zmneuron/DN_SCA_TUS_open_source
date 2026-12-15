"""A19. Static audit of two archived PC readouts. Never import a network worker."""
import ast,sys,hashlib,json,importlib.util
from pathlib import Path
import h5py,numpy as np,pandas as pd,yaml
here=Path(__file__).resolve().parent
A=here.parents[1]
D=Path(sys.argv[1]);D.mkdir(exist_ok=False)
R=here/'input';L=R/'legacy_runtime';F=L/'PySONIC';C=R/'assets/calibration'
G=A/'snapshot/old'
def check(x,y):np.testing.assert_allclose(x,y,rtol=0,atol=1e-7)
def js(p):return json.loads(p.read_text())
def save(name,data):
    pd.DataFrame(data).to_csv(D/(name+'.csv'),index=False,float_format='%.14g')
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
assert __debug__
info=[]
for f in sorted(C.iterdir()):
    act=F/f.name
    same=digest(f)==digest(act)
    eq=f.read_text()==act.read_text()
    info.append(dict(file=f.name,assets_sha256=digest(f),runtime_sha256=digest(act),identical=same,identical_text_universal_newlines=eq))
    assert eq
save('pc_assets',info)
table=C/'pc_sonic_biophysical_lookup_v2.csv'
assert digest(table)==js(C/'pc_sonic_biophysical_lookup_v2_manifest.json')['lookup_sha256']
# Only the isolated lookup module (stdlib, dataclasses, path constants) is loaded.
# The calibration and network programs are never executed.
spec=importlib.util.spec_from_file_location('pc_offline',L/'pc_sonic_biophysical_lookup.py')
original=importlib.util.module_from_spec(spec);sys.modules[spec.name]=original;spec.loader.exec_module(original)
ref=js(F/'sonic_calibration_reference_dc030.json')['families']['purkinje_cell']
worker=(L/'run_batch_tus.py').read_text()
dct,=[v.value for v in ast.parse(worker).body if isinstance(v,ast.Assign) and getattr(v.targets[0],'id','')=='TUS_CONFIG']
defaults={ast.literal_eval(k):ast.literal_eval(v) for k,v in zip(dct.keys,dct.values) if isinstance(v,ast.Constant)}
assert '"resolution": 0.1' in worker and 'sim_config.resolution = 0.1' in worker
assert defaults['manual_focus_center'] is None and defaults['focus_mode']=='Target'
assert defaults['pressure_bin_amplitude_mode']=='bin_midpoint'
assert 'if abs(pressure_amplitude) < 1.0e-12:' in worker and worker.index('["n_direct_stimulated"] = int(len(stimulated_gids))')<worker.index('if abs(pressure_amplitude) < 1.0e-12:')
registry=yaml.safe_load((G/'model_registry.yaml').read_text())['models']
a1=registry['mainline.healthy_tus'];a2=registry['mainline.sca_tus_overlay']
dt=.1
# Independent dimensional check of the stored coefficient and its residuals.
r=pd.read_csv(F/'sensitivity_sonic_results.csv');r=r.loc[r.Neuron=='PurkinjeNew'].pivot(index='Pressure_kPa',columns='DutyCycle',values='FiringRate_Hz')
assert a1['tus']['duty_cycle']==.3 and not r.isna().any().any()
y=(r[.1]+r[.5])/2
positive=r[1.].gt(0)&y.gt(0)
ratio=(y[positive]/r.loc[positive,1.]).median()
area=334.e-12/(1.16*1.e-2)
m=pd.read_csv(F/'equivalent_current_mapping.csv')
m['target_eq_pA']=m.Eq_I_mA_m2*1.e9*area*ratio
m['stored_line_pA']=ref['gain_pA_per_kpa']*m.P_ac_kPa
m['residual_pA']=m.stored_line_pA-m.target_eq_pA
m['whole_cell_relative_error']=m.residual_pA/m.target_eq_pA
m['reference_fr_hz']=r[1.].reindex(m.P_ac_kPa).to_numpy()
m['same_fr']=np.isclose(m.reference_fr_hz,m.FR_Hz,rtol=0,atol=1e-7)
check([ratio,area,ref['gain_pA_per_kpa'],ref['fit_rmse_pA']],[ref['duty_scale_vs_reference'],ref['equivalent_area_m2'],(m.target_eq_pA*m.P_ac_kPa).sum()/(m.P_ac_kPa**2).sum(),np.mean(m.residual_pA**2)**.5])
check(m.target_eq_pA,[u['eq_current_pA'] for u in ref['fit_points']])
save('pc_calibration',m)
print('fixed scale / area m2 / gain pA per kPa / RMSE pA',ratio,area,ref['gain_pA_per_kpa'],ref['fit_rmse_pA'])
print(m.to_string(index=False))
# All 360 PC locations in each version. IDs here are placement row indices, not biological GIDs.
lc=pd.read_csv(table)
names=['pressure_kpa','carrier_freq_hz','prf_hz','duty_cycle','duration_ms','sonophore_radius_nm']
axes=lc[names]
bins=[];sums=[];schedules=[]
for key,entry in [('healthy_tus',a1),('sca_tus_overlay',a2)]:
    lookup=(key=='sca_tus_overlay')
    cfg={**defaults,**entry['tus']}
    assert cfg['tus_surrogate_mode']==('pc_bidirectional_lookup' if lookup else 'pc_dominant')
    with h5py.File(G/entry['scaffold'],'r') as h:
        pc=h['placement/purkinje_cell']
        xyz=np.concatenate([pc[c]['position'][:].astype(float) for c in sorted(pc.keys(),key=int) if 'position' in pc[c]])
    assert xyz.shape==(360,3) and np.isfinite(xyz).all()
    outer=np.linalg.norm(xyz-xyz.mean(axis=0),axis=1).argsort()[-36:]
    focus=xyz[outer].mean(axis=0)
    sigmas=np.array([cfg['beam_fwhm_lateral_um'],cfg['beam_fwhm_axial_um'],cfg['beam_fwhm_lateral_um']])/2.355
    press=cfg['tus_max_pressure_kpa']*np.exp(-.5*(((xyz-focus)/sigmas)**2).sum(axis=1))
    cutoff=max(cfg['nice_p_thresh_kpa'],lc.pressure_kpa.min() if lookup else 0.)
    width=cfg['pressure_bin_step_kpa']
    active=press[press>cutoff]
    mid=(np.floor(active/width)+.5)*width
    countfull=int(sum(press>cutoff))
    nonzero=0;exact=0;outofrange=0
    duration=cfg['stim_stop']-cfg['stim_start']
    period=1000./cfg['prf_hz']
    nperiod,non=[round(x/dt) for x in [period,period*cfg['duty_cycle']]]
    total=round(duration/dt)
    assert 0<non<nperiod
    nstarts=(total+nperiod-1)//nperiod
    ticks=(nstarts-1)*non+min(non,total-(nstarts-1)*nperiod)
    assert ticks==sum(i%nperiod<non for i in range(total))
    schedules.append(dict(arm=key,ms=duration,nest_resolution_ms=dt,nominal_frequency_hz=cfg['prf_hz'],nominal_duty=cfg['duty_cycle'],
        requested_onsets=int(np.ceil(duration/period-1e-9)),step_period=nperiod,step_on=non,
        quantized_frequency_hz=1000/(dt*nperiod),quantized_duty=non/nperiod,starts=nstarts,total_on_ms=ticks*dt,actual_fraction=ticks/total))
    for p,n in zip(*np.unique(mid,return_counts=True)):
        row=dict(arm=key,bin_mid_kpa=p,n_PC=n)
        if not lookup:
            val=ref['gain_pA_per_kpa']*p
            domain=m.P_ac_kPa.min()<=p<=m.P_ac_kPa.max()
            if not domain:outofrange+=n
            isexact=bool((m.P_ac_kPa==p).any())
            row.update(pressure_in_eq_table_span=domain,pressure_in_recruitment_span=r.index.min()<=p<=r.index.max(),table_row='gain_reference')
        else:
            q=pd.Series([p,cfg['carrier_freq_hz'],cfg['prf_hz'],cfg['duty_cycle'],duration,cfg['sonic_sonophore_radius_nm']],index=names)
            assert (axes.max()>=q).all() and (axes.min()<=q).all()
            widths=(axes.max()-axes.min()).clip(lower=1.)
            j=(((axes-q)/widths)**2).sum(axis=1).idxmin()
            picked=lc.loc[j];match=axes.iloc[:,1:].eq(q.iloc[1:]).all(axis=1)
            lo=axes.loc[match,'pressure_kpa'].min();hi=axes.loc[match,'pressure_kpa'].max()
            if not lo<=p<=hi:outofrange+=n
            isexact=bool((axes.loc[j]-q).abs().le(1.e-9).all())
            assert picked.response_window=='suppressive_validated' and not cfg['pc_sonic_allow_suppressive_candidate_injection']
            assert picked.suppression_evidence_level in ['ca_kca_validated','heuristic_only'] and picked.during_firing_hz<picked.baseline_firing_hz
            val=-abs(picked.equivalent_current_pA) if picked.suppression_evidence_level=='ca_kca_validated' else 0.
            res=original.lookup_pc_sonic_response(pressure_kpa=p,carrier_freq_hz=q.carrier_freq_hz,prf_hz=q.prf_hz,duty_cycle=q.duty_cycle,
                sonication_duration_ms=q.duration_ms,sonophore_radius_nm=q.sonophore_radius_nm,lookup_path=table,forbid_extrapolation=cfg['pc_sonic_lookup_forbid_extrapolation'])
            assert res.lookup_row_id==picked.row_id and res.lookup_interpolation_used==(not isexact) and not res.lookup_extrapolation_used
            check(val,res.current_amplitude_pA)
            row.update(table_row=picked.row_id,selected_kpa=picked.pressure_kpa,other_columns_same=bool(match.iloc[j]),pressure_bracketed=lo<=p<=hi,
                evidence=picked.suppression_evidence_level,window=res.response_window)
        if isexact:exact+=int(n)
        if abs(val)>=1.e-12:nonzero+=int(n)
        row.update(exact_pressure_key=isexact,nonzero_request=abs(val)>=1.e-12,current_pA=val)
        bins.append(row)
    sums.append(dict(arm=key,pc_n=len(xyz),min_kpa=press.min(),max_kpa=press.max(),threshold_kpa=cutoff,
        eligible=countfull,excluded=len(press)-countfull,bins=len(np.unique(mid)),min_midpoint_kpa=np.min(mid),max_midpoint_kpa=np.max(mid),
        beyond_pressure_range=outofrange,exact_table_PC=exact,zero_after_selection=countfull-nonzero,nonzero_request=nonzero,
        n_unbinned_pressure_below_50=int(sum(active<50.)),n_midpoint_below_50=int(sum(mid<50.))))
for name,z in [('pc_domain',sums),('pc_bins',bins),('pc_clock',schedules)]:
    save(name,z);print(name,pd.DataFrame(z).to_string(index=False) if name!='pc_bins' else len(z))
