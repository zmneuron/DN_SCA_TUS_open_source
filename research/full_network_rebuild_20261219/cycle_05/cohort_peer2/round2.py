"""Independent review using only synthetic placeholders in new temporary archive."""
from pathlib import Path
from dataclasses import replace
import json,csv,hashlib,tempfile,runpy,sys,math
from scripts.research.audit_network_conditional import fixture,execute
from dn_sca_tus.full_network.cohort import *
from dn_sca_tus.full_network.conditional import Channel,freeze_inputs,issue_inputs,seal_predictions,prediction_response
from dn_sca_tus.full_network.measurements import SealedSpikeFiles,SpikePolicy,load_registry,SPIKE_HEADER
from dn_sca_tus.full_network.synaptic import SynapticEvent,SynapticEventTable,load_synaptic_events,event_times_for_replay,summarize_synaptic_events
from dn_sca_tus.full_network.replay import CurrentDrive,make_synthetic_waveform,load_current_waveform,replay_current,WAVEFORM_COLUMNS

root=Path(tempfile.mkdtemp(prefix='probes-',dir=Path.cwd().parent))
print(root,flush=True)
results={'commit':Path('../commit').read_text().strip(),'work':str(root),'status':'synthetic placeholders only; animal/public-neighbor used solely as test labels','tests':{}}
def h(t):return hashlib.sha256(t.encode()).hexdigest()
def save(target,obj):target.write_text(json.dumps(obj,indent=2,ensure_ascii=False,default=str)+'\n')
def probe(name,fn):
    try: v={'accepted':True,'output':fn()}
    except Exception as exc:v={'accepted':False,'reason':type(exc).__name__+' '+str(exc)}
    results['tests'][name]=v
    print(name,json.dumps(v,ensure_ascii=False,default=str),flush=True)
    save(root/'results.json',results)
def rows(path):
    with path.open() as fp:return list(csv.DictReader(fp))
def write(path,rs):
    with path.open('w',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=tuple(rs[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rs)
def new(name):
    p=root/name;p.mkdir();return p

def evaluate(name):
    p=new(name)
    r,opts,shared,files,artifacts,outcomes=fixture(p)
    if name=='bad_iei_cv':
        ch=opts['channels'][0]
        opts['channels']=(replace(ch,features=('event_rate','iei_cv')),)+opts['channels'][1:]
    if name=='missing_count_cv':
        ch=opts['channels'][0]
        opts['channels']=(replace(ch,features=('iei_cv',)),)+opts['channels'][1:]
    if name in ('bad_iei_cv','missing_count_cv','sampling_rate','excluded_by_typo','metadata_upgrade','identical_cell'):
        ss=rows(p/'samples.csv')
        if name=='metadata_upgrade':
            aa=rows(p/'animals.csv')
            for a in aa:a['evidence_label']='animal'
            write(p/'animals.csv',aa)
            opts['measurement_policy']=replace(opts['measurement_policy'],preparation='terminal_slice')
        for s in ss:
            sid=s['sample_id']; path=files.get(sid) or next(x.files[sid] for x in outcomes.values() if sid in x.files)
            rr=rows(path)
            if name=='sampling_rate' and sid=='source-0-5':
                rr[0]['sampling_rate_hz']='0.5'
            elif name=='identical_cell' and sid=='source-0-5':
                rr[0]['unit_id']=s['unit_id']='cell-0'
            elif name=='excluded_by_typo' and sid=='source-0-5':
                s['modality']='spontaneuos'
                outcomes['held_out']=SealedSpikeFiles({k:v for k,v in outcomes['held_out'].files.items() if k!=sid})
            elif name in ('bad_iei_cv','missing_count_cv') and s['component']=='EPSC':
                rr[0]['value']='3'
                rr[1].update(feature='iei_cv',unit='1',value='1000')
                if name=='missing_count_cv':rr=rr[1:]
            elif name=='metadata_upgrade':
                for entry in [s,*rr]:entry.update(evidence_label='animal',preparation='terminal_slice')
            else:continue
            write(path,rr)
            s['source_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        write(p/'samples.csv',ss)
        r=load_registry(p/'animals.csv',p/'samples.csv',evidence_label='animal' if name=='metadata_upgrade' else 'synthetic')
    key=freeze_inputs(r,**shared,**opts)
    packet=issue_inputs(r,**shared,plan_sha256=key,files=files)
    save(p/'anonymous.json',packet)
    issued=shared['custody'].location/'inputs.issued.json'
    if name in ('bad_iei_cv','missing_count_cv'):
        response=prediction_response(packet,{k:{'firing_rate_hz':v['EPSC.iei_cv']} for k,v in packet['rows'].items()},artifacts=artifacts)
    else:
        response=execute(packet,artifacts)
    save(p/'response.json',response)
    if name=='swap_before_seal':
        payload=json.loads(issued.read_text())
        save(p/'before-swap.json',payload)
        owners=payload['mapping']
        left,right=[next(k for k,v in owners.items() if v==x) for x in ['BLIND-0','BLIND-3']]
        owners[left],owners[right]=owners[right],owners[left]
        issued.write_text(json.dumps(payload,sort_keys=True,separators=(',',':')))
    keys=seal_predictions(r,**shared,plan_sha256=key,response=response)
    summary=dict(packet_fields=list(packet),scores={})
    for split in ['held_out','final_confirmatory']:
        report=unblind_holdout(r,**shared,split=split,freeze_sha256=keys[split],outcomes=outcomes[split])
        score=report['endpoints']['firing_rate_hz']
        summary['scores'][split]=dict(observed=[a['observed'] for a in score['animals']],pred=[a['prediction'] for a in score['animals']],mae=score['mae'],D_TUS_MAE=score['by_condition']['D_TUS']['mae'],n=score['n_estimable'])
        summary['receipt']={k:report[k] for k in ['evidence_label','animal_confirmatory','biological_validation','prediction_type','external_custody_verified']}
    return summary
for name in ('baseline','swap_before_seal','sampling_rate','bad_iei_cv','missing_count_cv','excluded_by_typo','identical_cell','metadata_upgrade'):
    probe(name,lambda:evaluate(name))
