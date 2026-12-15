"""Independent arrays and archive audit only. No project code, k-Wave, model or simulation imports."""
import hashlib, json, platform, re, sys
from pathlib import Path
import h5py
import numpy as np

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'src'
KW = SRC / 'kwave_runtime'
DIR2, DIR3 = KW / 'ratlas_lh_2d', KW / 'ratlas_lh_3d'
OUT = ROOT / 'evidence'
OUT.mkdir(exist_ok=True)
def encode(obj):
    if isinstance(obj,np.ndarray): return obj.tolist()
    if isinstance(obj,np.generic): return obj.item()
    raise TypeError(str(type(obj)))
def dump(name,d):
    (OUT/name).write_text(json.dumps(d,default=encode,allow_nan=False,indent=2,ensure_ascii=False)+'\n')
def read(path): return json.loads(path.read_text())
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def eq(a,b): return bool(np.allclose(a,b,rtol=1e-7,atol=1e-9,equal_nan=False))
def compare(est,ref):
    return {k:{'got':est[k],'expected':v,'ok':eq(est[k],v)} for k,v in ref.items()}
def resolve(key):
    if key.startswith('research/kwave_runtime/'):return SRC / key.removeprefix('research/')
    if key.startswith('src/dn_sca_tus/'):return SRC / key.removeprefix('src/dn_sca_tus/')
    if key.startswith('scripts/acoustic/'):return SRC / key.removeprefix('scripts/acoustic/')
    return SRC / Path(key).name

def hashes():
    result={}
    for label,files in [('repository',[SRC/'subset_sha.txt',SRC/'additional_sha.txt']),('runtime',[KW/'SHA256SUMS'])]:
        rows=[]
        for f in files:
            for line in f.read_text().splitlines():
                expected,key=line.split(None,1)
                path=resolve(key)
                got=sha(path) if path.is_file() else None
                rows.append(dict(key=key,local=str(path.relative_to(ROOT)),expected=expected,got=got,ok=expected==got))
        dump(label+'_digests.json',rows)
        result[label]={'total':len(rows),'matches':sum(r['ok'] for r in rows),'unmatched':[r for r in rows if not r['ok']]}
    manifest=read(KW/'runtime_manifest.json')
    tag=manifest['kwave']
    version_file=(KW/'source/k-wave-python/kwave/__init__.py').read_text()
    commit_file=(KW/'source/k-wave-python.commit').read_text().strip()
    checks={'commit_file':tag['commit']==commit_file,'version_file':bool(re.search(r'__version__\s*=\s*["\']'+re.escape(tag['version'])+r'["\']',version_file))}
    for f in sorted(DIR2.glob('*factor*_report.json'))+[KW/'outputs/uniform_medium_python_cpu_report.json']:
        r=read(f)
        checks[f.name]=r['kwave_commit']==tag['commit'] and r['kwave_version']==tag['version'] and r['output_sha256']==sha(resolve(r['output']))
        if 'anatomy_sha256' in r:
            checks[f.stem+'_inputs']=r['anatomy_sha256']==sha(SRC/'Ratlas-LH.nii.gz') and r['brain_sha256']==sha(SRC/'Ratlas-LH_Brain.nii.gz')
    impl=read(DIR3/'implementation_manifest.json')
    for f in sorted(DIR3.glob('*kwave*.h5')):
        with h5py.File(f) as h:
            r=json.loads(h.attrs['simulation_metadata_json'])
            a=json.loads(h.attrs['anatomy_metadata_json'])
            rr=read(f.with_suffix('.report.json'))
            checks[f.name]=r['kwave_commit']==tag['commit'] and r['kwave_version']==tag['version'] and rr['output_sha256']==sha(f)==impl['artifacts'][f.name]['sha256']
            checks[f.stem+'_inputs']=a['head_sha256']==sha(SRC/'Ratlas-LH.nii.gz') and a['brain_sha256']==sha(SRC/'Ratlas-LH_Brain.nii.gz')
            checks[f.stem+'_config_matches_current']=a['config_sha256']==sha(SRC/'ratlas_lh_research_3d.yaml')
    result['bindings']=checks
    result['kwave']=tag
    result['audit_environment']={'python':sys.version,'platform':platform.platform(),'numpy':np.__version__,'h5py':h5py.__version__}
    dump('integrity.json',result)
    print('digests and bindings',json.dumps(result))

def by_order(mask,order):
    return np.array(np.unravel_index(np.flatnonzero(mask.ravel(order=order)),mask.shape,order=order)).T
def rowsame(a,b):return np.all(a==b,axis=1)
def firstbad(a,b):
    loc=np.flatnonzero(~rowsame(a,b))
    if not len(loc):return None
    i=loc[0]
    return dict(row=i,expected_C=a[i],assigned_F=b[i])
def src_identity(mask,rows,pml,delay_fn=None):
    c=by_order(mask,'C')
    expanded=by_order(np.pad(mask,pml),'C')-pml
    assert np.array_equal(c,expanded)
    mismatch=~rowsame(c,rows)
    res=dict(n=len(c),padded_C_vs_unpadded=int(np.sum(~rowsame(c,expanded))),row_misassigned=int(mismatch.sum()),first_row_error=firstbad(c,rows))
    # Explicit position tags as independent source labels at one time, no injection solver.
    vals=np.ravel_multi_index(rows.T,mask.shape)+1
    expected=np.arange(mask.size).reshape(mask.shape)+1
    pad_buffer=np.zeros(np.pad(mask,pml).size,dtype=int)
    pad_buffer[np.pad(mask,pml).ravel()]=vals
    actual=pad_buffer.reshape(np.pad(mask,pml).shape)[tuple(slice(pml,-pml) for _ in mask.shape)]
    assert np.count_nonzero(actual[mask]!=expected[mask])==res['row_misassigned']
    if delay_fn is not None:
        want=delay_fn(c)
        got=delay_fn(rows)
        res.update(delay_misassigned=int(np.sum(want!=got)),delay_steps_minmax=[want.min(),want.max()],unique_offsets=len(set(want)),max_abs_delay_error_in_steps=np.max(np.abs(want-got)))
    return res
def tiny(shape,subset):
    tag=1+np.arange(np.prod(shape)).reshape(shape)
    mask=(tag%3==0)|(tag%7==1) if subset else np.ones(shape,dtype=bool)
    pml=2
    src=src_identity(mask,by_order(mask,'F'),pml)
    # Check active row order through zero-padded binary sensor, max over last (time) axis.
    points=np.pad(mask,pml)
    ts=np.stack([np.pad(field,pml).ravel()[np.where(points.ravel())[0]] for field in (-tag*2,tag)],axis=1)
    pmax=ts.max(axis=-1)
    record={}
    for order in ('C','F'):
        coords=by_order(mask,order)
        est=np.zeros(shape,dtype=int)
        est[tuple(coords.T)]=pmax
        if not subset: assert np.array_equal(est,pmax.reshape(shape,order=order))
        bad=(est!=tag)&mask
        first=np.argwhere(bad)
        record[order]={'sensor_misplaced':bad.sum(),'first':None if not bad.any() else {'index':first[0],'expected':tag[tuple(first[0])],'got':est[tuple(first[0])],'true_origin':np.unravel_index(est[tuple(first[0])]-1,shape)}}
    assert record['C']['sensor_misplaced']==0 and record['F']['sensor_misplaced']>0
    return dict(shape=shape,mask_kind='asymmetric' if subset else 'full',points=np.argwhere(mask),source=src,sensor=record)
def smoke():
    with np.load(KW/'outputs/uniform_medium_python_cpu_pressure.npz',allow_pickle=False) as h:
        a,b=h['pressure_timeseries'],h['pressure_peak']
        est=np.abs(a).max(axis=1)
        return dict(timeseries_shape=a.shape,grid_shape=b.shape,all_mask=bool(h['sensor_mask'].all()),exact_C=np.array_equal(est.reshape(b.shape,order='C'),b),also_close_F=eq(est.reshape(b.shape,order='F'),b))
def start():
    hashes()
    small=[tiny(s,subset) for s in [(3,5),(3,4,5)] for subset in [False,True]]
    dump('tiny.json',small)
    dump('smoke.json',smoke())
    print('tiny',[(s['shape'],s['mask_kind'],s['source']['n'],s['source']['row_misassigned'],s['sensor']) for s in small])
    print('smoke',smoke())

def origin(idx,shape):
    return np.unravel_index(np.ravel_multi_index(tuple(idx),shape,order='F'),shape,order='C')
def position_misses(shape,mask,pml):
    pad_idxs=by_order(np.pad(np.ones(shape,bool),pml),'C')-pml
    assert np.array_equal(pad_idxs,by_order(np.ones(shape,bool),'C'))
    ids=np.arange(np.prod(shape))
    c=ids.reshape(shape)
    f=ids.reshape(shape,order='F')
    sel=tuple(slice(0,n) for n in mask.shape)
    return int(np.count_nonzero((c[sel]!=f[sel])&mask))
def delay3(points,target,spacing,dt):
    d=np.linalg.norm((points-target)*(spacing/1000.),axis=1)
    return np.rint(20.+(d.max()/1500.-d/1500.)/dt).astype(int)
def stats2(a,b,t,spacing,world):
    peak=a[b].max()
    focus=b&(a>=peak*10.**(-6./20.))
    center=np.argwhere(focus).mean(axis=0)*spacing+np.array([-12.449999809265137,-16.424999237060547])
    p50,p95=np.percentile(a[b],[50,95])
    return dict(spacing_mm=spacing,target_pressure_kpa=a[tuple(t)]/1000.,brain_pressure_p50_kpa=p50/1000.,brain_pressure_p95_kpa=p95/1000.,brain_peak_kpa=peak/1000.,centroid_mm=center,centroid_error_mm=np.linalg.norm(center-world[[0,2]]),minus6db_area_mm2=focus.sum()*spacing**2,global_peak_kpa=a.max()/1000.)
def pair2(before,after):
    def pc(k): return 100.*abs(after[k]-before[k])/before[k]
    return dict(coarse_spacing_mm=before['spacing_mm'],fine_spacing_mm=after['spacing_mm'],target_pressure_change_pct=pc('target_pressure_kpa'),brain_p50_change_pct=pc('brain_pressure_p50_kpa'),brain_p95_change_pct=pc('brain_pressure_p95_kpa'),focus_centroid_shift_mm=np.linalg.norm(after['centroid_mm']-before['centroid_mm']),minus6db_area_change_pct=pc('minus6db_area_mm2'))
def gates2(last):
    return dict(target_pressure_change_lt_5pct=bool(last['target_pressure_change_pct']<5),focus_centroid_shift_lt_0_1mm=bool(last['focus_centroid_shift_mm']<0.1),minus6db_area_change_lt_10pct=bool(last['minus6db_area_change_pct']<10))
def audit2():
    rows=[]
    for k in (4,3,2):
        prefix='ratlas_lh_2d_factor'+str(k)
        r=read(DIR2/(prefix+'_report.json'))
        with np.load(DIR2/(prefix+'_pressure.npz'),allow_pickle=False) as h:
            a,b,t,s,sp,w=[h[x] for x in ['pressure_peak_pa','brain_mask','target_index','source_mask','spacing_m','target_world_mm']]
        shape=a.shape
        assert list(shape)==r['grid_shape'] and eq(sp*1000,r['spacing_mm'])
        half=round(20./(sp*1000.))//2
        x=np.arange(max(2,t[0]-half),min(shape[0]-2,t[0]+half+1))
        pts=np.stack([x,np.full_like(x,shape[1]-5)],axis=1)
        assert np.array_equal(pts,by_order(s,'C')) and np.array_equal(pts,by_order(s,'F'))
        def delay2(points):
            d=np.sqrt(((points[:,0]-t[0])*sp)**2+((points[:,1]-t[1])*sp)**2)
            return np.rint(20.+(d.max()/1500.-d/1500.)/r['time_step_s']).astype(int)
        src=src_identity(s,pts,10,delay2)
        c=a.ravel(order='F').reshape(shape,order='C')
        roundtrip=np.array_equal(c.ravel().reshape(shape,order='F'),a)
        assert roundtrip and np.array_equal(np.sort(c,axis=None),np.sort(a,axis=None))
        real=origin(t,shape)
        idx=int(t[0])+int(t[1])*shape[0]
        assert real==divmod(idx,shape[1]) and a[tuple(t)]==c[real]
        orig=stats2(a,b,t,sp*1000,w)
        new=stats2(c,b,t,sp*1000,w)
        report=compare(orig,{key:r[key] for key in ['target_pressure_kpa','brain_pressure_p50_kpa','brain_pressure_p95_kpa']})
        row=dict(factor=k,shape=shape,source=src,target_index=t,target_in_brain=b[tuple(t)],origin_of_stored_target=real,origin_inside_brain=b[real],total=a.size,position_misses=position_misses(shape,np.ones_like(b),10),brain_count=b.sum(),brain_position_misses=position_misses(shape,b,10),equal_pressure_values=np.sum(c==a),roundtrip_exact=roundtrip,stored=orig,reindexed=new,comparison=report)
        rows.append(row)
        print('2D',json.dumps(row,default=encode))
    comp=read(DIR2/'ratlas_lh_2d_convergence_report.json')
    details={}
    for key in ['stored','reindexed']:
        pairs=[pair2(u[key],v[key]) for u,v in zip(rows,rows[1:])]
        details[key]=dict(comparisons=pairs,gates=gates2(pairs[-1]))
        if key=='stored':
            details[key]['check']=[compare(a,b) for a,b in zip(pairs,comp['comparisons'])]
            details[key]['gates_match']=details[key]['gates']==comp['gates']
    print('convergence',json.dumps(details,default=encode))
    dump('grids_2d.json',rows)
    dump('convergence_2d.json',details)

def stored_metrics(a,ms,aff,sp,hz,duty):
    dn=ms['dn_proxy']
    pc=ms['pc_proxy']
    p50,p95=np.percentile(a[dn],[50,95])
    off=np.percentile(a[pc],95)
    high=a.max()
    peak=np.unravel_index(a.argmax(),a.shape)
    err=np.linalg.norm(aff[:3,:3]@(np.array(peak)-np.argwhere(dn).mean(axis=0)))
    isppa=(high*1e3)**2/(2*1040*1540)/1e4
    return dict(dn_pressure_p50_kpa=p50,dn_pressure_p95_kpa=p95,pc_pressure_p95_kpa=off,pc_p95_to_dn_p50_ratio=off/p50,peak_pressure_kpa=high,focus_centroid_error_mm=err,minus_6db_volume_mm3=(a>=high*.5).sum()*sp.prod(),mechanical_index_screening=high*1e-3/np.sqrt(hz/1e6),isppa_w_cm2_screening=isppa,ispta_w_cm2_screening=isppa*duty)
def scenario(a,ms,sp,meta,pad):
    shape=(*a.shape[:2],a.shape[2]+pad)
    target=np.rint(np.argwhere(ms['dn_proxy']).mean(axis=0)).astype(int)
    zz=shape[2]-2
    x,y=np.indices(shape[:2])
    radius=meta['aperture_mm']/(2.*sp[:2].mean())
    mask=np.zeros(shape,bool)
    mask[:,:,zz]=(x-target[0])**2+(y-target[1])**2<=radius**2
    pts=by_order(mask,'F')
    src=src_identity(mask,pts,2,lambda p:delay3(p,target,sp,meta['time_step_s']))
    src['swapped_xy_count']=np.count_nonzero(rowsame(pts[:,[1,0,2]],by_order(mask,'C')))
    # Recover only observed entries. Independent address scatter + prefix test.
    loc=np.indices(a.shape).reshape(3,-1)
    addr=np.ravel_multi_index(tuple(loc),shape,order='F')
    assert np.array_equal(np.sort(addr),np.arange(a.size))
    workspace=np.full(np.prod(shape),np.nan,dtype=a.dtype)
    workspace[addr]=a.ravel()
    assert np.array_equal(workspace[:a.size],a.ravel(order='F'))
    expanded=workspace.reshape(shape)
    restored=expanded[:,:,:a.shape[2]]
    observed=np.isfinite(restored)
    roundtrip=np.array_equal(workspace.reshape(shape,order='F')[:,:,:a.shape[2]],a)
    assert roundtrip
    oldpeak=np.unravel_index(a.argmax(),a.shape)
    knownpeak=origin(oldpeak,shape)
    assert expanded[knownpeak]==a[oldpeak]
    coverage={}
    for key,m in {'volume':np.ones(a.shape,bool),**ms}.items():
        retained=np.sum(m&observed)
        total=m.sum()
        info=dict(total=total,retained=retained,missing=total-retained,stored_position_misses=position_misses(shape,m,2))
        if key in ('dn_proxy','pc_proxy') and retained==total:
            vals=restored[m]
            info.update(conditional_p50_kpa=np.percentile(vals,50),conditional_p95_kpa=np.percentile(vals,95))
        if key=='dn_proxy':
            info.update(coordinates=np.argwhere(m),stored_values_kpa=a[m],origin_of_stored=[origin(i,shape) for i in np.argwhere(m)],conditional_observed_values_kpa=restored[m&observed])
        coverage[key]=info
    independent={}
    for u,v,w in np.argwhere(ms['dn_proxy']):
        c_idx=(u*shape[1]+v)*shape[2]+w
        h5_idx=(c_idx%shape[0],(c_idx//shape[0])%shape[1],c_idx//(shape[0]*shape[1]))
        if h5_idx[2]<a.shape[2]:
            assert a[h5_idx]==restored[u,v,w]
            independent[str((int(u),int(v),int(w)))]=dict(archive_index=h5_idx,value_kpa=a[h5_idx])
    bound=None
    if observed[ms['dn_proxy']].all() and knownpeak[2]<a.shape[2]:
        bound=dict(observed_peak_origin_masks=[k for k,v in ms.items() if v[knownpeak]],largest_observed_in_anatomical_box_kpa=restored[knownpeak],dn_max_kpa=restored[ms['dn_proxy']].max(),excludes_full_box_peak_in_dn=bool(restored[knownpeak]>restored[ms['dn_proxy']].max()))
    return dict(inverse_check=independent,one_sided_check=bound,user_shape=shape,anatomy_shape=a.shape,added_z=pad,source=src,source_z=zz,target=target,full_size=workspace.size,retained=a.size,discarded=workspace.size-a.size,retained_in_coupling=np.isfinite(expanded[:,:,a.shape[2]:]).sum(),retained_roundtrip_exact=roundtrip,old_peak_index=oldpeak,old_peak_true_origin=knownpeak,origin_in_coupling=knownpeak[2]>=a.shape[2],origin_in_source=mask[knownpeak],coverage=coverage)
def audit3():
    records=[]
    for path in sorted(DIR3.glob('*kwave*.h5')):
        with h5py.File(path) as h:
            assert h.attrs['axis_order']=='xyz'
            meta=json.loads(h.attrs['simulation_metadata_json'])
            anat=json.loads(h.attrs['anatomy_metadata_json'])
            sp=np.array(json.loads(h.attrs['spacing_mm_json']))
            aff=np.array(json.loads(h.attrs['affine_mm_json']))
            ms={k:h['masks'][k][...].astype(bool) for k in h['masks']}
            stored=h['pressure_peak_kpa'][...]
            a=stored.astype(np.float64)
            assert np.all(np.isfinite(a)) and stored.dtype==np.float32
            r=read(path.with_suffix('.report.json'))
            attr=json.loads(h.attrs['audit_json'])
            orig=stored_metrics(a,ms,aff,sp,h.attrs['carrier_freq_hz'],h.attrs['duty_cycle'])
            expected=dict(r['audit']['metrics'])
            constant=expected.pop('temperature_rise_c_screening')
            comparison=compare(orig,expected)
            record=dict(file=path.name,meta=meta,anatomy=anat,stored_metrics=orig,comparison=comparison,external_temperature_constant=constant,attr_equals_report=attr==r['audit'],historical_failures=r['audit']['failures'])
            if 'coupling_pad_mm' in meta:
                cases={'conditional_v2_workflow':max(1,round(meta['coupling_pad_mm']/sp[2]))}
            else:
                cases={'counterfactual_no_layer':0,'counterfactual_same_as_v2':round(10./sp[2])}
            record['cases']={key:scenario(a,ms,sp,meta,pad) for key,pad in cases.items()}
            records.append(record)
            print('3D',path.name,'raw_matches',sum(item['ok'] for item in comparison.values()),'attrs_match',record['attr_equals_report'])
            print('cases',json.dumps(record['cases'],default=encode))
    dump('grids_3d.json',records)

def validate():
    # Validate arithmetic replay separately from position identity. Preserve failures.
    g2=read(OUT/'grids_2d.json')
    c2=read(OUT/'convergence_2d.json')
    g3=read(OUT/'grids_3d.json')
    checks=[v['ok'] for r in g2+g3 for v in r['comparison'].values()]
    conv=[v['ok'] for r in c2['stored']['check'] for v in r.values()]
    checks+=conv
    assert all(checks) and all(row['attr_equals_report'] for row in g3) and c2['stored']['gates_match']
    assert not all(c2['stored']['gates'].values()) and not all(c2['reindexed']['gates'].values())
    assert all(not r['origin_inside_brain'] and r['roundtrip_exact'] for r in g2)
    print('numeric comparisons matched',sum(checks),'of',len(checks))
    print('convergence gates',c2['stored']['gates'],c2['reindexed']['gates'])
    print('v2 lower-bound witness',g3[-1]['cases']['conditional_v2_workflow']['one_sided_check'])

if __name__=='__main__':
    start()
    audit2()
    audit3()
    validate()
