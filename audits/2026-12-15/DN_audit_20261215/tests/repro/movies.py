from util import *
from PIL import Image
import subprocess
from scipy.ndimage import minimum_filter
W,H=1188,528
w2=(.98-.075)*W/(1+.34/2)/(1+1.45)
w1=w2*1.45
def image_space(x,z):
    return .075*W+(x+75)*w1/114, H*(1-(.84+.23)*.5)+(15-z)*w1/114
def groups(g):
    f=graph(g,18041)
    c=rows(f/'cells.csv')
    assert all(int(i['gid'])==k for k,i in enumerate(c))
    mask=np.array([i['population'] for i in c])
    latpid=int(next(i['path_id'] for i in rows(f/'pathways.csv') if i['name']=='Lat_to_VL'))
    x,y,idx=np.loadtxt(f/'edges.csv.gz',delimiter=',',skiprows=1,usecols=(0,1,2),dtype=int,unpack=True)
    lat=np.unique(x[(idx==latpid)&(mask[y]=='VL_R')]);assert (mask[lat]=='Lat_E_L').all()
    return [np.where(mask=='PC_L')[0],lat,np.where(mask=='VL_R')[0],np.where(mask=='CFA_L5ET_R')[0]]
def decode(g):
    d=S/'results/media'
    if g=='base':d=d/'base'
    r=read(d/'receipt.json');v=d/r['file'];q=next(i for i in rows('branches.csv') if i['grid']==g and i['seed']=='18041' and i['arm']=='native' and i['amplitude_mm']=='1.5')
    assert r['case']==[g,18041,1.5]
    onset=float(q['first_motion_ms']);load1=float(q['confirm_ms']);start=float(q['td0_ms']);target=int(q['target'])
    assert r['physical_onset_ms']==[start,onset] and r['td1']['t_ms']==load1 and r['preassigned']==target and r['td1']['rung']==int(q['first_rung']) and close(r['error_mm'],float(q['error_mm']))
    ff=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,width,height,r_frame_rate,duration,nb_frames:frame=best_effort_timestamp_time','-of','json',str(v)]))
    meta=ff['streams'][0]
    frames=rows(d/'frames.csv');tt=np.array([int(i['simulation_ms']) for i in frames])
    assert [int(i['frame']) for i in frames]==list(range(len(tt)))
    assert (meta['width'],meta['height'],meta['codec_name'],meta['r_frame_rate'],int(meta['nb_frames']))==(W,H,'h264','25/1',len(tt))
    assert float(meta['duration'])==len(tt)/25
    assert close([float(i['best_effort_timestamp_time']) for i in ff['frames']],np.arange(len(tt))/25)
    near=math.floor((onset-120)/2)*2;end=math.ceil((load1+100)/2)*2
    expected=[*range(36000,near,32),*range(near,end+1,2)]+[end]*25
    assert np.array_equal(tt,expected)
    f=full(g,18041,1.5); t=load(f/'body.npz','t_ms');i=np.searchsorted(t,tt)
    assert np.array_equal(t[i],tt) and np.array_equal(load(f/'trunk.npz','t_ms'),t)
    x=load(f/'body.npz','x_mm')[i,0];z=load(f/'body.npz','z_mm')[i,0];force=1000*load(f/'body.npz','load_N')[i,0]
    contact=load(f/'body.npz','contact')[i,0]
    xx,zz=axis(load(f/'body.npz','wheel_mm')[i].astype(float),target)
    valid=tt>=start;outside=valid&((xx>39)|(xx< -75)|(zz< -17)|(zz>47))
    rng=np.random.default_rng(18041)
    chosen=[np.sort(rng.choice(pool,size=12,replace=False)) for pool in groups(g)]
    assert np.array_equal(chosen,list(r['shown_gids'].values()))
    ids=np.full(18000,-1,np.int16);ids[np.ravel(chosen)]=np.arange(48)
    with np.load(f/'spikes.npz') as sp:
        dt=float(sp['dt_ms']);tick=sp['tick'];gid=sp['gid']
    a=tick.searchsorted(round(34600/dt));b=tick.searchsorted(round(end/dt),side='right')
    lane=ids[gid[a:b]];show=lane>=0
    st=tick[a:b][show]*dt;lane=lane[show]
    assert np.all(np.diff(st)>=0)
    ta=(1-.84)*H+(lane//12+1-(lane%12+.5)/12)*H*(.84-.23)/4
    vfile=subprocess.Popen(['ffmpeg','-v','error','-threads','2','-i',str(v),'-f','rawvideo','-pix_fmt','gray','-'],stdout=subprocess.PIPE)
    totals=np.zeros((2,4),int);hits=totals.copy()
    idx0=int(np.searchsorted(tt,start));idx1=int(np.searchsorted(tt,load1))
    examples={0,idx0-1,idx0,idx1-1,idx1,idx1+1,len(tt)-1}
    lf=[];log=[];miss=[]
    for k,tick0 in enumerate(tt):
        arr=np.frombuffer(vfile.stdout.read(W*H),np.uint8).reshape(H,W)
        if k in examples:Image.fromarray(arr).save(f'{g}_{k}.png')
        d5=minimum_filter(arr,size=5)
        tx,ty=image_space(x[k],z[k]);uf=float(d5[round(ty),round(tx)])
        lf.append(uf<220)
        row=dict(k=k,video_s=k/25,sim_ms=tick0,x=float(x[k]),z=float(z[k]),mN=float(force[k]),contact=bool(contact[k]),goal_shown=bool(valid[k]),goal_x=xx[k],goal_z=zz[k],goal_out=bool(outside[k]),LF_center_dark=bool(uf<220))
        for shift in [0,1]:
            ref=tick0-1000*shift
            lo,hi=np.searchsorted(st,[ref-200,ref],side='right')
            lx=np.rint(.98*W+(st[lo:hi]-ref)*w2/200).astype(int)
            ly=np.rint(ta[lo:hi]).astype(int)
            ok=d5[ly,lx]<220
            cat=lane[lo:hi]//12
            den=np.bincount(cat,minlength=4);num=np.bincount(cat[ok],minlength=4)
            totals[shift]+=den;hits[shift]+=num
            row['lag'+str(shift)+'_s_predicted']=int(den.sum());row['lag'+str(shift)+'_s_present']=int(num.sum())
            if not shift:miss.extend((int(k),int(lx[j]),int(ly[j])) for j in np.flatnonzero(~ok))
        log.append(row)
    assert not vfile.stdout.read() and vfile.wait()==0
    write(f'{g}_decoded.csv',log)
    r0=hits.sum(axis=1)/totals.sum(axis=1)
    out=dict(meta=meta,selected_cell_counts=[len(c) for c in chosen],times_ms=[tt[0],near,end],single_transition_step_ms=near-tt[tt<near][-1],held_extra=25,first_assignment_frame=idx0,first_reload_frame=idx1,first_reload_frame_sim_ms=tt[idx1],reload_time_ms=load1,phase_lag_ms=tt[idx1]-load1,first_reload_frame_contact=contact[idx1],first_reload_frame_force=force[idx1],target=target,goal_outside_frames=outside.sum(),goal_frames=valid.sum(),goal_first_xy=[xx[idx0],zz[idx0]],first_visible_center_sim_ms=tt[valid&~outside][0],visible_LF_dark_center=sum(lf),pixel_hits=hits.tolist(),pixel_denominators=totals.tolist(),rates_by_group=(hits/totals).tolist(),rates_all=r0.tolist(),pass_rule=bool(r0[0]>=.90 and r0[0]-r0[1]>=.2),miss_first=miss[:4])
    dump(f'{g}_video_check.json',out)
    return out
if __name__=='__main__':
    for grid in grids:print(grid,decode(grid),flush=True)
