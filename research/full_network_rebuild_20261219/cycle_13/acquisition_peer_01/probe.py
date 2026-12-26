from decimal import localcontext, getcontext
from fractions import Fraction as Q
from pathlib import Path
from hashlib import sha256
import csv, json, platform, sys, types

home=Path(__file__).resolve().parent
pkg=types.ModuleType('dn_sca_tus')
pkg.__path__=[str(home/'pinned/src/dn_sca_tus')]
sys.modules['dn_sca_tus']=pkg
from dn_sca_tus.full_network import clamp, conditional, cohort, file_access, measurements
from dn_sca_tus.full_network.backend import neural
assert not neural._library.cache_info().currsize
for name,mod in sys.modules.copy().items():
    if name.startswith('dn_sca_tus.') and getattr(mod,'__file__',None):
        assert Path(mod.__file__).is_relative_to(home/'pinned')
def digest(data): return sha256(data).hexdigest()
def exact(x): return Q(str(x))
def rule(sign=1,width=2,gap=3):
    return clamp.ClampRule('IPSC' if sign==1 else 'EPSC',sign,-70. if sign==1 else 0.,10.,4,width,gap,15.,.2,2.,digest(b'made-up-filter'))
def save(path,value):
    path.write_text(json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+'\n')
def probe(folder,duration,hz,prec,sign=1,mutation='none'):
    r=rule(sign)
    hold=0.0 if sign>0 else -70.0
    drive=[10,11,0,0,0,13,13,0]
    count=2
    rate=count*1000./duration
    n=exact(duration)*exact(hz)/1000
    expected=mutation=='none' and n==len(drive)
    info=dict(duration_ms=duration,hz=hz,decimal_precision=prec,polarity=sign,mutation=mutation,
              rational_sample_count=str(n),exact_offset_from_8=str(n-8),expected=expected)
    with localcontext() as c:
        c.prec=prec
        step='Channel'
        try:
            ch=conditional.Channel(r.component,('event_rate','mean_abs_peak','mean_abs_charge'),duration,hold,sampling_rate_hz=hz)
            step='preprocessing'
            ph=digest(clamp.preprocessing_bytes([ch],[r]))
            step='record'
            folder.mkdir(parents=True)
            rawfile,csvfile=folder/'A.json',folder/'A.csv'
            shared=dict(sample_id='A',animal_id='Synthetic',unit_id='U',split='held_out',condition='H_sham',evidence_label='synthetic',
                         preparation='synthetic',identity_status='confirmed',nucleus='Lat',laterality='left',cell_class='glutamatergic',
                         temperature_C=34.,recording_mode='voltage_clamp',component=r.component,duration_ms=duration,sampling_rate_hz=hz)
            raw=dict(shared,schema='clamp-sample-export/1',sample_index=list(range(-4,8)),current_pA=[0.]*4+[sign*d for d in drive],
                     current_unit='pA',time_unit='ms',sign_convention='outward_positive',command_mV=hold+6.4,junction_mV=6.4,
                     reversal_mV=r.reversal_mV,series_before_MOhm=8.,series_after_MOhm=9.6,compensated=False,space_clamp_review='qualified',
                     acquisition_filter_sha256=r.acquisition_filter_sha256,offline_filter='none')
            if mutation=='shift': raw['sample_index'][0]=-5
            if mutation=='missing': raw['current_pA'].pop()
            if mutation=='duration': raw['duration_ms']+=.5
            if mutation=='sampling': raw['sampling_rate_hz']+=1
            if mutation=='opposite': raw['current_pA']=[-x for x in raw['current_pA']]
            if mutation=='sign': raw['sign_convention']='outward_negative'
            if mutation=='command': raw['command_mV']+=.1
            if mutation=='wrong_filter': raw['acquisition_filter_sha256']=digest(b'other')
            if mutation=='baseline': raw['current_pA'][0]=10
            if mutation=='right_censored': raw['current_pA'][-1]=10*sign
            if mutation=='false_count': count=1; rate=count*1000./duration
            save(rawfile,raw)
            original=digest(rawfile.read_bytes())
            measured=dict(event_rate=rate,mean_abs_peak=12.,mean_abs_charge=47/(hz*2))
            if mutation=='charge': measured['mean_abs_charge']*=1000
            if mutation=='nan': measured['mean_abs_peak']='nan'
            with csvfile.open('w') as f:
                writer=csv.DictWriter(f,fieldnames=conditional.FEATURE_HEADER)
                writer.writeheader()
                for name,val in measured.items():
                    writer.writerow(dict(shared,holding_mV=hold,event_count=count,iei_sd='sample',original_sha256=original,preprocessing_sha256=ph,
                                         feature=name,unit=ch.units[name],value=val))
            registry=cohort.Cohort((cohort.Animal('Synthetic','L','held_out','H_sham','B'),)).register((
                cohort.Sample('A','Synthetic','synaptic_summary','synthetic',digest(csvfile.read_bytes()),'confirmed','synthetic','U',r.component,original),))
            sample=registry.resolve('A')
            policy=measurements.SpikePolicy('synthetic','Lat','left','glutamatergic','cell_attached',33.,35.,0.,100.,digest(b'synthetic-detector'),10000.)
            step='_features'
            feat,metadata=conditional._features(csvfile,registry,sample,ch,policy,ph,file_access.path_pin(csvfile))
            step='recompute'
            verified,audit=clamp.recompute(rawfile,file_access.path_pin(rawfile),registry,sample,ch,r,metadata,feat)
            save(folder/'audit.json',audit)
            info.update(accepted=True,detected_hz=audit['features']['event_rate'],issued_hz=verified['event_rate'],
                        delta_hz=verified['event_rate']-audit['features']['event_rate'],measured_duration_ms=audit['duration_ms'])
        except ValueError as e:
            info.update(accepted=False,reason=str(e),rejected_at=step)
    info['match']=info['accepted']==expected
    return info
def main(dest):
    dest.mkdir(exist_ok=True)
    tests={}
    for duration,hz,key in [(4.,2000.,'integer'),(4.000001,2000.,'fraction'),(4.000000000000004,1999.999999999998,'near')]:
        for prec in [6,28,56]:
            name=f'{key}_{prec}'
            out=tests[name]=probe(dest/'records'/name,duration,hz,prec)
            print(name, out)
    for sign in [1,-1]:
        for mutation in ['none','shift','missing','duration','sampling','opposite','sign','command','wrong_filter','baseline','right_censored','false_count','charge','nan']:
            name=f'probe_{sign}_{mutation}'
            tests[name]=probe(dest/'records'/name,4.,2000.,28,sign,mutation)
    assert not neural._library.cache_info().currsize
    failures=[key for key,t in tests.items() if not t['match']]
    print('gate failures:',failures)
    save(dest/'interface.json',dict(tests=tests,total=len(tests),failures=failures,default_precision=getcontext().prec,
           python=platform.python_version(),backend_calls=neural._library.cache_info().misses))
    return 1 if failures else 0
if __name__=='__main__': sys.exit(main(Path(sys.argv[1]).resolve()))
