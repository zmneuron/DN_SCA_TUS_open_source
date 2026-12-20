"""Reproduction of the first round attacks, adjusted for newly required metadata."""
from pathlib import Path
exec(Path(__file__).with_name('round2.py').read_text().split("for name in ('baseline'")[0])
from unittest.mock import patch
import shutil

u=Animal('U1','L2','held_out','D_TUS','B1',('AliasU',))
a=Animal('A1','L1','train','D_sham','B1',('AliasA',))
f=Animal('F1','L3','final_confirmatory','D_TUS','B1')
probe('shared_litter',lambda:Cohort((a,replace(u,litter_id=' Ｌ１ '))).balance())
probe('shared_alias',lambda:Cohort((a,replace(u,animal_id='aliasA'))).balance())
probe('dtus',lambda:Cohort((replace(u,split='train'),)).authorize('fit',('AliasU',)))
c=Cohort((a,u,f),'animal')
def sampled(n,who='A1',mod='spontaneous',prep='terminal_slice',unit=None,component=None):
    return Sample(n,who,mod,prep,h('placeholder'+n),'confirmed','animal',unit,component,h('raw'+n))
s1=sampled('s1','U1',unit='C1')
s2=sampled('s2','AliasU',unit='Ｃ１')
probe('same_cell',lambda:c.register((s1,s2)).sha256)
probe('missing_unit',lambda:c.register((replace(s1,unit_id=None),)).sha256)
probe('reused_original',lambda:c.register((s1,replace(s2,unit_id='c2',original_sha256=s1.original_sha256))).sha256)
probe('phantom',lambda:c.register((sampled('p',prep='phantom',unit='c1'),)).authorize('fit',['p']))
ref=sampled('ref',unit='C3')
contrast=sampled('contrast',prep='in_vivo',unit='C4')
reg=c.register((s1,ref,contrast))
policy=SpikePolicy('terminal_slice','Lat','left','glutamatergic','cell_attached',33.,35.,0.,1000.,h('detector'))
def reserve(name,**chg):
    p=new(name)
    args=dict(ledger=p/'ledger',custody=Custody(p/'protection','test'),split='held_out',
              measurement_policy=policy,endpoints=policy.endpoints(['firing_rate_hz']),uses=(),
              predictions=[Prediction('U1','firing_rate_hz',0.)],model_sha256=h('model'),preprocessing_sha256=h('prep'))
    return freeze_holdout(reg,**{**args,**chg})
probe('no_custody',lambda:reserve('nocustody',custody=None))
probe('no_policy',lambda:reserve('nopolicy',measurement_policy=None))
probe('mixed_fit',lambda:reserve('mixed',uses=(DevelopmentUse('fit',('ref',)),DevelopmentUse('fit',('contrast',)))))
probe('negative_prediction',lambda:reserve('negative',predictions=[Prediction('U1','firing_rate_hz',-50.)]))
p=new('events')
q=p/'no_registry.csv'
q.write_text('animal_id,cell_id,event_time_ms,peak_pA,rise_ms,decay_ms,receptor\nAliasU,c1,1,30,0.2,2,EPSC\n')
probe('pending_7_columns',lambda:summarize_synaptic_events(load_synaptic_events(q))['rows'])
e=SynapticEvent('AliasU','c1',1.,30.,.2,2.,'EPSC',evidence_label='animal')
table=SynapticEventTable((e,),'unverified','future_experiment','animal')
probe('unregistered_manual',lambda:event_times_for_replay(table,animal_id='AliasU',cell_id='c1',receptor='EPSC').tolist())
q=p/'events.csv'
q.write_text('animal_id,cell_id,event_time_ms,peak_pA,rise_ms,decay_ms,receptor,evidence_label,recording_id\nAliasA,c1,1,30,0.2,2,EPSC,animal,r\nAliasA,Ｃ１,1,30,0.2,2,EPSC,animal,r\n')
probe('cohort_unregistered',lambda:summarize_synaptic_events(load_synaptic_events(q,animal_splits=c))['rows'])
def evs(q):
    samp=replace(sampled('s','A1','synaptic_events',unit='c1',component='EPSC'),source_sha256=hashlib.sha256(q.read_bytes()).hexdigest())
    raw=load_synaptic_events(q,registry=c.register((samp,)),sample_id='s')
    return summarize_synaptic_events(raw)['rows'][0]['event_count']
probe('same_cell_variants',lambda:evs(q))
p1=p/'one.csv';p1.write_text('\n'.join(q.read_text().splitlines()[:2])+'\n')
probe('registered_event',lambda:evs(p1))
q=p/'raw.csv'
with q.open('w') as stream:
    w=csv.writer(stream)
    w.writerow(WAVEFORM_COLUMNS)
    w.writerow(['AliasA','c1','rec1','EPSC','D_sham','train','animal','terminal_slice','confirmed','voltage_clamp',-60.,'outward_positive',0.,.1,.1,0.,5.])
probe('waveform_cohort_only',lambda:load_current_waveform(q,animal_splits=c))
sample=Sample('s','A1','synaptic_current','terminal_slice',hashlib.sha256(q.read_bytes()).hexdigest(),'confirmed','animal','c1','EPSC')
registry=c.register((sample,))
original=load_current_waveform(q,registry=registry,sample_id='s')
rr=replay_current(original,dt_ms=.1,duration_ms=.1)
syn=replay_current(make_synthetic_waveform([-99.],sample_interval_ms=.1,receptor='EPSC',holding_mV=-60.),dt_ms=.1,duration_ms=.1)
class Backend:
    dt_ms=.1
    def population_gids(self,population):return [123]
def drive(replay):
    _,trace,info=CurrentDrive(replay,'Lat_E_L',0,registry=registry,sample_id='s').plan(Backend(),'D_sham',.2)
    return {'trace':trace.tolist(),'rebinned':info['recording']['original_rebinned']}
probe('normal_drive',lambda:drive(rr))
probe('swapped_array_only',lambda:drive(replace(rr,mean_current_pA=syn.mean_current_pA)))
probe('swapped_array_and_replay_hash',lambda:drive(replace(rr,mean_current_pA=syn.mean_current_pA,replay_sha256=syn.replay_sha256)))
probe('swapped_metadata',lambda:drive(replace(rr,cell_id='other',recording_id='other',receptor='IPSC')))
probe('synthetic_as_raw',lambda:drive(replace(syn,animal_id='A1',condition='D_sham',source_kind='raw_csv',evidence_label='animal',preparation='terminal_slice',source_sha256=sample.source_sha256)))
m=runpy.run_path('tests/unit/test_full_network_measurements.py')
def technical(i,row):
    if i==3:row.update(qc_status='qc_failed',spike_count='',spike_times_ms_json='')
p=new('zero')
reg,files=m['fixture'](p,label='animal',specs=[('U','c1',[]),('U','c2',list(range(1,101))),('S','c1',[]),('T','c1',[])],mutate=technical)
key=m['freeze'](p,reg)
raw=Path.read_bytes
counts={}
def spy(path):
    if path in files.files.values():counts['accesses']=counts.get('accesses',0)+1
    return raw(path)
def score(*,ledger=p/'ledger',cust=Custody(p/'secure','test'),data=files,token=key):
    counts['accesses']=0
    with patch.object(Path,'read_bytes',spy):
        q=unblind_holdout(reg,ledger=ledger,custody=cust,split='held_out',outcomes=data,freeze_sha256=token)
        return {k:q['endpoints'][k]['animals'] for k in ['firing_rate_hz','isi_cv']}
def check(n,fn):
    counts['accesses']=0;probe(n,fn);results['tests'][n]['file_reads']=counts['accesses'];save(root/'results.json',results)
check('arbitrary_negative_raw_outcome',lambda:score(data=[Outcome('s0','firing_rate_hz',-50.)]))
check('valid_zero_and_qc',score)
check('repeat_same',score)
(p/'ledger'/'held_out.opened.json').rename(p/'archived.opened.json')
check('repeat_stale_score',score)
shutil.copytree(p/'ledger',p/'copy')
(p/'copy'/'held_out.scores.json').rename(p/'copy.held_out.scores.json')
check('repeat_copy',lambda:score(ledger=p/'copy'))
check('repeat_other_ledger_same_custody',lambda:m['freeze'](p,reg,ledger=p/'newledger'))
p2=new('external_authority')
key2=m['freeze'](p2,reg)
check('repeat_new_ledger_new_root',lambda:score(ledger=p2/'ledger',cust=Custody(p2/'secure','test'),token=key2))
p3=new('joint')
r,opts,shared,fs,artifacts,held=fixture(p3)
def hold(split):
    return freeze_holdout(r,**shared,split=split,measurement_policy=opts['measurement_policy'],
               endpoints=opts['measurement_policy'].endpoints(['firing_rate_hz']),uses=(),model_sha256=h('model'),
               preprocessing_sha256=h('prep'),predictions=[Prediction(a.animal_id,'firing_rate_hz',0.) for a in r.cohort.animals if a.split==split])
def joint(split,key):
    def spy2(path):
        if path in held[split].files.values():counts['accesses']+=1
        return raw(path)
    with patch.object(Path,'read_bytes',spy2):
        return unblind_holdout(r,**shared,split=split,freeze_sha256=key,outcomes=held[split])['endpoints']['firing_rate_hz']['mae']
hk=hold('held_out')
check('open_held_without_final_freeze',lambda:joint('held_out',hk))
fk=hold('final_confirmatory')
check('open_final_before_held',lambda:joint('final_confirmatory',fk))
check('open_held_after_joint',lambda:joint('held_out',hk))
check('open_final_after_held',lambda:joint('final_confirmatory',fk))
