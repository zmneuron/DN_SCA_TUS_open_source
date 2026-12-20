"""All probes use generated placeholders only. No biological data."""
from pathlib import Path
from dataclasses import replace
from hashlib import sha256
from tempfile import mkdtemp
import csv,json
from dn_sca_tus.full_network.cohort import Animal,Cohort,Sample,Outcome,Prediction,Endpoint,freeze_holdout,unblind_holdout
from dn_sca_tus.full_network.replay import CurrentDrive,load_current_waveform,make_synthetic_waveform,replay_current,WAVEFORM_COLUMNS
from dn_sca_tus.full_network.synaptic import SynapticEvent,SynapticEventTable,summarize_synaptic_events,load_synaptic_events,event_times_for_replay

where=Path(mkdtemp(prefix='probe-',dir=Path.cwd()))
def digest(t):return sha256(t.encode()).hexdigest()
out={'commit': Path('commit').read_text().strip(), 'run':where.name, 'all_inputs':'synthetic placeholders'}
def record(name,fn):
    try: out[name]=dict(accepted=True,returned=fn())
    except Exception as ex:out[name]=dict(accepted=False,reason=f"{type(ex).__name__}: {ex}")

u=Animal('U1','L2','held_out','D_TUS','B1',('AliasU',))
a=Animal('A1','L1','train','D_sham','B1',('AliasA',))
f=Animal('F1','L3','final_confirmatory','D_TUS','B1')
record('control_shared_litter',lambda:Cohort((a,replace(u,litter_id=' Ｌ１ '))).balance())
record('control_alias',lambda:Cohort((a,replace(u,animal_id='aliasA'))).balance())
record('control_dtus',lambda:Cohort((replace(u,split='train'),)).authorize('fit',('AliasU',)))
def scoring_data(names=('C1r1','C1r2','C2r1')):
    return Cohort((u,f)).register(tuple(Sample(n,'U1','spontaneous','terminal_slice',digest(n),'confirmed') for n in names))
def hold(r,path,split='held_out',model='M'):
    return freeze_holdout(r,ledger=path,split=split,
        endpoints=[Endpoint('rate','spontaneous','terminal_slice','Hz')],
        predictions=[Prediction('U1' if split=='held_out' else 'F1','rate',0.)],
        uses=(),model_sha256=digest(model),preprocessing_sha256=digest('P'))
calls=[]
def reveal(r,path,key,split='held_out',x=0.):
    def data():
        calls.append([path.name,split,x])
        for s in r.samples:
            if r.cohort.split_for(s.animal_id)==split:
                yield Outcome(s.sample_id,'rate',x if 'C1' in s.sample_id else 100.)
    d=unblind_holdout(r,ledger=path,split=split,freeze_sha256=key,outcomes=data())
    return d['endpoints']['rate']['animals'][0]
def score(r,path):
    return reveal(r,path,hold(r,path))
r=scoring_data()
record('control_one_per_cell',lambda:score(scoring_data(('C1r1','C2r1')),where/'one_per_cell'))
p=where/'multiple_per_cell'
key=hold(r,p)
record('repeat_cell_and_early_release_before_final_freeze',lambda:reveal(r,p,key))
record('control_second_release_same_directory',lambda:reveal(r,p,key))
record('freeze_final_after_early_release',lambda:hold(r,p,'final_confirmatory'))
new=where/'other_path'
record('same_registry_reveal_other_directory',lambda:reveal(r,new,hold(r,new),x=10.))
out['identical_freeze_in_two_ledgers']=(p/'held_out.freeze.json').read_bytes()==(new/'held_out.freeze.json').read_bytes()
record('final_first_no_held_freeze',lambda:reveal(r,where/'final_first',hold(r,where/'final_first','final_confirmatory'),'final_confirmatory'))
out['lazy_reader_calls']=calls
q=where/'no_registry.csv'
q.write_text('animal_id,cell_id,event_time_ms,peak_pA,rise_ms,decay_ms,receptor\nAliasU,c1,1,30,0.2,2,EPSC\n')
record('unclassified_event_numeric_release',lambda:summarize_synaptic_events(load_synaptic_events(q))['rows'][0])
e=SynapticEvent('AliasU','c1',1.,30.,.2,2.,'EPSC',evidence_label='animal')
table=SynapticEventTable((e,),'unverified','future_experiment','animal')
record('constructed_animal_no_metadata',lambda:event_times_for_replay(table,animal_id='AliasU',cell_id='c1',receptor='EPSC').tolist())
cohort=Cohort((a,u),'animal')
q=where/'events.csv'
q.write_text('animal_id,cell_id,event_time_ms,peak_pA,rise_ms,decay_ms,receptor,evidence_label,recording_id\nAliasA,c1,1,30,0.2,2,EPSC,animal,r\nAliasA,Ｃ１,1,30,0.2,2,EPSC,animal,r\n')
record('cohort_only_unregistered_recording_and_cell_variants',lambda:summarize_synaptic_events(load_synaptic_events(q,animal_splits=cohort))['rows'])
q=where/'fake_raw.csv'
with q.open('w') as stream:
    w=csv.writer(stream)
    w.writerow(WAVEFORM_COLUMNS)
    w.writerow(['AliasA','c1','rec1','EPSC','D_sham','train','animal','terminal_slice','confirmed','voltage_clamp',-60.,'outward_positive',0.,.1,.1,0.,5.])
original=load_current_waveform(q,animal_splits=cohort)
rr=replay_current(original,dt_ms=.1,duration_ms=.1)
sample=Sample('s','A1','synaptic_current','terminal_slice',sha256(q.read_bytes()).hexdigest(),'confirmed','animal')
registry=cohort.register((sample,))
syn=replay_current(make_synthetic_waveform([-99.],sample_interval_ms=.1,receptor='EPSC',holding_mV=-60.),dt_ms=.1,duration_ms=.1)
class Backend:
    dt_ms=.1
    def population_gids(self,population):
        return [123]
def testdrive(replay):
    drive=CurrentDrive(replay,'Lat_E_L',0,registry=registry,sample_id='s')
    _,trace,info=drive.plan(Backend(),'D_sham',.2)
    rec=info['recording']
    return {'trace':trace.tolist(),'kind':rec['source_kind'],'evidence':rec['evidence_label'],'registered_source_digest':rec['source_sha256']==sample.source_sha256,'waveform_digest_equal_to_original':rec['waveform_sha256']==rr.waveform_sha256,'cell':rec['cell_id'],'recording':rec['recording_id'],'receptor':rec['receptor']}
record('control_registered_command',lambda:testdrive(rr))
record('control_swapped_array_only',lambda:testdrive(replace(rr,mean_current_pA=syn.mean_current_pA)))
record('swapped_array_and_replay_hash',lambda:testdrive(replace(rr,mean_current_pA=syn.mean_current_pA,replay_sha256=syn.replay_sha256)))
record('swapped_metadata',lambda:testdrive(replace(rr,cell_id='other',recording_id='other',receptor='IPSC')))
record('fake_synthetic_as_raw',lambda:testdrive(replace(syn,animal_id='A1',condition='D_sham',source_kind='raw_csv',evidence_label='animal',preparation='terminal_slice',source_sha256=sample.source_sha256)))
(where/'result.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print((where/'result.json').read_text())
