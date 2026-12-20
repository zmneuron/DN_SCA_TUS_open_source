"""Independent offline verification of saved synthetic rasters and engineering summaries.

Only Python standard library and NumPy are used. This module never imports the model,
its solver, its metric implementations, or repository audit scripts.
"""
import csv, hashlib, json, math, os, platform, sys
from pathlib import Path
import numpy as np

CACHE=Path(os.environ['CASE_CACHE'])
OUT=Path(os.environ['CASE_EVIDENCE'])
SRC=Path(os.environ['CASE_SRC'])/'dn_sca_tus'/'full_network'
S0=20261219
LAT='Lat_E_L'
PC='purkinje_to_dn_excitatory_glutamatergic'
STATES=('DD','UD','DU','UU')
PORTS=('ex','in','slow')
sha=lambda data:hashlib.sha256(data).hexdigest()
read=lambda p:json.loads(Path(p).read_text())
def write(name,body):
    (OUT/name).write_text(json.dumps(body,sort_keys=True,indent=2,allow_nan=False)+'\n')
def table(name,rows):
    with (OUT/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
def tagged(seed,h):
    return f'{seed}-{round(h*10000)}'
def errors(x,y):
    return np.abs(x-y)/np.maximum(1.,np.abs(y))
def check(x,why):
    if not x:
        raise AssertionError(why)

params=read(SRC/'backend/neural_parameters.json')
manifest=read(SRC/'manifest_v2.json')
gr=read(CACHE/'graph.json')
groups={}; n=0
for p in manifest['populations']:
    gids=np.arange(n,n+p['count'])
    groups[p['name']]=gids
    check(np.array_equal(gids,gr['groups'][p['name']]),'gid mapping')
    n+=len(gids)
groups['total']=np.arange(n)
with np.load(CACHE/'graph.npz') as z:
    edges=z['edges']
    pop_index=z['ip']
    taus=z['params'][:,7:10]
topology=sha(edges[:,[0,1,2,4]].astype('<i4').tobytes())
check(topology==manifest['default_graph_sha256'],'address digest')
check(n==manifest['canonical_reduced_total_cells'] and len(edges)==manifest['dynamic_backend_edges'],'dimensions')
elig=np.ones((n,3),bool)
elig[np.r_[groups['Ia'],groups['Skin']]]=False
elig[:,2]=False
elig[groups[LAT],2]=True

# Re-read release parameters and delays from the unmodified numeric file.
paths=[]
def graph_checks():
    registry={**params['scaffold_paths'],**params['new_paths']}
    counts=[]
    with np.load(SRC/'backend/scaffold_edges.npz',allow_pickle=False) as z:
        for pid,(name,row) in enumerate(registry.items()):
            src,tgt,tag,port,delay,peak,*rest=row
            imported=name in params['scaffold_paths']
            idx=edges[edges[:,2]==pid]
            pre,post=idx[:,:2].T
            a,b=groups[src],groups[tgt]
            c=('EX','IN','SLOW','LATIN').index(port)
            check(np.isin(pre,a).all() and np.isin(post,b).all(),'address outside '+name)
            check(np.all(idx[:,3]==round(delay/.1)) and np.all(idx[:,4]==c),'port or delay '+name)
            check(np.all(taus[b,min(2,c) if c!=3 else 0]==params['populations'][tgt][8+(c%3)]),'alpha time '+name)
            if imported:
                keys=z[tag].astype(int)
                check(np.array_equal(np.sort((pre-a[0])*n+post-b[0]), np.sort(keys[:,0]*n+keys[:,1])),'pair '+name)
                U,rec,fac,x=rest
            else:
                U=rec=fac=0.; x=1.
                mask=rest[0]
                degree=np.full(len(b),tag)
                if mask=='left_flex':
                    degree[(pop_index[b,1]!=0)|(~np.isin(pop_index[b,2],[0,2]))]=0
                check(np.array_equal(np.bincount(post,minlength=n)[b],degree),'degree '+name)
                check(len(np.unique(pre*n+post))==len(pre) and np.all(pre!=post),'multapse '+name)
                if mask=='candidate_projection':
                    candidates=np.isin(groups[LAT],pre)
                    vector=np.zeros(n,dtype=np.uint8)
                    vector[groups[LAT]]=candidates
                    check(sha(vector.tobytes())==manifest['projection_mask_sha256'],'Lat identity')
                if mask=='LF':
                    check(np.all(pop_index[pre,1]==0),'LF mask')
                if mask in ('homonymous','limb'):
                    cols=slice(1,3 if mask=='homonymous' else 2)
                    check(np.array_equal(pop_index[pre,cols],pop_index[post,cols]),'limb mask')
            paths.append(dict(name=name,src=src,tgt=tgt,port=c%3,delay=delay,peak=peak,U=U,
                              rec=rec,fac=fac,x=x,pre=pre.copy(),post=post.copy()))
            counts.append(dict(pid=pid,name=name,pairs=len(pre),distinct_sources=len(np.unique(pre)),
                  distinct_targets=len(np.unique(post)),zero_peak=peak==0,origin='npz' if imported else 'engineered'))
    check(len(paths)==manifest['dynamic_backend_pathways'],'paths')
    table('pathways.csv',counts)

def load(key):
    with np.load(CACHE/(key+'.npz')) as z:
        ticks=z['tick'].astype('i8'); gids=z['gid'].astype('i8'); stats=z['stats']
    r=read(CACHE/(key+'.json'))
    check(sha(np.column_stack([ticks,gids]).astype('<i4').tobytes())==r['spike_sha256'],'raster '+key)
    check(sha(stats.astype('<f8').tobytes())==r['port_observation']['stats_sha256'],'stats '+key)
    check(len(ticks)==r['n_spikes'] and np.all(np.diff(ticks*n+gids)>0),'order or size '+key)
    check(r['graph']['topology_sha256']==topology and r['mode']=='MP','graph/mode '+key)
    return ticks,gids,stats,r

def trains(ticks,gids):
    order=np.argsort(gids,kind='stable')
    return np.split(ticks[order],np.cumsum(np.bincount(gids,minlength=n))[:-1])

def spike_endpoints(by_gid,h,start,end):
    # All h in the audit divide 100 ms exactly. Require both timestamps in (start,end].
    out={k:np.full(n,np.nan) for k in ['spike_count','firing_rate_hz','active_fraction','isi_cv','cv2',
                                         'long_pause_fraction','long_pause_time_fraction']}
    for gid,t in enumerate(by_gid):
        t=t[(t>start)&(t<=end)]
        out['spike_count'][gid]=len(t)
        out['active_fraction'][gid]=bool(len(t))
        out['firing_rate_hz'][gid]=1000.*len(t)/(h*(end-start))
        if len(t)<2: continue
        gaps=np.diff(t)
        if end-start>round(100/h):
            pause=gaps>round(100/h)
            out['long_pause_fraction'][gid]=pause.mean()
            out['long_pause_time_fraction'][gid]=gaps[pause].sum()/gaps.sum()
        if len(t)>=3:
            out['isi_cv'][gid]=np.std(gaps,ddof=1)/gaps.mean()
            out['cv2'][gid]=np.mean(np.abs(np.diff(gaps))/((gaps[:-1]+gaps[1:])*.5))
    return out

def releases(p,tt,h,weight):
    # Evolve residual resources *after* release per source; never per target.
    if not p['rec']:
        return np.full(len(tt),weight,dtype=float)
    arr=np.empty(len(tt))
    post=None
    for j,t in enumerate(tt):
        if post is None:
            avail=p['x']; use=.5
        else:
            dt=(int(t)-prev)*h
            avail=1-(1-post)*math.exp(-dt/p['rec'])
            use=p['U']+(1-p['U'])*use*math.exp(-dt/p['fac']) if p['fac'] else p['U']
        released=avail*use
        post=avail-released
        arr[j]=weight*released
        prev=int(t)
    return arr

def events(p,by_gid,h,end,weight):
    # Preserve coincident multapses. Expansion is independent of backend queues.
    pre=p['pre'];post=p['post']
    delay=round(p['delay']/h)
    sources,first,counts=np.unique(pre,return_index=True,return_counts=True)
    tparts=[];gparts=[];aparts=[]
    for source,offset,k in zip(sources,first,counts):
        t=by_gid[source]
        t=t[t<end-delay]
        if not len(t) or not weight: continue
        a=releases(p,t,h,weight)
        good=a>0
        if not good.any():continue
        tparts.append(np.repeat(t[good]+delay,k))
        gparts.append(np.tile(post[offset:offset+k],int(good.sum())))
        aparts.append(np.repeat(a[good],k))
    if not tparts:return (np.array([],dtype='i8'),)*2+(np.array([]),)
    return np.concatenate(tparts),np.concatenate(gparts),np.concatenate(aparts)

def area(t,a,h,start,end,tau):
    # Sum right-edge alpha samples directly, including pre-window tail contributions.
    x=np.arange(end+1)*h/tau
    remaining=np.r_[np.cumsum((h*x*np.exp(1-x))[::-1])[::-1],0.]
    return a*(remaining[np.maximum(0,start-t)+1]-remaining[end-t+1])

def rebuild(by_gid,r):
    h=r['dt_ms']
    start=round(r['port_observation']['start_ms']/h); end=round(r['duration_ms']/h)
    w=r['overrides']['pathways']
    arrivals=[[] for _ in PORTS]
    expected=np.zeros((n,3,7))
    carried=np.zeros((n,3))
    per_path={}
    term={}
    for p in paths:
        name=p['name']; component=p['port']; tau=params['populations'][p['tgt']][8+component]
        t,g,a=events(p,by_gid,h,end,w.get(name,p['peak']))
        if name=='Lat_to_VL':
            term=dict(native_arrived_peak_sum_nS=float(a.sum()),delivered_peak_sum_nS=float(a.sum()),
                      delivered_alpha_area_nS_ms=float(area(t,a,h,0,end,tau).sum()),
                      window_peak_nS=float(a[t>=start].sum()),window_area_nS_ms=float(area(t,a,h,start,end,tau).sum()),
                      window_carry_nS_ms=float(area(t[t<start],a[t<start],h,start,end,tau).sum()),
                      arrival_exact_start=int((t==start).sum()))
        per_path[name]=dict(positive_pairs=int((t>=start).sum()),prewindow_positive=int((t<start).sum()),
                            peak_nS=float(a[t>=start].sum()))
        if len(t):
            arrivals[component].append((t,g,a))
    # Synthetic pulse recipe in simulate.py has exactly 60 complete, grid-aligned onsets.
    if r['tus_gain_nS_per_pa']:
        on=np.arange(round(20/h),round(80/h))
        t=on[on%round(1/h)<round(.5/h)]+1
        a=500*r['tus_gain_nS_per_pa']*h/.5
        gids=groups[LAT]
        arrivals[0].append((np.repeat(t,len(gids)),np.tile(gids,len(t)),np.full(len(t)*len(gids),a)))
    metrics={}
    for j,key in enumerate(PORTS):
        if not arrivals[j]:
            arrivals[j].append((np.empty(0,dtype=int),np.empty(0,dtype=int),np.empty(0)))
        ts,gs,amps=(np.concatenate(v) for v in zip(*arrivals[j]))
        order=np.argsort(gs*end+ts)
        t,g,a=ts[order],gs[order],amps[order]
        first=np.flatnonzero(np.r_[True,(g[1:]!=g[:-1])|(t[1:]!=t[:-1])])
        if len(t):t,g,a=t[first],g[first],np.add.reduceat(a,first)
        sums=np.zeros(len(t))
        for tau in np.unique(taus[g,j]):
            idx=taus[g,j]==tau
            sums[idx]=area(t[idx],a[idx],h,start,end,tau)
        expected[:,j,2]=np.bincount(g,weights=sums,minlength=n)
        carried[:,j]=np.bincount(g[t<start],weights=sums[t<start],minlength=n)
        keep=t>=start
        t,g,a=t[keep],g[keep],a[keep]
        count=np.bincount(g,minlength=n)
        expected[:,j,0]=count
        expected[:,j,1]=np.bincount(g,weights=a,minlength=n)
        np.maximum.at(expected[:,j,3],g,t)
        np.maximum.at(expected[:,j,6],g,a)
        avg=np.full(n,np.nan); cv=np.full(n,np.nan)
        for gid,times in enumerate(np.split(t,np.cumsum(count)[:-1])):
            if len(times)<2:continue
            gap=np.diff(times)
            expected[gid,j,4]=gap.sum()
            expected[gid,j,5]=gap@gap
            avg[gid]=gap.mean()*h
            if len(gap)>=2:cv[gid]=np.std(gap,ddof=1)/gap.mean()
        peak=expected[:,j,1]; energy=expected[:,j,2]
        for k,values in dict(positive_bins=count,sum_peaks_nS=peak,area_nS_ms=energy,
                positive_bin_rate_hz=count*1000/((end-start)*h),
                mean_peak_per_positive_bin_nS=peak/np.where(count>0,count,np.nan),
                interval_mean_ms=avg,interval_cv=cv,clamp_proxy_pC=energy*[-.06,.02,-.06][j]).items():
            metrics[key+'_'+k]=np.where(elig[:,j],values,np.nan)
    return expected,metrics,term,carried,per_path

def avg(metric,array):
    if not array.size:return None
    return float(array.sum() if metric=='spike_count' else array.mean())
def calc(readouts):
    dd,ud,du,uu=(readouts[k] for k in STATES)
    return dict(delta_input=None if dd is None or ud is None else ud-dd,
                delta_intrinsic=None if dd is None or du is None else du-dd,
                delta_total=None if dd is None or uu is None else uu-dd,
                interaction=None if None in (dd,ud,du,uu) else (uu-du)-(ud-dd))
def contrast(by_state,reported,seed,h,output):
    maxerr=0.; nvalues=missing=0
    def verify(exp,actual):
        nonlocal maxerr,nvalues,missing
        nvalues+=1
        if exp is None or actual is None:
            check(exp is actual,'undefined handling')
            missing+=1
        else:
            err=abs(exp-actual)/max(1.,abs(exp))
            maxerr=max(maxerr,err)
            check(err<1e-8,f'contrast {exp} vs {actual}')
    for pop,idx in groups.items():
        for metric in by_state['DD']:
            arrays={s:by_state[s][metric][idx] for s in STATES}
            subset=np.all(np.isfinite(np.stack(list(arrays.values()))),axis=0)
            for mode in ('all','common'):
                values={s:x[subset if mode=='common' else np.isfinite(x)] for s,x in arrays.items()}
                readouts={s:avg(metric,x) for s,x in values.items()}
                obs=reported['decompositions'][pop][metric][mode]
                if mode=='common':
                    check(obs['n']==int(subset.sum()) and obs['gid_sha256']==sha(idx[subset].astype('<i4').tobytes()),'common roster')
                else:
                    check(obs['n']=={s:len(x) for s,x in values.items()},'available counts')
                for s,v in readouts.items():verify(v,obs['readouts'][s])
                delta=calc(readouts)
                for k,v in delta.items(): verify(v,obs[k])
                if pop in (LAT,'VL_R','total','PC_L') and metric in (
                        'spike_count','firing_rate_hz','isi_cv','cv2','long_pause_fraction','long_pause_time_fraction',
                        'ex_positive_bin_rate_hz','in_positive_bin_rate_hz','in_interval_cv','in_sum_peaks_nS',
                        'ex_area_nS_ms','in_area_nS_ms','slow_area_nS_ms'):
                    output.append(dict(seed=seed,dt_ms=h,population=pop,metric=metric,subset=mode,
                        **{'n_'+s:len(x) for s,x in values.items()},**readouts,**delta))
    return dict(seed=seed,dt_ms=h,compared=nvalues,undefined=missing,max_scaled_error=maxerr)

def verify_case(key,seed,h):
    print('offline',key,flush=True)
    t,g,observed,r=load(key)
    check(seed==r['seed'] and h==r['dt_ms'] and r['animal_count']==0 and r['biological_validation'] is False,'metadata')
    start=round(r['port_observation']['start_ms']/h); end=round(r['duration_ms']/h)
    by=trains(t,g)
    expected,metrics,term,carried,per_path=rebuild(by,r)
    metrics.update(spike_endpoints(by,h,start,end))
    te=max(abs(term[k]-v)/max(1.,abs(v)) for k,v in r['terminal_dose'].items())
    exact=bool(np.array_equal(observed[:,:,[0,3,4,5]],expected[:,:,[0,3,4,5]]))
    err=float(np.max(errors(expected,observed)))
    check(err<1e-8 and exact and te<1e-8,'port or terminal mismatch '+key)
    lat=groups[LAT]
    row=dict(case=key,seed=seed,dt_ms=h,start_ms=start*h,stop_ms=end*h,spikes=len(t),
        raster_sha256=r['spike_sha256'],ports_sha256=r['port_observation']['stats_sha256'],
        effective_cells_sha256=r['graph']['effective_cells_sha256'],
        effective_synapses_sha256=r['graph']['effective_synapses_sha256'],port_integer_equal=exact,
        max_scaled_port_error=err,max_scaled_terminal_error=te,**term,
        lat_full_spikes=int(np.isin(g,lat).sum()),lat_window_spikes=int(metrics['spike_count'][lat].sum()),
        lat_in_window_mean_area_nS_ms=float(expected[lat,1,2].mean()),
        lat_in_pre_window_tail_nS_ms=float(carried[lat,1].mean()),
        lat_in_window_positive_pairs=sum(per_path[p['name']]['positive_pairs'] for p in paths if p['tgt']==LAT and p['port']==1),
        lat_in_window_merged_bins=int(expected[lat,1,0].sum()))
    return row,metrics,per_path,r

def physical_pulse(h,case,r):
    gain=r['tus_gain_nS_per_pa']
    width=round(.5/h)
    positions=np.array([round(ms/h)+i for ms in range(20,80) for i in range(1,width+1)])
    size=500*gain*h/.5
    schedule=r['exposure_delivery']
    import struct
    body=b''.join(struct.pack('<qd',int(pos),size) for pos in positions) if gain else b''
    check(sha(body)==schedule['tick_peak_sha256'],'tick & amplitude recipe')
    check(schedule['on_ms']==30 and not schedule['pending_events_per_cell'],'pulse support')
    total=size*len(positions)
    check(abs(schedule['integrated_peak_sum_nS_per_cell']-total)<=1e-14*abs(total),'per-cell sum')
    return dict(drive=case,gain_nS_per_pa=gain,physical_on_ms=30.,target_count=schedule['scheduled_target_count'],
         peak_sum_per_cell_nS=total,events_per_cell=schedule['scheduled_events_per_cell'],
         first_ms=positions[0]*h if gain else None,last_ms=positions[-1]*h if gain else None,
         centroid_ms=positions.mean()*h if gain else None,
         scheduled_sha256=schedule['scheduled_spatial_tick_peak_sha256'])

def main():
    graph_checks()
    findings=[]; checks=[]; curve=[]; terminal=[]; pulse=[]; hash_control={}
    for seed in (S0,S0+1,S0+2):
        for h in ((.1,.05,.025,.0125) if seed==S0 else (.1,.05,.025)):
            t=tagged(seed,h)
            reported=read(CACHE/(t+'-exchange.json'))
            values={}; rows={}; sources={}
            for s in STATES:
                row,values[s],sources[s],r=verify_case(t+'-'+s,seed,h)
                check(reported['state_receipts'][s]==r,'state receipt drift')
                check(r['overrides']['pathways']=={PC:1.1 if s[0]=='D' else .9} and
                      r['overrides']['intrinsic']=={LAT:{'bias_pA':185. if s[1]=='D' else 190.}},'axis values')
                check(r['exposure_delivery']['status']=='sham' and r['command_clock']['sampling']=='constant_zero'
                      and r['waveform_drive'] is None and r['port_observation']['start_ms']==100.,'external settings')
                check(r['graph']['effective_cells_sha256']==hash_control.setdefault(('cells',seed,s[1]),
                    r['graph']['effective_cells_sha256']),'within seed identity')
                check(r['graph']['effective_synapses_sha256']==hash_control.setdefault(('paths',s[0]),
                    r['graph']['effective_synapses_sha256']),'path identity')
                rows[s]=row; findings.append(row)
            for metric in ('native_arrived_peak_sum_nS','window_peak_nS','delivered_alpha_area_nS_ms','window_area_nS_ms',
                           'lat_full_spikes','lat_window_spikes'):
                a={s:rows[s][metric] for s in STATES}
                terminal.append(dict(seed=seed,dt_ms=h,metric=metric,**a,**calc(a)))
            if seed==S0 and h==.1:
                write('path_history_0p1.json',sources)
            checks.append(contrast(values,reported,seed,h,curve))
    for h in (.1,.05,.025):
        for case in ('zero','tiny','standard'):
            key=tagged(S0,h)+'-'+case
            row,metrics,sources,r=verify_case(key,S0,h)
            findings.append(row)
            vals=read(CACHE/(key+'-ports.json'))
            for metric,x in metrics.items():
                y=x[groups[LAT]]
                v=avg(metric,y[np.isfinite(y)])
                check((v is None and vals[metric] is None) or (
                    v is not None and vals[metric] is not None and abs(vals[metric]-v)<=1e-8*max(1.,abs(v))),'pulse readout')
            pulse.append(dict(seed=S0,dt_ms=h,**physical_pulse(h,case,r),
                spike_sha256=row['raster_sha256'],lat_window_spikes=row['lat_window_spikes'],
                **{k:vals[k] for k in ('firing_rate_hz','ex_positive_bin_rate_hz','ex_interval_cv',
                   'ex_sum_peaks_nS','ex_mean_peak_per_positive_bin_nS','ex_area_nS_ms')},
                endogenous_ex_positive_pairs=sum(sources[p['name']]['positive_pairs'] for p in paths
                   if p['tgt']==LAT and p['port']==0)))
    for ex in (.5,1.):
        row,metrics,src,r=verify_case('repeat'+str(ex),S0,.1)
        findings.append(row)
        ref=read(CACHE/'20261219-1000-standard.json')
        check(ref['spike_sha256']==r['spike_sha256'] and ref['terminal_dose']==r['terminal_dose'] and
            ref['port_observation']==r['port_observation'] and ref['exposure_delivery']['tick_peak_sha256']==r['exposure_delivery']['tick_peak_sha256'],
            'repeat/invariance')
    table('verification.csv',findings)
    table('exchange.csv',curve)
    table('terminal_windows.csv',terminal)
    table('pulses.csv',pulse)
    write('checks.json',dict(commit='db8fef56206967fb6f21d28b80a44100e3791c32',
        manifest_version=manifest['version'],python=sys.version.split()[0],numpy=np.__version__,machine=platform.machine(),
        native_kernel_sha256=sha((SRC/'backend/neural_kernel.c').read_bytes()),
        manifest_sha256=sha((SRC/'manifest_v2.json').read_bytes()),
        params_sha256=sha((SRC/'backend/neural_parameters.json').read_bytes()),
        pairs_sha256=sha((SRC/'backend/scaffold_edges.npz').read_bytes()),
        n_cells=n,n_pairs=len(edges),n_paths=len(paths),topology_sha256=topology,
        n_simulations=len(findings),total_port_scalars=n*3*7*len(findings),
        all_port_bin_counts_last_ticks_and_gap_moments_exact=all(x['port_integer_equal'] for x in findings),
        max_scaled_port_error=max(x['max_scaled_port_error'] for x in findings),
        max_scaled_terminal_error=max(x['max_scaled_terminal_error'] for x in findings),
        exchange_checks=checks,n_contrast_scalars=sum(x['compared'] for x in checks),
        n_null_contrast_scalars=sum(x['undefined'] for x in checks),
        max_scaled_contrast_error=max(x['max_scaled_error'] for x in checks),
        within_seed_axis_and_cross_dt_identity=True,
        unique_cell_tables=len({v for k,v in hash_control.items() if k[0]=='cells'}),
        unique_synapse_tables=len({v for k,v in hash_control.items() if k[0]=='paths'}),
        same_step_rerun_and_exchange_change_equal=True,animal_count=0,biological_validation=False))
if __name__=='__main__': main()
