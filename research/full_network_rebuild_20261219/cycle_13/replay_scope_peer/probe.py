"""Arithmetic-only checks for ab52ae36. Never instantiate a circuit or run a simulation."""
from dataclasses import replace
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path
import csv, math, json, sys
from itertools import groupby
import numpy as np
from search import run as search
# The pinned subset deliberately excludes the repository-level namespace.
# Never import a system-installed copy of dn_sca_tus.
from types import ModuleType
package=ModuleType("dn_sca_tus")
package.__path__=[str(Path(__file__).resolve().parent/"pinned/src/dn_sca_tus")]
sys.modules["dn_sca_tus"]=package
from dn_sca_tus.full_network import replay as r, synaptic as s, clamp
from dn_sca_tus.full_network.backend.neural import NeuralCircuit, POPULATIONS
from dn_sca_tus.full_network.exchange_origin import declare
from dn_sca_tus.full_network.mechanism import NetworkState

ROOT=Path(__file__).resolve().parent
PKG=ROOT/'pinned/src/dn_sca_tus/full_network'
assert Path(r.__file__).resolve()==PKG/'replay.py'
for entry in csv.DictReader((ROOT/'evidence/source.tsv').open(), delimiter='\t'):
    file=ROOT/'pinned'/entry['path']
    assert sha256(file.read_bytes()).hexdigest()==entry['sha256'],file
MAN=json.loads((PKG/'manifest_v2.json').read_bytes())
PAR=json.loads((PKG/'backend/neural_parameters.json').read_bytes())
NAMES=tuple(p['name'] for p in MAN['populations'])
assert NAMES==POPULATIONS
COUNTS=[p['count'] for p in MAN['populations']]
assert all(n==PAR['populations'][p][0] for p,n in zip(NAMES,COUNTS))
DT=MAN['dt_ms']
assert DT==.1
REF=PAR['populations']['Lat_E_L'][PAR['membrane_columns'].index('refractory_ms')]
assert REF==.6
TARGET='Lat_E_L'
FIRST=sum(COUNTS[:NAMES.index(TARGET)])
ABS_TOL=1e-9

def plan(rep,*,onset=0,sim_ms=.5,condition='D_sham',local_id=0,target=TARGET):
    drive=r.CurrentDrive(rep,target,local_id,onset_ms=onset)
    cache=Readback()
    gid,trace,meta=drive.plan(cache,condition,sim_ms)
    return drive,cache,gid,trace,meta

class Readback:
    """Subset for address lookup and arithmetic readback only. No advance method."""
    dt_ms=DT
    population_gids=NeuralCircuit.population_gids
    def __init__(self):
        self._lookup={name:np.arange(sum(COUNTS[:k]),sum(COUNTS[:k+1])) for k,name in enumerate(NAMES)}
    def waveform_samples(self):return self.wave,self.mask
    def waveform_charge(self):return self.charges.copy()

def sample(xs,interval=.1,rec='EPSC',holding=-63.,start=0.):
    return r.make_synthetic_waveform(xs,sample_interval_ms=interval,receptor=rec,holding_mV=holding,start_ms=start)

def rebin(wave,span,start=0.):
    return r.replay_current(wave,dt_ms=DT,duration_ms=span,start_ms=start)

def catch(fn):
    try: fn()
    except (ArithmeticError,ValueError,RuntimeError,TypeError) as error:
        return {'class':type(error).__name__,'message':str(error)}
    return None

def oracle(values,spacing_us,dt_us=100):
    assert len(values)*spacing_us%dt_us==0
    means=[]
    for k in range(len(values)*spacing_us//dt_us):
        lo=k*dt_us;hi=lo+dt_us
        means.append(sum(Q(str(x))*max(0,min(hi,(i+1)*spacing_us)-max(lo,i*spacing_us)) for i,x in enumerate(values))/dt_us)
    return means

def test_period(candidate,repeats):
    seq=candidate['period'];interval=candidate['interval_us']
    truth=oracle(seq,interval)
    assert not sum(truth)
    arr=np.tile(seq,repeats)
    span_ticks=len(truth)*repeats
    wave=sample(arr,interval/1000)
    repetition=rebin(wave,span_ticks/10)
    full_ms=((span_ticks+5)//5)*.5
    _,_,gid,trace,info=plan(repetition,sim_ms=full_ms)
    reference=np.tile([float(x) for x in truth],repeats)
    mean_diff=max(abs(repetition.mean_current_pA-reference))
    assert info['pending_ticks']==0 and gid==FIRST
    assert np.array_equal(trace[1:1+span_ticks],-repetition.mean_current_pA)
    charge=repetition.charge_pA_ms
    return dict(spacing_us=interval,period_pA=seq,repeats=repeats,n_source=len(arr),n_bins=span_ticks,
        source_pA_ms=wave.charge_pA_ms,oracle_pA_ms=0.,exact_period_means_pA=list(map(str,truth)),
        actual_period_means_pA=repetition.mean_current_pA[:len(truth)].tolist(),
        max_bin_error_pA=float(mean_diff),window_ms=span_ticks/10,sim_ms=full_ms,
        replay_pA_ms=charge,planned_inward_pA_ms=info['scheduled_inward_pA_ms'],
        area_tolerance_passed=abs(charge)<=ABS_TOL,nonzero_command_bins=int(np.count_nonzero(trace)),
        source_sha256=wave.source_sha256,command_sha256=info['command_sha256'])

def accum(values):
    """Translation of neural_kernel.c:310-314 for a *single* group."""
    total=err=0.
    for v in values:
        v=float(v)
        new=total+v
        err+=((total-new)+v) if abs(total)>=abs(v) else ((v-new)+total)
        total=new
    return (total+err)*DT

def split_example(n,amp):
    # Fake event at tick 2 and six refractory steps. No spiking mechanism is invoked.
    assert (n+1)%5==0 and n>8
    wave=sample([-amp]+[amp]*(n-1),rec='IPSC',holding=5.)
    rep=rebin(wave,n/10)
    drive,cache,gid,trace,info=plan(rep,sim_ms=(n+1)/10)
    assert info['pending_ticks']==0 and gid==FIRST
    cache._tick=n+1
    cache._fp={(gid,5):REF}
    cache.wave=np.asarray([0.,amp]+[-amp]*(n-1),dtype='<f8')
    assert np.array_equal(cache.wave,trace)
    cache.mask=np.zeros(n+1,dtype=np.uint8)
    cache.mask[2:8]=1
    events=np.array([[2,gid]],dtype='<i4')
    cache.charges={}
    for bit,group in enumerate(('applied','refractory_excluded')):
        data=cache.wave[cache.mask==bit]
        for label,values in [('inward',data),('absolute',abs(data))]:
            scalar=accum(values)
            assert scalar==math.fsum(values)*DT
            cache.charges[group+'_'+label+'_pA_ms']=scalar
    def combine(label):
        direct=math.fsum(trace if label=='inward' else abs(trace))*DT
        grouped=math.fsum([cache.charges[group+'_'+label+'_pA_ms'] for group in ('applied','refractory_excluded')])
        exact=Q(str(amp))*Q((2-n) if label=='inward' else n,10)
        return dict(exact_pA_ms=str(exact),direct=direct,regrouped=grouped,
                    direct_error=float(Q(direct)-exact),regrouped_error=float(Q(grouped)-exact),
                    gap=direct-grouped,ulp=math.ulp(direct))
    failure=catch(lambda:r.verify_delivery(drive,cache,events,trace,info))
    return dict(n_source=n,sim_ms=(n+1)/10,amplitude_pA=amp,gid=gid,manual_spike_tick=2,
      excluded_tick_range=[2,8],commands_exact=True,groups_equal_fsum=True,arithmetic_only=True,
      charges=cache.charges,signed=combine('inward'),absolute=combine('absolute'),
      exception=failure,command_sha256=info['command_sha256'])

def synth_record():
    e=s.SynapticEvent('mouse','cell',.05,35.,.1,.8,'EPSC','synthetic','synthetic','rec','train','D_sham',0.,1.)
    return s.SynapticEventTable((e,),'artificial','synthetic','synthetic')

def synth(polarity):
    return r.synthesize_events(synth_record(),animal_splits={'mouse':'train'},sample_interval_ms=.05,
                               duration_ms=1.,holding_mV=-63.,polarity=polarity)

def labels():
    xs=[-24.,-36.,12.,18.]
    wave=sample(xs,start=8.5)
    initial=rebin(wave,.2,8.5)
    shifted=replace(initial,start_ms=8.7)
    genuine=rebin(wave,.2,8.7)
    drive,_,_,stale,meta=plan(shifted)
    _,_,_,fresh,correct=plan(genuine)
    assert meta['recording']['source_sha256']==correct['recording']['source_sha256']
    changed_source=replace(initial,receptor='IPSC',holding_mV=12.)
    label_plan=plan(changed_source)[4]['recording']
    true_event=rebin(synth(-1),1.)
    false_polarity=replace(true_event,event_polarity=1)
    info=plan(false_polarity,sim_ms=1.5)[4]
    state=NetworkState('test',{}, {},current_drive=drive)
    same=declare('same_replay',state,state)
    return dict(original_source_pA=xs,source_start_ms=8.5,record_start_ms=8.5,shifted_start_ms=8.7,
      span_ms=.2,metadata_only_command_pA=stale.tolist(),fresh_command_pA=fresh.tolist(),
      metadata_only_charge_pA_ms=meta['scheduled_inward_pA_ms'],fresh_charge_pA_ms=correct['scheduled_inward_pA_ms'],
      metadata_only_receipt=meta['recording'],fresh_receipt=correct['recording'],
      declaration_accepted_only=same['D']==same['U'],source_relabel_accepted=label_plan['receptor']=='IPSC' and label_plan['source_sha256']==initial.source_sha256,
      event_polarity_reported=info['recording']['event_polarity'],event_polarity_used=true_event.event_polarity,
      event_outward_min_pA=float(min(false_polarity.mean_current_pA)),
      python_bool_rejection=catch(lambda:synth(True)),numpy_bool_rejection=catch(lambda:synth(np.bool_(True))),
      numpy_bool_aliases_positive=synth(np.bool_(True)).source_sha256==synth(1).source_sha256)

def groups():
    table=synth_record()
    e=table.events[0]
    e2=replace(e,event_time_ms=.4)
    good=replace(table,events=(e,e2))
    alias=replace(table,events=(e,replace(e2,cell_id='ＣＥＬＬ')))
    duplicate=replace(table,events=(e,replace(e,cell_id='ＣＥＬＬ')))
    rows=lambda t:[{k:x[k] for k in ['cell_id','event_count','event_frequency_hz','interval_mean_ms']} for x in s.summarize_synaptic_events(t)['rows']]
    return dict(is_normalized_equal=s._key('cell')==s._key('ＣＥＬＬ'),same_clock=rows(good),mixed_spelling=rows(alias),
        duplicate_error=catch(duplicate.validate),synthesis_rejection=catch(lambda:r.synthesize_events(alias,animal_splits={'mouse':'train'},sample_interval_ms=.05,duration_ms=1.,holding_mV=-63.,polarity=-1)))

def clamp_gap():
    rows=[]
    for receptor,sign,reverse in [('EPSC',-1,0.),('IPSC',1,-74.)]:
        rule=clamp.ClampRule(receptor,sign,reverse,10.,3,2,3,15.,.2,1.,'a'*64)
        for mid in [[0.,15.,0.],[0.,0.,0.],[0.,0.]]:
            data=[0.]*3+[sign*x for x in [20.,20.,*mid,25.,25.,0.]]
            failure=catch(lambda:clamp.detect(data,rule,10000))
            audit=None if failure else clamp.detect(data,rule,10000)
            rows.append(dict(receptor=receptor,middle_pA=[sign*x for x in mid],max_consecutive_blank=max((len(list(g)) for val,g in groupby(mid,lambda v:v<10) if val),default=0),
                error=failure,accepted=None if failure else audit['event_count'],
                short=None if failure else audit['discarded_short'],threshold_abs_pC=None if failure else sum(x['absolute_pC'] for x in audit['events']),
                raw_centered_pA_ms=None if failure else audit['signed_total_centered_pA_ms']))
    return rows

def polarity_and_clock():
    rows=[]
    for rec,hold,sign in [('EPSC',-62.,-1),('IPSC',3.,1)]:
        values=[sign*x for x in [2.,5.,-9.,30.,7.,-3.,4.,17.,8.,10.]]
        wave=sample(values,.03,rec,hold,7.15)
        rep=rebin(wave,.3,7.15)
        ref=np.array([float(x) for x in oracle(values,30)])
        for pop,k in [('Lat_E_L',224),('Lat_I_local_L',0),('Lat_I_NO_L',0)]:
            _,_,gid,x,info=plan(rep,onset=.4,sim_ms=1.,target=pop,local_id=k)
            expected=np.r_[np.zeros(5),-ref,np.zeros(2)]
            assert gid==sum(COUNTS[:NAMES.index(pop)])+k
            assert np.max(abs(x-expected))<1e-12
            rows.append(dict(receptor=rec,holding_mV=hold,population=pop,local_id=k,gid=gid,nominal_bins_pA=ref.tolist(),
               command_inward_pA=x.tolist(),onset_ms=.4,record_start_ms=7.15,max_diff_pA=float(max(abs(x-expected))),pending=info['pending_ticks']))
    return rows

def main():
    candidates=search()
    A=[test_period(row,n) for row,n in zip(candidates['rebin'],[1250,3000,1250,750])]
    B=[split_example(n,a) for n,a in [(844,99999.75),(849,99999.75),(994,85000.25),(41939,2000.5)]]
    C=labels()
    D=groups()
    E=clamp_gap()
    F=polarity_and_clock()
    assert any(not x['area_tolerance_passed'] for x in A)
    assert B[1]['exception'] and B[2]['exception']
    assert C['metadata_only_charge_pA_ms']*C['fresh_charge_pA_ms']<0
    assert C['numpy_bool_rejection'] is None
    assert len(D['mixed_spelling'])==2
    obj=dict(commit=(ROOT/'evidence/commit.txt').read_text().strip(),python=sys.version,numpy=np.__version__,
        animals=0,network_runs=0,biological_validation=False,source='fresh synthetic arrays only',
        A_rebin=A,B_partition=B,C_provenance=C,D_event_identity=D,E_gap=E,F_clock_sign_targets=F)
    print(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False,sort_keys=True))
if __name__=='__main__':main()
