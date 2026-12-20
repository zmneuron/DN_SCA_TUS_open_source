"""Small local clock translation and causality checks. No circuit is constructed."""
from fractions import Fraction as Q
from pathlib import Path
from types import ModuleType,SimpleNamespace
from hashlib import sha256
from collections import Counter
import csv,json,sys
import numpy as np
root=Path(__file__).resolve().parent
base=ModuleType('dn_sca_tus')
base.__path__=[str(root/'pinned/src/dn_sca_tus')]
sys.modules['dn_sca_tus']=base
from dn_sca_tus.full_network import replay as r,current_math as cm
assert Path(r.__file__).resolve()==root/'pinned/src/dn_sca_tus/full_network/replay.py'
for row in csv.DictReader((root/'evidence/source.tsv').open(),delimiter='\t'):
    assert sha256((root/'pinned'/row['path']).read_bytes()).hexdigest()==row['sha256']
PS=10**9; S=30000000; DT=100000000; O=20000000; LIMIT=Q(1,10**9)
manifest=json.loads((Path(r.__file__).parent/'manifest_v2.json').read_text())
par=json.loads((Path(r.__file__).parent/'backend/neural_parameters.json').read_text())
pops=manifest['populations']
j=[p['name'] for p in pops].index('Lat_E_L')
GID=sum(p['count'] for p in pops[:j])
REF=par['populations']['Lat_E_L'][par['membrane_columns'].index('refractory_ms')]
assert (GID,REF,manifest['dt_ms'])==(1582,.6,.1)
out=Path(sys.argv[1])
out.mkdir(exist_ok=False)
def save(name,obj):
    (out/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2,sort_keys=True)+'\n')
def declared(t):
    x=t/PS
    assert Q(str(x))*PS==t and round(Q(x)*PS)==t
    return x
def clock(t):
    x=declared(t);p=Q(x)*PS
    return dict(declared_ms=repr(x),ps=t,exact_binary64_ps=str(p),nearest_ps=round(p),
                scaled_float_ps=repr(x*PS),implementation_ps=r._ps(x,'clock'),delta_ps=r._ps(x,'clock')-t)
def truth(values,first,nbins):
    means=[]
    for k in range(nbins):
        a=first+k*DT;b=a+DT
        mass=sum(Q(value)*max(0,min((i+1)*S,b)-max(i*S,a)) for i,value in enumerate(values))
        means.append(mass/DT)
    return means
def handrep(rep):
    # These values simulate a lossless receipt under a no-spike assumption. No native calls.
    mock=SimpleNamespace(dt_ms=.1,population_gids=lambda name:[GID])
    d=r.CurrentDrive(rep,'Lat_E_L',0)
    gid,x,info=d.plan(mock,'D_sham',.5)
    assert gid==GID and info['pending_ticks']==0 and np.array_equal(x[1:len(rep.mean_current_pA)+1],-rep.mean_current_pA)
    charges={'applied_inward_pA_ms':float(sum(map(Q,x),Q(0))/10),
             'applied_absolute_pA_ms':float(sum(map(Q,abs(x)),Q(0))/10),
             'refractory_excluded_inward_pA_ms':0.,'refractory_excluded_absolute_pA_ms':0.}
    mock._tick=len(x)
    mock._fp={(gid,5):REF}
    mock.waveform_samples=lambda:(x.copy(),np.zeros(len(x),dtype=np.uint8))
    mock.waveform_charge=lambda:charges.copy()
    r.verify_delivery(d,mock,np.empty((0,2),dtype=np.int32),x,info)
    return dict(hand_readback_only=True,no_network_run=True,plan_inward_pA=x.tolist(),plan_inward_pA_ms=info['scheduled_inward_pA_ms'],
               verifier_accepted=True,balance_pA_ms=info['charge_balance_residual_pA_ms'])
def replay(w,v,a,d,n):
    start=a+d
    cp=clock(start)
    expected=truth(v,d,n)
    rep=r.replay_current(w,start_ms=declared(start),dt_ms=.1,duration_ms=n/10)
    actual=rep.mean_current_pA
    check_correct_ticks=cm.means(w.current_pA,round(Q(declared(start))*PS)-round(Q(declared(a))*PS),S,DT,n)
    assert list(map(Q,check_correct_ticks))==expected
    dif=max(abs(Q(x)-m) for x,m in zip(actual,expected))
    raw=sum(expected)*DT/PS
    rebin=sum(map(Q,actual),Q(0))*DT/PS
    scalar=Q(rep.charge_pA_ms)
    return dict(start=cp,offset_ps=cp['implementation_ps']-r._ps(w.record_start_ms,'start'),
       expected_means_pA=list(map(float,expected)),means_pA=actual.tolist(),charge_pA_ms=rep.charge_pA_ms,expected_charge_pA_ms=float(raw),
       integer_reference_means_pA=check_correct_ticks.tolist(),max_error_pA=float(dif),raw_array_integral_error_pA_ms=float(rebin-raw),
       charge_error_pA_ms=float(scalar-raw),within_limits=max(dif,abs(rebin-raw),abs(scalar-raw))<=LIMIT,replay_sha256=rep.replay_sha256,
       manual=handrep(rep))
def run(epoch,q,n,z):
    a=epoch*PS+q
    v=[0.]*4+[z]+[0.]*(n-5)
    row=dict(epoch_ms=epoch,delay_ps=q,n=n,future_pA=z,source_start=clock(a),source_stop=clock(a+n*S),requested=clock(a+O))
    if n==8:row['second_start']=clock(a+O+DT)
    try:
        w=r.make_synthetic_waveform(v,start_ms=declared(a),sample_interval_ms=.03,receptor='EPSC',holding_mV=-62.)
    except (ValueError,ArithmeticError) as e:
        row.update(accepted=False,stage='waveform',error=type(e).__name__,message=str(e))
        return row
    row.update(stored_start_ms=repr(w.record_start_ms),stored_stop_ms=repr(w.record_stop_ms))
    try:
        row['first']=replay(w,v,a,O,1)
        if n==8:
            row['second']=replay(w,v,a,O+DT,1)
            row['joined']=replay(w,v,a,O,2)
            row['join_delta_ps']=row['second']['offset_ps']-row['first']['offset_ps']-DT
            separate=row['first']['means_pA']+row['second']['means_pA']
            row['same_as_joint']=separate==row['joined']['means_pA']
            row['separate_minus_joint_pA_ms']=float((sum(map(Q,separate),Q(0))-sum(map(Q,row['joined']['means_pA']),Q(0)))/10)
    except (ValueError,ArithmeticError,RuntimeError) as e:
        row.update(accepted=False,stage='replay_or_hand_readback',error=type(e).__name__,message=str(e))
        return row
    row['accepted']=True
    return row
def generate():
    stats={};featured={}
    for epoch in (0,4200000):
        allrows=[];counts=Counter()
        for q in range(65):
            x,y,j=(run(epoch,q,n,z) for n,z in [(5,100.),(5,-100.),(8,100.)])
            allrows.append(dict(q=q,plus=x,minus=y,adjacent=j))
            if x['source_start']['delta_ps']:counts['start_wrong']+=1
            if x['requested']['delta_ps']:counts['request_wrong']+=1
            assert x['accepted']==y['accepted']
            if not x['accepted']:
                counts['pair_rejected']+=1
                featured.setdefault('rejection',x)
            else:
                counts['pair_accepted']+=1
                if x['first']['replay_sha256']!=y['first']['replay_sha256']:
                    counts['future_leaks']+=1
                    featured.setdefault('leak',dict(plus=x,minus=y))
                if not (x['first']['within_limits'] and y['first']['within_limits']):
                    counts['pair_out_of_bound']+=1
            if not j['accepted']:counts['joint_rejected']+=1
            else:
                counts['joint_accepted']+=1
                if not j['same_as_joint']:
                    counts['joint_mismatch']+=1
                    featured.setdefault('adjacent',j)
                if j['join_delta_ps']>0:counts['adjacent_gap']+=1
                if j['join_delta_ps']<0:counts['adjacent_overlap']+=1
            if q in (1,3,5,9) and epoch==0:featured[f'control_{q}']=dict(plus=x,minus=y)
        stats[str(epoch)]={k:counts[k] for k in ['start_wrong','request_wrong','pair_rejected','pair_accepted','future_leaks',
            'pair_out_of_bound','joint_rejected','joint_accepted','joint_mismatch','adjacent_gap','adjacent_overlap']}
        save('sweep_'+str(epoch),allrows)
    save('featured',featured)
    save('clock_summary',dict(by_epoch=stats,network_runs=0,manual_checks=True,biological_validation=False,
        python=sys.version,numpy=np.__version__,commit=(root/'evidence/commit.txt').read_text().strip()))
    print(json.dumps(stats,indent=2))
    fail=any(v[k]>0 for v in stats.values() for k in ('pair_rejected','pair_out_of_bound','future_leaks','joint_rejected','joint_mismatch'))
    return int(fail)
if __name__=='__main__':sys.exit(generate())
