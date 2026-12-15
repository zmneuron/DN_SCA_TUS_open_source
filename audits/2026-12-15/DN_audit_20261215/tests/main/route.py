"""A1-V3 + A2 and A3. Only archived source files are read, no model calls."""
import numpy as np
from pathlib import Path
import math,itertools,gzip,csv,collections,json,sys
A=Path(__file__).resolve().parents[2]; S=A/'snapshot/spindle_length'; N=S/'nominal_target/record'
out=Path(sys.argv[1]) if len(sys.argv)>1 else A/'tests/main/results';out.mkdir(exist_ok=True,parents=True)
def rows(path):
    with path.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def save(name,data):
    with (out/(name+'.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,data[0]);w.writeheader();w.writerows(data)
def js(f):return json.loads(f.read_text())
def spikes(f):
    with np.load(f/'spikes.npz') as z:return z['tick'].astype('i8')*100000+z['gid']
def trace(f):
    with np.load(f/'trace.npz') as z:return dict(zip(z['fields'].tolist(),z['values'].T))
def firstdiff(u,v,ids,dt,zero):
    # IDs and ticks together, use per-population spike multisets.
    select=lambda a:set(a[np.isin(a%100000,ids)].tolist())
    delta=select(u)^select(v)
    return (min(delta)//100000)*dt-zero if delta else None
def signal(x,y,name,zero):
    a=np.flatnonzero(abs(x[name]-y[name])>1e-12)
    return x['t_ms'][a[0]]-zero if len(a) else None
def tol(x,y):
    if abs(float(x)-float(y))>1e-8:raise AssertionError((x,y))
def project(g,s):
    directory,=(S/f'task/{g}/graphs').glob(f's{s}_*')
    cells=rows(directory/'cells.csv')
    paths={int(r['path_id']):r for r in rows(directory/'pathways.csv')}
    assert all(j==int(x['gid']) for j,x in enumerate(cells))
    bypid=collections.defaultdict(list)
    with gzip.open(directory/'edges.csv.gz','rt') as f:
        for e in csv.DictReader(f):
            p=int(e['path_id']);u=int(e['source_gid']);v=int(e['target_gid'])
            assert cells[u]['population']==paths[p]['source'] and cells[v]['population']==paths[p]['target']
            tol(e['delay_ms'],paths[p]['delay_ms']);bypid[p].append((u,v))
    assert all(len(bypid[j])==int(p['n_edges']) for j,p in paths.items())
    lat=[i for i,x in enumerate(cells) if x['candidate_Lat_to_VL']=='1']
    assert set(lat)=={u for u,v in bypid[23]}
    vl=[i for i,x in enumerate(cells) if x['population']=='VL_R']
    l5=[i for i,x in enumerate(cells) if x['population']=='CFA_L5ET_R']
    spin=collections.Counter(cells[v]['limb']+'_'+cells[v]['muscle'] for u,v in bypid[38])
    mot=collections.Counter((cells[u]['limb']+'_'+cells[u]['muscle'],cells[v]['limb']+'_'+cells[v]['muscle']) for u,v in bypid[41])
    # Structural reverse reachability, including the intralaminar alternatives.
    for muscle in ['protract','retract','flex','extend']:
        mn={i for i,c in enumerate(cells) if c['limb']=='LF' and c['muscle']==muscle and c['population']=='MN'}
        prev=lambda p,vs:{u for u,v in bypid[p] if v in vs}
        sp=prev(41,mn); et=prev(38,sp); vv=prev(26,et)
        latvia=prev(23,vv)
        via23=prev(23,prev(25,prev(27,et)))
        viaI=prev(23,prev(25,prev(29,prev(30,et))))
        dc=[float(cells[i]['bias_pA'])+float(cells[i]['rhythm_gain_pA']) for i in mn]
        thresholds=[float(cells[i]['gL_nS'])*(float(cells[i]['threshold_mV'])-float(cells[i]['EL_mV'])) for i in mn]
        connectivity.append(dict(grid=g,seed=s,LF_muscle=muscle,n_mn=len(mn),inputs_spin=len(sp),L5_direct_to_those_spin=len(et),VL_direct=len(vv),lat_source_direct=len(latvia),lat_via_l23=len(via23),lat_via_l23_i=len(viaI),n_L5_spin_edges=spin[f'LF_{muscle}'],max_drive_plus_bias_min_pA=min(dc),max_drive_plus_bias_max_pA=max(dc),isolated_DC_threshold_pA=max(thresholds)))
    assert all(k==l for k,l in mot)
    bp=js(S/'parent_source/parent_source/inherited/inputs/model/body_parameters.json')['values']
    delay=sum(float(paths[p]['delay_ms']) for p in (23,26,38,41))+float(bp['nm_delay_ms'])
    graphs.append(dict(grid=g,seed=s,units=len(cells),edges=sum(map(len,bypid.values())),synthetic=sum(len(bypid[j]) for j,p in paths.items() if p['source_type']=='synthetic_fixed_indegree'),lat_candidates=len(lat),vl=len(vl),l5=len(l5),L5_to_spin_sources=len({u for u,v in bypid[38]}),L5_to_spin_targets=len({v for u,v in bypid[38]}),min_ms=delay,equations=str(dict(collections.Counter(x['equation'] for x in cells)))))
    return lat,vl,l5,delay
connectivity=[];graphs=[];timing=[];exposure=[];resolution=[];effects=[];cerv=[]
p=S/'paired_projection/record';c=S/'cervical_inputs/donor_record'
expect={(r['grid'],int(r['seed']),float(r['physical_mm'])):r for r in rows(p/'trials.csv') if r['arm']=='other_donor'}
cerref={(int(r['seed']),r['arm']):r for r in rows(c/'paired.csv')}
for g,s in itertools.product(('base','fine'),(18041,18042)):
    lat,vl,l5,delay=project(g,s)
    folder=N/f'{g}_{s}'; old=folder/'native_+0'
    sham=trace(old);dt=js(old/'trial.json')['dt_ms'];u=spikes(old)
    for a in (-1.5,1.5):
        new=folder/f'native_{a:+g}'; x=trace(new);v=spikes(new)
        o=x['t_ms'][np.flatnonzero(x['encoder_mm']!=sham['encoder_mm'])[0]]
        ta=firstdiff(u,v,lat,dt,o)
        early=ta+delay
        f,e=[signal(x,sham,k,o) for k in ('flex_raw','extend_raw')]
        timing.append(dict(grid=g,seed=s,cmd=a,Lat_first_diff=ta,min_via_CFA_ms=early,flex=f,extend=e,flex_before=f<early,extend_before=e<early,first_vl=firstdiff(u,v,vl,dt,o),first_l5=firstdiff(u,v,l5,dt,o)))
        for arm in ['native','nominal']:
            r=trace(folder/f'{arm}_{a:+g}');w0=trace(folder/f'{arm}_+0')
            diff=r['encoder_mm']-w0['encoder_mm']; t=r['t_ms'];j=np.flatnonzero(diff)[0]
            q=792./8192.
            def onset(thr):
                ix=np.flatnonzero(abs(diff)>=thr)
                return t[ix[0]]-t[j] if len(ix) else None
            resolution.append(dict(arm=arm,grid=g,seed=s,cmd=a,abs_first_mm=abs(diff[j]),half_count_ms=onset(q/2),one_count_ms=onset(q),peak_mm=diff[np.argmax(abs(diff))],end_mm=diff[-1]))
    def summary(f):
        r=js(f/'trial.json')
        return np.array([r['td1']['rung'],r['error_mm'],r['td1']['confirm_ms']-r['td0']['confirm_ms']])
    vals={}
    for amp in (0,1.5):
        own=p/f'{g}_{s}'/f'own_donor_{amp:+g}'; other=own.parent/f'other_donor_{amp:+g}'
        nc=folder/f'native_{amp:+g}'
        for sub in [own,other]:
            info=js(sub/'donor.json');assert info['max_error_nS']==0 and info['exchange_lookahead_ticks']==0
        assert np.array_equal(spikes(own),spikes(nc))
        ref=trace(own);swapped=trace(other)
        assert all(np.array_equal(ref[k],v) for k,v in trace(nc).items())
        z=spikes(own); zz=spikes(other)
        vtime=firstdiff(z,zz,vl,dt,o); ltime=firstdiff(z,zz,l5,dt,o)
        for key,value in [('donor_change_ms',ta),('VL_change_ms',vtime),('CFA_L5_change_ms',ltime)]:tol(value,expect[g,s,amp][key])
        assert vtime>=ta+3-1e-8
        vals[amp,amp]=summary(own);vals[amp,1.5-amp]=summary(other)
        dr,de,dl=summary(other)-summary(own)
        exposure.append(dict(grid=g,seed=s,physical=amp,donor_first_diff=ta,VL_diff=vtime,L5_diff=ltime,swap_minus_own_rod=dr,de=de,dl=dl,joint=dr==0 and abs(de)<=1 and abs(dl)<=10))
    full=vals[1.5,1.5]-vals[0,0]
    for donor in (0,1.5):
        delta=vals[1.5,donor]-vals[0,donor]
        dr,de,dl=delta-full
        effects.append(dict(grid=g,seed=s,fixed_donor=donor,dr=delta[0],de=delta[1],dl=delta[2],vs_native_dr=dr,vs_native_de=de,vs_native_dl=dl,joint=dr==0 and abs(de)<=1 and abs(dl)<=10))
    if g!='fine':continue
    for arm in ('own','skin_sham','Ia_sham','RF_sham','all_sham'):
        real=c/f'{g}_{s}'/f'{arm}_+1.5';sh=c/f'{g}_{s}'/f'{arm}_+0'
        x,y=trace(real),trace(sh);t=x['t_ms']-o
        d=np.stack([x[k]-y[k] for k in ('flex_raw','extend_raw')])
        rms=np.sqrt(np.mean(d[:,(t>=0)&(t<35)]**2)); check=cerref[s,arm]
        assert math.isclose(float(check['early_joint_raw_rms']),rms,abs_tol=1e-16,rel_tol=1e-8)
        dr,de,dl=summary(real)-summary(sh)
        cerv.append(dict(seed=s,arm=arm,early_ms=35,rms=rms,delta_rod=dr,de=de,dl=dl))
for name,data in [('connectivity',connectivity),('graphs',graphs),('timing',timing),('resolution',resolution),('projection',exposure),('effects_fixed_donor',effects),('cervical',cerv)]:save(name,data)
print(graphs[0]);print(*connectivity[:4],sep='\n')
print('Earlier than conservative fastest return, flex and ext',sum(x['flex_before'] for x in timing),sum(x['extend_before'] for x in timing),'of',len(timing))
print('Exposure',sum(x['joint'] for x in exposure),'of',len(exposure),'max dE,dT',max(abs(x['de']) for x in exposure),max(abs(x['dl']) for x in exposure))
for fld in ['abs_first_mm','half_count_ms','one_count_ms','peak_mm','end_mm']:
    a=[abs(x[fld]) for x in resolution if x[fld]!=None];print(fld,len(a),min(a),max(a))
