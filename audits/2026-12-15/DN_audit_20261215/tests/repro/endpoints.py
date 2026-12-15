from util import *
assert (task['minimum_unloaded_ms'],task['minimum_load_dwell_ms'],task['target_stride_rungs'],task['nominal_speed_mm_s'],params['load_threshold_N'])==(8,2,2,74.9,.002)
allrows=[]; targets={};dat={}; obs=[];isensor=[]; force_diffs=[];full_rows=[];below_n=0
def checkcsv(q,**cols):
    for k,v in cols.items():
        if v is None: assert not q[k],(k,v,q[k])
        elif isinstance(v,(bool,np.bool_)): assert q[k]==str(v),(k,v,q[k])
        elif type(v) is str: assert q[k]==v,(k,v,q[k])
        elif type(v) is int or 'rung' in k or k.endswith('_ms'): assert float(q[k])==v,(k,v,q[k])
        else: assert close(float(q[k]),v),(k,v,q[k])
def single(table,**cols):
    def same(v,u):return v==u if type(u)==str else float(v)==u
    found=[q for q in rows(table) if all(same(q[k],v) for k,v in cols.items())]
    assert len(found)==1,(table,cols)
    return found[0]
def run():
    global below_n
    for g,s,a in prod(grids,seeds,amps):
        f=full(g,s,a)
        r=read(f/'run.json')
        assert (r['seed'],r['amplitude_mm'])==(s,a)
        h=0.25 if g=='base' else .125
        assert r['clocks_ms']==dict(neural=h/5,physics=h/2,exchange=h)
        fw=load(f/'force_window.npz')
        assert np.isfinite(fw).all() and np.array_equal(fw[:,0],np.arange(46000,49000+h,h))
        geometry(fw)
        i0,j0,r0,i1,j1,r1,tgt,err=endpoint(fw)
        assert fw[0,8]==1 and fw[0,7]==34
        q=single(B/'trials.csv',grid=g,seed=s,amplitude_mm=a)
        d0=fw[j0,0];d1=fw[j1,0]
        vals=dict(td0_touch_ms=fw[i0,0],td0_t_ms=d0,td0_rung=r0,td1_touch_ms=fw[i1,0],td1_t_ms=d1,td1_rung=r1,target_rung=tgt,hit=r1==tgt,reloaded=True,error_mm=err,latency_ms=d1-d0)
        checkcsv(q,**vals)
        full_rows.append(dict(g=g,seed=s,a=a,**vals))
        if a==0:
            off=np.flatnonzero(fw[:j0,8]==0)
            ar=single(N/'clock_audit/assignment.csv',grid=g,seed=s)
            checkcsv(ar,force_at_46s_mN=fw[0,5]*1000,first_off_ms=fw[off[0],0],last_off_ms=fw[off[-1],0],unloaded_span_ms=fw[off[-1],0]-fw[off[0],0],touch_ms=fw[i0,0],assigned_ms=d0,origin=r0,target=tgt,encoder_mm=fw[j0,1],paw_x_mm=fw[j0,3],paw_z_mm=fw[j0,4],load_mN=fw[j0,5]*1000)
        ia=load(f/'ia_port.npz','samples')
        assert np.isfinite(ia).all() and np.array_equal(ia[:,0],np.arange(0,49000,h))
        dx=ia[:,1]-11
        native=.16+.11*dx+.003*np.maximum(ia[:,2],0)
        actual=native+(.42-.11)*np.clip(dx,0,.825)
        assert close(np.clip(native,0,1),ia[:,3]) and close(np.clip(actual,0,1),ia[:,4])
        isensor.append(dict(grid=g,seed=s,cmd=a,blocks=len(ia),changed=int((np.abs(ia[:,3]-ia[:,4])>1e-12).sum())))
        for arm in arms:
            d=br(g,s,a,arm);y=load(d/'trace.npz');dat[g,s,a,arm]=y
            assert np.isfinite(y).all() and np.array_equal(y[:,0],np.arange(d0,d0+1000+h,h))
            rod,on=geometry(y)
            below_n+=int(((y[:,5]>=.002)&~on).sum())
            if arm=='native':assert np.array_equal(fw[j0:j0+len(y)],y[:,:9])
            assert np.array_equal(y[0,:9],fw[j0])
            t=load(d/'target_input.npz')
            assert np.isfinite(t).all() and np.array_equal(t[:,1],y[:-int(6/h)-1,0])
            assert np.array_equal(t[:,0]-6,t[:,1]) and np.array_equal(t[:,2],y[:len(t),1])
            assert close(t[:,3],y[0,1]-.0749*(t[:,1]-d0))
            assert np.array_equal(t[:,4],t[:,2 if arm=='native' else 3])
            cue=load(d/'trace.npz','cue')
            assert np.array_equal(cue[:,[0,1,2,5]],t[:,[0,1,4,5]])
            f1,j,rnext=next(events(y));fo=next(events(y,True))
            if fo!=(f1,j,rnext):force_diffs.append([g,s,a,arm,fo[2],float(y[fo[1],0]-d0),rnext,float(y[j,0]-d0)])
            m=y[:,1]!=dat[g,s,0,arm][:,1]
            assert (m.any()==(a!=0))
            motion=y[np.argmax(m),0] if m.any() else None
            end_x=axis(y[j,1],tgt)[0]
            x0=axis(y[0,1],tgt)[0]
            err=y[j,3]-end_x
            identity=dict(grid=g,seed=s,amplitude_mm=a,arm=arm)
            expected=dict(td0_ms=d0,start_rung=r0,target=tgt,first_rung=rnext,hit=tgt==rnext,reloaded=True,actual_motion=m.any(),first_motion_ms=motion,error_mm=err,latency_ms=y[j,0]-d0,foot_displacement_mm=y[j,3]-y[0,3],target_displacement_mm=end_x-x0)
            checkcsv(single(R/'trials.csv',**identity),**expected)
            q=dict(**identity,**expected,touch_ms=y[f1,0],confirm_ms=y[j,0],motion_to_confirm_ms=None if motion is None else y[j,0]-motion,branch_samples=len(y),target_rows=len(t))
            targets[g,s,a,arm]=q;allrows.append(q)
            tr=np.concatenate([fw[:j0,:9],y[:,:9]])
            for stride,offset in ([(1,0)] if g=='base' else [(1,0),(2,0),(2,1)]):
                u=tr[offset::stride]
                ii,jj,rr,kk,ll,rr2,tt,ee=endpoint(u)
                key=dict(**identity,observation_ms=h*stride,offset_ms=h*offset)
                o=dict(td0_rung=rr,td0_touch_ms=u[ii,0],td0_confirm_ms=u[jj,0],td1_rung=rr2,td1_touch_ms=u[kk,0],td1_confirm_ms=u[ll,0],same_rods=(rr,rr2)==(r0,rnext),error_change_mm=ee-err,latency_change_ms=u[ll,0]-u[jj,0]-expected['latency_ms'])
                checkcsv(single(N/'clock_audit/observer.csv',**key),**o)
                obs.append(dict(**key,**o))
    write('full_trials.csv',full_rows);write('branches.csv',allrows);write('observer.csv',obs);write('spindle.csv',isensor)
    clocks=[]
    for arm,s,a in prod(arms,seeds,amps):
        x,y=[targets[g,s,a,arm] for g in grids]
        same=all(x[k]==y[k] for k in ['start_rung','target','first_rung'])
        de=y['error_mm']-x['error_mm'];dt=y['latency_ms']-x['latency_ms']
        key=dict(arm=arm,seed=s,amp=a)
        check=dict(same=same,difference_mm=de,difference_ms=dt,passed=(same and abs(de)<=1 and abs(dt)<=10))
        checkcsv(single(R/'clocks.csv',**key),**check)
        clocks.append(dict(**key,**check))
    write('clocks.csv',clocks)
    summary={}
    for arm in arms:
        z=[o for o in allrows if o['arm']==arm]
        real=[o for o in z if o['amplitude_mm']!=0]
        summary[arm]=dict(hits=sum(i['hit'] for i in z),real_hits=sum(i['hit'] for i in real),loaded=sum(i['reloaded'] for i in z),motion=sum(i['actual_motion'] for i in z),clock_pass=sum(i['passed'] for i in clocks if i['arm']==arm),median_signed=np.median([i['error_mm'] for i in z]),median_signed_real=np.median([i['error_mm'] for i in real]),MAE_median=[np.median([abs(i['error_mm']) for i in z if i['grid']==g]) for g in grids])
    changed=[]
    for g,s,a in prod(grids,seeds,amps):
        u,v=[targets[g,s,a,arm] for arm in arms]
        sham,sham2=[targets[g,s,0,arm] for arm in arms]
        if u['first_rung']!=v['first_rung']:changed.append([g,s,a])
        dt=v['latency_ms']-u['latency_ms'];de=v['error_mm']-u['error_mm']
        align=u['first_motion_ms'] if a else u['td0_ms']
        es=min(v['confirm_ms'],u['confirm_ms'])
        col=[v0[v0[:,0]==es][0] for v0 in [dat[g,s,a,arm] for arm in arms]]
        diff=col[1]-col[0]
        pairs=dict(assigned_ms=u['td0_ms'],physical_first_sample_ms=u['first_motion_ms'],alignment_ms=align,native_first_rung=u['first_rung'],nominal_first_rung=v['first_rung'],confirm_delta_ms=dt,error_delta_mm=de,shared_confirm_after_anchor_ms=es-align,shared_paw_delta_mm=diff[3],shared_paw_z_delta_mm=diff[4],sham_adjusted_confirm_delta_ms=dt-sham2['latency_ms']+sham['latency_ms'] if a else None,sham_adjusted_error_delta_mm=de-sham2['error_mm']+sham['error_mm'] if a else None)
        checkcsv(single(N/'paired_timeline.csv',grid=g,seed=s,command_mm=a),**pairs)
        if [g,s,a]==['fine',18042,1.5]:summary['changed_focus']=pairs
    summary.update(changed=changed,below_axis_samples=below_n,force_only_differences=force_diffs,obs_pairs=len(obs)-len(allrows),obs_max_mm=max(abs(i['error_change_mm']) for i in obs),obs_max_ms=max(abs(i['latency_change_ms']) for i in obs),resampled_changed=sum(not i['same_rods'] for i in obs),target_reference_rows=sum(i['target_rows'] for i in allrows),ia_rows=sum(i['blocks'] for i in isensor))
    dump('endpoint_summary.json',summary);print(json.dumps(summary,default=lambda v:v.item()))
if __name__=='__main__':run()
