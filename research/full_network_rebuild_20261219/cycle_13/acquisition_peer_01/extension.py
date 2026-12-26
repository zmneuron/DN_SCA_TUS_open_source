from probe import clamp,conditional,cohort,measurements,file_access,rule,probe,save,exact,digest,neural
from decimal import Decimal, localcontext
from pathlib import Path
from itertools import product
from dataclasses import replace
from unittest.mock import patch
import json,sys,csv

def integer_check(duration_ms,sampling_rate_hz):
    if (not measurements.finite(duration_ms) or not measurements.finite(sampling_rate_hz)
        or duration_ms<=0 or sampling_rate_hz<=0):
        raise ValueError('invalid sampling clock')
    a,b=Decimal(str(duration_ms)).as_integer_ratio()
    c,d=Decimal(str(sampling_rate_hz)).as_integer_ratio()
    n,remainder=divmod(a*c,1000*b*d)
    if remainder or n<1:
        raise ValueError('full measurement window must span a positive integer number of samples')
    return n
def test_integer():
    ds=[.001,.05,.1,1.,1.000000000000001,4.,4.000001,4.000000000000004,4.00000001,20.,100.,1000.,1000.001,10.5]
    rs=[250.,500.,999.999999999999,1000.,1999.999999999998,2000.,44100.,1e6]
    outcomes=[]
    for prec,d,r in product((6,28,56),ds,rs):
        with localcontext() as c:
            c.prec=prec
            q=exact(d)*exact(r)/1000
            row=dict(precision=prec,ms=d,hz=r,oracle=int(q) if q.denominator==1 and q>=1 else None)
            for name,func in [('pinned',measurements.acquisition_samples),('candidate',integer_check)]:
                try: row[name]=func(d,r)
                except ValueError: row[name]=None
            outcomes.append(row)
    return outcomes
def test_extra(dest,sign,variant):
    kind='gap_eq' if variant.startswith('force') else variant
    drive={'gap_island':[10,10,0,11,0,10,10,0], 'gap_eq':[10,10,0,0,0,10,10,0], 'gap_lt':[10,10,0,0,10,10,0,0]}[kind]
    key=f'{sign}_{variant}'
    path=dest/'variants'/key
    path.mkdir(parents=True)
    original=dest/'records'/f'probe_{sign}_none'
    raw=json.loads((original/'A.json').read_text())
    rows=list(csv.DictReader((original/'A.csv').open()))
    r=rule(sign)
    raw['current_pA']=[0]*4+[sign*x for x in drive]
    hold=float(rows[0]['holding_mV'])
    if variant.startswith('force'):
        hold=sign*(.1 if variant=='force_eq' else .10000000000000002)
        r=replace(r,reversal_mV=0.)
        raw.update(series_before_MOhm=10.,series_after_MOhm=10.,command_mV=hold,junction_mV=0.,reversal_mV=0.)
    ch=conditional.Channel(r.component,('event_rate','mean_abs_peak','mean_abs_charge'),4.,hold,sampling_rate_hz=2000.)
    ph=digest(clamp.preprocessing_bytes([ch],[r]))
    rawfile,csvfile=path/'A.json',path/'A.csv'
    save(rawfile,raw)
    orig=digest(rawfile.read_bytes())
    with csvfile.open('w') as f:
        w=csv.DictWriter(f,fieldnames=conditional.FEATURE_HEADER)
        w.writeheader()
        for row in rows:
            row.update(original_sha256=orig,preprocessing_sha256=ph,holding_mV=hold,
                       value={'event_rate':500.,'mean_abs_peak':10.,'mean_abs_charge':.01}[row['feature']])
            w.writerow(row)
    reg=cohort.Cohort((cohort.Animal('Synthetic','L','held_out','H_sham','B'),)).register((
          cohort.Sample('A','Synthetic','synaptic_summary','synthetic',digest(csvfile.read_bytes()),'confirmed','synthetic','U',r.component,orig),))
    sample=reg.resolve('A')
    policy=measurements.SpikePolicy('synthetic','Lat','left','glutamatergic','cell_attached',33.,35.,0.,100.,digest(b'synthetic-detector'),10000.)
    obs,row=conditional._features(csvfile,reg,sample,ch,policy,ph,file_access.path_pin(csvfile))
    result=dict(expected=variant not in ('gap_lt','force_eq'),sign=sign,variant=variant)
    try:
        values,audit=clamp.recompute(rawfile,file_access.path_pin(rawfile),reg,sample,ch,r,row,obs)
        save(path/'audit.json',audit)
        result.update(accepted=True,visible_pC=sum(v['absolute_pC'] for v in audit['events']),total_pA_ms=audit['signed_total_centered_pA_ms'],
                      issued=values,short=audit['discarded_short'],error_mV=audit['max_uncompensated_error_mV'],holding_mV=hold)
        assert result['visible_pC']==.02 and result['total_pA_ms']==sign*(25.5 if variant=='gap_island' else 20.)
    except ValueError as exc:
        result.update(accepted=False,reason=str(exc))
        assert (variant=='gap_lt' and 'unresolved' in str(exc)) or (variant=='force_eq' and 'quality' in str(exc))
    return result
def main(dest):
    extra=[test_extra(dest,s,k) for s,k in product([1,-1],['gap_island','gap_eq','gap_lt','force_eq','force_gt'])]
    rows=test_integer()
    save(dest/'grid.json',rows)
    save(dest/'variants.json',extra)
    base=json.loads((dest/'interface.json').read_text())['tests']
    rerun={}
    with patch.object(clamp,'acquisition_samples',integer_check),patch.object(conditional,'acquisition_samples',integer_check),patch.object(measurements,'acquisition_samples',integer_check):
        for key,t in base.items():
            rerun[key]=probe(dest/'candidate'/key,t['duration_ms'],t['hz'],t['decimal_precision'],t['polarity'],t['mutation'])
    save(dest/'candidate.json',rerun)
    opt=dict(grid_tested=len(rows),original_grid_errors=sum(r['oracle']!=r['pinned'] for r in rows),
             candidate_grid_errors=sum(r['oracle']!=r['candidate'] for r in rows),candidate_cases=len(rerun),
             corrected=[k for k,v in rerun.items() if v['accepted']!=base[k]['accepted']],
             candidate_errors=[k for k,t in rerun.items() if not t['match']],
             unchanged=[k for k,t in base.items() if t['accepted'] and rerun[k]['accepted'] and
                        (dest/'records'/k/'audit.json').read_bytes()==(dest/'candidate'/k/'audit.json').read_bytes()],
             extra_cases=len(extra),extra_errors=[t for t in extra if t['accepted']!=t['expected']],backend_calls=neural._library.cache_info().misses)
    save(dest/'extension.json',opt)
    print(opt)
    assert opt['corrected']==['fraction_6','near_28','near_6'] and not opt['candidate_errors'] and not opt['candidate_grid_errors']
    assert len(opt['unchanged'])==5 and not opt['extra_errors'] and not opt['backend_calls']
if __name__=='__main__': main(Path(sys.argv[1]).resolve())
