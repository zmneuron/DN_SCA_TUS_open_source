#!/usr/bin/env python3
"""Independent archived-event audit only. No project imports or network integration."""
import os,sys,io,subprocess,hashlib,json,platform,csv,itertools,math,collections
from pathlib import Path
import numpy as np
dst=Path(__file__).resolve().parent
assert dst.parent==Path('/tmp') and dst.name.startswith('dn_mf_grid13.') and sys.dont_write_bytecode and __debug__
os.environ.update(GIT_OPTIONAL_LOCKS='0',GIT_NO_REPLACE_OBJECTS='1',GIT_NO_LAZY_FETCH='1')
repo='/root/work/DN_SCA_TUS_full_network_rebuild'
rev='f446914307b3d932dec747f357e0edbd2d6515d7'
root='research/full_network_rebuild_20261219/'
old='cycle_12/mf_01/'
new='cycle_13/mf_grid_01/'
protocol='cycle_13/mf_grid_protocol.md'
arms=['1110','1010','1101','1001']
settings=[(20261219,m,h) for m in ['euler','exponential_midpoint'] for h in [1000,500,250]]+[(s,'euler',1000) for s in [20261220,20261221]]
def sk(s): return '_'.join(map(str,s))
def sha(b): return hashlib.sha256(b).hexdigest()
def jwrite(f,a): (dst/f).write_text(json.dumps(a,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def tsv(f,rows):
    with (dst/f).open('w',encoding='utf8',newline='') as out:
        w=csv.DictWriter(out,list(rows[0]),delimiter='\t',lineterminator='\n')
        w.writeheader();w.writerows(rows)
source={}
permitted={protocol,*(d+nm for d in (old,new) for nm in ('sha256.json','design.json'))}
for i,s in enumerate(settings):
    for a in arms:
        stem=old+'driven_'+a if i==0 else new+sk(s)+'_'+a
        permitted.update(stem+'/'+nm for nm in ['start.json','status.json','record.json','ports.npz'])
def get(p,expected=None):
    assert p in permitted
    b=subprocess.check_output(['git','-C',repo,'cat-file','blob',rev+':'+root+p])
    digest=dict(sha256=sha(b),bytes=len(b))
    if expected is not None: assert digest==expected,p
    source[root+p]=digest
    return b
protocolsha=sha(get(protocol))
man={d:json.loads(get(d+'sha256.json')) for d in [old,new]}
def blob(d,f): return get(d+f,man[d][f])
plans={d:json.loads(blob(d,'design.json')) for d in [old,new]}
assert protocolsha==plans[new]['source_sha256'][root+protocol]
assert plans[new]['prior_digest']==source[root+old+'sha256.json']['sha256']
assert set(f for f in man[new] if f.endswith('.npz'))=={sk(s)+'_'+a+'/ports.npz' for s in settings[1:] for a in arms}
design={r['key']:r for r in plans[new]['rows']}
assert len(design)==len(plans[new]['rows'])==32
def provenance(d):
    plan=plans[d]
    return dict(git_base=plan['git_base'],numpy=plan['numpy'],python=plan['python'],platform=plan['platform'],
        source_sha256={k:v for k,v in plan['source_sha256'].items() if '/backend/' in k or 'manifest_v2.json' in k})
version=dict(fixed_revision=rev,python=sys.version,python_executable=sys.executable,platform=platform.platform(),
    numpy=np.__version__,protocol_sha256=protocolsha,reported={d:provenance(d) for d in [old,new]},simulations=0)
jwrite('version.json',version)
# Candidate roster, checked against every saved native integer-table digest.
sizes=[100,1000,50,36,36,360,225,37,112,112,12,16,64,16,64,32,32,32,64,128,32,16]
names='MF_L Granule_L Golgi_L Basket_L Stellate_L PC_L Lat_E_L Lat_I_local_L Lat_I_NO_L IO_L IPN_L RF_BS VL_R TRN_R CFA_L23E_R CFA_L5ET_R CFA_L6CT_R CFA_I_R SpIN MN Ia Skin'.split()
bounds=np.cumsum([0]+sizes)
pops={k:(int(bounds[i]),int(bounds[i+1])) for i,k in enumerate(names)}
ip=[]
for k,(lo,hi) in pops.items():
    for j in range(hi-lo):
        limb,muscle=-1,-1
        if k in ('Ia','MN','SpIN'): limb,muscle=divmod(j//((hi-lo)//16),4)
        if k=='Skin': limb,muscle=divmod(j//((hi-lo)//8),2)
        if k=='MF_L': limb,muscle=0,j%4
        ip.append([names.index(k),limb,muscle,j])
index_sha=sha(np.array(ip,dtype='<i4').tobytes())
def zeros(a):
    return {p:0. for v,L in zip(a,[['mossy_fibers_to_purkinje'],['MF_to_Granule'],['Granule_to_PC'],['Basket_to_PC','Stellate_to_PC']]) if v=='0' for p in L}
def encoded(z): return sha(z.tobytes(order='C'))
def verify_motor(ev,m,held):
    start=m['motor_gid_start']; assert start==pops['MN'][0] and m['blocks']==4000 and m['block_ms']==.5
    assert not m['body_connected'] and not m['feedback_generated'] and not m['behavioral_prediction']
    t,g=ev[(ev[:,1]>=start)&(ev[:,1]<start+128)].T
    x=np.bincount((t-1)//held*128+(g-start),minlength=4000*128).reshape(4000,4,4,8).astype('<i4')
    assert m['counter_resolution_steps']==held and m['spike_count']==len(g)
    assert encoded(x)==m['units_sha256'] and x.sum(axis=(0,3)).tolist()==m['pools']
def load(i,s,a):
    seed,m,h=s; dt=h/10000; N=20000000//h; held=5000//h
    d=old if i==0 else new; key=sk(s)+'_'+a
    f=('driven_'+a if i==0 else key)+'/'
    start,status,r=[json.loads(blob(d,f+fn+'.json')) for fn in ('start','status','record')]
    expect=dict(key=key,seed=seed,solver=m,dt_ms=dt,bits=a,paths=zeros(a),prior=(old+'driven_'+a if i==0 else None))
    assert design[key]==expect and status['complete']
    if i==0:
        assert plans[old]['parameters']['driven_'+a]['paths']==zeros(a)
        assert start==dict(drive='driven',switches=a,seed=seed,dt_ms=dt,duration_ms=2000.,override=zeros(a))
        assert all(status[k]==v for k,v in start.items())
        assert (status['spikes'],status['spike_sha256'],status['max_hG_over_C'])==(r['n_spikes'],r['spike_sha256'],r['numerics']['max_hG_over_C'])
    else:
        assert start==expect and (status['events'],status['event_digest'],status['peak_hG_C'])==(r['n_spikes'],r['spike_sha256'],r['numerics']['max_hG_over_C'])
    assert r['condition']=='D_sham' and r['mode']=='MP' and r['seed']==seed and r['duration_ms']==2000. and r['dt_ms']==dt and r['exchange_ms']==.5
    assert r['overrides']==dict(pathways=zeros(a),intrinsic={},profile_name='mf_switches_'+a,source='named_hypothesis')
    assert r['dynamic_backend_cells']==r['manifest_total_cells']==2576 and r['dynamic_backend_edges']==70876 and r['dynamic_backend_pathways']==50
    assert r['animal_count']==0 and not r['biological_validation'] and r['waveform_drive'] is None
    assert r['tus_route']=='sham' and r['tus_gain_nS_per_pa']==r['tus_active_blocks']==r['tus_active_time_fraction']==0
    assert not r['behavior']['generated'] and not r['behavior']['observed'] and r['behavior']['scope']=='missing_behavior'
    g=r['graph']; c=r['command_clock']; o=r['port_observation']; u=o['source_split']; num=r['numerics']; e=r['exposure_delivery']
    assert g['native_cell_index_sha256']==index_sha and g['verified'] and g['native_initial_state_verified'] and g['structure_seed']==20261219
    assert g['native_escape_streams']==112 and g['native_rate_history_verified'] and g['rate_filter_initial_Hz']==60 and g['slow_rate_tau_ms']==100
    assert c['sampling']=='exchange_hold' and c['sampling_convention']=='left_edge_zero_order_hold' and not c['generated_feedback']
    assert c['provider_calls']==4000 and c['engagement_integral_ms']==1700 and c['held_steps']==held and c['dt_ms']==dt
    assert c['ticks']==c['native_end_tick']==N==held*4000 and c['native_start_window_tick']==N//2
    assert c['native_run_verified'] and c['native_intervals_verified'] and c['native_port_bindings_verified']
    assert e['status']=='sham' and e['native_injection_count']==e['active_blocks']==0 and e['completed_blocks']==4000
    assert num['membrane_solver']==m and num['dt_ms']==dt and 0<num['max_hG_over_C']<1 and num['updates_over_one']==0
    assert num['spike_check']=='right_edge' and num['refractory_steps_excluded'] and (m=='euler')==num['euler_guard']
    assert o['start_ms']==1000 and o['stop_ms']==2000 and (u['start_tick'],u['stop_tick'])==(N//2,N)
    assert r['terminal_window_ms']==[1000.,2000.] and u['arrival_ports']==['ex','in','slow','latin']
    # File digest before decoding, then decoded binary hashes before event analysis.
    b=blob(d,f+'ports.npz')
    with np.load(io.BytesIO(b),allow_pickle=False) as arc: z={k:arc[k] for k in arc}
    assert set(z)=={'events','stats','arrivals','delivered'}
    for k,ref in [('events',r['spike_sha256']),('stats',o['stats_sha256']),('arrivals',u['arrivals_sha256']),('delivered',u['delivered_sha256'])]:
        assert encoded(z[k])==ref
    ev=z['events']; t,x=ev.T
    assert ev.dtype==np.dtype('<i4') and ev.shape==(r['n_spikes'],2) and len(ev)==c['native_events_verified']
    assert t.min()>0 and t.max()<=N and x.min()>=0 and x.max()<2576 and np.all((t[1:]>t[:-1]) | ((t[1:]==t[:-1]) & (x[1:]>x[:-1])))
    count=np.bincount(x,minlength=2576)
    assert {k:int(count[l:h].sum()) for k,(l,h) in pops.items()}==r['population_spike_counts']
    verify_motor(ev,r['motor_output'],held)
    assert z['stats'].shape==(2576,3,7) and z['delivered'].shape==(3,2576,3,7) and z['arrivals'].shape==(2,2576,4,2)
    assert all(np.isfinite(z[k]).all() and (z[k]>=0).all() for k in ['stats','delivered','arrivals'])
    assert not z['arrivals'][1].any() and not z['delivered'][1:].any()
    arr=z['arrivals'][0]
    assert np.array_equal(arr[:,:,0],np.round(arr[:,:,0])) and np.array_equal(arr[:,:,0]==0,arr[:,:,1]==0)
    assert arr[:,:,0].sum()==u['graph_positive_contacts'] and z['stats'][:,:,0].sum()==u['aggregated_bins']
    assert np.array_equal(z['delivered'][0][:,:,[0,1,3,4,5,6]],z['stats'][:,:,[0,1,3,4,5,6]])
    # Aggregate arrivals per receptor. No attempt to infer source addresses from sums.
    raw=arr[:,:3,:].copy(); raw[:,0,:]+=arr[:,3,:]
    assert np.all(raw[:,:,0]>=z['stats'][:,:,0]) and np.array_equal(raw[:,:,0]==0,z['stats'][:,:,0]==0)
    err=np.abs(raw[:,:,1]-z['stats'][:,:,1])/np.maximum(1.,np.abs(z['stats'][:,:,1]))
    assert np.max(err)<=1e-10
    for k,(l,h2) in pops.items():
        ports.append(dict(setting=sk(s),bits=a,pop=k,**{f'{port}_{unit}':float(arr[l:h2,j,zcol].sum())
                for j,port in enumerate(u['arrival_ports']) for zcol,unit in enumerate(('contacts','peak_nS'))}))
    l,h2=pops['PC_L']; inhibition=arr[l:h2,1,:]
    if a[3]=='0': assert not inhibition.any()
    else: assert np.all(inhibition[:,0]>0) and np.max(abs(inhibition[:,1]-.1*inhibition[:,0]))<1e-9
    rec=dict(setting=sk(s),bits=a,archive=d+f,seed=seed,solver=m,dt_ms=dt,held=held,stop=N,events=len(ev),
        exactly_1s=int((t==N//2).sum()),exactly_2s=int((t==N).sum()),max_q=num['max_hG_over_C'],over_one=num['updates_over_one'],
        merged_peak_error=float(err.max()),clock=c['expanded_sha256'],sampled=r['external_input_sha256'],
        cells=g['effective_cells_sha256'],native_settings=g['native_settings_sha256'],synapses=g['effective_synapses_sha256'],
        topology=g['topology_sha256'],roster=index_sha,spikes=r['spike_sha256'],motor=r['motor_output']['units_sha256'],
        zeroed=','.join(sorted(zeros(a))))
    records.append(rec)
    return ev
records=[];ports=[];evs={}
for i,s in enumerate(settings):
    evs[s]={a:load(i,s,a) for a in arms}
    print('Integrity OK',sk(s),flush=True)
assert permitted=={k.removeprefix(root) for k in source}
for field,group,numvals in [('clock','dt_ms',3),('sampled',None,1),('cells','seed',3),('synapses','bits',4),('topology',None,1),('roster',None,1)]:
    groups=collections.defaultdict(set)
    for r in records:groups[r.get(group)].add(r[field])
    assert all(len(v)==1 for v in groups.values()) and len(set(r[field] for r in records))==numvals
assert all(len(set(r['native_settings'] for r in records if r['setting']==sk(s)))==1 for s in settings)
tsv('records.tsv',records);tsv('ports.tsv',ports);jwrite('file_sha256.json',source)
# Exact same-setting controls over (0,2000] ms.
controls=[]
for s in settings:
    for k in ['MF_L','Golgi_L','Ia','Skin','Granule_L','Basket_L','Stellate_L']:
        l,h=pops[k]
        arrays={a:e[(e[:,1]>=l)&(e[:,1]<h)] for a,e in evs[s].items()}
        for paired in ([arms] if k in ['MF_L','Golgi_L','Ia','Skin'] else [['1110','1101'],['1010','1001']]):
            for a,b in itertools.combinations(paired,2):
                x,y=arrays[a],arrays[b]; ok=np.array_equal(x,y)
                controls.append(dict(setting=sk(s),pop=k,arm_a=a,arm_b=b,events_a=len(x),events_b=len(y),exact=ok,sha_a=encoded(x),sha_b=encoded(y)))
tsv('controls.tsv',controls)
assert all(r['exact'] for r in controls)
def cellmetrics(ev,window,s):
    per_s=10000000//s[2]
    t,g=ev.T;sel=(t>window*per_s)&(t<=(window+1)*per_s)
    t,g=t[sel],g[sel]
    n=np.bincount(g,minlength=2576)
    order=g.argsort(kind='stable'); t=t[order];g=g[order]
    same=g[1:]==g[:-1]
    isi=np.diff(t)[same].astype(float);gid=g[1:][same]
    cnt=np.maximum(n-1,0)
    def sums(gid,a):return np.bincount(gid,weights=a,minlength=2576)
    assert (isi>0).all()
    assert np.array_equal(sums(gid,np.ones_like(isi)),cnt)
    valid=n>=3
    avg=sums(gid,isi)/np.maximum(cnt,1)
    dev2=sums(gid,(isi-avg[gid])**2)
    metrics={k:np.full(2576,np.nan) for k in ('cv','cv_sample','cv2')}
    for k,ddof in [('cv',0),('cv_sample',1)]:
        metrics[k][valid]=np.sqrt(dev2[valid]/(cnt[valid]-ddof))/avg[valid]
    pairs=gid[1:]==gid[:-1]
    ratios=2*np.abs(np.diff(isi))/(isi[1:]+isi[:-1])
    numer=sums(gid[1:][pairs],ratios[pairs])
    metrics['cv2'][valid]=numer[valid]/(cnt[valid]-1)
    assert all(np.array_equal(np.isfinite(a),valid) for a in metrics.values())
    return n,metrics
def clean(v): return float(v) if np.isfinite(v) else None
def avg(v): return float(np.mean(v)) if v.size else None
def diff(x,y):return x-y if x is not None and y is not None else None
def hmask(mask,l): return encoded((np.flatnonzero(mask)+l).astype('<i4'))
def common(vals,mask):
    return {k:avg(z[mask]) for k,z in vals.items()}
summary=[];cmp=[];effects=[];bygid=[]
keys=('cv','cv_sample','cv2')
for s in settings:
    for window in (0,1):
        data={a:cellmetrics(ev,window,s) for a,ev in evs[s].items()}
        for k,(l,h) in pops.items():
            n=h-l
            fields=dict(setting=sk(s),window=window,pop=k,n_all=n)
            counts={a:v[0][l:h] for a,v in data.items()}
            metrics={a:{field:val[l:h] for field,val in v[1].items()} for a,v in data.items()}
            eligible={a:c>=3 for a,c in counts.items()}
            four=np.logical_and.reduce(list(eligible.values()))
            d4={a:common(vals,four) for a,vals in metrics.items()}
            for a in arms:
                c=counts[a]
                summary.append(dict(**fields,bits=a,spikes=int(c.sum()),Hz=float(c.sum())/n,silent=int(sum(c==0)),n_3plus=int(sum(eligible[a])),
                    **common(metrics[a],eligible[a]),n_four=int(sum(four)),**{'four_'+q:v for q,v in d4[a].items()}))
                if k in ('PC_L','Lat_E_L'):
                    for j in range(n):
                        bygid.append(dict(**fields,bits=a,gid=j+l,spikes=int(c[j]),four=int(four[j]),**{q:clean(v[j]) for q,v in metrics[a].items()}))
            pairdiff={}
            for which,on,off in [('E','1110','1010'),('I','1101','1001')]:
                both=eligible[on]&eligible[off];dc=counts[on]-counts[off]
                p1=common(metrics[on],both);p0=common(metrics[off],both)
                entry=dict(**fields,direction=which,on=on,off=off,delta=int(dc.sum()),Hz=float(dc.sum())/n,
                    up=int(sum(dc>0)),flat=int(sum(dc==0)),down=int(sum(dc<0)),n_pair=int(sum(both)),n_four=int(sum(four)),
                    pair_gid_sha=hmask(both,l),four_gid_sha=hmask(four,l))
                for prefix,mask,m1,m0 in [('pair',both,p1,p0),('four',four,d4[on],d4[off])]:
                    for q in keys:
                        x=metrics[on][q][mask]-metrics[off][q][mask]
                        val=avg(x)
                        assert val is None or abs(val-(m1[q]-m0[q]))<1e-12
                        entry[prefix+'_'+q+'_on']=m1[q];entry[prefix+'_'+q+'_off']=m0[q]
                        entry[prefix+'_'+q]=val
                cmp.append(entry);pairdiff[which]=entry
            e,i=pairdiff['E'],pairdiff['I']
            out=dict(**fields,E=e['delta'],I=i['delta'],E_minus_I=e['delta']-i['delta'],E_Hz=e['Hz'],I_Hz=i['Hz'],
                 E_minus_I_Hz=(e['delta']-i['delta'])/n,n_E=e['n_pair'],n_I=i['n_pair'],n_four=e['n_four'])
            for q in keys:
                for p in ['pair','four']:
                    f=p+'_'+q
                    out[f+'_E']=e[f];out[f+'_I']=i[f]
                    if p=='four':out[f+'_E_minus_I']=diff(e[f],i[f])
            effects.append(out)
            if k in ('PC_L','Lat_E_L'):
                print(sk(s),window,k,[int(counts[a].sum()) for a in arms],[out[f] for f in ['E','I','E_minus_I','n_E','n_I','n_four']],
                      [round(out[f],8) for f in ['pair_cv_E','pair_cv_I','pair_cv2_E','pair_cv2_I','four_cv_E','four_cv_I','four_cv2_E','four_cv2_I']])
tsv('by_gid_pc_lat.tsv',bygid)
tsv('cell_summary.tsv',summary)
tsv('matched.tsv',cmp)
tsv('effects.tsv',effects)
# Direct per-cell re-evaluation for PC and Lat_E_L, separate from vectorized ISI code.
review={(r['setting'],r['bits'],r['window'],r['gid']):r for r in bygid}
max_delta=0.
for s in settings:
    per_s=10000000//s[2]
    for a,ev in evs[s].items():
        z=ev[(ev[:,1]>=1222)&(ev[:,1]<1807)]
        trains=collections.defaultdict(list)
        for t,g in z.tolist(): trains[((t-1)//per_s,g)].append(t)
        for window in [0,1]:
            for gid in range(1222,1807):
                row=review[(sk(s),a,window,gid)];sp=trains[(window,gid)]
                assert len(sp)==row['spikes']
                if len(sp)<3:
                    assert all(row[q] is None for q in keys);continue
                isi=np.diff(sp).astype(float)
                estimates=[isi.std(ddof=0)/isi.mean(),isi.std(ddof=1)/isi.mean(),np.mean(2*np.abs(np.diff(isi))/(isi[:-1]+isi[1:]))]
                max_delta=max(max_delta,*(abs(row[q]-v) for q,v in zip(keys,estimates)))
assert max_delta<1e-12
bykey={(r['setting'],r['window'],r['pop']):r for r in effects}
diagnostics=[];method_diffs=[];signs=[]
metrics=['E','I','E_minus_I']+[k for k in effects[0] if k.startswith('four_') or k.startswith('pair_')]
for w in (0,1):
    for k in names:
        q=[bykey[(sk(s),w,k)] for s in settings]
        for field in metrics:
            x=[r[field] for r in q];f=dict(window=w,pop=k,metric=field)
            for scope,vals in [('all',x),('new',x[1:])]:
                defined=[e for e in vals if e is not None]
                signs.append(dict(**f,scope=scope,positive=sum(e>0 for e in defined),negative=sum(e<0 for e in defined),
                    zero=sum(e==0 for e in defined),missing=len(vals)-len(defined),minimum=min(defined,default=None),maximum=max(defined,default=None)))
            for i,m in [(0,'euler'),(3,'exponential_midpoint')]:
                v=x[i:i+3]; d1=diff(v[1],v[0]);d2=diff(v[2],v[1])
                trend=None if d1 is None or d2 is None else ('smaller' if abs(d2)<abs(d1) else 'larger' if abs(d2)>abs(d1) else 'equal')
                diagnostics.append(dict(**f,solver=m,x_1000=v[0],x_500=v[1],x_250=v[2],step1=d1,step2=d2,abs_change=trend,
                    first_comparison_mixes_versions=int(i==0),contains_zero_step=int(d1==0 or d2==0)))
            for j,i in [(3,0),(4,1),(5,2),(7,6),(6,0),(7,0)]:
                method_diffs.append(dict(**f,left=sk(settings[j]),right=sk(settings[i]),left_value=x[j],right_value=x[i],
                    left_minus_right=diff(x[j],x[i]),same_kernel=int(i!=0),different_seed=int(settings[j][0]!=settings[i][0])))
tsv('halving.tsv',diagnostics)
tsv('cross.tsv',method_diffs)
tsv('signs.tsv',signs)
def counts_summary(k,idx):
    z=[row for row in effects if row['pop']==k and row['window']==1][idx:]
    return {'settings':len(z),'E_pos':sum(r['E']>0 for r in z),'I_neg':sum(r['I']<0 for r in z),
            'E_minus_I_pos':sum(r['E_minus_I']>0 for r in z),'E_minus_I_neg':sum(r['E_minus_I']<0 for r in z)}
primary={k:{'all':counts_summary(k,0),'new':counts_summary(k,1)} for k in ['PC_L','Lat_E_L']}
for k in primary:
    z=[r for r in cmp if r['pop']==k]
    primary[k]['denominator_ranges']={f:[min(r[f] for r in z),max(r[f] for r in z)] for f in ['n_all','n_pair','n_four']}
    primary[k]['pair_equals_four_everywhere']=all(r['pair_gid_sha']==r['four_gid_sha'] for r in z)
    primary[k]['summary_1_2s']=[r for r in effects if r['pop']==k and r['window']==1]
res=dict(rev=rev,archives=len(records),archives_new=len(records)-4,events=sum(r['events'] for r in records),
    files_verified=len(source),decoded_array_hashes=4*len(records),motor_hashes=len(records),upstream_exact=len(controls),
    max_relative_port_error=max(r['merged_peak_error'] for r in records),max_hG_over_C=max(r['max_q'] for r in records),
    updates_over_one=sum(r['over_one'] for r in records),PC_Lat_E_individual_windows=len(bygid),
    max_cellmetric_independent_error=max_delta,main=primary,simulations=0,animal_count=0,biological_validation=False,
    checks_limited_to_archives=True)
jwrite('summary.json',res)
print('ALL CHECKS PASSED',res['archives'],res['events'],len(controls),max_delta)
