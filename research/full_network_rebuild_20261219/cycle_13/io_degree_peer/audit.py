#!/usr/bin/env python3
"""Read-only fixed-object IO→PC audit. No package imports, backend loading or simulation.
Run with PYTHONDONTWRITEBYTECODE=1 /root/.cache/dn-sca-tus-arm64/bin/python audit.py
"""
import os, sys, ast, csv, io, json, gzip, math, hashlib, subprocess
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import numpy as np

OUT=Path(__file__).resolve().parent
assert OUT.parent==Path('/tmp') and OUT.name.startswith('dn_io_degree13.') and sys.dont_write_bytecode
assert __debug__, 'Do not disable checks'
REPO='/root/work/DN_SCA_TUS_full_network_rebuild'
REV='2d1ac473c8cb4654a9c39eecf233f2d10b594cde'
BRANCH='codex/full-network-rebuild-20261219'
os.environ.update(GIT_OPTIONAL_LOCKS='0', GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1')
SRC='src/dn_sca_tus/full_network'
BK=SRC+'/backend'
ROOT='research/full_network_rebuild_20261219'
MF='cycle_12/mf_01'
BR='cycle_12/bridge_01'
LATE='cycle_10/late_01'
GROUPS=(MF,BR,LATE)
ALLOW={SRC+'/manifest_v2.json',SRC+'/contract.py',SRC+'/runner.py',
       *[BK+'/'+p for p in ['neural.py','neural_kernel.c','scaffold_edges.npz','neural_parameters.json']]}
sha=lambda b: hashlib.sha256(b).hexdigest()
def git(*args):
    return subprocess.check_output(['git','-C',REPO,*args])
assert git('symbolic-ref','--short','HEAD').decode().strip()==BRANCH
assert git('rev-parse','--verify',REV+'^{commit}').decode().strip()==REV
def writejson(name,data):
    (OUT/name).write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def tsv(name,rows):
    assert rows
    with (OUT/name).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter='\t',lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
seen={}
def read(path,check=None):
    allowed=path in ALLOW or any(path.startswith(f'{ROOT}/{g}/') for g in GROUPS)
    assert allowed and '..' not in path and not path.endswith('receipt.json')
    b=git('cat-file','blob',REV+':'+path)
    item=dict(sha256=sha(b),bytes=len(b))
    if check is not None: assert item==check,path
    seen[path]=item
    return b
src={p:read(p) for p in sorted(ALLOW)}
mf=json.loads(src[SRC+'/manifest_v2.json'])
par=json.loads(src[BK+'/neural_parameters.json'])
assert sha(src[BK+'/scaffold_edges.npz'])==mf['pair_archive_sha256']
assert sha(src[BK+'/neural_parameters.json'])==mf['default_parameters_sha256']
# Pull only literals needed from the Python object, never import project code.
assign={n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(src[BK+'/neural.py']).body
        if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name)
        and n.targets[0].id in {'POPULATIONS','PORTS'}}
names=assign['POPULATIONS']; ports=assign['PORTS']
assert names==tuple(row['name'] for row in mf['populations'])
count={k:par['populations'][k][0] for k in names}
assert list(count.values())==[x['count'] for x in mf['populations']]
n=sum(count.values()); assert n==mf['canonical_reduced_total_cells']
start={k:sum(count[p] for p in names[:i]) for i,k in enumerate(names)}
gids={k:np.arange(start[k],start[k]+count[k]) for k in names}
pc0,io0=start['PC_L'],start['IO_L']
pnum,inum=count['PC_L'],count['IO_L']
sources=range(io0,io0+inum); pcs=range(pc0,pc0+pnum)
paths={**par['scaffold_paths'],**par['new_paths']}
assert list(paths)==[p['backend_name'] for p in mf['pathways']]
iopath='io_to_purkinje'
assert paths[iopath]==['IO_L','PC_L','io_pc','EX',4.,30.,.9,100.,0.,0.]
assert [k for k,v in paths.items() if v[:2]==['IO_L','PC_L']]==[iopath]
assert [k for k,v in paths.items() if v[1]=='PC_L' and v[3]=='EX']==[
    'mossy_fibers_to_purkinje',iopath,'Granule_to_PC']
# Resolve all registered and engineered addresses directly from the input graph,
# structure RNG, cell labels and path masks. No dynamic initial conditions are drawn.
structure_rng=np.random.default_rng(np.random.SeedSequence(mf['seed'],spawn_key=(1,)))
candidates=np.sort(structure_rng.choice(count['Lat_E_L'],64,replace=False))
def labels(pop):
    q=np.arange(count[pop])
    if pop=='Skin': return (q*8//count[pop])//2,(q*8//count[pop])%2
    if pop in ['MN','Ia','SpIN']: return (q*16//count[pop])//4,(q*16//count[pop])%4
    return np.full(len(q),-1),np.full(len(q),-1)
edges={}; topo=[]
with np.load(io.BytesIO(src[BK+'/scaffold_edges.npz']),allow_pickle=False) as archive:
    assert set(archive.files)=={p['pair_key'] for p in mf['pathways'] if p.get('pair_key')}
    for pid,(name,row) in enumerate(paths.items()):
        s,t,key,port,delay,wt=row[:6]
        m=mf['pathways'][pid]
        assert (s,t,port,delay,wt)==tuple(m[f] for f in ['source','target','port','delay_ms','peak_nS'])
        if name in par['scaffold_paths']:
            ij=archive[key].astype('<i4')
            assert sha(ij.tobytes())==m['pair_sha256'] and key==m['pair_key']
            assert np.all(ij>=0) and np.all(ij<[count[s],count[t]])
            pairs=ij+[start[s],start[t]]
        else:
            mask=row[-1]; pairs=[]
            sl,sm=labels(s); tl,tm=labels(t)
            for j,dest in enumerate(gids[t]):
                if mask=='left_flex' and (tl[j]!=0 or tm[j] not in [0,2]): continue
                pool=gids[s]
                if mask=='candidate_projection': pool=pool[candidates]
                elif mask=='LF': pool=pool[sl==0]
                elif mask=='homonymous': pool=pool[(sl==tl[j]) & (sm==tm[j])]
                elif mask=='limb': pool=pool[sl==tl[j]]
                else: assert mask in ['all','left_flex']
                picked=structure_rng.choice(pool[pool!=dest],size=key,replace=False)
                pairs.extend((int(pre),int(dest)) for pre in picked)
            pairs=np.array(pairs)
        assert len(pairs)==m['edge_count']
        edges[name]=pairs
        topo.extend((int(a),int(b),pid,ports.index(port)) for a,b in pairs)
def addr_hash(rows):
    return sha(np.array(sorted(rows,key=lambda z:(z[0],z[2],z[1])),dtype='<i4').tobytes())
topohash=addr_hash(topo)
assert topohash==mf['default_graph_sha256'] and len(topo)==mf['dynamic_backend_edges']
own={int(p):int(a) for a,p in edges[iopath]}
assert len(own)==len(edges[iopath])==pnum and set(own)==set(pcs)
degree=Counter(own.values()); assert all(a in sources for a in own.values())
def effective_sha(over):
    assert set(over)<=set(paths)
    table=[[over.get(k,v[5]),*(v[6:] if k in par['scaffold_paths'] else [0,0,0,1])] for k,v in paths.items()]
    return sha(np.array(table,dtype='<f8').tobytes())
def ticks(ms,dt):
    v=round(ms/dt)
    assert abs(ms/dt-v)<1e-8
    return v
def release(ts,name,dt,over):
    """Source-level emitted impulses, including both zeroes and pending arrivals."""
    row=paths[name]
    delay=ticks(row[4],dt); w=over.get(name,row[5])
    U,rec,fac,x0=row[6:] if name in par['scaffold_paths'] else [0,0,0,1]
    assert fac==0
    out=[]; last=None
    for t in ts:
        t=int(t)
        if rec:
            if last is None: x,u=x0,0.5
            else:
                assert last<t
                x=1.+(x*(1.-u)-1.)*math.exp(-((t-last)*dt)/rec)
                u=U
            peak=w*(x*u)
        else: peak=w
        assert math.isfinite(peak) and peak>=0
        if name==iopath: assert (peak>0)==(last is not None)
        out.append((t,t+delay,peak))
        last=t
    return out
print('Topology',topohash,'IO outdegree histogram',Counter(degree[x] for x in sources),flush=True)
# Independently reproduce the available PC/EX graph arrival and merged-bin columns.
# Every PC/EX contact is from MF, Granule or IO. The conductance area is deliberately
# excluded: it is an alpha history quantity, not an arrival-statistic identity.
pc_inputs=defaultdict(list)
for k,row in paths.items():
    if row[1]=='PC_L' and row[3]=='EX':
        for a,p in edges[k]: pc_inputs[int(p)].append((k,int(a)))
def check_ports(ts,io_stream,dt,over,lower,upper,z):
    rel={}
    for k in ('mossy_fibers_to_purkinje',iopath,'Granule_to_PC'):
        if over.get(k,paths[k][5])==0: continue
        for a in sorted(set(int(u) for u in edges[k][:,0])):
            if k==iopath: impulses=io_stream[a]
            elif k=='Granule_to_PC':
                bins=ts[a]+ticks(paths[k][4],dt)
                sel=(bins>=lower)&(bins<upper)
                arr=bins[sel]
                if len(arr): rel[(k,a)]=(arr,ts[a][sel],np.full(len(arr),a),np.full(len(arr),over.get(k,paths[k][5])))
                continue
            else: impulses=release(ts[a],k,dt,over)
            out=[(v,u,a,w) for u,v,w in impulses if lower<=v<upper and w>0]
            if out: rel[(k,a)]=np.array(out).T
    vals=np.zeros((pnum,7))
    for p in pcs:
        parts=[rel[q] for q in pc_inputs[p] if q in rel]
        if not parts: continue
        at,em,gid,amp=np.concatenate(parts,axis=1)
        order=np.lexsort((gid,em,at))
        it,amp=at[order],amp[order]
        first=np.r_[True,it[1:]!=it[:-1]]
        bins=it[first]
        peaks=np.zeros(len(bins))
        np.add.at(peaks,np.cumsum(first)-1,amp)
        gaps=np.diff(bins)
        vals[p-pc0]=[len(at),len(bins),np.cumsum(peaks)[-1],bins[-1],gaps.sum(),(gaps*gaps).sum(),peaks.max()]
    contact=z['arrivals'][0,pc0:pc0+pnum,0,:]
    merged=z['stats'][pc0:pc0+pnum,0,:]
    source=z['delivered'][0,pc0:pc0+pnum,0,:]
    labels=['contacts','bins','sum_nS','last','gap_sum','gap_square_sum','max_nS']
    err={}; mismatches={}
    def chk(label,actual,expected,abs_tol=0.):
        dx=np.abs(actual-expected)
        assert np.isfinite(dx).all()
        err[label]=float(dx.max())
        if np.any(dx>abs_tol):
            mismatches[label]=[(int(i+pc0),float(actual[i]),float(expected[i])) for i in np.where(dx>abs_tol)[0]]
    chk('contacts',vals[:,0],contact[:,0])
    chk('graph_sum_nS',vals[:,2],contact[:,1],1.e-10)
    for prefix,obs in [('merged',merged),('graph',source)]:
        for col,idx in enumerate([0,1,3,4,5,6],1):
            chk(prefix+'_'+labels[col],vals[:,col],obs[:,idx],1.e-10 if idx in [1,6] else 0.)
    return err,mismatches
def digest_arrays(z,r):
    meta=r['port_observation']; split=meta['source_split']
    assert set(z)=={'events','stats','arrivals','delivered'}
    assert z['events'].dtype==np.dtype('<i4') and z['events'].shape==(r['n_spikes'],2)
    assert z['stats'].shape==(n,3,7) and z['arrivals'].shape==(2,n,4,2) and z['delivered'].shape==(3,n,3,7)
    assert sha(z['events'].tobytes())==r['spike_sha256']
    assert sha(z['stats'].tobytes())==meta['stats_sha256']
    for a in ['arrivals','delivered']: assert sha(z[a].tobytes())==split[a+'_sha256']
    assert split['arrival_sources']==['graph','injected'] and split['delivered_sources']==['graph','injected','surrogate']
    assert split['injected_positive_calls']==0 and not np.any(z['arrivals'][1])
    assert not np.any(z['delivered'][1:,pc0:pc0+pnum])
    assert meta['raw_columns']==['positive_bins','sum_peaks_nS','area_nS_ms','last_tick','sum_gap_ticks','sum_squared_gap_ticks','max_peak_nS']
def event_times(ev,N,r):
    t,s=ev.T
    assert t.min()>=1 and t.max()<=N and s.min()>=0 and s.max()<n
    assert np.all((t[1:]>t[:-1]) | ((t[1:]==t[:-1]) & (s[1:]>s[:-1])))
    counts=np.bincount(s,minlength=n)
    assert {k:int(counts[gids[k]].sum()) for k in names}==r['population_spike_counts']
    return np.split(t[np.argsort(s,kind='stable')],np.cumsum(counts)[:-1])
all_runs={}; meta_checks={}; mismatches={}; archives=[]; port_err=[]
for g in GROUPS:
    indir=ROOT+'/'+g+'/'
    manifest=json.loads(read(indir+'sha256.json'))
    def grab(key): return read(indir+key,manifest[key])
    plan=json.loads(grab('plan.json' if g==LATE else 'design.json'))
    assert not plan['biological_validation'] and plan['animal_count']==0
    matching={p:{'reported':plan['source_sha256'][p],'fixed':sha(src[p]),'equal':sha(src[p])==plan['source_sha256'][p]}
              for p in sorted(ALLOW) if p in plan['source_sha256']}
    for p in ['neural_parameters.json','scaffold_edges.npz']:
        assert matching[BK+'/'+p]['equal']
    meta_checks[g]=dict(reported_git_base=plan['git_base'],checks=matching)
    if g==MF: expected={k+'/ports.npz' for k,v in plan['parameters'].items() if v['reuse'] is None}
    elif g==BR: expected={a+'_'+b+'/ports.npz' for a,b in plan['controls']}
    else: expected={f'{solver}_{int(dt*10000)}/{arm}.npz' for solver,dt in plan['grid'] for arm in ['DD','DU','UD','UU']}
    assert expected=={p for p in manifest if p.endswith('.npz')} and len(expected)==(4 if g==BR else 24)
    late_states={}
    for file in sorted(expected):
        folder,part=file.split('/')
        if g==LATE:
            if folder not in late_states:
                # Only retain run provenance metadata. Do not use any aggregate conclusions.
                late_states[folder]=json.loads(gzip.decompress(grab(folder+'/exchange.json.gz')))['state_receipts']
            r=late_states[folder][part[:-4]]
            assert r['overrides']['profile_name']==part[:-4]
            assert [r['numerics']['membrane_solver'],r['dt_ms']] in plan['grid']
            assert folder==r['numerics']['membrane_solver']+'_'+str(int(1e4*r['dt_ms']))
        else:
            r=json.loads(grab(folder+'/record.json'))
            if g==MF: assert r['overrides']['pathways']==plan['parameters'][folder]['paths']
            assert r['numerics']['membrane_solver']=='euler' and r['dt_ms']==.1
        key=g+'/'+file
        assert r['mode']=='MP' and r['condition']=='D_sham' and r['waveform_drive'] is None
        assert r['seed']==(202612271 if g==LATE else 20261219) and r['duration_ms']==(5000. if g==LATE else 2000.)
        assert r['graph']['verified'] and r['graph']['topology_sha256']==topohash and r['graph']['structure_seed']==mf['seed']
        assert r['graph']['native_escape_streams']==inum and not r['biological_validation'] and r['animal_count']==0
        over=r['overrides']['pathways']
        assert iopath not in over and effective_sha(over)==r['graph']['effective_synapses_sha256']
        dt=r['dt_ms']; stop=ticks(r['duration_ms'],dt); lower=ticks(2000 if g==LATE else 1000,dt)
        split=r['port_observation']['source_split']
        assert (lower,stop)==(split['start_tick'],split['stop_tick'])
        with np.load(io.BytesIO(grab(file)),allow_pickle=False) as data: z={k:data[k] for k in data}
        digest_arrays(z,r)
        ts=event_times(z['events'],stop,r)
        streams={a:release(ts[a],iopath,dt,over) for a in sources}
        err,diffs=check_ports(ts,streams,dt,over,lower,stop,z)
        port_err.append(dict(run=key,**err))
        if diffs: mismatches[key]=diffs
        run=dict(run=key,group=g,seed=r['seed'],solver=r['numerics']['membrane_solver'],dt_ms=dt,
                 delay_ticks=ticks(paths[iopath][4],dt),stop=stop,observe_start=lower,
                 events=r['n_spikes'],io_spikes=r['population_spike_counts']['IO_L'],
                 spike_sha256=r['spike_sha256'],synapses_sha256=r['graph']['effective_synapses_sha256'],
                 topology_sha256=r['graph']['topology_sha256'],input_sha256=r['external_input_sha256'],
                 verified_npz_arrays=4,port_mismatch_fields=len(diffs))
        all_runs[key]=dict(**run,streams=streams)
        archives.append(run)
    print('Checked',g,len(expected),'PC EX mismatches',len(mismatches),flush=True)
writejson('source_check.json',meta_checks)
writejson('file_sha256.json',seen)
writejson('port_mismatches.json',mismatches)
tsv('port_error.tsv',port_err)
tsv('archives.tsv',archives)
print('Max error',max(max(v for k,v in row.items() if k!='run') for row in port_err),flush=True)
# Freeze the eligibility rule and witness using mf_01 ONLY.
runs=list(all_runs.values())
training=[r for r in runs if r['group']==MF]
assert len(training)==24
def sig(r,a,delivered=False):
    return tuple((v,float(w).hex()) for t,v,w in r['streams'][a] if w>0 and (not delivered or v<r['stop']))
def spks(r,a): return tuple(t for t,v,w in r['streams'][a])
S={a:tuple(spks(r,a) for r in training) for a in sources}
E={a:tuple(sig(r,a) for r in training) for a in sources}
D={a:tuple(sig(r,a,True) for r in training) for a in sources}
Q={a for a in sources if max(map(len,S[a]))<=1}
silent={a for a in sources if not any(S[a])}
assert Q=={a for a in sources if not any(E[a])}
quiet_pcs=[p for p in pcs if own[p] in Q]
AUX={}
for a in sources:
    AUX[a]=dict(io_gid=a,io_local=a-io0,degree=degree[a],pcs=','.join(str(p) for p in pcs if own[p]==a),
                all_mf_zero_spikes=int(a in silent),all_mf_at_most_one=int(a in Q),
                mf_min_spikes=min(map(len,S[a])),mf_max_spikes=max(map(len,S[a])),
                mf_no_spike_runs=sum(not e for e in S[a]),mf_one_spike_runs=sum(len(e)==1 for e in S[a]),
                mf_at_least_two_spike_runs=sum(len(e)>1 for e in S[a]),
                mf_potential_positive_emitted=sum(map(len,E[a])),mf_potential_positive_consumed=sum(map(len,D[a])),
                mf_potential_positive_pending=sum(map(len,E[a]))-sum(map(len,D[a])),
                mf_edge_emitted=degree[a]*sum(map(len,E[a])),mf_edge_consumed=degree[a]*sum(map(len,D[a])))
tsv('sources.tsv',list(AUX.values()))
pairs=[]; tally=Counter(); examples={}
for p,q in combinations(pcs,2):
    a,b=own[p],own[q]
    if a==b: klass='same_source_no_change'
    elif a in Q and b in Q:
        klass='both_silent' if a in silent and b in silent else 'one_silent' if a in silent or b in silent else 'both_spiked'
        examples.setdefault('first',(p,q,a,b))
        examples.setdefault(klass,(p,q,a,b))
    elif E[a]==E[b]: klass='equal_nonempty_emissions'
    elif D[a]==D[b]: klass='equal_only_before_stop'
    else: klass='different_deliveries'
    tally[klass]+=1
    pairs.append(dict(pc_a=p,pc_b=q,io_a=a,io_b=b,classification=klass,
                      distinct=int(a!=b),spikes_equal=int(S[a]==S[b]),emissions_equal=int(E[a]==E[b]),
                      consumed_equal=int(D[a]==D[b]),sufficient_rule=int(a!=b and a in Q and b in Q)))
tsv('pairs.tsv',pairs)
n_swap=sum(v['sufficient_rule'] for v in pairs)
assert n_swap==math.comb(len(quiet_pcs),2)-sum(math.comb(degree[a],2) for a in Q)
assert n_swap==sum(degree[a]*degree[b] for a,b in combinations(Q,2))
assert n_swap==sum(tally[k] for k in ['both_silent','one_silent','both_spiked'])
assert examples['first']==min((p,q,own[p],own[q]) for p,q in combinations(quiet_pcs,2) if own[p]!=own[q])
p,q,a,b=examples['first']
def changed_address(rows,pc_a,pc_b,io_a,io_b):
    path_id=list(paths).index(iopath)
    change={(io_a,pc_a):pc_b,(io_b,pc_b):pc_a}
    ret=[(s,change.get((s,t),t) if k==path_id else t,k,h) for s,t,k,h in rows]
    assert len(set(ret)^set(rows))==4
    assert Counter((s,k) for s,t,k,h in rows)==Counter((s,k) for s,t,k,h in ret)
    assert Counter((t,k) for s,t,k,h in rows)==Counter((t,k) for s,t,k,h in ret)
    assert len(set(ret))==len(set(rows))
    return addr_hash(ret)
newhash=changed_address(topo,p,q,a,b)
assert newhash!=topohash
num_assignments=math.factorial(len(quiet_pcs))//math.prod(math.factorial(degree[c]) for c in Q)
print('Pair classes',tally,'examples',examples,'assignments',num_assignments,flush=True)
print('Source counts',len(Q),len(Q&set(own.values())),len(silent),len(silent&set(own.values())),len(quiet_pcs))
# No re-selection on either comparison cohort. Quantify positive (PC,arrival tick)
# differences at fixed archived spike trains, not propagation after the divergence.
witness=[]; changes=[]; release_rows=[]; source_counts=[]
for r in runs:
    key=r['run']; dt=r['dt_ms']; N=r['stop']; L=r['observe_start']; cut=ticks(2000,dt)
    streams=r['streams']; base=dict(run=key,dt_ms=dt)
    for x in sources:
        train=streams[x]
        emitted=sum(w>0 for t,v,w in train)
        consumed=sum(w>0 and v<N for t,v,w in train)
        source_counts.append(dict(**base,io=x,outdegree=degree[x],spikes=len(train),
            potential_positive_emissions=emitted,positive_emissions_on_edges=emitted*degree[x],
            potential_positive_consumed=consumed,positive_consumed_on_edges=consumed*degree[x],
            positive_pending_on_edges=(emitted-consumed)*degree[x]))
        for t,v,w in train:
            release_rows.append(dict(**base,io=x,outdegree=degree[x],emit_tick=t,arrival_tick=v,
                potential_per_edge_peak_nS=float(w),potential_peak_hex=float(w).hex(),potential_positive=int(w>0),
                actual_positive_contacts=degree[x]*int(w>0),before_stop=int(v<N),
                observed=int(L<=v<N),witness_io=int(x in [a,b])))
    trains=[{v:w for t,v,w in streams[x] if w>0 and v<N} for x in (a,b)]
    train_a,train_b=trains
    def measure(lo,hi):
        changed=[v for v in sorted(set(train_a)|set(train_b)) if lo<=v<hi and train_a.get(v,0.)!=train_b.get(v,0.)]
        return dict(n_a=sum(lo<=v<hi for v in train_a),n_b=sum(lo<=v<hi for v in train_b),
            diff_ticks=len(changed),diff_pc_ticks=2*len(changed),
            L1_nS=2*math.fsum(abs(train_a.get(v,0.)-train_b.get(v,0.)) for v in changed),
            first_tick=changed[0] if changed else None,first_ms=round(dt*changed[0],6) if changed else None,
            first_a_nS=train_a.get(changed[0],0.) if changed else None,first_b_nS=train_b.get(changed[0],0.) if changed else None,
            sums_a_nS=math.fsum(w for v,w in train_a.items() if lo<=v<hi),
            sums_b_nS=math.fsum(w for v,w in train_b.items() if lo<=v<hi))
    row=dict(**base,seed=r['seed'],solver=r['solver'],io_a=a,io_b=b,pc_a=p,pc_b=q,
             a_spike_ticks=','.join(map(str,spks(r,a))),b_spike_ticks=','.join(map(str,spks(r,b))),
             a_spikes=len(streams[a]),b_spikes=len(streams[b]),
             a_pending=len(sig(r,a))-len(train_a),b_pending=len(sig(r,b))-len(train_b))
    for prefix,lo,hi in [('full',0,N),('before_2s',0,cut),('observed',L,N)]:
        row.update({prefix+'_'+k:v for k,v in measure(lo,hi).items()})
    if r['group']==LATE:
        assert row['full_diff_ticks']==row['before_2s_diff_ticks']+row['observed_diff_ticks']
    witness.append(row)
    for v in sorted(set(train_a)|set(train_b)):
        x=train_a.get(v,0.); y=train_b.get(v,0.)
        for target,orig,swapped in [(p,x,y),(q,y,x)]:
            changes.append(dict(**base,pc=target,arrival_tick=v,arrival_ms=round(dt*v,6),
                original_nS=orig,swapped_nS=swapped,delta_nS=swapped-orig,in_recorded_port_window=int(L<=v<N)))
tsv('source_counts.tsv',source_counts)
tsv('all_io_emissions.tsv',release_rows)
tsv('witness.tsv',witness)
tsv('witness_changed_bins.tsv',changes)
summary={}
for g in GROUPS:
    rows=[w for w in witness if w['run'].startswith(g+'/')]
    cons=[c for c in source_counts if c['run'].startswith(g+'/')]
    gruns=[r for r in runs if r['group']==g]
    summary[g]=dict(records=len(rows),seed=rows[0]['seed'],spikes=sum(r['events'] for r in gruns),
                    io_spikes=sum(r['io_spikes'] for r in gruns),
                    edge_emissions=sum(c['positive_emissions_on_edges'] for c in cons),
                    edge_consumed=sum(c['positive_consumed_on_edges'] for c in cons),
                    edge_pending=sum(c['positive_pending_on_edges'] for c in cons),
                    observed_positive_contacts=sum(degree[x] for r in gruns for x in sources
                        for t,v,w in r['streams'][x] if w>0 and r['observe_start']<=v<r['stop']),
                    potential_nonzero_from_unconnected=sum(c['potential_positive_emissions'] for c in cons if c['outdegree']==0),
                    actual_positive_source_emissions=sum(c['potential_positive_emissions'] for c in cons if c['outdegree']>0),
                    positive_at_exact_stop=sum(degree[x] for r in gruns for x in sources
                        for t,v,w in r['streams'][x] if w>0 and v==r['stop']),
                    witness_a_spikes=sum(w['a_spikes'] for w in rows),witness_b_spikes=sum(w['b_spikes'] for w in rows),
                    distinct_2s_quiet_sources=sum(all(len(r['streams'][x])<=1 for r in gruns) for x in sources) if g!=LATE else None,
                    witness_pending=sum(w['a_pending']+w['b_pending'] for w in rows))
    for pref in ['full','before_2s','observed']:
        times=[w[pref+'_first_ms'] for w in rows if w[pref+'_first_ms'] is not None]
        summary[g][pref]=dict(changed=len(times),first_ms_min=min(times,default=None),first_ms_max=max(times,default=None),
            **{k:sum(w[pref+'_'+k] for w in rows) for k in ['n_a','n_b','diff_ticks','diff_pc_ticks','L1_nS']},
            changed_contacts_per_run=dict(sorted(Counter(w[pref+'_diff_ticks'] for w in rows).items())),
            equal_contact_counts=sum(w[pref+'_n_a']==w[pref+'_n_b'] for w in rows),
            equal_peak_sums=sum(w[pref+'_sums_a_nS']==w[pref+'_sums_b_nS'] for w in rows))
summary_obj=dict(revision=REV,branch=BRANCH,python=sys.version.split()[0],numpy=np.__version__,group=summary,
    path=dict(index=list(paths).index(iopath),params=paths[iopath],pc_start=pc0,pc_count=pnum,io_start=io0,io_count=inum,
        degree_hist=dict(sorted(Counter(degree[x] for x in sources).items())),no_edges=sorted(set(sources)-set(own.values()))),
    mf=dict(quiet_all=len(Q),quiet_connected=len(Q&set(own.values())),silent_all=len(silent),
        silent_connected=len(silent&set(own.values())),quiet_pcs=len(quiet_pcs),quiet_same_source=sum(math.comb(degree[x],2) for x in Q),
        silent_pcs=sum(degree[x] for x in silent),all_pairs=len(pairs),classes=tally,sufficient_pairs=n_swap,
        distinct_assignments_including_original=str(num_assignments),emission_identical_pairs=sum(v['distinct']*v['emissions_equal'] for v in pairs),
        consumed_identical_pairs=sum(v['distinct']*v['consumed_equal'] for v in pairs),
        spike_identical_pairs=sum(v['distinct']*v['spikes_equal'] for v in pairs),
        connected_quiet_sources=sorted(Q&set(own.values())),witness_categories_p_q_a_b=examples,
        source_a=AUX[a],source_b=AUX[b],topology_sha256=topohash,swapped_topology_sha256=newhash,
        pending_only_counts=sum(v['distinct'] and v['consumed_equal'] and not v['emissions_equal'] for v in pairs)),
    checks=dict(run_count=len(archives),npz_arrays=len(archives)*4,pc_ex_checks=len(archives)*pnum,
        max_pc_ex_error=max(max(v for k,v in row.items() if k!='run') for row in port_err),
        port_mismatch_runs=len(mismatches),input_files=len(seen),source_hash_disagreements={
            g:[k for k,v in meta_checks[g]['checks'].items() if not v['equal']] for g in GROUPS}))
writejson('summary.json',summary_obj)
print(json.dumps(summary,indent=2))
assert not mismatches
assert len(runs)==52 and len(witness)==52 and len(pairs)==math.comb(pnum,2)
assert sum(tally.values())==len(pairs)
assert sum(w['full_diff_pc_ticks'] for w in witness)==sum(v['delta_nS']!=0 for v in changes)
for g,v in summary.items():
    assert v['edge_emissions']==v['edge_consumed']+v['edge_pending']
    assert v['observed_positive_contacts']<=v['edge_consumed']
print('ALL INTERNAL CHECKS PASSED')
