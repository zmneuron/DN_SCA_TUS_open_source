from pathlib import Path
exec(Path(__file__).with_name('round2.py').read_text().split("for name in ('baseline'")[0])
from decimal import Decimal
m=runpy.run_path('tests/unit/test_full_network_measurements.py')
def omission(name,typo=False):
    p=new(name)
    reg,files=m['fixture'](p,specs=[('U','c1',[]),('U','c2',list(range(1,101)))])
    if typo:
        rr=rows(p/'samples.csv')
        rr[1]['modality']='spontaneuos'
        write(p/'samples.csv',rr)
        reg=load_registry(p/'animals.csv',p/'samples.csv',evidence_label='synthetic')
    wanted={s.sample_id:files.files[s.sample_id] for s in reg.samples if s.modality=='spontaneous'}
    key=m['freeze'](p,reg)
    out=m['unblind'](p,reg,SealedSpikeFiles(wanted),key)['endpoints']['firing_rate_hz']
    return {k:out[k] for k in ['mae','n_registered','n_estimable','n_missing','animals']}
probe('same_mouse_no_typo',lambda:omission('reference'))
probe('same_mouse_typo',lambda:omission('typo',True))
def timing():
    p=new('json-precision')
    sample='[28.1,128.100000000000001,228.1]'
    t=json.loads(sample,parse_float=Decimal)
    diff=[y-x for x,y in zip(t,t[1:])]
    truth=sum(d>100 for d in diff)/len(diff)
    def change(i,row):row.update(spike_times_ms_json=sample)
    r,s=m['fixture'](p,specs=[('A','c1',[1,2,3])],mutate=change)
    out=m['unblind'](p,r,s,m['freeze'](p,r))['endpoints']
    return dict(exact_gaps=diff,truth=truth,actual=out['long_pause_fraction']['animals'][0]['observed'],
                actual_time_fraction=out['long_pause_time_fraction']['animals'][0]['observed'])
probe('pause_literal_precision',timing)
def submission():
    p=new('no-computation')
    r,opts,shared,files,artifacts,outcomes=fixture(p)
    key=freeze_inputs(r,**shared,**opts)
    packet=issue_inputs(r,**shared,plan_sha256=key,files=files)
    response=prediction_response(packet,{k:{'firing_rate_hz':0.} for k in packet['rows']},artifacts=artifacts)
    keys=seal_predictions(r,**shared,plan_sha256=key,response=response)
    bound=json.loads((shared['custody'].location/'inputs.bound.json').read_text())
    out=unblind_holdout(r,**shared,split='held_out',freeze_sha256=keys['held_out'],outcomes=outcomes['held_out'])
    return {'mae':out['endpoints']['firing_rate_hz']['mae'],'predictor_executed':False,
            'algorithm_execution_verified_in_binding':bound['algorithm_execution_verified'],
            'algorithm_execution_verified_in_score':out.get('algorithm_execution_verified','missing'),
            'evidence_label':out['evidence_label'],'biological_validation':out['biological_validation']}
probe('declaration_without_algorithm_execution',submission)
