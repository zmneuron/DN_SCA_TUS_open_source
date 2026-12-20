"""Independent read-only source review. No circuit or network created."""
from pathlib import Path
from dataclasses import replace
from fractions import Fraction
from types import ModuleType,SimpleNamespace
from hashlib import sha256
import csv,json,sys
import numpy as np
root=Path(__file__).resolve().parent
out=Path(sys.argv[1]).resolve()
out.mkdir(exist_ok=False)
base=ModuleType('dn_sca_tus')
base.__path__=[str(root/'pinned/src/dn_sca_tus')]
sys.modules['dn_sca_tus']=base
from dn_sca_tus.full_network import replay as r,synaptic as s
from dn_sca_tus.full_network.cohort import Cohort,Animal,Sample
from dn_sca_tus.full_network.mechanism import NetworkState
from dn_sca_tus.full_network.exchange_origin import declare
assert Path(r.__file__).resolve()==root/'pinned/src/dn_sca_tus/full_network/replay.py'
for item in csv.DictReader((root/'evidence/source.tsv').open(),delimiter='\t'):
    assert sha256((root/'pinned'/item['path']).read_bytes()).hexdigest()==item['sha256']
m=json.loads((Path(r.__file__).parent/'manifest_v2.json').read_text())
gids={}
n=0
for pop in m['populations']:
    gids[pop['name']]=range(n,n+pop['count']);n+=pop['count']
clock=SimpleNamespace(dt_ms=m['dt_ms'],population_gids=gids.__getitem__)
assert clock.dt_ms==.1 and gids['Lat_E_L'][0]==1582
V=[-24.,-36.,12.,18.]
def wave_csv(label):
    path=out/(label+'_trace.csv')
    prep='synthetic' if label=='synthetic' else 'terminal_slice'
    with path.open('x',newline='') as f:
        w=csv.writer(f);w.writerow(r.WAVEFORM_COLUMNS)
        for i,x in enumerate(V):
            w.writerow(['known' if label=='engineering' else 'mouse','ＣＥＬＬ','rec','EPSC','D_sham','train',label,prep,
                   'confirmed','voltage_clamp',-63.,'outward_positive',8.5,8.9,.1,(85+i)/10,x])
    c=Cohort((Animal('mouse','fam','train','D_sham','batch',('known',)),),label)
    rec=Sample('wave','mouse','synaptic_current',prep,sha256(path.read_bytes()).hexdigest(),'confirmed',label,'cell','EPSC')
    return path,c,rec
def events():
    e=s.SynapticEvent('mouse','cell',.05,35.,.1,.8,'EPSC','synthetic','synthetic','rec','train','D_sham',0.,1.)
    return s.SynapticEventTable((e,replace(e,event_time_ms=.4)),'artificial','synthetic','synthetic')
def synth(polarity,t=None):
    return r.synthesize_events(t or events(),animal_splits={'mouse':'train'},sample_interval_ms=.05,duration_ms=1.,holding_mV=-63.,polarity=polarity)
def win(w,a):return r.replay_current(w,start_ms=a,duration_ms=.2,dt_ms=.1)
def drive(rep,reg=None,sid=None):return r.CurrentDrive(rep,'Lat_E_L',0,registry=reg,sample_id=sid)
def plan(d):
    gid,x,info=d.plan(clock,'D_sham',.5)
    rec=info['recording']
    tx=json.dumps(info,ensure_ascii=False)
    assert str(out) not in tx and 'trace.csv' not in tx and '_created_sha256' not in tx
    assert rec['creation_binding_checked'] and rec['biological_validation'] is False
    return dict(gid=gid,cmd=x.tolist(),inward=info['scheduled_inward_pA_ms'],sample=info['sample_id'],
                unit=rec['cell_id'],component=rec['receptor'],rebinned=rec['original_rebinned'],
                registry_sha256=info['registry_sha256'],source_sha256=rec['source_sha256'])
def same(d,other=None):
    a=NetworkState('A',{},{},current_drive=d)
    b=NetworkState('B',{},{},current_drive=other or d)
    res=declare('same_replay',a,b)
    assert res['D']==res['U']
    return {'id':res['D']['sample_id'],'registry_sha256':res['D']['registry_sha256']}
def call(fn):
    try:return dict(accepted=True,value=fn())
    except ValueError as e:return dict(accepted=False,error=type(e).__name__,detail=str(e))
def write(name,data):
    (out/(name+'.json')).write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False,sort_keys=True)+'\n')
p,c,rec=wave_csv('synthetic')
wcsv=r.load_current_waveform(p,animal_splits={'mouse':'train'})
rep=win(wcsv,8.5)
extra={}
for label,unit,comp in [('matched','cell','EPSC'),('spelling','ＣＥＬＬ','EPSC'),('wrong_cell','other','EPSC'),
                        ('wrong_component','cell','IPSC'),('both_wrong','other','IPSC')]:
    reg=c.register([replace(rec,unit_id=unit,component=comp)])
    d=drive(rep,reg,'wave')
    extra[label]=dict(unit=unit,component=comp,source_sha256=rec.source_sha256,
      plan=call(lambda:plan(d)),same=call(lambda:same(d)))
extra['no_registration']=call(lambda:plan(drive(rep)))
write('new_synthetic',extra)

p2,c2,s2=wave_csv('engineering')
p3=out/'other_trace.csv'
p3.write_bytes(p2.read_bytes().replace('ＣＥＬＬ'.encode(),b'another').replace(b',rec,',b',rec-second,'))
reg=c2.register([s2,replace(s2,sample_id='other',source_sha256=sha256(p3.read_bytes()).hexdigest(),unit_id='another')])
other_wave=r.load_current_waveform(p3,registry=reg,sample_id='other')
assert plan(drive(win(other_wave,8.5),reg,'other'))['inward']==6.
wreg=r.load_current_waveform(p2,registry=reg,sample_id='wave')
registered=win(wreg,8.5)
a=drive(registered,reg,'wave')
other={}
for name,sid in [('official','wave'),('known_variant','ＷＡＶＥ'),('other_sample','other'),('unknown','wrong'),('missing',None)]:
    d=replace(a,sample_id=sid)
    other[name]=dict(plan=call(lambda:plan(d)),same=call(lambda:same(d)),pair_with_official=call(lambda:same(a,d)))
other['same_registry_resolution']=reg.resolve('wave')==reg.resolve('ＷＡＶＥ')
write('outer_registration',other)
tp=out/'engineering_events.csv'
with tp.open('x',newline='') as f:
    writer=csv.writer(f);writer.writerow([*s.REQUIRED_COLUMNS,'evidence_label','recording_id'])
    for animal,cell,t in [('known','ＣＥＬＬ',.05),('mouse','cell',.4)]:
        writer.writerow([animal,cell,t,35.,.1,.8,'EPSC','engineering','rec'])
e_reg=c2.register([replace(s2,sample_id='ev',modality='synaptic_events',source_sha256=sha256(tp.read_bytes()).hexdigest())])
treg=s.load_synaptic_events(tp,registry=e_reg,sample_id='ev')
def query(t,**changes):
    args=dict(animal_id='mouse',cell_id='cell',receptor='EPSC',recording_id='rec')
    args.update(changes)
    return s.event_times_for_replay(t,**args).tolist()
queries={k:call(lambda:query(treg,**change)) for k,change in [('official',{}),('alias',dict(animal_id='known')),
    ('cell_spelling',dict(cell_id='ＣＥＬＬ')),('record_spelling',dict(recording_id='ＲＥＣ')),('unknown',dict(cell_id='else'))]}
queries['alias_match']=c2.resolve('known')==c2.resolve('mouse')
queries['summary_counts']=[row['event_count'] for row in s.summarize_synaptic_events(treg)['rows']]
queries['partition_count']=len(s.split_synaptic_events(treg,c2)['train'].events)
write('query',queries)
pol={}
for name,v in [('int_minus',-1),('np_int_minus',np.int32(-1)),('int_plus',1),('np_int_plus',np.int64(1)),
        ('python_true',True),('python_false',False),('numpy_true',np.bool_(True)),('numpy_false',np.bool_(False)),
        ('beyond_one',Fraction(2**60+1,2**60)),('below_minus_one',-Fraction(2**60+1,2**60))]:
    pol[name]=call(lambda:{'input':str(v),'event_polarity':synth(v).event_polarity,'source':synth(v).source_sha256})
write('polarity',pol)
print(json.dumps(dict(synthetic={name:row['plan']['accepted'] for name,row in extra.items() if 'plan' in row},
    registered={name:[row[k]['accepted'] for k in ('plan','same','pair_with_official')] for name,row in other.items() if isinstance(row,dict)},
    queries=queries,polarity={k:v['accepted'] for k,v in pol.items()}),indent=2,ensure_ascii=False))
# Additional positive and negative regression evidence. Neither old tests nor a network is invoked.
sw=r.make_synthetic_waveform(V,sample_interval_ms=.1,receptor='EPSC',holding_mV=-63.,start_ms=8.5)
constant=r.make_synthetic_waveform([17.]*4,sample_interval_ms=.1,receptor='IPSC',holding_mV=6.,start_ms=8.5)
ew=synth(-1)
checks=[]
def assess(case,fn,expected,flag=True):
    item=call(fn)
    if expected=='reject': correct=not item['accepted']
    else: correct=item['accepted'] and item['value']==expected
    checks.append(dict(case=case,passed=correct,expected=expected,result=item))
for kind,w,start,reg0,sid in [('sample',sw,8.5,None,None),('uniform',constant,8.5,None,None),('csv',wcsv,8.5,None,None),
        ('engineering',wreg,8.5,reg,'wave'),('events',ew,0.,None,None)]:
    w.validate()
    older=win(w,start);newer=win(w,start+.2)
    for j,rp in enumerate([older,newer]):
        expected=([0.,24.,36.,0.,0.] if j==0 else [0.,-12.,-18.,0.,0.])
        if kind=='uniform':expected=[0.,-17.,-17.,0.,0.]
        if kind=='events':expected=[0.,-float(w.current_pA[4*j:4*j+2].mean()),-float(w.current_pA[4*j+2:4*j+4].mean()),0.,0.]
        d=drive(rp,reg0,sid)
        assess(f'{kind}/window_{j}/command',lambda:plan(d)['cmd'],expected)
        assess(f'{kind}/window_{j}/declaration',lambda:same(d)['id'],sid)
        if kind not in ('events','uniform'):
            assess(f'{kind}/window_{j}/inward',lambda:plan(d)['inward'],[6.,-3.][j])
    if kind=='uniform':assert older.replay_sha256==newer.replay_sha256
    edits={'stale_start':dict(start_ms=start+.2),'wrong_receptor':dict(receptor='IPSC' if w.receptor=='EPSC' else 'EPSC'),
       'wrong_hold':dict(holding_mV=5.),'wrong_cell':dict(cell_id='another'),
       'wrong_dt':dict(dt_ms=.05,duration_ms=.1),'wrong_recording':dict(recording_id='another'),
       'wrong_source':dict(source_sha256='9'*64)}
    if kind!='uniform':edits['bins_and_hash']=dict(mean_current_pA=newer.mean_current_pA,replay_sha256=newer.replay_sha256)
    if kind=='events':edits.update(polarity=dict(event_polarity=1),count=dict(event_count=1))
    if kind=='engineering':
        edits.update(registration=dict(_source=replace(older._source,sample_id='other')),
                     path=dict(_source=replace(older._source,path=p3)),removed=dict(_source=None))
    for tag,edit in edits.items():
        obj=replace(older,**edit)
        d=drive(obj,reg0,sid)
        for endpoint,fn in [('validate',obj.validate),('receipt',obj.receipt),('plan',lambda:plan(d)),('declaration',lambda:same(d))]:
            assess(f'{kind}/{tag}/{endpoint}',fn,'reject')
    for k in (0,-1):
        values=w.current_pA.copy();values[k]+=1.
        values=np.frombuffer(values.tobytes(),dtype='<f8')
        bad=replace(w,current_pA=values,waveform_sha256=sha256(values).hexdigest())
        assess(f'{kind}/changed_sample_{k}/validate',bad.validate,'reject')
        assess(f'{kind}/changed_sample_{k}/window',lambda:win(bad,start),'reject')
    if kind=='engineering':
        payload=p2.read_bytes()
        try:
            p2.write_bytes(payload.replace(b'-24.0',b'-26.0'))
            assert p2.read_bytes()!=payload
            for endpoint,fn in [('validate',older.validate),('receipt',older.receipt),('plan',lambda:plan(drive(older,reg0,sid))),
                                 ('declaration',lambda:same(drive(older,reg0,sid)))]:
                assess('engineering/changed_file/'+endpoint,fn,'reject')
        finally:p2.write_bytes(payload)
        assess('engineering/restored_original',lambda:plan(drive(older,reg0,sid))['inward'],6.)
base_table=events()
first,second=base_table.events
for key,patch in [('cell',dict(cell_id='ＣＥＬＬ')),('animal',dict(animal_id='ＭＯＵＳＥ')),('rec',dict(recording_id='ＲＥＣ'))]:
    bad_table=replace(base_table,events=(first,replace(second,**patch)))
    for action,fn in [('validate',bad_table.validate),('summary',lambda:s.summarize_synaptic_events(bad_table)),
                      ('partition',lambda:s.split_synaptic_events(bad_table,{'mouse':'train','ＭＯＵＳＥ':'train'})),
                      ('query',lambda:query(bad_table)),('synthesize',lambda:synth(-1,bad_table))]:
        assess(f'alias/{key}/{action}',fn,'reject')
for key,patch in [('animal',dict(animal_id='second')),('cell',dict(cell_id='second')),('rec',dict(recording_id='second')),
                   ('receptor',dict(receptor='IPSC'))]:
    table=replace(base_table,events=(first,replace(second,**patch)))
    assess('valid_pair/'+key,lambda:[row['event_count'] for row in s.summarize_synaptic_events(table)['rows']],[1,1])
for k,expected in [('int_minus',True),('int_plus',True),('np_int_minus',True),('np_int_plus',True),('python_true',False),('python_false',False),('numpy_true',False),('numpy_false',False)]:
    assess('polarity/'+k,lambda:pol[k]['accepted'],expected)
write('regressions',checks)
failure_ids=[x['case'] for x in checks if not x['passed']]
findings=[]
for name in ('wrong_cell','wrong_component','both_wrong'):
    if extra[name]['plan']['accepted']: findings.append('synthetic_registration/'+name)
for name in ('other_sample','unknown','missing'):
    if other[name]['same']['accepted']: findings.append('preflight/'+name)
if other['same_registry_resolution'] and not other['known_variant']['pair_with_official']['accepted']:
    findings.append('preflight/valid_sample_spelling')
for key in ('alias','cell_spelling','record_spelling'):
    if queries[key].get('value')==[]:findings.append('query/'+key)
for key in ('beyond_one','below_minus_one'):
    if pol[key]['accepted']:findings.append('polarity/'+key)
cohort_checks={}
for owner in ('known','ＭＯＵＳＥ'):
    table=replace(base_table,events=(first,replace(second,animal_id=owner)))
    def summarize_after_split(tab,mapping):
        chunk=s.split_synaptic_events(tab,mapping)['train']
        return [dict(owner=row['animal_id'],n=row['event_count']) for row in s.summarize_synaptic_events(chunk)['rows']]
    cohort_checks[owner]=dict(authorized=c.resolve(owner)==c.resolve('mouse'),
         scoped=call(lambda:summarize_after_split(table,c)),
         mapping=call(lambda:summarize_after_split(table,{'mouse':'train',owner:'train'})),
         duplicate=call(lambda:summarize_after_split(replace(table,events=(first,replace(first,animal_id=owner))),c)))
    if not cohort_checks[owner]['scoped']['accepted']:findings.append('cohort/partition_'+owner)
write('cohort',cohort_checks)
status=dict(commit=(root/'evidence/commit.txt').read_text().strip(),regression_count=len(checks),
  regression_failures=failure_ids,new_counterexample_cases=findings,synthetic_only=True,network_runs=0,biological_validation=False)
write('status',status)
print(json.dumps(status,indent=2,ensure_ascii=False))
sys.exit(1 if failure_ids or findings else 0)
