"""Independent read-only reconstruction from stored synthetic spikes plus fixed topology.
No neural integration or C/runner observer is used for the reconstruction.
"""
import json,os,pathlib,math,hashlib,struct
from fractions import Fraction as F
import numpy as np
from dn_sca_tus.full_network.backend.neural import NeuralCircuit
src=pathlib.Path(os.environ['SRC'])
dest=pathlib.Path(os.environ['OUT'])/'results'
data=json.loads(pathlib.Path(os.environ['MOD'],'backend','neural_parameters.json').read_text())
archived=json.loads((src/'sha256.json').read_text())
def sha(a):
    return hashlib.sha256(a).hexdigest()
def dump(path,d):
    (dest/path).write_text(json.dumps(d, indent=2,allow_nan=False)+'\n')
def check_close(a,b,rel=1.e-10):
    a,b=np.broadcast_arrays(a,b)
    assert np.isfinite(a).all() and np.isfinite(b).all()
    err=abs(a-b)
    use=(b!=0)
    return dict(n=int(a.size), max_abs_delta=float(err.max(initial=0)),
        max_rel_delta_nonzero=float((err[use]/np.abs(b[use])).max(initial=0)),
        mismatch=int((err>rel*np.abs(b)).sum()), zero_mismatch=int(((a==0)!=(b==0)).sum()))
def exact(a,b):
    return int(np.sum(np.asarray(a)!=np.asarray(b)))
def expand(events,dt,stop):
    # At each presynaptic spike update the remaining vesicle fraction once per pathway.
    times=[];ports=[];tgts=[];peaks=[];hidden=0;late=0;window_boundary=0
    active={}
    for ti,gi in events:
        t,g=int(ti),int(gi)
        for pid,post,channel in edge_groups[g]:
            pk,delay,U,rec,fac,x0=path_info[pid]
            if not pk:continue
            if rec:
                key=(g,pid)
                if key in active:
                    prev,residual,u_prev=active[key]
                    elapsed=(t-prev)*dt
                    x=residual+(1-residual)*(-math.expm1(-elapsed/rec))
                    u=U+(1-U)*u_prev*math.exp(-elapsed/fac) if fac else U
                else:
                    x=x0
                    u=.5
                active[key]=(t,x*(1-u),u)
                pk=pk*x*u
            if pk==0:
                hidden+=len(post)
                continue
            arrival=t+round(delay/dt)
            if arrival>=stop:
                late+=len(post)
                if arrival==stop:window_boundary+=len(post)
                continue
            n=len(post)
            times.extend([arrival]*n);ports.extend([channel]*n);tgts.extend(post);peaks.extend([pk]*n)
    return tuple(map(np.asarray,(times,tgts,ports,peaks))),dict(zero_weight_plastic_contacts=hidden,
        delayed_beyond_or_at_stop=late,at_stop_tick=window_boundary)
def synth(m,dt):
    ex=m['exposure_delivery']['exposure']
    ua=lambda x:F(str(x))
    dt=ua(dt)
    onset,end=ua(ex['onset_ms']),ua(ex['stop_ms'])
    period=1000/ua(ex['pulse_repetition_hz'])
    width=period*ua(ex['duty_cycle'])
    occupied={}
    while onset<end:
        right=min(end,onset+width)
        for k in range(int(onset//dt),math.ceil(right/dt)):
            overlap=max(F(0),min(right,(k+1)*dt)-max(onset,k*dt))
            if overlap:occupied[k+1]=occupied.get(k+1,F(0))+overlap
        onset+=period
    gain=m['tus_gain_nS_per_pa']
    ticks=np.asarray(sorted(occupied) if gain>0 else [],dtype=np.int64)
    weights=np.asarray([ex['pressure_pa']*gain*float(occupied[t])/0.5 for t in ticks],dtype=float)
    addrs=groups[ex['target_population']].astype('<i4') if gain>0 else np.array([],dtype='<i4')
    hashed=hashlib.sha256()
    for t,w in zip(ticks,weights):hashed.update(struct.pack('<qd',int(t),w))
    signature=sha(struct.pack('<dq',float(dt),len(addrs))+addrs.tobytes()+hashed.digest())
    sumw=math.fsum(weights)
    gate=m['exposure_delivery']
    assert gate['tick_peak_sha256']==hashed.hexdigest()
    assert gate['scheduled_spatial_tick_peak_sha256']==signature
    assert gate['native_injection_count']==len(ticks)*len(addrs)
    assert gate['integrated_peak_sum_nS_per_cell']==sumw
    assert gate['pending_events_per_cell']==0
    assert gate['on_ms']==float(sum(occupied.values()))
    assert gate['scheduled_events_per_cell']==len(ticks)
    if gain:assert int(ticks[0])==gate['first_arrival_tick'] and int(ticks[-1])==gate['last_arrival_tick']
    return ticks,weights,addrs
def raw_summary(t,g,p,w,start):
    inwin=t>=start
    ids=g[inwin]*4+p[inwin]
    return np.stack([np.bincount(ids,minlength=4*n),np.bincount(ids,weights=w[inwin],minlength=4*n)],axis=-1).reshape(n,4,2)
def build_moments(t,g,p,w,start,stop,dt):
    # Group by (GID, effective receptor, tick). LATIN maps to EX in MP.
    ids=g*3+np.where(p==3,0,p)
    encoded=ids.astype(np.int64)*stop+t.astype(np.int64)
    k,inv=np.unique(encoded,return_inverse=True)
    if not len(k):return np.zeros((n,3,7))
    waves=np.bincount(inv,weights=w)
    idx=k//stop
    ticks=k%stop
    moments=np.zeros((n*3,7))
    tau=decay.ravel()[idx]
    # Right-edge discrete alpha impulse response, integrated through a long-double prefix sum.
    for duration in np.unique(tau):
        a=tau==duration
        y=np.arange(1,stop+1,dtype=np.longdouble)*np.longdouble(dt)/duration
        kernel=np.exp(1-y)*y*dt
        pref=np.r_[np.longdouble(0),np.cumsum(kernel,dtype=np.longdouble)]
        area=(pref[stop-ticks[a]]-pref[np.maximum(0,start-ticks[a])])*waves[a]
        moments[:,2]+=np.bincount(idx[a],weights=area.astype(np.float64),minlength=n*3)
    inwin=ticks>=start
    pos=idx[inwin]
    z=ticks[inwin]
    hits=waves[inwin]
    gaps=np.where(np.diff(pos)==0,np.diff(z),0)
    moments[:,0]=np.bincount(pos,minlength=n*3)
    moments[:,1]=np.bincount(pos,weights=hits,minlength=n*3)
    np.maximum.at(moments[:,3],pos,z)
    moments[:,4]=np.bincount(pos[1:],weights=gaps,minlength=n*3)
    moments[:,5]=np.bincount(pos[1:],weights=gaps*gaps,minlength=n*3)
    np.maximum.at(moments[:,6],pos,hits)
    return moments.reshape(n,3,7)
def fixed_trace(meta,z,dt,stop):
    pars=meta['params']
    cap,leak,rev,th,reset,ref,base,tau,*_=pars
    onset=z['injected_ticks'][:,None]
    assert base==0 and pars[10]==rev
    def direct(x):
        arg=np.maximum(0,x-onset)*dt/tau
        return np.sum(arg*np.exp(1-arg)*meta['peak_nS'],axis=0)
    full=direct(np.arange(1,stop+1))
    g=full if meta['solver']=='euler' else direct(np.arange(stop)+.5)
    v=rev
    trace=[]
    for ge in g:
        steady=rev*leak/(leak+ge)
        q=(leak+ge)*dt/cap
        v=steady+(v-steady)*(1-q if meta['solver']=='euler' else math.exp(-q))
        assert v<th
        trace.append(v)
    return {'fixed_g':check_close(z['g'],full),'fixed_v':check_close(z['voltage'],trace)}
def audit(f):
    for path in [f,f.with_suffix('.json')]:
        assert archived[path.name]['sha256']==sha(path.read_bytes()) and archived[path.name]['bytes']==path.stat().st_size
    meta=json.loads(f.with_suffix('.json').read_text())
    assert meta['graph']['topology_sha256']==topo
    dt=meta['dt_ms']
    ref={}
    with np.load(f,allow_pickle=False) as z:
        if f.stem.startswith('fixed'):
            stop=round(meta['terminal_ms']/dt)
            start=0 # no impulses before the gate for any of the three grids
            assert all(v==0 for v in meta['pathways_nS'].values()) and len(meta['pathways_nS'])==len(path_info)
            assert np.array_equal(z['targets'],groups['Lat_E_L'])
            ticks=z['injected_ticks']
            weights=np.full(len(ticks),meta['peak_nS'])
            targets=z['targets']
            graph=(np.array([],int),np.array([],int),np.array([],int),np.array([],float))
            ref.update(fixed_trace(meta,z,dt,stop))
        else:
            events=np.column_stack([z['tick'],z['gid']])
            assert sha(events.astype('<i4').tobytes())==meta['spike_sha256']
            assert meta['mode']=='MP'
            start,stop=[round(x/dt) for x in meta['terminal_window_ms']]
            graph,aux=expand(events,dt,stop)
            ticks,weights,targets=synth(meta,dt)
            info=meta['port_observation']
            assert sha(z['stats'].astype('<f8').tobytes())==info['stats_sha256']
            for k in ['delivered','arrivals']:assert sha(z[k].astype('<f8').tobytes())==info['source_split'][k+'_sha256']
            aux['at_start_tick']=int((graph[0]==start).sum())
            aux['prewindow_positive_contacts']=int((graph[0]<start).sum())
            ref.update(aux)
        nt=len(targets)
        inj=(np.repeat(ticks,nt),np.tile(targets,len(ticks)),np.zeros(len(ticks)*nt,dtype=int),np.repeat(weights,nt))
        both=tuple(np.concatenate((a,b)) for a,b in zip(graph,inj))
        raw=np.stack([raw_summary(*p,start) for p in [graph,inj]])
        graph_stats,inj_stats,combined=[build_moments(*p,start,stop,dt) for p in [graph,inj,both]]
        delivered=np.stack([graph_stats,inj_stats,np.zeros_like(graph_stats)])
        ref.update(graph_contacts=int(raw[0,:,:,0].sum()),positive_calls=int(raw[1,:,:,0].sum()),
            graph_bins=int(graph_stats[:,:,0].sum()),injected_bins=int(inj_stats[:,:,0].sum()),
            collisions=int(delivered[:,:,:,0].sum()-combined[:,:,0].sum()),combined_bins=int(combined[:,:,0].sum()),
            graph_area_nS_ms=float(graph_stats[:,:,2].sum()),injected_area_nS_ms=float(inj_stats[:,:,2].sum()),
            raw_counts_exact_mismatches=exact(z['arrivals'][...,0],raw[...,0]),
            delivered_discrete_mismatches=exact(z['delivered'][...,[0,3,4,5]],delivered[...,[0,3,4,5]]),
            combined_discrete_mismatches=exact(z['stats'][...,[0,3,4,5]],combined[...,[0,3,4,5]]),
            arrivals=check_close(z['arrivals'],raw),delivered=check_close(z['delivered'],delivered),
            combined=check_close(z['stats'],combined))
        if not f.stem.startswith('fixed'):
            l=graph[2]==3
            lat=build_moments(*(a[l] for a in graph),start,stop,dt)
            terminal=np.array([lat[:,:,1].sum(),lat[:,:,1].sum(),lat[:,:,2].sum()])
            ref['terminal']=check_close(list(meta['terminal_window'].values()),terminal)
        np.savez_compressed(dest/(f.stem+'-independent.npz'),arrivals=raw,delivered=delivered,combined=combined)
    return ref
net=NeuralCircuit(seed=20261219,structure_seed=20261219)
edges=net.edges.copy()
groups={p:net.population_gids(p) for p in net.population_names}
n=len(net.cells)
net.close()
topo=sha(edges[:,[0,1,2,4]].astype('<i4').tobytes())
path_info=[]
for p in data['scaffold_paths'].values():
    _,_,_,_,delay,w,U,rec,fac,x0=p
    path_info.append((w,delay,U,rec,fac,x0))
for p in data['new_paths'].values():
    _,_,_,_,delay,w,_=p
    path_info.append((w,delay,0,0,0,1))
decay=np.zeros((n,3))
for pop,ids in groups.items():decay[ids]=data['populations'][pop][8:11]
edge_groups=[[] for _ in range(n)]
for arr in np.split(edges,1+np.where(np.any(np.diff(edges[:,[0,2]],axis=0),axis=1))[0]):
    assert np.all(arr[:,4]==arr[0,4])
    edge_groups[int(arr[0,0])].append((int(arr[0,2]),arr[:,1].astype(int).tolist(),int(arr[0,4])))
results={}
for p in sorted(src.glob('*.npz')):
    results[p.stem]=audit(p)
    print(p.stem,json.dumps(results[p.stem]),flush=True)
    dump('offline_checks.json',results)
assert len(results)==15
assert all(v['mismatch']==0 for row in results.values() for v in row.values() if type(v) is dict)
assert all(v==0 for row in results.values() for k,v in row.items() if k.endswith('_mismatches'))
