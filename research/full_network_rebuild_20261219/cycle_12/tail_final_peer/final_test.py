from fixture import *
import traceback
src=(HERE/'freeze.json').read_bytes()
assert hashlib.sha256(src).hexdigest()=='8cc62b26acff319a643dbdbf3f71d29a6c9cfa4d22b76a7243d14a16cff3d780'
f=json.loads(src)
assert REV==f['candidate'] and getcontext().prec==110
def run(s):
    if s['group']=='weak_MR':
        return projection(s['start'],n=s['stop']-s['start'],w=s['w'],tau=s['tau'],dt=s['dt'],mode='MR')
    if s['group']=='graph':
        return graph_probe(**{k:s[k] for k in ('dt','tau','start','stop','weight','target')})
    return native_schedule(**{k:s[k] for k in ('dt','tau','target','start','stop','arrival','w','gain')})
results=[];metrics_all=[]
for idx,s in enumerate(f['cases'],1):
    try:
        t=run(s)
        mismatches=[k for k in s if k in t and s[k]!=t[k]]
        if 'gain' in s:
            rec=t['receipt']
            if not (rec['gain_nS_per_pa']==s['gain'] and rec['first_arrival_tick']==s['arrival'] and
               rec['scheduled_peak_sum_nS_per_cell']==s['w'] and rec['integrated_events_per_cell']==1 and
               rec['consumed_alpha_resolution_checked'] and rec['native_queue_verified'] and rec['native_injection_count']==1):
                mismatches.append('gate_receipt')
        checks={k:v for k,v in t.items() if isinstance(v,dict) and 'same_rounded' in v}
        metrics_all+=list(checks.values())
        failed=[k for k,v in checks.items() if not (math.isfinite(v['value']) and v['value']>=0 and v['same_positive'] and v['close_1e10'] and (v['rel_to_float'] or 0)<=f['rtol'])]
        reject=[k for k in ('verify_sources','checked') if t.get(k,'pass')!='pass']
        if s['group']=='weak_MR' and t['projection_reports']:
            p=t['projection_reports'][0]['window']
            if t['analytical_peak']['value']!=p['delivered_peak_nS'] or t['analytical_right']['value']!=p['area_right_nS_ms']:mismatches.append('projection_total')
        ok=bool(checks) and not(mismatches or failed or reject)
        results.append(dict(id=idx,group=s['group'],ok=ok,mismatches=mismatches,failed=failed,reject=reject,initial=INITIAL[-1],checks=list(checks),detail=t))
        print(idx,s['group'],s['start'],t['rounded_right'],t.get('native',t.get('measured',t.get('graph')))['value'],t.get('term_right',t.get('analytical_right'))['value'],t.get('checked',t.get('verify_sources')),ok,failed,reject,mismatches,flush=True)
    except Exception:
        results.append(dict(group=s['group'],id=idx,ok=False,error=traceback.format_exc()))
        traceback.print_exc()
summary=dict(cases=len(results),passed=sum(int(c['ok']) for c in results),checks=len(metrics_all),same_positive=sum(int(m['same_positive']) for m in metrics_all),
             rtol_pass=sum(int(m['close_1e10']) for m in metrics_all),same_rounded=sum(int(m['same_rounded']) for m in metrics_all),
             max_rel_to_rounded=max((m['rel_to_float'] or 0) for m in metrics_all),loss_checks=len(INITIAL),loss_pass=sum(int(c['verified']) for c in INITIAL))
print(summary,flush=True)
(HERE/'readings.json').write_text(json.dumps(dict(candidate=REV,source_sha256=READ,system=platform.platform(),python=sys.version,numpy=np.__version__,longdouble_bits=int(np.finfo(np.longdouble).nmant+1),compiler=sp.check_output(['cc','--version'],text=True).splitlines()[0],summary=summary,cases=results),indent=2,allow_nan=False)+'\n')
assert summary['passed']==summary['cases']==summary['loss_pass']==13
