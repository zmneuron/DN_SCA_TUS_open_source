"""Temporary engineering verification. Execute from extracted work/ with PYTHONPATH=.:src."""
import os,sys,json,csv,math,struct,hashlib
from pathlib import Path
from collections import defaultdict
import numpy as np
from dn_sca_tus.full_network import AcousticExposure,FullNetworkRunner,build_default_manifest
from dn_sca_tus.full_network.tus import ExposureSchedule
from dn_sca_tus.full_network.backend.neural import NeuralCircuit

OUT=Path(__file__).parent/sys.argv[1]; OUT.mkdir(exist_ok=False)
PARAM=json.loads(Path('src/dn_sca_tus/full_network/backend/neural_parameters.json').read_text())
SEED=20261219
MANIFEST=build_default_manifest()
SPECS={r.route:r for r in MANIFEST.tus_routes}
TARGETS={'Lat_E_L':'direct_lcn','MF_L':'sensory_auditory','PC_L':'off_focus','IO_L':'sensory_auditory'}
BASE='Lat_E_L'
ZERO=(np.zeros(4),0.,np.zeros((4,4)),np.zeros(4))
checks={}
def test(name,ok):
    if name in checks: raise ValueError(name)
    checks[name]=bool(ok)
    if not ok: print('FAIL',name,flush=True)
def dump(name,payload):
    with (OUT/name).open('x') as f:
        json.dump(payload,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write('\n')
def csvout(name,rows):
    with (OUT/name).open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def nt(ms,dt):
    n=round(ms/dt)
    if abs(ms/dt-n)>1e-8: raise ValueError('not on step grid')
    return n
def ticktrain(start,stop,dt):
    # Only the registered 1000 Hz, 50 percent train; no production pulse arithmetic.
    return [i+1 for i in range(nt(start,dt),nt(stop,dt))
            if (i-nt(start,dt))%nt(1.,dt)<nt(.5,dt)]
def kernel(dt,tau):
    u=dt/tau; r=math.exp(-u); d=-math.expm1(-u)
    def F(n):
        return math.exp(-u*(1+n))*(1+n*d)/(d*d)
    def finite(w,arrivals,a,b):
        return math.e*u*dt*w*math.fsum(F(max(0,a-t))-F(max(0,b-t)) for t in arrivals)
    return finite
def recurrent(dt,tau,w,ticks,A,B,T):
    u=dt/tau; d=math.exp(-u); pulses=set(ticks)
    x=g=0.; area=[]
    for tick in range(T):
        if tick in pulses: x+=math.e*w
        g=d*g+u*d*x; x*=d
        area.append(g*dt)
    return [math.fsum(area[a:b]) for a,b in ((A,B),(B,T),(A,T))]
def base_input(target,dt,gate_start,gate_stop,duration):
    n=PARAM['populations'][target][0]; tau=PARAM['populations'][target][8]
    T=nt(duration,dt);A=nt(gate_start,dt);B=nt(gate_stop,dt)
    arrivals=ticktrain(gate_start,gate_stop,dt); weight=.005*dt/.5
    area=kernel(dt,tau)
    aa=[area(weight,arrivals,a,b) for a,b in ((A,B),(B,T),(A,T))]
    reference=recurrent(dt,tau,weight,arrivals,A,B,T)
    error=n*max(abs(v-y) for v,y in zip(aa,reference))
    scheduled=n*weight*len(arrivals)
    integrated=n*weight*sum(A<=t<T for t in arrivals)
    return dict(target=target,n=n,tau=tau,dt=dt,T=T,first=arrivals[0],last=arrivals[-1],scheduled=scheduled,
                consumed=integrated,pending=scheduled-integrated,area_gate=n*aa[0],area_tail=n*aa[1],
                area_all=n*aa[2],naive_infinite_area_continuous=scheduled*math.e*tau,
                max_closed_form_error=error)
def analytic(dt,start,stop,duration):
    base={p:base_input(p,dt,start,stop,duration) for p in TARGETS}
    result=[]
    for pop,row in base.items():
        tag=f'analytic.{duration}.{dt}.{pop}'
        test(tag+'.recurrence', row['max_closed_form_error']<=1e-9)
        test(tag+'.sum',abs(row['area_all']-row['area_gate']-row['area_tail'])<=1e-9)
        for method,key in [('P','consumed'),('A','area_all'),('A_gate_only','area_gate')]:
            if row[key]<=0: raise ValueError('nonpositive matched denominator')
            factor=base[BASE][key]/row[key]
            item=dict(**row,method=method,factor=factor,gain_nS_per_pa=factor*1e-5)
            for z in ('consumed','area_all','area_gate','area_tail'):
                item['matched_'+z]=row[z]*factor
            item['target_residual']=item['matched_'+key]-base[BASE][key]
            test(tag+'.'+method,abs(item['target_residual'])<=1e-9)
            result.append(item)
    return result

all_main=[row for dt in (.1,.05,.025) for row in analytic(dt,2000,2500,3000)]
csvout('analytic_main.csv',all_main)
short=analytic(.1,5,15,20)
csvout('analytic_short.csv',short)
print('main coefficients',[(r['target'],r['method'],r['factor']) for r in all_main if r['dt']==.1],flush=True)

def expose(pop,start,stop,prf=1000.,duty=.5):
    return AcousticExposure(TARGETS[pop],500.,480.,prf,duty,pop,start,stop)
def isolated(row):
    pop=row['target']; dt=.1; spec=SPECS[TARGETS[pop]]
    q=ExposureSchedule(spec,expose(pop,5.,15.),row['gain_nS_per_pa'],dt,5,40)
    paths={**PARAM['scaffold_paths'],**PARAM['new_paths']}
    b=NeuralCircuit(seed=SEED,dt_ms=dt,exchange_ms=.5,overrides=dict.fromkeys(paths,0.))
    first=None
    try:
        gids=b.population_gids(pop)
        test('isolate.'+pop+'.tau.'+row['method'],np.all(b._fp[gids,7]==row['tau']))
        for k in range(40):
            if k==10: b.observe_ports()
            if k==30:
                first=b.port_stats()
                b.observe_ports()
            q.deliver(b,k);b.advance(*ZERO)
        post=b.port_stats()
        rec=q.receipt()
    finally:b.close()
    area=first[gids,0,2]+post[gids,0,2]
    peaks=first[gids,0,1]+post[gids,0,1]
    errors=[np.max(abs(peaks-row['matched_consumed']/len(gids))),
            np.max(abs(area-row['matched_area_all']/len(gids))),
            np.max(abs(first[gids,0,2]-row['matched_area_gate']/len(gids))),
            np.max(abs(post[gids,0,2]-row['matched_area_tail']/len(gids)))]
    other=np.ones(len(post),bool);other[gids]=False
    tag='isolate.'+pop+'.'+row['method']
    test(tag+'.error',max(errors)<=1e-10)
    test(tag+'.other',not first[other].any() and not post[other].any() and not first[gids,1:].any() and not post[gids,1:].any())
    test(tag+'.gate',rec['scheduled_target_count']==len(gids) and rec['scheduled_events_per_cell']==50 and not rec['pending_events_per_cell'])
    test(tag+'.P',abs(math.fsum(peaks)-row['matched_consumed'])<=1e-9)
    test(tag+'.A',abs(math.fsum(area)-row['matched_area_all'])<=1e-9)
    return dict(target=pop,method=row['method'],tau=row['tau'],factor=row['factor'],
                C_peaks=math.fsum(peaks),C_area=math.fsum(area),C_post_area=math.fsum(post[gids,0,2]),
                max_cell_error=float(max(errors)),observed_bins_per_cell=int(first[gids[0],0,0]),
                ex_rows=sha((first+post)[gids,0,:3].astype('<f8').tobytes()),drive=rec['scheduled_spatial_tick_peak_sha256'])
iso=[isolated(row) for row in short if row['method']!='A_gate_only']
csvout('native_isolated.csv',iso)
print('isolation',max(row['max_cell_error'] for row in iso),flush=True)
