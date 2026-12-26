#!/usr/bin/env python3
"""Independent read-only output rescore of 032f0bad. No project imports. Python 3.10, NumPy 1.26.4."""
import csv,hashlib,io,json,math,os,statistics,subprocess,sys
from collections import Counter,defaultdict
from decimal import Decimal as D,getcontext
from fractions import Fraction as F
from pathlib import Path
import numpy as np
getcontext().prec=72
ROOT='/root/work/DN_SCA_TUS_full_network_rebuild'
REV='032f0badab7b830641af4573b550496e3243a797'
R='research/full_network_rebuild_20261219/'
P=R+'cycle_13/'
FIX=P+'fixed_clock_01/'
S='src/dn_sca_tus/full_network/'
REG='f10a9914b1d6a5466e5fe045054bf163ba02d83e96263c4f0f9f817e03e935d4'
sha=lambda b:hashlib.sha256(b).hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
require(len(sys.argv)==2 and Path(sys.argv[1]).resolve().is_relative_to('/tmp'), 'new path below /tmp required')
OUT=Path(sys.argv[1]).resolve()
OUT.mkdir(exist_ok=False)
require(sha(Path(__file__).with_name('CRITERIA_zh.md').read_bytes())==REG,'registration changed')
files={}
def src(path):
    require('raw' not in Path(path).parts and '..' not in Path(path).parts and path.startswith((R,S,'scripts/research/')),path)
    data=subprocess.check_output(['git','--no-replace-objects','-C',ROOT,'show',REV+':'+path],env={k:v for k,v in os.environ.items() if not k.startswith('GIT_')})
    oid=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\x00'+data).hexdigest()
    files[path]=dict(path=path,commit=REV,git_blob_sha1=oid,sha256=sha(data),bytes=len(data))
    return data
def js(path):return json.loads(src(path))
def output(name,rows):
    with (OUT/(name+'.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
def jwrite(name,record):
    (OUT/(name+'.json')).write_text(json.dumps(record,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def joined(seq): return ' '.join(map(str,sorted(seq)))
def dec(q):return D(q.numerator)/D(q.denominator)
def printable(q):return None if q is None else format(dec(q) if isinstance(q,F) else q,'.19g')
def checked(data,meta,label):
    require(len(data)==meta['bytes'] and sha(data)==meta['sha256'],label+' manifest mismatch')
    return data
def stream_ok(ev,n,max_tick):
    require(ev.ndim==2 and ev.shape[1]==2 and ev.dtype==np.dtype('<i4'),'invalid event format')
    tick,gid=ev.T
    require(np.all((tick>0)&(tick<=max_tick)&(gid>=0)&(gid<n)),'invalid event range')
    require(np.all(np.diff(tick.astype(np.int64)*n+gid)>0),'non-monotone or duplicate')
def isi(seq):
    gaps=[b-a for a,b in zip(seq,seq[1:])]
    if len(gaps)<2:return None
    require(min(gaps)>0,'zero gap')
    # Exact rational variance using centered integer intervals. Only square roots are inexact.
    mu=F(sum(gaps),len(gaps))
    r=sum((F(g)-mu)**2 for g in gaps)/(len(gaps)-1)/mu**2
    cv=dec(r).sqrt()
    cv2=sum(F(2*abs(y-x),x+y) for x,y in zip(gaps,gaps[1:]))/(len(gaps)-1)
    require(abs(float(cv)-statistics.stdev(gaps)/statistics.mean(gaps))<1e-13,'sample CV')
    q=np.array(gaps,dtype=float)
    require(abs(float(cv2)-float(np.mean(2*np.abs(np.diff(q))/(q[1:]+q[:-1]))))<1e-13,'CV2')
    return cv,cv2
def contacts(emissions,fanout,lo,hi,delay):
    # Integer departure ticks, arrival ticks, number of outgoing contacts
    triples=[(t,t+delay,fanout[g]) for t,g in emissions if fanout[g]]
    c=lambda condition:sum(w for t,r,w in triples if condition(t,r))
    gen=c(lambda t,r:lo<t<=hi)
    carry=c(lambda t,r:t<=lo<=r)
    pending=c(lambda t,r:t<=hi<=r)
    hit=c(lambda t,r:lo<=r<hi)
    require(gen+carry-pending==hit,'contact flow')
    return dict(projecting_spikes=sum(lo<t<=hi for t,r,w in triples),generated=gen,carry=carry,
                pending=pending,arrived=hit,at_start=c(lambda t,r:r==lo),at_end=c(lambda t,r:r==hi),
                wrong_right_closed=c(lambda t,r:lo<r<=hi))
def direct(full,tail,arrival):return full>0 and tail<0 and arrival>0
def mfdir(full,tail):
    if full is None or tail is None:return None
    return full>0 and tail<0
def tests():
    require(isi([1,4]) is None and isi([1,3,5])==(0,0),'ISI boundary')
    v=isi([1,3,7])
    require(abs(float(v[0])-math.sqrt(2)/3)<1e-15 and v[1]==F(2,3),'hand ISI')
    for arr in ([[1,0],[1,0]],[[2,0],[1,1]],[[1,2]],[[0,0]],[[11,0]]):
        try:stream_ok(np.array(arr,dtype='<i4'),2,10)
        except ValueError:continue
        raise ValueError('bad event accepted')
    e=[(t,1) for t in (6,7,8,10,11,16,17,20)]+[(11,2)]
    a=contacts(e,{1:2,2:0},10,20,3)
    require((a['generated'],a['carry'],a['pending'],a['arrived'],a['at_start'],a['at_end'])==(8,6,4,10,2,2),'hand arrivals')
    b=contacts([(8,1),(10,1)],{1:3},10,11,3)
    require((b['carry'],b['arrived'],b['pending'])==(6,0,6),'shorter than delay')
    require(direct(1,-1,1) and not direct(0,-1,1) and not direct(1,-1,0) and not direct(1,0,1),'strict direct')
    require(mfdir(None,1) is None and mfdir(1,-1) and not mfdir(1,0) and not mfdir(-1,1),'strict MF')
    print('PASS hand ISI, two boundary cases, five corrupt-event cases, strict gates, empty supports',flush=True)
tests()
design=js(FIX+'design.json')
for path in (P+'fixed_route_clock_protocol.md',P+'route_grid_protocol.md',P+'route_native_protocol.md',P+'route_onset_protocol.md',
             P+'projection_flow_protocol.md',S+'backend/neural.py',S+'contract.py',S+'terminal.py',S+'runner.py',
             S+'interval_support.py','scripts/research/network_spike_support.py','scripts/research/network_rescore.py',R+'cycle_04/routes_01/protocol.json'):
    src(path)  # declaration provenance only
man=js(S+'manifest_v2.json')
par=js(S+'backend/neural_parameters.json')
require(np.__version__==design['numpy'],'numpy version')
require((design['mode'],design['seed'],design['event_step_ms'],design['stop_ms'],design['exchange_ms'],design['gate'],design['prefix_ms'])==('MP',20261219,.1,2180,.5,'A',2000),'design conditions')
def build_graph():
    # Regenerate the static connectivity alone. No membrane update or state replay.
    pools={}
    start=0
    for pop in man['populations']:
        name=pop['name']
        n=pop['count']
        require(n==par['populations'][name][0],'population count')
        pools[name]=range(start,start+n)
        start+=n
    require(start==2576 and len(pools['Lat_E_L'])==225 and len(pools['VL_R'])==64,'rosters')
    rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence(20261219,spawn_key=(1,))))
    candidates=sorted(pools['Lat_E_L'][i] for i in rng.choice(225,64,replace=False))
    mask=bytes(int(g in candidates) for g in range(start))
    require(sha(mask)==man['projection_mask_sha256'],'projection mask')
    es=[]
    port={'EX':0,'IN':1,'SLOW':2,'LATIN':3}
    with np.load(io.BytesIO(src(S+'backend/scaffold_edges.npz')),allow_pickle=False) as fixed:
        for idx,record in enumerate(par['scaffold_paths'].values()):
            a,b,k,p=record[:4]
            es.extend((pools[a][int(u)],pools[b][int(v)],idx,port[p]) for u,v in fixed[k])
    require(len(es)==man['registered_core_edges'],'registered edges')
    for idx,(name,(a,b,k,p,delay,w,rule)) in enumerate(par['new_paths'].items(),len(par['scaffold_paths'])):
        if p=='LATIN':
            require((name,a,b,k,delay,w,rule)==('Lat_to_VL','Lat_E_L','VL_R',12,3,1,'candidate_projection'),'path config')
            pid=idx
        for local,dest in enumerate(pools[b]):
            source=pools[a]
            if rule=='candidate_projection':source=candidates
            elif rule=='LF':source=source[:len(source)//4]
            elif rule=='left_flex':
                if local//(len(pools[b])//16) not in (0,2):continue
            elif rule in ('homonymous','limb'):
                partitions=16 if rule=='homonymous' else 4
                block=local*partitions//len(pools[b])
                chunk=len(source)//partitions
                source=source[block*chunk:(block+1)*chunk]
            else:require(rule=='all','unsupported map')
            possible=[g for g in source if g!=dest]
            chosen=rng.choice(len(possible),size=k,replace=False)
            es.extend((possible[i],dest,idx,port[p]) for i in chosen)
    es.sort(key=lambda e:(e[0],e[2],e[1]))
    topo=sha(np.asarray(es,dtype='<i4').tobytes())
    require(topo==man['default_graph_sha256'] and len(es)==man['dynamic_backend_edges'],'full graph SHA')
    proj=[(u,v) for u,v,i,p in es if i==pid]
    fan=Counter(u for u,v in proj)
    require(set(fan)==set(candidates) and len(set(proj))==len(proj)==768 and set(Counter(v for u,v in proj).values())=={12},'projection integrity')
    dig={step:sha(np.asarray([(u,v,pid,3000//step,3) for u,v in proj],dtype='<i4').tobytes()) for step in (100,50,25)}
    output('fanout',[dict(gid=g,positive_fanout=fan[g]) for g in pools['Lat_E_L']])
    jwrite('graph',dict(topology_sha256=topo,candidate_mask_sha256=sha(mask),edges=len(es),projection_edges=len(proj),projection_sha256=dig,
                        projection_sources=len(fan),projection_targets=len(pools['VL_R']),lat_start=pools['Lat_E_L'].start,vl_start=pools['VL_R'].start,
                        lat_n=225,vl_n=64,projection_delay_us=3000,peak_nS=1))
    print('PASS full topology and mask',topo,flush=True)
    return start,pools,proj,fan,dig
N,pools,proj,fan,dig=build_graph()
LAT=pools['Lat_E_L']
VL=pools['VL_R']
steps=(100,50,25)
solvers=('euler','exponential_midpoint')
grids=[(s,t) for s in solvers for t in steps]
arms=('sham','direct','mf')
clocks=('original','fixed')
windows={'full':2000000,'tail':2120500}
armspec={(x['solver'],x['step_us'],x['arm']):x for x in design['arms']}
require(len(design['arms'])==18 and set(armspec)=={(s,t,a) for s,t in grids for a in arms},'design coverage')
indices={path:js(path+'sha256.json') for path in (R+'cycle_02/lat_v2/',P+'route_grid_01/',P+'route_delay_01/',FIX)}
require(indices[FIX]['design.json']['sha256']==files[FIX+'design.json']['sha256'],'indexed design')
for path,info in files.items():
    if path in design['source_sha256']:require(design['source_sha256'][path]==info['sha256'],'design source '+path)
def get_indexed(path):
    root=next(p for p in indices if path.startswith(p))
    return checked(src(path),indices[root][path[len(root):]],path)
identity=[]
events={}
signatures=set()
def retrieve(key,clock):
    solver,step,arm=key
    item=armspec[key]
    hist=item['historical_only']
    require(hist==(solver=='euler' and step!=100 and arm=='sham'),'historical flag')
    require(item['simulate']==(arm!='sham' and step!=100) and item['tag']==f'{solver}_{step:03d}_{arm}','arm flag')
    new=clock=='fixed' and item['simulate']
    path=FIX+item['tag'] if new else R+item['reference']
    npz=path if hist else path+'/raw.npz'
    receipt=path[:-4]+'.json' if hist else path+'/receipt.json'
    meta=json.loads(get_indexed(receipt))
    if hist:meta=meta['receipt']
    with np.load(io.BytesIO(get_indexed(npz)),allow_pickle=False) as ar:
        ev=ar['events']
        calls=all(f'call_{k}' in ar.files for k in ['serial','tick','gid','port','peak'])
    require(calls!=hist,'call field status')
    graph=meta['graph']
    require(graph['structure_seed']==meta['seed']==20261219 and meta['exchange_ms']==.5 and meta['mode']=='MP','run settings')
    require(meta['duration_ms']==(5000 if hist else 2180) and meta['dt_ms']==step/1000,'dt and duration')
    require(meta['tus_route']==dict(sham='sham',direct='direct_lcn',mf='sensory_auditory')[arm] and
            meta['condition']==('D_sham' if arm=='sham' else 'D_TUS'),'arm label '+path)
    require(not meta['overrides']['intrinsic'] and not meta['overrides']['pathways'],'overrides')
    require(graph['topology_sha256']==man['default_graph_sha256'],'graph '+path)
    signatures.add((graph['effective_synapses_sha256'],graph['effective_cells_sha256']))
    stated_solver=meta.get('numerics',{}).get('membrane_solver')
    require(stated_solver==(None if hist else solver),'solver declaration')
    if not hist:
        r=meta['terminal_projection']
        require((r['projection_edge_sha256'],r['contact_peak_nS'],r['delay_ticks'],r['edge_count'])==(dig[step],1,3000//step,768),'projection sha '+path)
    stream_ok(ev,N,int(meta['duration_ms']*1000)//step)
    h=sha(ev.tobytes())
    require(h==meta['spike_sha256'] and len(ev)==meta['n_spikes'],'event receipt')
    pre=sha(ev[ev[:,0]<=2020000//step].tobytes())
    require(pre==item['pre_sha256']==item['sham_pre_sha256'],'pre-sha '+path)
    trial=ev[ev[:,0]<=2180000//step].copy()
    identity.append(dict(solver=solver,step_us=step,arm=arm,usage='new_fixed' if new else ('original' if item['simulate'] else 'both'),
                         historical_only=hist,solver_field=stated_solver,call_fields_present=calls,projection_sha_checked=not hist,
                         raw_n=len(ev),through_2180_n=len(trial),raw_event_sha256=h,pre_2020_sha256=pre,topology=graph['topology_sha256'],
                         synapses=graph['effective_synapses_sha256'],cells=graph['effective_cells_sha256'],archive=npz))
    return trial
for k,spec in armspec.items():
    events[('original',)+k] = retrieve(k,'original')
    events[('fixed',)+k] = retrieve(k,'fixed') if spec['simulate'] else events[('original',)+k]
require(len(identity)==len(set(x['archive'] for x in identity))==26 and len(signatures)==1,'source identities')
for solver,step in grids:
    prefix=lambda ev:ev[ev[:,0]<=2020000//step]
    sham=events['original',solver,step,'sham']
    for clock in clocks:
        for arm in arms:
            require(np.array_equal(prefix(sham),prefix(events[clock,solver,step,arm])),'history mismatch')
output('archive_identity',identity)
output('source_git_hashes',[files[k] for k in sorted(files)])
print('PASS all 26 source identities, 24 new-format projection hashes, 36 prefixes',flush=True)
stats={}
support={}
isi_map={}
roster=[]
def masked(ev,gids):
    return ev[(ev[:,1]>=gids.start)&(ev[:,1]<gids.stop)]
for (clock,solver,step,arm),ev in events.items():
    lat=masked(ev,LAT)
    vl=masked(ev,VL)
    series=defaultdict(list)
    for t,g in lat:series[int(g)].append(int(t))
    for win,start in windows.items():
        lo=start//step
        hi=2180000//step
        lag=3000//step
        key=(clock,solver,step,arm,win)
        sub={g:[t for t in series[g] if lo<t<=hi] for g in LAT}
        derived=contacts(lat.tolist(),fan,lo,hi,lag)
        # A second count scans each physical edge in the source-shifted interval.
        independent=sum(sum(lo-lag<=x<hi-lag for x in series[u]) for u,v in proj)
        require(derived['arrived']==independent,'arrival by edge')
        count=sum(len(v) for v in sub.values())
        require(count==np.count_nonzero(lat[:,0]>lo),'Lat count check')
        vl_n=int(np.count_nonzero(vl[:,0]>lo))
        require(vl_n==sum(int(g) in VL for g in ev[ev[:,0]>lo,1]),'VL count check')
        iso={g:isi(seq) for g,seq in sub.items() if len(seq)>=3}
        support[key]=set(iso)
        isi_map[key]=iso
        stats[key]=dict(clock=clock,solver=solver,step_us=step,arm=arm,window=win,lat_n=225,lat_spikes=count,
                        active_n=sum(bool(v) for v in sub.values()),at_least_3_n=len(iso),vl_n=64,vl_spikes=vl_n,**derived)
        for g,seq in sub.items():
            cv,cv2=iso.get(g,(None,None))
            roster.append(dict(clock=clock,solver=solver,step_us=step,arm=arm,window=win,gid=g,n=len(seq),isi_cv=printable(cv),cv2=printable(cv2)))
output('counts',list(stats.values()))
output('lat_by_gid',roster)
print('PASS 72 arm windows, two arrival derivations, 16200 address rows, CV/CV2 arithmetic',flush=True)
changes=[]
diffs=[]
for s,t in grids:
    for arm in arms:
        orig=events['original',s,t,arm]
        fix=events['fixed',s,t,arm]
        shared=orig is fix
        for win,bound in {'record':0,**windows}.items():
            def vals(ev):
                x=ev[ev[:,0]>bound//t]
                return x[:,0].astype(np.int64)*N+x[:,1]
            old,new=vals(orig),vals(fix)
            drop=np.setdiff1d(old,new,assume_unique=True)
            add=np.setdiff1d(new,old,assume_unique=True)
            if win=='record':require(all(len(x)==0 or x[0]//N>2020000//t for x in (drop,add)),'early asymmetry')
            else:
                pair=lambda ev:set(map(tuple,ev[ev[:,0]>bound//t].tolist()))
                distinct=pair(orig)^pair(fix)
                require(distinct=={divmod(int(x),N) for vec in (drop,add) for x in vec},'tuple vs encoded difference')
            for pop,group in [('network',range(N)),('lat',LAT),('vl',VL)]:
                select=lambda x:x[((x%N)>=group.start)&((x%N)<group.stop)]
                d,a=select(drop),select(add)
                comb=np.concatenate([d,a])
                net=len(a)-len(d)
                require(len(select(new))-len(select(old))==net,'net difference')
                if win!='record' and pop!='network':
                    field=pop+'_spikes'
                    require(net==stats['fixed',s,t,arm,win][field]-stats['original',s,t,arm,win][field],'delta vs raw')
                diffs.append(dict(solver=s,step_us=t,arm=arm,shared_file=shared,window=win,population=pop,
                                  original_n=len(select(old)),fixed_n=len(select(new)),only_original=len(d),only_fixed=len(a),
                                  net=net,symmetric=len(comb),changed_gids=len(np.unique(comb%N)),
                                  first_difference_us=None if not len(comb) else int(comb.min()//N)*t,
                                  last_difference_us=None if not len(comb) else int(comb.max()//N)*t))
            if win!='record':
                labels=dict(solver=s,step_us=t,arm=arm,shared_file=shared,window=win)
                for field in ('lat_spikes','vl_spikes','projecting_spikes','generated','carry','pending','arrived'):
                    labels[field+'_fixed_minus_original']=stats['fixed',s,t,arm,win][field]-stats['original',s,t,arm,win][field]
                changes.append(labels)
output('symmetric_difference',diffs)
output('clock_count_deltas',changes)
print('PASS event differences and net changes',flush=True)
def pair(c,s,t,w):
    return support[c,s,t,'mf',w] & support[c,s,t,'sham',w]
local={(c,s,t):set.intersection(*(pair(c,s,t,w) for w in windows)) for s,t in grids for c in clocks}
six={c:set.intersection(*(local[c,s,t] for s,t in grids)) for c in clocks}
both=set.intersection(*six.values())
def mean_delta(vals1,vals0):
    if len(vals1)==0:return None,None,None
    avg=lambda x:sum(x)/len(x)
    a,b=avg(vals1),avg(vals0)
    delta=avg([x-y for x,y in zip(vals1,vals0)])
    require(abs((a-b)-delta)<D('1e-66'),'mean difference')
    if isinstance(delta,D) and abs(delta)<D('1e-52'):
        require(vals1==vals0,'unresolved tiny CV')
        delta=D(0)
    return a,b,delta
def estimate(c,s,t,w,gids,index):
    def vals(arm):
        d=isi_map[c,s,t,arm,w]
        return [d[g][index] for g in sorted(gids)]
    return mean_delta(vals('mf'),vals('sham'))
levels=('pair_window','pair_both_windows','clock_six','matched_grid_clocks','both_clocks_all')
scores={}
cvrows=[]
for c in clocks:
    for s,t in grids:
        for w in windows:
            sets=(pair(c,s,t,w),local[c,s,t],six[c],local['original',s,t]&local['fixed',s,t],both)
            for level,roster_ids in zip(levels,sets):
                row=dict(clock=c,solver=s,step_us=t,window=w,support=level,n=len(roster_ids),gids=joined(roster_ids))
                for i,metric in enumerate(('isi_cv','cv2')):
                    m,h,d=estimate(c,s,t,w,roster_ids,i)
                    scores[c,s,t,w,level,metric]=d
                    row[metric+'_mf']=printable(m)
                    row[metric+'_sham']=printable(h)
                    row[metric+'_delta']=printable(d)
                cvrows.append(row)
output('mf_means_and_rosters',cvrows)
paired=[]
for s,t in grids:
    for w in windows:
        for level,roster_ids in [('matched_grid_clocks',local['original',s,t]&local['fixed',s,t]),('both_clocks_all',both)]:
            q=dict(solver=s,step_us=t,window=w,support=level,n=len(roster_ids))
            for i,metric in enumerate(('isi_cv','cv2')):
                o=scores['original',s,t,w,level,metric]
                f=scores['fixed',s,t,w,level,metric]
                q[metric+'_original']=printable(o)
                q[metric+'_fixed']=printable(f)
                d=None if o is None else f-o
                q[metric+'_fixed_minus_original']=printable(d)
                q[metric+'_sign_reversal']=None if o is None else f*o<0
                for arm in ('sham','mf'):
                    old,now=[[isi_map[clock,s,t,arm,w][g][i] for g in sorted(roster_ids)] for clock in clocks]
                    dd=mean_delta(now,old)[2]
                    require(dd is None or abs(dd-(0 if arm=='sham' else d))<D('1e-65'),'sham or clock identity')
            paired.append(q)
output('clock_mf_deltas',paired)
gates=[]
for c in clocks:
    for s,t in grids:
        def delta(w,field):return stats[c,s,t,'direct',w][field]-stats[c,s,t,'sham',w][field]
        full=delta('full','lat_spikes')
        tail=delta('tail','lat_spikes')
        arr=delta('tail','arrived')
        row=dict(clock=c,solver=s,step_us=t,d_lat_full=full,d_lat_tail=tail,d_arrival_full=delta('full','arrived'),d_arrival_tail=arr,
                 d_vl_full=delta('full','vl_spikes'),d_vl_tail=delta('tail','vl_spikes'),direct_pass=direct(full,tail,arr),
                 wrong_tail_arrival=delta('tail','wrong_right_closed'),wrong_direct_pass=direct(full,tail,delta('tail','wrong_right_closed')))
        for lab,level,ids in [('local','pair_both_windows',local[c,s,t]),('six','clock_six',six[c]),('all','both_clocks_all',both)]:
            row[lab+'_n']=len(ids)
            for metric in ('isi_cv','cv2'):
                for w in windows:
                    row[lab+'_'+metric+'_'+w]=printable(scores[c,s,t,w,level,metric])
            row[lab+'_pass']=mfdir(*(scores[c,s,t,w,level,'isi_cv'] for w in windows))
        gates.append(row)
output('gates',gates)
overview={}
for c in clocks:
    overview[c]={'six_n':len(six[c]),'six_gids':sorted(six[c])}
    for field in ('direct','local','six','all'):
        flags=[x[field+'_pass'] for x in gates if x['clock']==c]
        overview[c][field]=dict(passed=flags.count(True),failed=flags.count(False),unavailable=flags.count(None),
                                 six_of_six=all(flags) if None not in flags else (False if False in flags else None))
overview['both_n']=len(both)
overview['both_gids']=sorted(both)
overview['independent_arms_with_differences']={pop:sum(1 for d in diffs if d['window']=='record' and d['population']==pop and d['symmetric'] and not d['shared_file']) for pop in ('network','lat','vl')}
jwrite('summary',overview)
print('PASS intersections, paired means, deltas and six-cell direction scoring')
print(json.dumps(overview,ensure_ascii=False))
# Post hoc arithmetic diagnostics. They do not replace any predeclared gate.
split=[]
leverage=[]
for c in clocks:
    for s,t in grids:
        loc=local[c,s,t]
        for win in windows:
            for i,metric in enumerate(('isi_cv','cv2')):
                a=estimate(c,s,t,win,both,i)[2]
                b=estimate(c,s,t,win,loc-both,i)[2]
                whole=estimate(c,s,t,win,loc,i)[2]
                if a is not None and b is not None:
                    require(abs((a*len(both)+b*len(loc-both))/len(loc)-whole)<D('1e-65'),'decomposition')
                split.append(dict(clock=c,solver=s,step_us=t,window=win,metric=metric,
                                  local_n=len(loc),all_n=len(both),only_local_n=len(loc-both),local_delta=printable(whole),
                                  all_delta=printable(a),only_local_delta=printable(b),sign_flip=bool(a*whole<0) if a is not None else None,
                                  local_roster_changed=local['original',s,t]!=local['fixed',s,t]))
        for what,ids in [('local',loc),('all',both)]:
            if len(ids)<2:continue
            pass_ids=[]
            effects={w:{} for w in windows}
            for w in windows:
                for g in sorted(ids):effects[w][g]=isi_map[c,s,t,'mf',w][g][0]-isi_map[c,s,t,'sham',w][g][0]
            base={w:sum(effects[w].values())/len(ids) for w in windows}
            for g in sorted(ids):
                if mfdir(*[(base[w]*len(ids)-effects[w][g])/(len(ids)-1) for w in windows]):pass_ids.append(g)
            flag=mfdir(*base.values())
            changed_gid=(ids-set(pass_ids)) if flag else set(pass_ids)
            leverage.append(dict(clock=c,solver=s,step_us=t,support=what,n=len(ids),original_pass=flag,
                                 omit_one_pass_n=len(pass_ids),changed_n=len(changed_gid),changed_gids=joined(changed_gid)))
output('posthoc_split',split)
output('posthoc_omit_one',leverage)
print('PASS posthoc arithmetic checks, no gate replacement')
