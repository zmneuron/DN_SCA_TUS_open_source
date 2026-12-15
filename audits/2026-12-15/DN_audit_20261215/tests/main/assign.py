"""A5/8/9. Read-only cross-check from parent, full S and branch measurements."""
from pathlib import Path
import sys,csv,json,gzip,hashlib,itertools,math
from collections import Counter,defaultdict
from datetime import datetime
import numpy as np
A=Path(__file__).resolve().parents[2]; S=A/'snapshot/spindle_length'; P=A/'snapshot/parent49'
out=Path(sys.argv[1]) if len(sys.argv)>1 else A/'tests/main/results'
out.mkdir(exist_ok=True,parents=True)
def rd(p):return json.loads(p.read_text())
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
def write(file,rows):
    with (out/(file+'.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
def match(x,y):
    if not abs(float(x)-float(y))<1.e-8:raise AssertionError((x,y))
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def atomic(x,fields):
    return {k:v for k,v in x.items() if k in fields}
def valid(v,r):
    t=v[:,0];k=np.where(v[:,8].astype(bool),r,-8888);breaks=np.flatnonzero(np.diff(k))+1
    ready=False
    for ii,jj in zip(np.r_[0,breaks],np.r_[breaks,len(k)]):
        duration=t[jj-1]-t[ii]
        if k[ii]==-8888:
            if duration>=8:ready=True
        elif ready and duration>=2:
            conf=np.searchsorted(t,t[ii]+2)
            yield conf,int(k[ii])
            ready=False
cfg=rd(S/'data/task_protocol.json')
body=rd(S/'parent_source/parent_source/inherited/inputs/model/body_parameters.json')['values']
cen=-500*body['fore_hind_spacing_m'];pitch=cfg['rung_pitch_mm'];radius=48*pitch/(2*math.pi)
def axis(w,k):
    q=(w+k*pitch-cen)/radius
    return cen+radius*np.sin(q),radius*(np.cos(q)-np.cos(cen/radius))
def extract(f):
    with np.load(f) as z:
        v=z['values']; assert list(z['fields'][:9])==['t_ms','encoder_mm','encoder_mm_s','paw_x_mm','paw_z_mm','LF_vertical_N','LF_shear_N','nearest_rung','loaded']
    t,w,_,x,z,F,_,stored,load=v[:,:9].T
    d=np.full(len(t),np.inf); k=np.zeros(len(t),int);high=np.zeros(len(t),bool)
    for j in range(-24,24):
        rung=np.rint(-w/pitch).astype(int)+j
        xx,zz=axis(w,rung)
        sq=np.maximum(abs(xx-x)-body['pad_half_flat_m']*1e3,0)**2+(z-zz)**2
        sel=sq<d;d[sel]=sq[sel];k[sel]=rung[sel];high[sel]=z[sel]>=zz[sel]
    assert np.array_equal(k,stored) and np.array_equal((F>=body['load_threshold_N'])&high,load)
    return v,list(valid(v,k))
def branch(f):
    v,ev=extract(f/'trace.npz');j,r=ev[0];origin=int(v[0,7])
    return [r,v[j,3]-axis(v[j,1],origin+2)[0],v[j,0]-v[0,0]],v
def index(row):
    return row['grid'],int(row['seed']),float(row['amplitude_mm'])
def diff(x,y):
    dr,de,dl=np.subtract(x,y)
    return dict(dr=int(dr),de=de,dl=dl,joint=dr==0 and abs(de)<=1 and abs(dl)<=10)
def validate(prefix,manifest,include):
    table=rd(manifest);keys=[p for p in table if p.startswith(include)]
    for p in keys:
        assert sha(prefix/p)==table[p],p
    print('manifest',str(manifest.relative_to(A)),len(keys),'/',len(table),include)
validate(P,P/'raw_manifest.json','task/')
validate(S.parent,S/'matched/raw_manifest.json','')
validate(S,S/'target_phase/record/raw_manifest.json','')
ph=S/'target_phase/record'
refs={(x['arm'],int(x['seed']),float(x['physical_mm'])):x for x in rows(ph/'trials.csv')}
known={index(x):x for x in rows(S/'matched_exposure.csv')}
mref={index(x):x for x in rows(S/'matched/trials.csv')}
gates=[];phases=[];acute=[];costs=[]
for folder,typ,table in [(P,'parent',A/'snapshot/parent/trials.csv'),(S,'S',S/'results/batch/trials.csv')]:
    tr={index(z):z for z in rows(table)};assert len(tr)==12
    for g,s in itertools.product(['base','fine'],[18041,18042]):
        grap,=(folder/'task'/g/'graphs').glob(f's{s}_*')
        cells=rows(grap/'cells.csv'); ids=[int(z['gid']) for z in cells if (z['population'],z['limb'],z['muscle'])==('Ia','LF','extend')]
        path,=[z for z in rows(grap/'pathways.csv') if z['name']=='Ia_to_SpIN']
        fan=defaultdict(list)
        with gzip.open(grap/'edges.csv.gz','rt') as file:
            for edge in csv.DictReader(file):
                if edge['path_id']==path['path_id'] and int(edge['source_gid']) in ids:
                    target=int(edge['target_gid']); assert cells[target]['limb']=='LF' and cells[target]['population']=='SpIN'
                    assert path['receptor']=='EX' and float(path['tau_rec_ms'])==0
                    fan[int(edge['source_gid'])].append((target,float(edge['delay_ms'])))
        assert set(fan)==set(ids) and len(ids)==2
        for amp in [0.,-1.5,1.5]:
            key=g,s,amp;expected=tr[key];loc=folder/expected['raw_folder'];meta=rd(loc/'run.json')
            assert sha(loc/'run.json')==expected['run_sha256']
            hist=rd(loc/'events.json');c=hist['contacts']
            with np.load(loc/'exact_contacts.npz') as z:
                conf=z['confirmations'];assert np.array_equal(conf[:,:2],[[q['confirm_ms'],q['rung']] for q in c])
            v,ev=extract(loc/'force_window.npz');(i,r),(j,k)=ev[:2]
            assert v[0,0]==46000 and v[-1,0]==49000 and v[0,8] and len(ev)>=2
            t0=v[i,0]; t1=v[j,0]; prior=conf[conf[:,0]<t0]
            assert conf[len(prior),0]==t0 and prior[-1,0]<46000
            for keyname,when,rod in [('td0',t0,r),('td1',t1,k)]:
                assert hist[keyname]['confirm_ms']==when and hist[keyname]['rung']==rod
                match(when,expected[keyname+'_t_ms']);match(rod,expected[keyname+'_rung'])
            with np.load(loc/'body.npz') as z:
                t=z['t_ms'];w=z['wheel_mm'].astype(float)
                p=np.searchsorted(t,t0-500)
                left=p if t[p]==t0-500 else p-1
                speeds=2*(w[[left,p]]-v[i,1])
                nominal=cfg['nominal_speed_mm_s'];lim=np.max(np.abs(speeds/nominal-1))<=.1
                interp=2*(np.interp(t0-500,t,w)-v[i,1])
                coarse=np.zeros((len(t),9));coarse[:,0]=t;coarse[:,8]=z['contact'][:,0]
                ncoarse=sum(t[b]<t0 for b,_ in valid(coarse,z['rung_id'][:,0]))
                mono=np.all(np.diff(w[(t>=t0-502)&(t<=t0)])<0)
            err=v[j,3]-axis(v[j,1],r+2)[0]
            match(err,expected['error_mm']); match(t1-t0,expected['latency_ms'])
            assert r+2==int(expected['target_rung']) and t1-t0<=1000
            ok=lim and mono and len(prior)>=3 and ncoarse>=3
            gates.append(dict(version=typ,grid=g,seed=s,cmd=amp,td0_ms=t0,n_prior_confirmed=len(prior),n_coarse_prior_excluding_initial=ncoarse,last_ms=prior[-1,0],last_rod=int(prior[-1,1]),speed_lo=min(speeds),speed_hi=max(speeds),speed_interp=interp,coarse_monotone=mono,compatible=ok,origin=r,target=r+2,first=k,hit=k==r+2,error_mm=err,latency_ms=t1-t0))
            costs.append(dict(version=typ,grid=g,seed=s,cmd=amp,**atomic(meta,['started_utc','ended_utc','wall_s','cpu_s','max_process_rss_KiB'])))
            if typ=='parent':
                b=known[key];f=S/'matched'/f'{g}_{s}'/f'acute_gain_{amp:+g}'
                q,x=branch(f);assert np.array_equal(x[0,:9],v[i,:9]);mr=mref[key]
                for val,nm in zip(q,['acute_rung','acute_error_mm','acute_latency_ms']):match(val,mr[nm])
                dt=meta['clocks_ms']['neural']
                def firing(loc):
                    with np.load(loc/'spikes.npz') as z:
                        ticks=z['tick'];a0,a1=np.searchsorted(ticks,[round(t0/dt),round((t0+1000)/dt)],side='right')
                        gids=z['gid'][a0:a1];ticks=ticks[a0:a1]
                    return Counter(zip(ticks[np.isin(gids,ids)],gids[np.isin(gids,ids)]))
                delta=firing(f);delta.subtract(firing(loc))
                arrival=Counter()
                for (tick,gid),number in delta.items():
                    if number:
                        for trg,delay in fan[gid]:arrival[tick+round(delay/dt),trg]+=number
                first_ia=min(tt for (tt,gid),x in delta.items() if x)*dt-t0
                first_diff=min(tt for (tt,tgt),x in arrival.items() if x)*dt-t0
                stop=min(q[2],t1-t0);timely=first_diff<stop
                match(first_diff,b['first_distinct_LF_SpIN_input_ms']);match(first_ia,b['first_extensor_Ia_change_ms'])
                assert timely==(b['direct_arrival_before_both']=='True')
                acute.append(dict(grid=g,seed=s,cmd=amp,ref=k,acute=q[0],goal=r+2,ia_ms=first_ia,spin_ms=first_diff,earlier_td1_ms=stop,in_time=timely,**diff(q,[k,err,t1-t0])))
            elif g=='fine' and amp>=0:
                for arm in ['own','other']:
                    f=ph/f'{g}_{s}'/f'{arm}_{amp:+g}';q,x=branch(f)
                    assert np.array_equal(x[0,:9],v[i,:9])
                    for val,nm in zip(q,['first_rung','error_mm','latency_ms']):match(val,refs[arm,s,amp][nm])
                    if arm=='own':
                        assert np.array_equal(x[:,:9],v[i:i+len(x),:9]);mine=q
                    else:phases.append(dict(grid=g,seed=s,cmd=amp,own=mine[0],other=q[0],goal=r+2,**diff(q,mine)))
for file,rs in [('eligibility',gates),('cost',costs),('matched_check',acute),('phase_check',phases)]:write(file,rs)
print('eligibility',len(gates),sum(v['compatible'] for v in gates),min(v['n_prior_confirmed'] for v in gates),min(v['n_coarse_prior_excluding_initial'] for v in gates),min(v['speed_lo'] for v in gates),max(v['speed_hi'] for v in gates))
for typ in ['S','parent']:
    line=[v for v in costs if v['version']==typ]
    print(typ,'total cpu_s',sum(v['cpu_s'] for v in line),'wall', (max(datetime.fromisoformat(v['ended_utc']) for v in line)-min(datetime.fromisoformat(v['started_utc']) for v in line)).total_seconds())
print('acute',len(acute),sum(v['in_time'] for v in acute),sum(v['joint'] for v in acute),'phase',len(phases),sum(v['joint'] for v in phases))
bounds=[]
for row in rows(out/'timing.csv'):
    l5=float(row['first_l5'])+9;lat=float(row['min_via_CFA_ms']);emg=float(row['flex'])
    bounds.append(dict(**row,L5_bound=l5,combined_bound=max(l5,lat),margin_ms=max(l5,lat)-emg,early=emg<max(l5,lat)))
write('joint_bounds',bounds)
print('strict early',sum(v['early'] for v in bounds),len(bounds),'min margin',min(v['margin_ms'] for v in bounds))
splice=[];pairs=rows(out/'pairs.csv')
for p in pairs:
    splice.append(dict(arm=p['arm'],grid=p['grid'],seed=p['seed'],cmd=p['cmd'],read_after_actual_ms=-float(p['delta_t']),uses_later_trajectory=float(p['delta_t'])<0))
write('splice',splice)
print('reads past observed time',Counter(p['arm'] for p in splice if p['uses_later_trajectory']))
for r in ['native','nominal']:
    rel=[v for v in rows(out/'landing.csv') if v['arm']==r and float(v['cmd'])]
    for metric in ['signed_peak_delta','enc_at_confirmation_delta','enc_at_end_delta']:
        z=[abs(float(v[metric])) for v in rel];print(r,metric,min(z),max(z))
