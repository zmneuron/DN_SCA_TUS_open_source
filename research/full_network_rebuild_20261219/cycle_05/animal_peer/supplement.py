"""Additional synthetic controls. No animal measurements."""
import json,hashlib,tempfile
from pathlib import Path
from dn_sca_tus.full_network.cohort import Animal,Cohort,Sample,Outcome,Endpoint,Prediction,DevelopmentUse,freeze_holdout,unblind_holdout

base=Path(tempfile.mkdtemp(prefix='additional-',dir=Path.cwd()))
def h(v):return hashlib.sha256(v.encode()).hexdigest()
a=Animal('A','L1','train','H_sham','B1')
u=Animal('U','L2','held_out','D_TUS','B1')
c=Cohort((a,u),'animal')
def s(i,who='A',mode='spontaneous',prep='terminal_slice'):
    return Sample(i,who,mode,prep,h('placeholder'+i),'confirmed','animal')
r=c.register((s('ref'),s('contrast',prep='in_vivo'),s('phantom',prep='phantom'),s('held','U')))
result={'all_inputs':'generated only, biological labels for negative controls','commit': Path('commit').read_text().strip(), 'run':base.name}
def probe(name,fn):
    try:result[name]={'accepted':True,'value':fn()}
    except Exception as ex:result[name]={'accepted':False,'reason':f'{type(ex).__name__}: {ex}'}
def freeze(ledger,uses=()):
    return freeze_holdout(r,ledger=ledger,split='held_out',endpoints=[Endpoint('spike','spontaneous','terminal_slice','Hz')],predictions=[Prediction('U','spike',0)],uses=uses,model_sha256=h('m'),preprocessing_sha256=h('p'))
def reveal(ledger,key,obs):
    res=unblind_holdout(r,ledger=ledger,split='held_out',freeze_sha256=key,outcomes=obs)
    return res['endpoints']['spike']['animals'][0]
def run(where,outcome):
    return reveal(where,freeze(where),[outcome])
probe('animal_phantom_fit',lambda:[s.sample_id for s in r.authorize('fit',['phantom'])])
probe('one_call_mixed_fit_control',lambda:freeze(base/'joint',[DevelopmentUse('fit',('ref','contrast'))]))
probe('split_calls_mixed_fit',lambda:freeze(base/'separate',[DevelopmentUse('fit',('ref',)),DevelopmentUse('fit',('contrast',))]))
probe('arbitrary_value_negative_hz',lambda:run(base/'arbitrary',Outcome('held','spike',-50)))
probe('status_silent',lambda:run(base/'silent',Outcome('held','spike',status='silent')))
probe('measured_zero',lambda:run(base/'zero',Outcome('held','spike',0.0)))
where=base/'receipt'
key=freeze(where)
seen=[]
def data():
    seen.append('read')
    yield Outcome('held','spike',0.)
probe('first_open',lambda:reveal(where,key,data()))
(where/'held_out.opened.json').rename(where/'archived.opened.json')
probe('stale_score_second_open',lambda:reveal(where,key,data()))
result['actual_reads_despite_stale_score']=seen
result['score_and_failure_exist']=[p.name for p in sorted(where.glob('held_out.*json'))]
(base/'result.json').write_text(json.dumps(result,indent=2)+'\n')
print((base/'result.json').read_text())
