"""Independent read-only event verification.  Runs without any project imports."""
from pathlib import Path
import argparse,csv,hashlib,io,json,math,statistics,subprocess,sys
from fractions import Fraction
from itertools import combinations
from collections import defaultdict
import numpy as np

parser=argparse.ArgumentParser()
parser.add_argument('output',type=Path)
parser.add_argument('--repo',default='/root/work/DN_SCA_TUS_full_network_rebuild')
arg=parser.parse_args()
out=arg.output
out.mkdir(exist_ok=False)
ref='2a09e0781054ea5f7f103a65a3360d1abfc787b6'
root='research/full_network_rebuild_20261219/'
cycle=root+'cycle_13/'
grid=cycle+'route_grid_01/'
delay=cycle+'route_delay_01/'
old=root+'cycle_02/lat_v2/'
model='src/dn_sca_tus/full_network/'
digest=lambda blob:hashlib.sha256(blob).hexdigest()
ahash=lambda array:digest(array.astype('<i4',copy=False).tobytes())
files,checks,rows={},[],defaultdict(list)
def save(name,data):
    if not data: return
    with open(out/(name+'.csv'),'w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)
def ck(ctx,name,state):
    checks.append(dict(context=ctx,check=name,ok=bool(state)))
    if not state:
        save('failed_checks',checks)
        raise AssertionError((ctx,name))
def read(path,expected=None):
    raw=subprocess.check_output(['git','-C',arg.repo,'show',ref+':'+path])
    files[path]={'bytes':len(raw),'sha256':digest(raw)}
    if expected is not None:
        ck(path,'digest_and_length',files[path]==expected if isinstance(expected,dict) else expected==digest(raw))
    return raw
def obj(*a):return json.loads(read(*a))
def array(*a):return np.load(io.BytesIO(read(*a)),allow_pickle=False)
gindex=obj(grid+'sha256.json')
design=obj(grid+'design.json',gindex['design.json'])
src=design['source_sha256']
def index(prefix):
    return obj(prefix+'sha256.json',src[prefix+'sha256.json'])
dindex=index(delay)
oindex=index(old)
pr=cycle+'route_grid_protocol.md'
raw=read(pr,src[pr])
ck('design','protocol_matches',raw==(Path(__file__).parent/'original_protocol.md').read_bytes())
manifest=model+'manifest_v2.json'
m=obj(manifest,src[manifest])
ranges={}; N=0
for group in m['populations']:
    ranges[group['name']]=range(N,N+group['count'])
    N+=group['count']
lat=ranges['Lat_E_L']; vl=ranges['VL_R']
ck('topology','manifest',len(ranges)==22 and N==2576 and lat==range(1582,1807) and vl==range(2096,2160))
with array(delay+'reachability.npz',dindex['reachability.npz']) as f:
    edges=f['edges']; peaks=f['peak_nS']
ck('topology','source_destination_path_port',edges.shape==(70876,5) and ahash(edges[:,[0,1,2,4]])==m['default_graph_sha256'])
proj=edges[edges[:,4]==3]
deg=np.bincount(proj[:,0],minlength=N)
ck('topology','projection',len(proj)==768 and np.count_nonzero(deg)==64 and set(proj[:,0])<=set(lat) and set(proj[:,1])==set(vl) and np.all(proj[:,3]==30) and np.all(peaks[proj[:,2]]==1))
solvers=['euler','exponential_midpoint']
steps=[100,50,25]
cells=[(s,h) for s in solvers for h in steps]
arms=['sham','direct','mf']
pairs=[('direct','sham'),('mf','sham'),('direct','mf')]
windows=dict(full=2000000,tail=2120500)
target=dict(sham=None,direct='Lat_E_L',mf='MF_L')
route=dict(sham='sham',direct='direct_lcn',mf='sensory_auditory')
ck('design','roster',len(design['rows'])==18 and {(v['solver'],v['step_us'],v['arm']) for v in design['rows']}=={(s,h,a) for s,h in cells for a in arms})
history,vals,totals,shas={},{},{},set()
def check_native(z,j,arm,h,tag):
    desired=np.asarray(ranges.get(target[arm],[]),dtype=np.int32)
    times=np.r_[2020000//h+1:2080000//h+1,2100000//h+1:2160000//h+1] if arm!='sham' else np.empty(0,dtype=int)
    n=len(times)*len(desired)
    ck(tag,'call_serial',np.array_equal(z['call_serial'],np.arange(1,n+1)))
    ck(tag,'call_tick_gid',np.array_equal(z['call_tick'],np.repeat(times,len(desired))) and np.array_equal(z['call_gid'],np.tile(desired,len(times))))
    ck(tag,'call_port_peak',np.array_equal(z['call_port'],np.zeros(n)) and z['call_peak'].shape==(n,) and np.all(np.abs(z['call_peak']-0.005*h/500)<=1e-10))
    ex=j['exposure_delivery']
    ck(tag,'declared_gate',ex['scheduled_events_per_cell']==len(times) and ex['active_blocks']==(240 if n else 0) and ex['native_injection_count']==n and ex['target_population']==target[arm] and ex['pending_events_per_cell']==0)
    ck(tag,'native_clock',j['command_clock']['sampling']=='constant_zero' and j['command_clock']['provider_calls']==0 and j['command_clock']['expanded_sha256']==digest(bytes(29*8*(2180000//h))))
    ck(tag,'euler_guard_or_midpoint',j['numerics']['membrane_solver']==solver and j['numerics']['dt_ms']==h/1000 and j['numerics']['euler_guard']==(solver=='euler') and (solver!='euler' or (j['numerics']['updates_over_one']==0 and j['numerics']['max_hG_over_C']<=1)))
    o=j['port_observation']; ss=o['source_split']
    for k,expected in [('stats',o['stats_sha256']),('arrivals',ss['arrivals_sha256']),('delivered',ss['delivered_sha256'])]:
        ck(tag,k+'_digest',digest(z[k].tobytes())==expected)
    expected_injected=np.zeros((N,4))
    expected_injected[desired,0]=np.count_nonzero((times>=2120500//h)&(times<2180000//h))
    ck(tag,'tail_injected_by_address',np.array_equal(z['arrivals'][1,:,:,0],expected_injected) and np.max(np.abs(z['arrivals'][1,:,:,1]-expected_injected*.005*h/500))<=1e-10)
    return z['arrivals'][0,:,3,:],n
def cv_times(times):
    gaps=[y-x for x,y in zip(times,times[1:])]
    n=len(gaps); q=sum(gaps)
    cv=math.sqrt(n*(n*sum(t*t for t in gaps)-q*q)/(n-1))/q
    cv2=float(sum(Fraction(2*abs(a-b),a+b) for a,b in zip(gaps,gaps[1:]))/(n-1))
    x=np.diff(times).astype(np.float64)
    return cv,cv2,abs(cv-statistics.stdev(gaps)/statistics.mean(gaps)),abs(cv2-np.mean(np.abs(np.diff(x))*2/(x[1:]+x[:-1])))
for item in design['rows']:
    tag,solver,h,arm,source=(item[k] for k in ('tag','solver','step_us','arm','source'))
    archived=solver=='euler' and arm=='sham' and h!=100
    native=not archived
    ck(tag,'tag',tag==f'{solver}_{h:03d}_{arm}')
    if archived:
        name=f'intact_rest_20261219_{h/1000}_5000'
        ck(tag,'legacy_selection',root+source==old+name+'.npz')
        record=obj(old+name+'.json',oindex[name+'.json'])
        ck(tag,'old_intact',record['key']=='intact' and record['driven']==False)
        j=record['receipt']
        with array(old+name+'.npz',oindex[name+'.npz']) as z: ev=z['events']
        native_arr=ncall=None
    else:
        reused=solver=='euler' and h==100
        prefix,ix,sub=(delay,dindex,'100_'+arm+'/') if reused else (grid,gindex,tag+'/')
        ck(tag,'native_selection',root+source+'/'==prefix+sub if reused else source is None)
        unit=obj(prefix+sub+'sha256.json',ix[sub+'sha256.json'])
        ck(tag,'nested_index',all(ix[sub+k]==unit[k] for k in ['raw.npz','receipt.json']))
        j=obj(prefix+sub+'receipt.json',unit['receipt.json'])
        with array(prefix+sub+'raw.npz',unit['raw.npz']) as z:
            ev=z['events']; native_arr,ncall=check_native(z,j,arm,h,tag)
    dur=5000 if archived else 2180
    g=j['graph']; ov=j['overrides']
    ck(tag,'protocol',j['duration_ms']==dur and j['seed']==g['structure_seed']==20261219 and j['exchange_ms']==0.5 and j['dt_ms']==h/1000 and j['mode']=='MP' and j['animal_count']==0 and j['biological_validation']==False)
    ck(tag,'neutral_no_parameter_override',j['disease_profile']=='SCA_unspecified' and j['disease_status']=='unparameterized_neutral' and not ov['pathways'] and not ov['intrinsic'] and ov['profile_name']==('diagnostic_intact' if archived else None))
    ck(tag,'no_external_commands',j['external_input_sha256']==digest(bytes(dur*2*29*8)))
    ck(tag,'condition',j['condition']==('D_sham' if arm=='sham' else 'D_TUS') and j['tus_route']==route[arm] and j['tus_gain_nS_per_pa']==(0.0 if arm=='sham' else 1e-5) and j['tus_active_blocks']==(0 if arm=='sham' else 240))
    ck(tag,'same_graph',g['verified'] and g['topology_sha256']==m['default_graph_sha256'])
    shas.add((g['effective_cells_sha256'],g['effective_synapses_sha256'],g['manifest_scaffold_sha256']))
    ck(tag,'full_raw_hash',ev.dtype==np.dtype('<i4') and ev.shape==(j['n_spikes'],2) and ahash(ev)==j['spike_sha256'])
    t,ids=ev.astype(np.int64).T
    ck(tag,'valid_order',1<=t.min()<=t.max()<=dur*1000//h and 0<=ids.min()<=ids.max()<N and np.all(np.diff(t*N+ids)>0))
    allcounts=np.bincount(ids,minlength=N)
    ck(tag,'full_raw_denominators',{pop:int(allcounts[r.start:r.stop].sum()) for pop,r in ranges.items()}==j['population_spike_counts'])
    ev=ev[t<=2180000//h]
    if solver=='euler' and arm=='sham':
        ck(tag,'legacy_2180_prefix',ahash(ev)==design['historical_prefixes'][str(h)])
    t,ids=ev.T; hist=ev[t<=2020000//h]
    history[solver,h,arm]=hist
    rows['sources'].append(dict(tag=tag,source=item['source'] or 'grid',native=native,solver_in_receipt=(j.get('numerics') or {}).get('membrane_solver'),duration_ms=dur,full_events=j['n_spikes'],full_hash=j['spike_sha256'],events2180=len(ev),hash2180=ahash(ev),events2020=len(hist),hash2020=ahash(hist),cell_hash=g['effective_cells_sha256'],synapse_hash=g['effective_synapses_sha256'],command_hash=j['external_input_sha256'],calls=ncall,euler_guard=(j.get('numerics') or {}).get('euler_guard'),maximum_hG_over_C=(j.get('numerics') or {}).get('max_hG_over_C')))
    L=(ids>=lat.start)&(ids<lat.stop)
    train={gid:[] for gid in lat}
    for tick,gid in ev[L].tolist():train[gid].append(tick)
    for win,start in windows.items():
        a,b,lag=start//h,2180000//h,3000//h
        counts=np.bincount(ids[(t>a)&(t<=b)],minlength=N)
        for pop,r in ranges.items():
            n=counts[r.start:r.stop]
            rows['all_populations'].append(dict(tag=tag,window=win,population=pop,total=len(n),active=int(sum(n>0)),ge3=int(sum(n>=3)),spikes=int(sum(n))))
        values={}; err1=err2=0.
        for gid in lat:
            x=[k for k in train[gid] if a<k<=b]
            if counts[gid]!=len(x):raise ValueError('Per-GID count mismatch')
            cv=cv2=None
            if len(x)>=3:
                cv,cv2,e1,e2=cv_times(x); values[gid]=(cv,cv2)
                err1=max(err1,e1);err2=max(err2,e2)
            rows['individual_lat'].append(dict(tag=tag,window=win,gid=gid,spikes=len(x),outdegree=deg[gid],cv=cv,cv2=cv2))
        ck(tag,'cv_cv2_'+win,max(err1,err2)<=1e-10)
        vals[solver,h,arm,win]=values
        G=int(counts@deg)
        I=int(deg[ids[(t<=a)&(a<=t+lag)&(t+lag<b)]].sum())
        O=int(deg[ids[(a<t)&(t<=b)&(t+lag>=b)]].sum())
        A=int(deg[ids[(a<=t+lag)&(t+lag<b)]].sum())
        by_target=np.zeros(N,dtype=np.int64)
        for pre,post,path,lag100,port in proj.tolist():
            by_target[post]+=sum(start<=k*h+lag100*100<2180000 for k in train[pre])
        ck(tag,'contact_balance_'+win,int(by_target.sum())==A==G+I-O)
        per_source=[]
        for gid in lat:
            degree=int(deg[gid])
            generated=int(degree*counts[gid])
            incoming=degree*sum(k*h<=start and start<=k*h+3000<2180000 for k in train[gid])
            pending=degree*sum(start<k*h<=2180000 and k*h+3000>=2180000 for k in train[gid])
            arrivals=degree*sum(start<=k*h+3000<2180000 for k in train[gid])
            per_source.append((generated,incoming,pending,arrivals))
            rows['by_source'].append(dict(tag=tag,window=win,gid=gid,n_spikes=int(counts[gid]),degree=degree,generated=generated,incoming=incoming,pending=pending,arrived=arrivals))
        ck(tag,'source_identity_'+win,np.array_equal(np.sum(per_source,axis=0),[G,I,O,A]) and all(g+i-o==ar for g,i,o,ar in per_source))
        gt=int(deg[ids[t+lag==a]].sum())
        if native and win=='tail':
            p=j['terminal_projection']; pw=p['window']
            ck(tag,'native_latin',np.all(native_arr==by_target[:,None]) and p['delay_ticks']==lag and pw['arrived_contacts']==A and p['pending_contacts']==O and pw['contacts_at_start']==gt)
            ck(tag,'native_0_to_2180',p['emitted_contacts']==int(deg[ids].sum()) and p['full']['arrived_contacts']==int(deg[ids[t+lag<b]].sum()))
        totals[solver,h,arm,win]=dict(lat=int(sum(counts[lat.start:lat.stop])),vl=int(sum(counts[vl.start:vl.stop])),generated=G,inflow=I,pending=O,arrived=A)
        rows['arm_windows'].append(dict(tag=tag,window=win,**totals[solver,h,arm,win],n_lat=len(lat),n_estimable=len(values),native_tail=int(native_arr[:,0].sum()) if native and win=='tail' else None,arrive_at_start=gt,err_cv=err1,err_cv2=err2))
ck('all','equal_graph_effective_hashes',len(shas)==1)
for s,h in cells:
    for arm in arms[1:]:
        ck(f'{s}_{h}_{arm}','pre2020_exact_rows',np.array_equal(history[s,h,arm],history[s,h,'sham']))
def flush():
    for name,dd in rows.items():save(name,dd)
    save('checks',checks)
    with open(out/'read_files.json','w') as f:json.dump(dict(ref=ref,files=files),f,indent=2,sort_keys=True)
flush()
def avg(seq):
    seq=list(seq)
    return math.fsum(seq)/len(seq) if seq else None
def sign(x):return None if x is None else int(x>0)-int(x<0)
def gids(seq):return ' '.join(str(x) for x in sorted(seq))
def ccode(c):return f'{c[0]}_{c[1]:03d}'
def lcomp(c,l,r,w,m,S):
    xx,yy=(vals[c+(a,w)] for a in (l,r))
    d={k:xx[k][m]-yy[k][m] for k in sorted(S)}
    return avg(xx[k][m] for k in sorted(S)),avg(yy[k][m] for k in sorted(S)),avg(d.values()),d
def unroll(a,b):
    return None if a is None or b is None else a-b
def criterion(*tests):
    if any(x is None for x in tests):return 'NA'
    return 'pass' if all(x>0 for x in tests) else 'fail'
panel=defaultdict(dict); names=['cv','cv2']
for left,right in pairs:
    pair=left+'-'+right
    sw={(c,w):set(vals[c+(left,w)])&set(vals[c+(right,w)]) for c in cells for w in windows}
    both={c:set.intersection(*(sw[c,w] for w in windows)) for c in cells}
    fixed=set.intersection(*both.values())
    no_old=[c for c in cells if c[0]!='euler' or c[1]==100]
    fixed4=set.intersection(*(both[c] for c in no_old))
    fresh=[c for c in cells if c[0]!='euler']
    fixed3=set.intersection(*(both[c] for c in fresh))
    if pair=='mf-sham':
        for gid in lat:
            for c in cells:
                missing=' '.join(a+'_'+w for a in [left,right] for w in windows if gid not in vals[c+(a,w)])
                rows['mf_membership'].append(dict(cell=ccode(c),gid=gid,passes=gid in both[c],missing=missing,passes_new3=gid in fixed3,passes_native4=gid in fixed4,passes_all6=gid in fixed))
                ck(ccode(c),f'eligibility_{gid}',(gid in both[c])==bool(not missing))
        for n in range(1,7):
            for sub in combinations(cells,n):
                common=set.intersection(*(both[c] for c in sub))
                subname=' '.join(ccode(c) for c in sub)
                for c in sub:
                    rr=dict(subset=subname,n_cells=n,includes_archive=bool(set(sub)-set(no_old)),all_midpoint=set(sub)<=set(fresh),cell=ccode(c),n=len(common),gids=gids(common))
                    for w in windows:
                        for i,metric in enumerate(names):
                            rr[w+'_'+metric]=lcomp(c,left,right,w,i,common)[2]
                    rr['result']=criterion(rr['full_cv'],-rr['tail_cv'] if common else None)
                    rows['mf_all_subsets'].append(rr)
        for prior,now,name in [(fixed3,fixed4,'new3_to_native4'),(fixed4,fixed,'native4_to_all6')]:
            for c in fresh:
                for w in windows:
                    for i,metric in enumerate(names):
                        d0,d1,dextra=[lcomp(c,left,right,w,i,K)[2] for K in (prior,now,prior-now)]
                        rows['mf_nested'].append(dict(cell=ccode(c),window=w,metric=metric,transition=name,n_before=len(prior),n_after=len(now),n_excluded=len(prior-now),old=d0,new=d1,removed_mean=dextra,excluded=gids(prior-now)))
    for c in cells:
        x=panel[c]; S=both[c]
        for w in windows:
            alone=sw[c,w]
            for field,y in totals[c+(left,w)].items():
                x[pair+'_'+w+'_'+field]=y-totals[c+(right,w)][field]
            by_scope={'window':alone,'both':S,'fixed6':fixed}
            if c in no_old:by_scope['native4']=fixed4
            if c in fresh:by_scope['new3']=fixed3
            for scope,Q in by_scope.items():
                key=pair+'_'+w+'_'+scope
                x[key+'_n']=len(Q)
                z=dict(cell=ccode(c),pair=pair,window=w,scope=scope,n=len(Q),gid_hash=ahash(np.array(sorted(Q),dtype='<i4')),gids=gids(Q))
                for i,metric in enumerate(names):
                    vlft,vrgt,delta,dm=lcomp(c,left,right,w,i,Q)
                    z[metric+'_left']=vlft; z[metric+'_right']=vrgt; z[metric+'_diff']=delta
                    x[key+'_'+metric]=delta
                    ck(key+'_'+ccode(c),metric+'_paired',not Q or abs(vlft-vrgt-delta)<1e-10)
                    if scope in ('both','fixed6') and len(Q)>1:
                        loo={k:avg(b for t,b in dm.items() if t!=k) for k in dm}
                        change=[k for k,d in loo.items() if sign(d)!=sign(delta)]
                        rows['leave_one_out'].append(dict(cell=ccode(c),pair=pair,window=w,metric=metric,scope=scope,n=len(Q),delta=delta,loo_min=min(loo.values()),loo_max=max(loo.values()),n_flip=len(change),gids_flip=gids(change)))
                rows['paired'].append(z)
            for i,metric in enumerate(names):
                dS=lcomp(c,left,right,w,i,S)[2]
                dC=lcomp(c,left,right,w,i,fixed)[2]
                dE=lcomp(c,left,right,w,i,S-fixed)[2]
                extra=((dE-dC)*len(S-fixed)/len(S) if S-fixed else 0) if fixed else None
                ck(ccode(c),pair+'_'+w+'_'+metric+'_composition',not fixed or abs(dS-dC-extra)<=1e-10)
                rows['composition'].append(dict(cell=ccode(c),pair=pair,window=w,metric=metric,n_local=len(S),n_fixed=len(fixed),n_extra=len(S-fixed),local=dS,fixed=dC,extra_mean=dE,shift=extra,sign_change=sign(dC)!=sign(dS) if fixed else None,extra_gids=gids(S-fixed)))
                for gid,v in lcomp(c,left,right,w,i,S)[3].items():
                    rows['contribution'].append(dict(cell=ccode(c),pair=pair,window=w,metric=metric,gid=gid,common6=gid in fixed,diff=v,local_contribution=v/len(S),fixed_contribution=v/len(fixed) if gid in fixed else None,extra_vs_fixed_contribution=(v-dC)/len(S) if gid not in fixed and fixed else None))
    comparisons=[((s,h1),(s,h2)) for s in solvers for h1,h2 in zip(steps,steps[1:])]+[((solvers[0],h),(solvers[1],h)) for h in steps]
    for a,b in comparisons:
        U=both[a]; V=both[b]; J=U&V
        for w in windows:
            for i,metric in enumerate(names):
                def contrast(c,Q):return lcomp(c,left,right,w,i,Q)[2]
                d0,d1,p0,p1=contrast(a,U),contrast(b,V),contrast(a,J),contrast(b,J)
                exit_shift=unroll(p0,d0); within=unroll(p1,p0); entry_shift=unroll(d1,p1)
                ck(pair,w+'_'+metric+'_entry_exit',not J or abs(d1-d0-exit_shift-within-entry_shift)<1e-10)
                rows['entry_exit'].append(dict(cell1=ccode(a),cell2=ccode(b),pair=pair,window=w,metric=metric,n_exit=len(U-V),n_common=len(J),n_entry=len(V-U),local1=d0,local2=d1,common1=p0,common2=p1,exit_shift=exit_shift,within_shift=within,entry_shift=entry_shift,net=unroll(d1,d0),local_sign_change=sign(d0)!=sign(d1),common_sign_change=sign(p0)!=sign(p1) if J else None,exit_gids=gids(U-V),entry_gids=gids(V-U),common_gids=gids(J)))
for c in cells:
    x=panel[c]
    rows['grid'].append(dict(cell=ccode(c),**{k:v for k,v in x.items() if 'native4' not in k and 'new3' not in k}))
    d1=x['direct-sham_full_lat']; d2=x['direct-sham_tail_lat']; d3=x['direct-sham_tail_arrived']
    item=dict(cell=ccode(c),direct_full=d1,direct_tail=d2,direct_arrival=d3,direct_result=criterion(d1,-d2,d3))
    for scope in ['both','fixed6','native4','new3']:
        y,z=[x.get('mf-sham_'+w+'_'+scope+'_cv') for w in windows]
        item.update({scope+'_n':x.get('mf-sham_tail_'+scope+'_n'),scope+'_full_cv':y,scope+'_tail_cv':z,scope+'_result':criterion(y,-z if z is not None else None)})
    rows['directions'].append(item)
    print(item)
for k in panel[cells[0]]:
    if 'native4' in k or 'new3' in k: continue
    for s in solvers:
        y,z,v=[panel[s,h][k] for h in steps]
        da=abs(z-y) if None not in (z,y) else None
        db=abs(v-z) if None not in (v,z) else None
        rows['successive_halves'].append(dict(solver=s,metric=k,at100=y,at050=z,at025=v,jump100_050=da,jump050_025=db,strictly_smaller=db<da if None not in (db,da) else None))
    for h in steps:
        y,z=[panel[s,h][k] for s in solvers]
        rows['same_step'].append(dict(step_us=h,metric=k,euler=y,midpoint=z,midpoint_minus_euler=unroll(z,y)))
flush()
