"""A16. Position test using pure helper bodies from the frozen Python backend.
No k-Wave import, time step, acoustic solver or network computation.
"""
import ast,hashlib,json,sys
from pathlib import Path
from types import SimpleNamespace
import h5py,numpy as np,pandas as pd
P=Path(__file__).resolve().parent;A=P.parents[1]
I=P/'input';L=P.parent/'legacy/input'; K=I/'research/kwave_runtime'
D=Path(sys.argv[1]) if len(sys.argv)>1 else P/'derived';D.mkdir(exist_ok=True,parents=True)
def rd(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(a,b):np.testing.assert_allclose(a,b,rtol=0,atol=1e-7)
def save(name,rows):
    pd.DataFrame(rows).to_csv(D/f'{name}.csv',index=False,float_format='%.14g')
# Verify both public files before isolating the selected methods.
public=rd(A/'record/kwave_github.json')
scope=dict(np=np)
for doc in public:
    src=K/'source/k-wave-python'/doc['path']
    data=src.read_bytes()
    blob=hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
    assert blob==doc['sha'] and doc['ref']==rd(K/'runtime_manifest.json')['kwave']['commit']
    print(doc['ref'],doc['path'],blob)
    root=ast.parse(data)
    funcs=[n for n in ast.walk(root) if isinstance(n,ast.FunctionDef) and n.name in {'_build_source_op','_setup_sensor_mask','_compute_aggregates','reshape_to_grid'}]
    if funcs: exec(compile(ast.Module(body=funcs,type_ignores=[]),str(src),'exec'),scope)
# The solver zero-pads the mask outside the requested domain. Order among its nonzero coordinates is unchanged.
positions=[];signals=[]
def roundtrip(shape,pml,name,mask=None,ticks=None):
    n=int(np.prod(shape))
    marker=np.arange(n,dtype=float).reshape(shape)
    grid=np.pad(marker,pml,constant_values=-1)
    selected=np.pad(np.ones(shape,dtype=bool),pml)
    state=SimpleNamespace(Nt=2,xp=np,sensor=SimpleNamespace(mask=selected),grid_shape=grid.shape,ndim=len(shape))
    scope['_setup_sensor_mask'](state)
    vals=state._extract(grid)
    rec=scope['_compute_aggregates']({'p':np.stack([vals-1,vals],axis=1)},len(shape),['p_max'])['p_max']
    assert rec.shape==(n,) and np.array_equal(rec,marker.ravel())
    via_api=scope['reshape_to_grid'](rec,shape)
    via_project=rec.reshape(shape,order='F')
    assert np.array_equal(via_api,marker)
    positions.append(dict(case=name,grid='x'.join(map(str,shape)),pml=pml,points=n,correct_via_api=np.sum(via_api==marker),correct_via_project_F=np.sum(via_project==marker),misplaced=np.sum(via_project!=marker)))
    if mask is not None:
        coords=lambda order:np.stack(np.unravel_index(np.flatnonzero(mask.ravel(order=order)),shape,order=order),axis=1)
        row_c=coords('C');row_f=coords('F')
        expanded=np.pad(mask,pml)
        # Test row-to-point placement from the backend additive operator. The spectral step is replaced by identity.
        op=scope['_build_source_op'](expanded,np.arange(1,len(row_c)+1)[:,None],'additive',1.,xp=np,
            grid_shape=expanded.shape,grid_size=expanded.size,source_kappa=None,diff_fn=lambda f,k:f)
        placed=op(0,np.zeros(expanded.shape))
        assert np.array_equal(placed[tuple((row_c+pml).T)],np.arange(1,len(row_c)+1))
        same=np.all(row_c==row_f,axis=1)
        dt=ticks(row_f)-ticks(row_c) if ticks else np.zeros(len(row_c))
        signals.append(dict(case=name,sources=len(row_c),different_rows=sum(~same),different_delay_ticks=sum(dt!=0),max_abs_delay_tick_error=np.max(abs(dt))))
    return via_project.astype(int)
for shape in ((3,5),(4,5,7)):roundtrip(shape,2,'tag_'+str(len(shape))+'d')
legacy=pd.read_csv(L/'outputs/dn_tus_final_results_20260716/ratlas_lh_2d_convergence.csv').set_index('factor')
stats=[];conv=[]
for factor in [4,3,2]:
    info=rd(K/f'ratlas_lh_2d/ratlas_lh_2d_factor{factor}_report.json')
    src=I/info['output']
    assert sha(src)==info['output_sha256'] and info['kwave_commit']==public[0]['ref'] and info['backend']=='python_cpu'
    data=np.load(src,allow_pickle=False)
    orig=data['pressure_peak_pa'].astype(float);brain=data['brain_mask'].astype(bool)
    shape=orig.shape;target=tuple(data['target_index']);step=info['spacing_mm']
    assert list(shape)==info['grid_shape'] and np.isclose(float(data['spacing_m'])*1e3,step)
    source=data['source_mask'].astype(bool)
    assert len(np.unique(np.where(source)[1]))==1
    idx=roundtrip(shape,10,f'factor{factor}',source)
    # Each archived sample (ix) belongs at the C-order linear index stored in idx[ix].
    fixed=np.empty(orig.size)
    fixed[idx.flat]=orig.flat
    fixed=fixed.reshape(shape)
    assert np.array_equal(fixed,orig.ravel(order='F').reshape(shape)) and np.array_equal(fixed.ravel().reshape(shape,order='F'),orig)
    for how,p in [('archive_F',orig),('conditional_C',fixed)]:
        b=p[brain];peak=b.max();focus=brain&(p>=peak*10**(-6/20))
        xy=np.argwhere(focus).mean(axis=0)*step+np.array([-12.449999809265137,-16.424999237060547])
        err=np.linalg.norm(xy-np.array(info['target_world_mm'])[[0,2]])
        row=dict(factor=factor,order=how,spacing_mm=step,target_pressure_kpa=p[target]/1e3,brain_pressure_p50_kpa=np.median(b)/1e3,
            brain_pressure_p95_kpa=np.percentile(b,95)/1e3,brain_peak_kpa=peak/1e3,focus_centroid_ml_mm=xy[0],focus_centroid_dv_mm=xy[1],focus_centroid_error_mm=err,minus6db_area_mm2=focus.sum()*step**2)
        if how=='archive_F':
            for k in set(row)&set(legacy.columns):verify(row[k],legacy.loc[factor,k])
        stats.append(row)
for how,g in pd.DataFrame(stats).groupby('order'):
    for i in range(2):
        x,y=g.iloc[i],g.iloc[i+1]
        ch=lambda key:100*abs(x[key]-y[key])/x[key]
        shift=np.hypot(y.focus_centroid_ml_mm-x.focus_centroid_ml_mm,y.focus_centroid_dv_mm-x.focus_centroid_dv_mm)
        target=ch('target_pressure_kpa');area=ch('minus6db_area_mm2')
        conv.append(dict(order=how,coarse_factor=x.factor,fine_factor=y.factor,pressure_delta_pct=target,brain_p50_delta_pct=ch('brain_pressure_p50_kpa'),
            brain_p95_delta_pct=ch('brain_pressure_p95_kpa'),centroid_shift_mm=shift,area_delta_pct=area,primary_finest=(i==1),target_ok=target<5,centroid_ok=shift<0.1,area_ok=area<10,all_ok=target<5 and shift<0.1 and area<10))
save('grids',stats);save('convergence',conv)
print(pd.DataFrame(stats).to_string(index=False));print(pd.DataFrame(conv).to_string(index=False))
# The saved volume is the F-shaped array cropped in z before writing. Only some C positions survive.
path=L/'research/kwave_runtime/ratlas_lh_3d/ratlas_lh_3d_kwave_factor12_v2.h5'
assert sha(path)==rd(path.with_suffix('.report.json'))['output_sha256']
with h5py.File(path) as h:
    m=rd(path.with_suffix('.report.json'))
    par=json.loads(h.attrs['simulation_metadata_json'])
    assert par['kwave_commit']==public[0]['ref'] and par['backend']=='python' and par['device']=='cpu'
    linear=np.array(json.loads(h.attrs['affine_mm_json']))[:3,:3];spacing=np.linalg.norm(linear,axis=0)
    p=h['pressure_peak_kpa'][:];dims=p.shape
    masks={k:x[:].astype(bool) for k,x in h['masks'].items()}
    pad=max(1,round(par['coupling_pad_mm']/spacing[-1]));shape=dims[:2]+(dims[2]+pad,)
    src=np.zeros(shape,dtype=bool)
    goal=np.rint(np.argwhere(masks['dn_proxy']).mean(axis=0)).astype(int)
    x,y=np.indices(shape[:2]);radius=par['aperture_mm']/(2*np.mean(spacing[:2]))
    src[:,:,shape[-1]-2]=(x-goal[0])**2+(y-goal[1])**2<=radius**2
    def ticks(c):
        d=np.linalg.norm((c-goal)*spacing/1e3,axis=1)
        return np.rint(20+(d.max()-d)/1500/par['time_step_s']).astype(int)
    perm=roundtrip(shape,2,'factor12_v2',src,ticks)
    saved=perm[:,:,:dims[-1]]
    flat=np.full(np.prod(shape),np.nan)
    flat[saved.flat]=p.flat
    out=flat.reshape(shape)
    assert np.array_equal(out.ravel().reshape(shape,order='F')[:,:,:dims[-1]],p)
    p2=out[:,:,:dims[-1]];finite=np.isfinite(p2)
    rows=[]
    for key,mask in dict(all_anatomy_grid=np.ones(dims,bool),**masks).items():
        n=int(mask.sum());count=int(sum(finite[mask]))
        rows.append(dict(region=key,voxel_count=n,recoverable=count,missing=n-count,coverage=count/n,identical_address=int(np.sum((saved==np.arange(perm.size).reshape(shape)[:,:,:dims[-1]])&mask)),full_stat_estimable=count==n))
    print('actual 3D lookup grid',shape,'stored',dims,'pad counted as retained',np.isfinite(out[:,:,dims[-1]:]).sum())
    print('global archived peak was from C index',np.unravel_index(int(saved[np.unravel_index(p.argmax(),dims)]),shape))
    save('coverage',rows);print(pd.DataFrame(rows).to_string(index=False))
save('positions',positions);save('source',signals)
print(pd.DataFrame(positions).to_string(index=False));print(pd.DataFrame(signals).to_string(index=False))
# A16a. Independent address mapping, plus partial identification in a clipped archive.
with h5py.File(path) as h:
    arr=[]
    for key in ('dn_proxy','pc_proxy'):
        for i,j,k in np.argwhere(masks[key]):
            n=(i*shape[1]+j)*shape[2]+k
            z,yx=divmod(int(n),shape[0]*shape[1])
            y,x=divmod(yx,shape[0])
            good=z<dims[-1]
            val=p[x,y,z] if good else np.nan
            assert (np.isnan(p2[i,j,k]) and not good) or val==p2[i,j,k]
            arr.append(dict(region=key,true_i=i,true_j=j,true_k=k,archive_i=x,archive_j=y,archive_k=z,retained=good,kpa=val))
    save('regional_addresses',arr)
    table=pd.DataFrame(arr)
    dn=table.loc[table.region=='dn_proxy','kpa'].to_numpy(dtype=float)
    pc=table.loc[table.region=='pc_proxy','kpa'].to_numpy(dtype=float)
    assert np.isfinite(dn).all() and np.median(dn)>0
    def bound(x,q,high):
        finite=np.sort(x[np.isfinite(x)])
        lo=0 if high else len(x)-len(finite)
        pos=(len(x)-1)*q
        if pos<lo:return -np.inf
        if pos>lo+len(finite)-1:return np.inf
        return np.interp(pos-lo,np.arange(len(finite)),finite)
    lo=bound(pc,.95,False);hi=bound(pc,.95,True);median=np.median(dn)
    boundrow=dict(dn_count=len(dn),dn_p50_kpa=median,pc_count=len(pc),pc_missing=sum(np.isnan(pc)),
                  pc_p95_lower_kpa=lo,pc_p95_upper_kpa=hi,ratio_lower=lo/median,ratio_upper=hi/median,
                  cutoff=.25,decision='fail' if lo/median>.25 else ('pass' if hi/median<=.25 else 'unknown'))
    print('DN recovered',dn,'bounds',boundrow);save('ratio_bound',[boundrow])
# Post-hoc A16b. One measured value outside the proxy can exclude a maximum inside.
best=np.unravel_index(np.nanargmax(p2),dims)
assert not masks['dn_proxy'][best] and p2[best]>np.max(dn)
outside=dict(true_address=','.join(map(str,best)),region='|'.join(k for k,v in masks.items() if v[best]),
             outside_retained_value=float(p2[best]),max_of_all_dn=np.max(dn),excludes_dn_max=True)
print('peak exclusion',outside);save('outside',[outside])
wrong=[]
for factor in [4,3,2]:
    info=rd(K/f'ratlas_lh_2d/ratlas_lh_2d_factor{factor}_report.json')
    data=np.load(I/info['output'],allow_pickle=False)
    mask=data['brain_mask'].astype(bool);i,j=map(int,data['target_index'])
    r,c=divmod(i+j*mask.shape[0],mask.shape[1])
    wrong.append(dict(factor=factor,expected_i=i,expected_j=j,old_read_i=r,old_read_j=c,expected_in_brain=mask[i,j],old_in_brain=mask[r,c]))
print('target locations',wrong);save('target',wrong)
