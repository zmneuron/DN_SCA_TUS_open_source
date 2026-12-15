from util import *
from movies import groups
from endpoints import single,checkcsv
def first_spike_change(g,s,real,sham,anchor,end):
    n=len(rows(graph(g,s)/'cells.csv'))
    step=.025 if g=='fine' else .05
    codes=[]
    for d in [real,sham]:
        t=load(d/'spikes.npz','tick')
        u=load(d/'spikes.npz','gid')
        tf,tl=np.searchsorted(t,[round(anchor/step),round(end/step)])
        y=t[tf:tl].astype('int64')*n+u[tf:tl]
        assert len(np.unique(y))==len(y)
        codes.append(y)
    vals=np.setxor1d(*codes,assume_unique=True)
    return (vals//n-round(anchor/step))*step,vals%n
def run():
    out={}
    for g in grids:
        f=full(g,18041,1.5);sham=full(g,18041,0)
        dt=.025 if g=='fine' else .05
        q=single('branches.csv',grid=g,seed=18041,arm='native',amplitude_mm=1.5)
        onset=float(q['first_motion_ms']);end=float(q['confirm_ms'])
        times,units=first_spike_change(g,18041,br(g,18041,1.5,'native'),br(g,18041,0,'native'),onset,onset+300)
        rate={}
        cs=rows(graph(g,18041)/'cells.csv')
        t=load(f/'spikes.npz','tick')
        gid=load(f/'spikes.npz','gid')
        z=np.searchsorted(t,[round(40000/dt),round(46000/dt)])
        hist=np.bincount(gid[z[0]:z[1]],minlength=len(cs))
        a=next(x for x in read(B/'brain_emg.json') if (x['grid'],x['seed'],x['amplitude_mm'])==(g,18041,1.5))
        assert a['actual_motion_bracket_ms']==[float(q['td0_ms']),onset] and a['first_reloading_ms_from_first_changed_wheel']==end-onset
        gids=groups(g)
        for name in ['RF_BS','SpIN','MN']:gids.append(np.array([int(r['gid']) for r in cs if r['population']==name]))
        for name,ii in zip(['PC_L','Lat_to_VL','VL_R','CFA_L5ET_R','RF_BS','SpIN','MN'],gids):
            hz=hist[ii].sum()/len(ii)/6
            checkcsv(single(B/'region_rates.csv',grid=g,seed=18041,epoch='walking',population=name),units=len(ii),mean_Hz=hz)
            ft=times[np.isin(units,ii)]
            v=ft[0] if len(ft) else None
            rate[name]=dict(hz=hz,n=len(ii),ms=v)
            c='Lat_projecting_VL' if name=='Lat_to_VL' else name
            if c in a['first_spike_differences_ms_from_first_changed_wheel']:
                assert close(v,a['first_spike_differences_ms_from_first_changed_wheel'][c])
        t2=load(f/'body.npz','t_ms');contact=load(f/'body.npz','contact')[:,0]
        obs=(t2>=40000)&(t2<46000)
        force=load(f/'body.npz','muscle_force_N')[:,0]
        emg=load(f/'body.npz','emg')[:,0]
        delta=load(f/'body.npz','emg_raw')[:,0]-load(sham/'body.npz','emg_raw')[:,0]
        rates={}
        for col,name in [(2,'flex'),(3,'extend')]:
            for phase,mask in [('support',obs&contact),('air',obs&~contact)]:
                nr=single(B/'muscles.csv',grid=g,seed=18041,muscle=name,phase=phase)
                checkcsv(nr,n=int(mask.sum()),mean_force_N=force[mask,col].mean(),mean_envelope=emg[mask,col].mean())
            time=t2[(t2>=onset)&(abs(delta[:,col])>1e-12)][0]
            assert a['emg'][name]['first_unequal_raw_sample']['t_ms']==time
            rates[name]=float(time-onset)
        w=[]
        if g=='fine':
            fig=read(S/'results/figures/sources.json');assert fig['shown_gids']==read(S/'results/media/receipt.json')['shown_gids']
            lo,hi=np.searchsorted(t,[round((onset-40)/dt),round((end+25)/dt)],side='left')
            for key,ids in fig['shown_gids'].items():w.append(int(np.isin(gid[lo:hi],ids).sum()))
        out[g]=dict(rate=rate,raw_emg_2ms=rates,fig3_visible_spikes=w)
    matched=[]
    for s,arm,a in prod(seeds,arms,[-1.5,1.5]):
        pair=single(N/'clock_audit/real_sham.csv',seed=s,arm=arm,amp=a)
        dd=[]
        for g in grids:
            z0,z1=[single('branches.csv',grid=g,seed=s,arm=arm,amplitude_mm=cmd) for cmd in (0,a)]
            align=float(z1['first_motion_ms']);stop=min(float(r['touch_ms']) for r in [z0,z1])-align
            u,v=[load(br(g,s,i,arm)/'trace.npz') for i in (a,0)]
            x=u[:,0]-align;d=u[:,11:13]-v[:,11:13]
            de=float(z1['error_mm'])-float(z0['error_mm']);dtime=float(z1['latency_ms'])-float(z0['latency_ms'])
            dd.append([dtime,de,int(z0['target'])])
            values=dict(real_minus_sham_ms=dtime,real_minus_sham_error_mm=de)
            for l,r,nm in [(0,35,'early'),(35,150,'late')]:
                mask=(x>=l)&(x<min(stop,r))
                values[nm+'_samples']=int(mask.sum());values[nm+'_joint_raw_rms']=np.sqrt(np.mean(d[mask]**2))
            for j,nm in enumerate(['flex','extend']):
                y=x[(x>=0)&(x<stop)&(abs(d[:,j])>1e-12)]
                values[nm+'_raw_first_ms']=y[0] if len(y) else None
            checkcsv(pair,**{k+'_'+g:v for k,v in values.items()})
        matched.append(dict(seed=s,arm=arm,a=a,same_target=dd[0][2]==dd[1][2],time_same=np.sign(dd[0][0])==np.sign(dd[1][0]),error_same=np.sign(dd[0][1])==np.sign(dd[1][1])))
    write('direction.csv',matched)
    out['matched']=matched
    stale=[]
    for g in grids:
        v=rows(f'{g}_decoded.csv')
        k=read(P(g+'_video_check.json'))['first_reload_frame']
        unloaded=[z for z in v[k:] if z['contact']=='False']
        stale.append(dict(grid=g,post=len(v[k:]),unloaded=len(unloaded),unique_unloaded=len(set(i['sim_ms'] for i in unloaded)),zero=len([r for r in unloaded if float(r['mN'])==0]),first_unloaded_after_ms=unloaded[0]['sim_ms'],last_load=float(v[-1]['mN'])))
    out['sustained_label']=stale
    traces=[]
    for g,s in prod(grids,seeds):
        fw=load(full(g,s,0)/'force_window.npz')
        end=next(events(fw))[1];y=fw[:end+1]
        traces.append(dict(g=g,s=s,x_range=[y[:,3].min(),y[:,3].max()],force_mN=[1000*y[:,5].min(),1000*y[:,5].max()],n=len(y)))
    out['assignment']=traces
    dump('figure_checks.json',out)
    print(out)
if __name__=='__main__':run()
