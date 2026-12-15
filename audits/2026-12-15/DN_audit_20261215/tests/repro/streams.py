from util import *
from endpoints import single, checkcsv
from functools import lru_cache
from collections import Counter
lpool=lru_cache(None)(pool_mapping)
sources={}; bodies={}
own=[]; mix=[]; replay={}; paired=[]
def spike_rows(g,s,tk,gd,lo=0,hi=49_000_000_000):
    ns=50000 if g=='base' else 25000
    sel=lpool(g,s)[gd]; mask=sel>=0
    due=tk[mask].astype('int64')*ns+2_000_000;pool=sel[mask]
    keep=(due>=lo)&(due<hi)
    return due[keep],pool[keep]
def encode(due,pool):
    d,back=np.unique(due,return_inverse=True)
    c=np.bincount(back*16+pool,minlength=len(d)*16).reshape(-1,4,4)
    return d,c
def same(f,due,pool):
    t,c=encode(due,pool)
    assert np.array_equal(load(f,'arrival_ns'),t) and np.array_equal(load(f,'pool_counts'),c),str(f)
def raw(g,s,a):
    f=full(g,s,a); native=br(g,s,a,'native')
    q=single('branches.csv',grid=g,seed=s,amplitude_mm=a,arm='native')
    ex=.125 if g=='fine' else .25
    t0=float(q['td0_ms']); t1=t0+1000
    with np.load(f/'spikes.npz') as sp:
        tk=sp['tick'];gd=sp['gid'];step=float(sp['dt_ms'])
    assert len(tk)==len(gd)==read(f/'metrics.json')['all_spikes'] and tk[0]>=1 and tk[-1]<=round(49000/step) and (np.diff(tk)>=0).all()
    assert gd.min()>=0 and gd.max()<len(lpool(g,s))
    i0,i1=np.searchsorted(tk,[round(t0/step),round(t1/step)],side='right')
    h=hashlib.sha256(tk[:i0]);h.update(gd[:i0])
    pref=read(native.parent/'prefix.json')
    assert h.hexdigest()==pref['prefix_sha256']==read(f/'metrics.json')['pre_assignment_spike_sha256']
    assert i0==pref['spikes']
    assert np.array_equal(load(native/'spikes.npz','tick'),tk[i0:i1])
    assert np.array_equal(load(native/'spikes.npz','gid'),gd[i0:i1])
    due,pool=spike_rows(g,s,tk,gd)
    same(f/'endplates.npz',due,pool)
    pre=(due>=round(t0*1e6))&(due<=round((t0+2)*1e6))
    for arm in arms:
        d=br(g,s,a,arm)
        with np.load(d/'spikes.npz') as sp:
            st,sg=sp['tick'],sp['gid']
        assert len(st)==len(sg)==read(d/'trial.json')['spikes'] and np.all(np.diff(st)>=0)
        assert sg.min()>=0 and sg.max()<len(lpool(g,s)) and st.min()>round(t0/step) and st.max()<=round(t1/step)
        child=spike_rows(g,s,st,sg,lo=round(t0*1e6),hi=round(t1*1e6))
        sources[g,s,a,arm]=np.r_[due[pre],child[0]],np.r_[pool[pre],child[1]]
    with np.load(f/'body.npz') as allbody,np.load(native/'body.npz') as sub:
        tm=allbody['t_ms'];subset=(tm>t0)&(tm<=t1)
        assert np.array_equal(tm,np.arange(0,49001,2))
        for c in sub.files:
            whole=allbody[c]; assert np.isfinite(whole).all() and np.array_equal(sub[c],whole[subset]),c
        assert np.array_equal(allbody['applied_counts'][int(t0/ex):int(t1/ex)],load(native/'trace.npz','applied'))
        if a==0:bodies[g,s]={k:allbody[k][:,0] for k in ['x_mm','z_mm','contact','load_N','rung_id']}
    for field in ['confirmations','cue']:
        arr=load(f/'exact_contacts.npz',field);tm=arr[:,0]
        sub=arr[(tm>t0)&(tm<=t1)] if field=='confirmations' else arr[tm<t1]
        assert np.array_equal(sub,load(native/'trace.npz',field))
    row=dict(grid=g,seed=s,command=a,full_spikes=len(tk),prefix_spikes=i0,exact_spikes=i1-i0,t0=t0,archived_mn_delivered=len(pool),carried=pre.sum(),native_body_rows=subset.sum(),body_fields=17)
    own.append(row)
    print('checked',row,flush=True)
def contrast(s):
    x,y=[bodies[g,s] for g in grids]
    t=np.arange(0,49001,2)
    first=lambda m:int(t[np.where(m)[0][0]])
    both=x['contact']&y['contact']
    gap=np.hypot(x['x_mm']-y['x_mm'],x['z_mm']-y['z_mm'])
    dif=both&(x['rung_id']!=y['rung_id'])
    steady=(t>=40000)&(t<46000)
    checkcsv(single(N/'clock_audit/pre_assignment.csv',seed=s),LF_force_gt_1mN_ms=first(abs(x['load_N']-y['load_N'])>.001),LF_paw_gt_1mm_ms=first(gap>1),LF_loaded_diff_ms=first(x['contact']!=y['contact']),first_both_loaded_different_rungs_ms=first(dif),steady_samples=int(steady.sum()),steady_both_loaded=int((both&steady).sum()),steady_both_loaded_different_rungs=int((dif&steady).sum()))
def inspect(g,s,a,code,mesh,f):
    y=load(f)
    assert np.isfinite(y).all() and np.all(np.diff(y[:,0])==(.25 if g=='base' else .125)) and y[-1,0]==y[0,0]+1000
    geometry(y)
    i,j,rung=next(events(y))
    tgt=int(y[0,7])+2;err=y[j,3]-axis(y[j,1],tgt)[0]
    lev=code+code[-1] if len(code)==3 else code
    donor=np.array([int(lev[2])]*2+[int(lev[0]),int(lev[1])]+[int(lev[3])]*12)
    ts=[];cs=[]
    for n,arm in enumerate(arms):
        d,c=sources[g,s,a,arm]
        take=donor[c]==n
        ts.extend(d[take]);cs.extend(c[take])
    same(f,np.asarray(ts),np.asarray(cs))
    direct=len(code)==3 and code in ('000','111') and mesh=='original'
    if direct:
        ref=load(br(g,s,a,arms[int(code[0])])/'trace.npz')
        assert np.array_equal(y[:,:13],ref)
    elif len(code)==4 and code[2]==code[3]:
        assert np.array_equal(y,load(M/'record'/f'fine_18042_+1.5_{code[:3]}_{mesh}.npz'))
    row=dict(grid=g,seed=s,command_mm=a,mesh=mesh,donor='d'+code,archive=str(f.relative_to(M)),samples=len(y),direct=direct,target=tgt,first_rung=rung,touch_ms=y[i,0],latency_ms=y[j,0]-y[0,0],error_mm=err,delivered=len(ts))
    mix.append(row);replay[g,s,a,code,mesh]=row
    if len(code)==3:
        q=single(M/'review/replays.csv',file=f.name)
        checkcsv(q,**{k:v for k,v in row.items() if k not in ('archive','direct')})
        assert float(load(f,'physics_ms'))==(.03125 if mesh=='refined' else (.125 if g=='base' else .0625))
def matrix():
    rs=rows(M/'split_record/matrix.csv');assert len(rs)==32 and len(set((z['donor'],z['mesh']) for z in rs))==32
    for r in rs:
        rec,=[q for q in mix if q['archive']==r['archive']]
        c=rec['donor'][1:];c=c+c[-1] if len(c)==3 else c
        assert r['donor']=='d'+c and rec['mesh']==r['mesh']
        checkcsv(r,target=rec['target'],first_rung=rec['first_rung'],latency_ms=rec['latency_ms']-.125,error_mm=rec['error_mm'],touch_from_motion_ms=rec['touch_ms']-46154,motion_ms=46154)
        if r['mesh']!='original':continue
        y=load(M/r['archive'])
        for ms in set([106.125,218.875,rec['latency_ms']-.125]):
            row=single(M/'figures/readings.csv',donor=r['donor'],time_ms=ms)
            p,=y[y[:,0]==46154+ms]
            checkcsv(row,paw_x_mm=p[3],paw_z_mm=p[4],load_mN=p[5]*1000,target_x_mm=axis(p[1],36)[0],encoder_mm=p[1],flex_N=p[13],extend_N=p[14],at_first_reload=(ms==rec['latency_ms']-.125))
    for k,row in replay.items():
        if k[-1]=='refined':continue
        y=replay[(*k[:-1],'refined')]
        de=y['error_mm']-row['error_mm'];dt=y['latency_ms']-row['latency_ms']
        passed=row['first_rung']==y['first_rung'] and abs(de)<=1 and abs(dt)<=10
        paired.append(dict(grid=k[0],seed=k[1],amp=k[2],code='d'+k[3],error_diff=de,latency_diff=dt,passed=passed,stage='first' if len(k[3])==3 else 'split'))
    checkgroups=Counter()
    for g,s,a,code in prod(grids,seeds,amps,['110','001']):
        orig=replay[g,s,a,code,'original']
        for name,i in [('elbow',0),('other',2)]:
            ref=replay[g,s,a,code[i]*3,'original']
            same=orig['first_rung']==ref['first_rung']
            checkgroups[name+'_same']+=int(same)
            checkgroups[name+'_all']+=int(same and abs(orig['error_mm']-ref['error_mm'])<=1 and abs(orig['latency_ms']-ref['latency_ms'])<=10)
    p0=[i for i in paired if i['stage']=='first']
    out=dict(full_spikes=sum(i['full_spikes'] for i in own),native_branch_matching_spikes=sum(i['exact_spikes'] for i in own),full_mn_deliveries=sum(i['archived_mn_delivered'] for i in own),replay_count=len(mix),exact_deliveries_all_replay=sum(i['delivered'] for i in mix),exact_direct=sum(i['direct'] for i in mix),exact_rows=sum(i['samples'] for i in mix if i['direct']),max_abs_error_diff=max(abs(i['error_diff']) for i in p0),max_latency_diff=max(abs(i['latency_diff']) for i in p0),passed_first=sum(i['passed'] for i in p0),passed_split=sum(i['passed'] for i in paired if i['stage']=='split'),donor_agreement=checkgroups)
    write('replay_checks.csv',mix);write('replay_refine.csv',paired);dump('replay_summary.json',out)
    print(out)
if __name__=='__main__':
    for g,s,a in prod(grids,seeds,amps):raw(g,s,a)
    write('raw_streams.csv',own)
    for s in seeds:contrast(s)
    for f in sorted((M/'record').glob('*.npz')):
        g,s,a,code,mesh=f.stem.split('_')
        inspect(g,int(s),float(a),code,mesh,f)
    for f in sorted((M/'split_record').glob('*.npz')):
        code,mesh=f.stem.split('_')
        inspect('fine',18042,1.5,code,mesh,f)
    matrix()
