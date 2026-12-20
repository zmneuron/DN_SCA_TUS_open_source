#!/usr/bin/env python3
"""Offline support review of immutable cycle_10 blobs. No model code imported."""
from pathlib import Path
import csv, gzip, hashlib, io, json, math, platform, subprocess, sys
if not __debug__: raise SystemExit("Run without -O so every integrity check executes.")
import numpy as np
ROOT=Path(sys.argv[1] if len(sys.argv)>1 else '/root/work/DN_SCA_TUS_full_network_rebuild')
OUT=Path(__file__).resolve().parent
REV='f1bcbc2204198b41a184609b96684df3758d5b2e'
BASE='research/full_network_rebuild_20261219/cycle_10/'
LATE=BASE+'late_01/'
MAN='src/dn_sca_tus/full_network/manifest_v2.json'
PRO=BASE+'late_protocol.md'
TRUST='8fbd80feac9b6f929c79e4b002a8b186d8958469513c482752455c9310938fe3'
states=('DD','UD','DU','UU')
settings=[(s,h) for s in ('euler','exponential_midpoint') for h in (10,20,40)] # ticks / ms
names=[('E' if s=='euler' else 'M')+str(1000//h) for s,h in settings]
main=(2000,5000)
windows=[main,(2000,2400),(4600,5000)]+[(a,a+400) for a in range(100,4900,400)]+[(100,b) for b in range(1000,5001,1000)]+[(a,a+1000) for a in range(2000,5000,1000)]
ks=(3,11,31)
measures=['spike_count','firing_rate_hz','active_fraction','isi_cv','cv2','long_pause_fraction','long_pause_time_fraction']
labels=['count','Hz','active','CV','CV2','pause_fraction','pause_time']
diffkeys=['delta_input','delta_intrinsic','delta_total','interaction']
def git(*args):
    return subprocess.check_output(['git','--no-optional-locks','--no-replace-objects','-C',str(ROOT),*args])
def sha(data):return hashlib.sha256(data).hexdigest()
def read(p):return git('show',REV+':'+p)
def write_csv(name,head,rows):
    def norm(v):
        if isinstance(v,(np.floating,float)):return format(float(v),'.16g') if math.isfinite(v) else ''
        return v
    with (OUT/name).open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(head)
        for r in rows:
            assert len(r)==len(head),(name,r)
            w.writerow(list(map(norm,r)))
def dump(name,x):(OUT/name).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def gidsha(gids):return sha(np.asarray(gids,dtype='<i4').tobytes())
def intervals(events,h,window,N):
    """Return per-cell integer counts and unweighted ISI-derived features.
    Exact integer first and second moments before final square root and scaling.
    Events are grouped by GID with a stable order within neuron."""
    a,b=window
    x=events[np.searchsorted(events[:,0],a*h,side='right'):np.searchsorted(events[:,0],b*h,side='right')]
    x=x[x[:,1].argsort(kind='stable')].astype(np.int64)
    ticks,gids=x.T
    n=np.bincount(gids,minlength=N)
    feat=np.full((N,len(measures)),np.nan)
    feat[:,0]=n;feat[:,1]=n*1000/(b-a);feat[:,2]=(n>0)
    ok=gids[1:]==gids[:-1]
    gap=np.diff(ticks)[ok];idgap=gids[1:][ok]
    assert (gap>0).all() and np.max(gap,initial=0)<=200000
    def by_gap(weights):return np.bincount(idgap,weights=weights,minlength=N).astype(np.int64)
    s=by_gap(gap);sq=by_gap(gap*gap)
    p=n>=2
    long=gap>100*h
    feat[p,5]=by_gap(long)[p]/(n[p]-1);feat[p,6]=by_gap(long*gap)[p]/s[p]
    q=n>=3;m=n[q]-1
    varnum=m*sq[q]-s[q]**2
    assert (varnum>=0).all()
    feat[q,3]=np.sqrt(varnum/(m*(m-1)))*m/s[q]
    pair=idgap[1:]==idgap[:-1]
    cv2=2*np.abs(gap[1:][pair]-gap[:-1][pair])/(gap[1:][pair]+gap[:-1][pair])
    feat[q,4]=np.bincount(idgap[1:][pair],weights=cv2,minlength=N)[q]/(m-1)
    return feat
def delta(v):
    dd,ud,du,uu=v
    return np.array([ud-dd,du-dd,uu-dd,(uu-ud)-(du-dd)])
def fixed(v,mask):
    return np.mean(v[:,:,mask],axis=-1) if mask.any() else np.full((6,4),np.nan)
def dirs(d):
    if not np.all(np.isfinite(d)):return 'NA'
    signs=set(np.sign(d))
    return ('mixed_zero' if len(signs)==3 else 'mixed' if -1 in signs and 1 in signs else 'zero' if signs=={0} else 'touch_zero' if 0 in signs else '+' if 1 in signs else '-')
def ingest():
    assert git('rev-parse',REV+'^{commit}').decode().strip()==REV
    root=read(LATE+'sha256.json');assert sha(root)==TRUST
    checks=json.loads(root)
    blobs={k:read(LATE+k) for k in checks}
    assert len(checks)==44 and {f[len(LATE):] for f in git('ls-tree','-r','--name-only',REV,'--',LATE).decode().splitlines()}==set(checks)|{'sha256.json'}
    assert all(checks[k]==dict(sha256=sha(v),bytes=len(v)) for k,v in blobs.items())
    plan=json.loads(blobs['plan.json']);rec=json.loads(blobs['receipt.json'])
    assert plan['source_sha256']==rec['source_sha256']
    assert all(sha(read(k))==plan['source_sha256'][k] for k in (MAN,PRO))
    manifest=json.loads(read(MAN))
    pop={};N=0
    for r in manifest['populations']:
        pop[r['name']]=np.arange(N,N+r['count']);N+=r['count']
    assert N==manifest['canonical_reduced_total_cells']==2576 and len(pop)==22
    tg=pop['Lat_E_L'];assert np.array_equal(tg,np.arange(1582,1807))
    assert rec['all_computed'] and rec['animal_count']==0 and not rec['biological_validation']
    assert plan['seed']==202612271 and [plan['first_observed_ms'],plan['end_ms']]==list(main)
    assert plan['grid']==[[s,1/h] for s,h in settings] and len(rec['grid'])==6
    receipts=[];table=[];W={w:[] for w in windows}; signatures=[];early=[]
    for j,(sol,h) in enumerate(settings):
        d=sol+'_'+str(10000//h)+'/'
        status=json.loads(blobs[d+'status.json']);start=json.loads(blobs[d+'start.json'])
        assert start==dict(seed=plan['seed'],solver=sol,dt_ms=1/h,directory=d[:-1])
        assert rec['grid'][j]==status and status['complete'] and all(status[k]==v for k,v in start.items())
        exchange=json.loads(gzip.decompress(blobs[d+'exchange.json.gz']))
        assert exchange['analysis_window_ms']==list(main) and exchange['metric']==measures[1]
        assert exchange['input_comparison']['both_sham'] and not exchange['biological_validation'] and exchange['animal_count']==0
        receipts.append(exchange)
        maxq=0
        for state in states:
            sr=exchange['state_receipts'][state]
            assert sr['seed']==plan['seed'] and sr['duration_ms']==5000 and sr['dt_ms']==1/h and sr['exchange_ms']==.5
            assert sr['mode']=='MP' and sr['tus_route']=='sham' and sr['waveform_drive'] is None
            beh=sr['behavior'];assert not beh['observed'] and not beh['generated'] and beh['incomplete']
            assert sr['animal_count']==0 and not sr['biological_validation']
            assert sr['terminal_window_ms']==list(main)
            cmd=sr['command_clock']; assert cmd['sampling']=='constant_zero' and cmd['provider_calls']==cmd['engagement_integral_ms']==0 and cmd['ticks']==5000*h and cmd['held_steps']==h//2
            exp=sr['exposure_delivery'];assert exp['status']=='sham' and exp['integrated_events_per_cell']==exp['scheduled_events_per_cell']==exp['pending_events_per_cell']==exp['native_injection_count']==0
            assert exp['completed_blocks']==10000
            gr=sr['graph'];assert gr['structure_seed']==manifest['seed']==20261219 and gr['topology_sha256']==manifest['default_graph_sha256']
            assert sr['dynamic_backend_cells']==N and sr['dynamic_backend_edges']==manifest['dynamic_backend_edges'] and sr['dynamic_backend_pathways']==manifest['dynamic_backend_pathways']
            signatures.append((state,gr['effective_synapses_sha256'],gr['effective_cells_sha256']))
            ovs=sr['overrides']; assert ovs['profile_name']==state
            assert ovs['pathways']=={'purkinje_to_dn_excitatory_glutamatergic':1.1 if state[0]=='D' else .9}
            assert ovs['intrinsic']=={'Lat_E_L':{'bias_pA':185.0 if state[1]=='D' else 190.0}}
            nu=sr['numerics']; assert nu['membrane_solver']==sol and nu['dt_ms']==1/h and nu['updates_over_one']==0
            maxq=max(maxq,nu['max_hG_over_C'])
            port=sr['port_observation'];sp=port['source_split']
            assert [port['start_ms'],port['stop_ms']]==list(main) and [sp['start_tick'],sp['stop_tick']]==[h*i for i in main]
            with np.load(io.BytesIO(blobs[d+state+'.npz']),allow_pickle=False) as z:
                ev,stats,dl,arr=[z[k] for k in ('events','stats','delivered','arrivals')]
            assert ev.dtype==np.dtype('<i4') and ev.shape==(sr['n_spikes'],2) and len(ev)==status['n_spikes'][state]
            assert sha(ev.tobytes())==sr['spike_sha256'] and sha(stats.tobytes())==port['stats_sha256']
            assert sha(dl.tobytes())==sp['delivered_sha256'] and sha(arr.tobytes())==sp['arrivals_sha256']
            assert np.array_equal(stats,dl[0]) and not np.any(dl[1:]) and not np.any(arr[1:])
            assert np.isfinite(stats).all() and np.isfinite(arr).all()
            t,g=ev.T;assert t.min()>=1 and t.max()<=5000*h and g.min()>=0 and g.max()<N
            assert np.all((np.diff(t)>0)|((np.diff(t)==0)&(np.diff(g)>0)))
            counts=np.bincount(g,minlength=N)
            assert sr['population_spike_counts']=={k:int(counts[I].sum()) for k,I in pop.items()}
            W[main].append(intervals(ev,h,main,N))
            lat=ev[(g>=tg.min())&(g<=tg.max())].copy();lat[:,1]-=tg.min()
            for w in windows[1:]: W[w].append(intervals(lat,h,w,len(tg)))
            early_win=(100,500);early_data=W[early_win][-1]
            for u in np.flatnonzero(early_data[:,0]>=3):
                ticks=lat[(lat[:,1]==u)&(lat[:,0]>100*h)&(lat[:,0]<=500*h),0]
                early.append([names[j],state,tg[u],h,' '.join(map(str,ticks)),*early_data[u,[0,1,3,4]]])
            table.append([names[j],state,len(ev),len(lat),int(W[main][-1][:,0].sum()),int(W[main][-1][tg,0].sum()),int((t==2000*h).sum()),int((t==5000*h).sum()),int((lat[:,0]==2000*h).sum()),int((lat[:,0]==5000*h).sum()),sr['spike_sha256']])
        assert maxq==status['max_q']
    for col in (1,2):
        assert len({r[col] for r in signatures})==2
        assert len({(r[0][col-1],r[col]) for r in signatures})==2
    write_csv("early_estimable.csv",["setting","state","gid","ticks_per_ms","ticks","count","Hz","CV","CV2"],early)
    write_csv('identity.csv',['setting','state','all_5s','lat_5s','all_main','lat_main','all_at_2000','all_at_5000','lat_at_2000','lat_at_5000','events_sha256'],table)
    dump('inputs.json',dict(commit=REV,sha256_json=TRUST,checked_files=len(blobs),protocol_sha256=sha(read(PRO)),manifest_sha256=sha(read(MAN)),python=platform.python_version(),numpy=np.__version__,events=sum(t[2] for t in table),main_events=sum(t[4] for t in table),lat_main_events=sum(t[5] for t in table),window_count=len(W),settings=dict(zip(names,[(s,1/h) for s,h in settings])),seed=plan['seed'],animal_count=0,biological_validation=False))
    return {w:np.stack(arr).reshape(6,4,-1,len(measures)) for w,arr in W.items()},pop,receipts

def receipt_check(mainall,pop,receipts):
    """Compare spike-derived fields, including state-specific and per-grid common masks."""
    records=[];fail=[];sizes=[]
    for j,ex in enumerate(receipts):
        for pname,gids in dict(pop,total=np.arange(mainall.shape[2])).items():
            x=mainall[j][:,gids,:]
            for m,key in enumerate(measures):
                cnt={k:0 for k in ('exact','null','float','failure')}
                maxerr=[0.,0.]
                def test(path,got,want,exact=False):
                    if want is None or isinstance(want,(float,np.floating)) and math.isnan(want):
                        tag='null';ok=got is None
                    elif exact:
                        tag='exact';ok=got==want
                    else:
                        tag='float';ok=(got is not None and math.isfinite(got) and math.isfinite(want))
                        if ok:
                            err=abs(got-want);scale=max(1.,abs(got))
                            ok=err<=1e-10*scale
                            maxerr[0]=max(maxerr[0],err);maxerr[1]=max(maxerr[1],err/scale)
                    cnt[tag]+=1
                    if not ok:
                        cnt['failure']+=1;fail.append([names[j],pname,key,path,got,want])
                v=x[:,:,m];avail=np.isfinite(v);shared=np.all(avail,axis=0)
                sub=ex['decompositions'][pname][key]
                if m==3:sizes.append([names[j],pname,len(gids),*avail.sum(axis=1),shared.sum(),gidsha(gids[shared])])
                for scope in ('all','common'):
                    a=sub[scope];readouts=[]
                    for i,state in enumerate(states):
                        mask=avail[i] if scope=='all' else shared;n=int(mask.sum())
                        avg=np.sum(v[i,mask]) if m==0 else np.mean(v[i,mask]) if n else np.nan
                        readouts.append(avg)
                        test(scope+'/'+state,a['readouts'][state],avg,m==0)
                        if scope=='all':
                            test(scope+'/n/'+state,a['n'][state],n,True)
                            if pname!='total':
                                pr=ex['population_readouts'][state][pname]
                                test('pop/'+state,pr[key],avg,m==0)
                                test('pop_n/'+state,pr['n_'+key],n,True)
                                if m==0:
                                    na=int((v[i]>0).sum())
                                    for field,val in dict(n_cells=len(gids),n_active=na,n_silent=len(gids)-na).items():
                                        test('pop_'+field+'/'+state,pr[field],val,True)
                            elif m==1:test('top/'+state,ex['readouts'][state],avg)
                    if scope=='common':
                        test('common/n',a['n'],int(shared.sum()),True)
                        test('common/gids',a['gid_sha256'],gidsha(gids[shared]),True)
                    dd=delta(readouts)
                    for dname,want in zip(diffkeys,dd):
                        test(scope+'/'+dname,a[dname],want,m==0)
                        if scope=='all' and pname=='total' and m==1:test('top/'+dname,ex[dname],want)
                    test(scope+'/closure',a['closure_error'],dd[2]-sum(dd[[0,1,3]]),m==0)
                records.append([names[j],pname,key,*cnt.values(),*maxerr])
    global_rows=[]
    for pname,gids in dict(pop,total=np.arange(mainall.shape[2])).items():
        counts=mainall[:,:,gids,0]
        for k in (2,*ks):
            mask=(counts>=k).all(axis=(0,1))
            global_rows.append([pname,len(gids),k,int(mask.sum()),*((counts>=k).all(axis=1).sum(axis=1)),gidsha(gids[mask])])
    write_csv('population_shared24.csv',['population','N','k','shared24',*names,'gid_sha256'],global_rows)
    write_csv('receipt_failures.csv',['setting','population','measure','path','receipt','reconstructed'],fail)
    write_csv('population_common.csv',['setting','population','N',*states,'common4','gid_sha256'],sizes)
    write_csv('receipt_audit.csv',['setting','population','measure','exact','null','float','failure','max_abs_error','max_scaled_error'],records)
    dump('receipt_summary.json',{k:float(max(r[i] for r in records)) if i>=7 else int(sum(r[i] for r in records)) for i,k in enumerate(['exact','null','float','failure','max_abs_error','max_scaled_error'],3)})
    return len(fail)

def matdelta(v):return np.array([delta(a) for a in v])
def compare(v,mask,m):
    if m==1: # as v contains rates, use integer spike counts in the calling code
        raise ValueError
    means=fixed(v,mask)
    return means,matdelta(means)
def measure(x,w,mask,m):
    if m==1:
        cnt,dd=compare(x[:,:,:,0],mask,0)
        dur=w[1]-w[0]
        return cnt*1000/dur,matdelta(np.sum(x[:,:,mask,0],axis=2))*1000/(mask.sum()*dur) if mask.any() else dd
    return compare(x[:,:,:,m],mask,m)
def compact(gids):
    if not len(gids):return ''
    spans=np.split(gids,np.where(np.diff(gids)!=1)[0]+1)
    return ' '.join(str(s[0]) if len(s)==1 else f'{s[0]}-{s[-1]}' for s in spans)
def support(W,pop):
    tg=pop['Lat_E_L']
    W={w:x[:,:,tg,:] if w==main else x for w,x in W.items()}
    masks={(w,k):np.all(x[:,:,:,0]>=k,axis=(0,1)) for w,x in W.items() for k in ks}
    sets=[];values=[];summary=[];qrows=[];cells=[];details=[];matching=[];js=[];raw=[];fail=[]
    def package(w,k,scope,mask,m,record=True):
        x=W[w]
        means,dd=measure(x,w,mask,m)
        if record:
            meta=[*w,k,scope,int(mask.sum()),labels[m]]
            for j,setting in enumerate(names):
                values.append([*meta,setting,*means[j],*dd[j]])
            for p,z in enumerate(dd.T):
                tag=dirs(z)
                refine=np.abs(z[[0,1,3,4,0,1,2]]-z[[1,2,4,5,3,4,5]])
                summary.append([*meta,diffkeys[p],tag,np.min(z),np.max(z),*refine])
                if tag not in ('+','-'):
                    fail.append([*meta,diffkeys[p],tag,*z])
        return means,dd
    for w,x in W.items():
        counts=x[:,:,:,0]
        package(w,0,'all225',np.ones(len(tg),dtype=bool),1)
        for j,s in enumerate(names):
            for i,st in enumerate(states):
                c=counts[j,i]
                raw.append([*w,s,st,int(c.sum()),int((c==0).sum()),int((c==1).sum()),int((c==2).sum()),*[int((c>=k).sum()) for k in ks],int(c.max())])
        for k in ks:
            sel=masks[w,k];avail=counts>=k
            a4=avail.all(axis=1).sum(axis=1)
            sets.append([*w,k,int(sel.sum()),*a4,int(avail.sum(axis=2).min()),int(avail.sum(axis=2).max()),gidsha(tg[sel]),compact(tg[sel])])
            for m in (3,4,1):package(w,k,'shared24',sel,m)
            if k==3:
                for m in (5,6):package(w,k,'shared24',sel,m)
            if w==main:
                for m in (3,4):
                    for j,s in enumerate(names):
                        for mode in ('per_state','common4','shared24'):
                            active=avail[j] if mode=='per_state' else np.tile(avail[j].all(axis=0) if mode=='common4' else sel,(4,1))
                            means=[np.mean(x[j,i,active[i],m]) for i in range(4)]
                            qrows.append([k,labels[m],s,mode,*active.sum(axis=1),*means,*delta(means)])
                    if sel.sum()>1:
                        for j,s in enumerate(names):
                            diffs=np.array([delta(x[j,:,u,m]) for u in np.flatnonzero(sel)])
                            for p,z in enumerate(diffs.T):
                                loo=(np.sum(z)-z)/(len(z)-1)
                                js.append([k,labels[m],s,diffkeys[p],sel.sum(),np.sum(z<0),np.sum(z==0),np.sum(z>0),np.mean(z),np.median(z),np.min(loo),np.max(loo),dirs(loo)])
        if w==main:
            for u,g in enumerate(tg):
                c=counts[:,:,u]
                cells.append([int(g),int(c.min()),int(c.max()),*(int(q) for q in c.ravel())])
            for low,high in [(0,3),(3,11),(11,31),(31,None)]:
                mask=counts.min(axis=(0,1))>=low
                if high is not None:mask &= (counts.min(axis=(0,1))<high)
                for m in ((1,3,4) if low>0 else (1,)):
                    package(w,low,'stratum_'+str(low)+'_'+(str(high) if high else 'up'),mask,m)
    # Quantify the change from the four-state common set to the cross-grid common set.
    x=W[main]
    for k in ks:
        cross=masks[main,k]
        for j,name in enumerate(names):
            local=(x[j,:,:,0]>=k).all(axis=0)
            extra=local & ~cross
            assert np.array_equal(local,extra|cross)
            for m in (3,4):
                a=measure(x,main,local,m)[1][j]
                b=measure(x,main,cross,m)[1][j]
                c=measure(x,main,extra,m)[1][j]
                if extra.any():
                    assert np.max(np.abs(a*local.sum()-b*cross.sum()-c*extra.sum()))<1e-10
                for z,dname in enumerate(diffkeys):
                    details.append([k,name,labels[m],dname,local.sum(),cross.sum(),extra.sum(),a[z],b[z],c[z],compact(tg[extra])])
    write_csv('main_local_extra.csv',['k','setting','measure','contrast','n_local4','n_shared24','n_extra','local4','shared24','extra','extra_gids'],details)
    # Check the nested threshold split and all-cell rate accounting.
    for low,high,m in [(0,3,1),(3,11,3),(11,31,3),(3,11,4),(11,31,4)]:
        lo=masks[main,low] if low else np.ones(len(tg),dtype=bool)
        hi=masks[main,high]
        grp=lo & ~hi
        ma,mb,mc=[measure(x,main,u,m)[1]*u.sum() for u in (lo,hi,grp)]
        assert np.max(np.abs(ma-mb-mc))<1e-10
    cmp_sets={
        'main_vs_early':[main,(100,500)],
        'late400_and_main':[main,(2000,2400),(4600,5000)],
        'main_vs_first400':[main,(2000,2400)],
        'main_vs_final400':[main,(4600,5000)],
        'main_vs_3subwindows':[main,*windows[-3:]],
        'main_vs_100_5000':[main,(100,5000)],
        'main_vs_100_4000':[main,(100,4000)],
        'main_vs_100_2000':[main,(100,2000)],
        'all12_slices':windows[3:15],
        'last11_slices':windows[4:15],
    }
    for title,ww in cmp_sets.items():
        for k in ks:
            mask=np.logical_and.reduce([masks[w,k] for w in ww])
            for w in ww:
                for m in (3,4,1):
                    means,dd=package(w,k,title,mask,m,False)
                    matching.append([title,*w,k,int(mask.sum()),gidsha(tg[mask]),labels[m],*[dirs(z) for z in dd.T],*dd.T.ravel()])
    # Compact signs ordered by the four protocol contrasts, with exact count arithmetic for Hz.
    code={"+":"+","-":"-","mixed":"X","mixed_zero":"B","touch_zero":"T","zero":"0","NA":"."}
    keys={}
    for a,b,k,scope,num,metric,contrast,tag,*_ in summary:
        keys.setdefault((a,b,k,scope,metric),[]).append(code[tag])
    compact_rows=[]
    for a,b in windows:
        def seq(k,m):return ''.join(keys[(a,b,k,'shared24' if k else 'all225',m)])
        compact_rows.append([a,b,seq(0,'Hz'),*[item for k in ks for item in (masks[(a,b),k].sum(),seq(k,'CV'),seq(k,'CV2'),seq(k,'Hz'))]])
    write_csv("overview.csv",["start","stop","all225_Hz",*[key+str(k) for k in ks for key in ("N","CV_ge","CV2_ge","Hz_ge")]],compact_rows)
    write_csv('window_support.csv',['start','stop','k','shared24',*names,'min_state_n','max_state_n','gid_sha256','gids_inclusive'],sets)
    write_csv('window_counts.csv',['start','stop','setting','state','sum','silent','one','two','ge3','ge11','ge31','max'],raw)
    write_csv('main_gid_counts.csv',['gid','min24','max24',*[s+'_'+c for s in names for c in states]],cells)
    common=['start','stop','k','scope','N','measure']
    write_csv('four_state.csv',[*common,'setting',*states,*diffkeys],values)
    write_csv('directions.csv',[*common,'contrast','sign','min','max','abs_E100_E50','abs_E50_E25','abs_M100_M50','abs_M50_M25','abs_E100_M100','abs_E50_M50','abs_E25_M25'],summary)
    write_csv('unsupported.csv',[*common,'contrast','flag',*names],fail)
    write_csv('main_denominators.csv',['k','measure','setting','scope',*['n_'+s for s in states],*states,*diffkeys],qrows)
    write_csv('main_cell_signs.csv',['k','measure','setting','contrast','N','n_negative','n_zero','n_positive','mean','median','loo_min','loo_max','loo_direction'],js)
    write_csv('matched_windows.csv',['comparison','start','stop','k','N','gid_sha256','measure',*diffkeys,*[p+'_'+s for p in diffkeys for s in names]],matching)
if __name__=='__main__':
    W,pop,receipts=ingest()
    nfail=receipt_check(W[main],pop,receipts)
    support(W,pop)
    print((OUT/'inputs.json').read_text(),(OUT/'receipt_summary.json').read_text())
    if nfail:sys.exit(1)
