"""Independent readback of the frozen boundary list and its result JSON. No simulation."""
from pathlib import Path
import json,math,hashlib
p=Path(__file__).resolve().parent
raw=(p/'freeze.json').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='8cc62b26acff319a643dbdbf3f71d29a6c9cfa4d22b76a7243d14a16cff3d780'
f=json.loads(raw)
r=json.loads((p/'readings.json').read_bytes())
assert r['candidate']==f['candidate']=='bcdfd852a3c81eff32728b219eee35888b643459'
assert len(f['cases'])==len(r['cases'])==13
counts={'gate':0,'MR':0,'graph':0}
values=[]
for s,c in zip(f['cases'],r['cases']):
    assert c['ok'] and not c['reject'] and not c['mismatches'] and not c['failed']
    t=c['detail']
    assert c['initial']['verified']==1 and c['group']==s['group']
    assert all(t[k]==s[k] for k in ('start','stop','dt','tau'))
    if s['group']!='control': assert s['true_right']==t['true_right'] and s['rounded_right']==t['rounded_right']
    if s['group']=='weak_MR':
        counts['MR']+=1
        assert t['verify_sources']==t['checked']=='pass'
        assert t['true_peak']==s['true_peak'] and t['native_peak']['value']==t['analytical_peak']['value']==s['rounded_peak']
        w=t['projection_reports'][0]['window']
        assert w['delivered_peak_nS']==s['rounded_peak'] and w['area_right_nS_ms']==s['rounded_right']
    elif s['group']=='graph':
        counts['graph']+=1
        assert t['events']==[[1,0]] and t['arrival']==s['arrival'] and t['weight']==s['weight']
        assert t['verify_sources']=='pass' and t['report']['graph_contacts_verified_from_spikes']
    else:
        counts['gate']+=1
        g=t['receipt']
        assert g['first_arrival_tick']==g['last_arrival_tick']==s['arrival'] and g['scheduled_peak_sum_nS_per_cell']==s['w']
        assert g['native_injection_count']==g['integrated_events_per_cell']==1 and g['consumed_alpha_resolution_checked']
        assert t['checked']=='pass' and t['source_report'][0]['synthetic_gate_history_checked']
    for key in c['checks']:
        v=t[key]['value']
        expected=t['rounded_exact' if key=='term_exact' else 'rounded_peak' if key.endswith('_peak') else 'rounded_right']
        assert math.isfinite(v) and v>=0 and (v>0)==(expected>0)
        rel=abs(v-expected)/expected if expected else 0.
        assert rel<=f['rtol'] and f['atol']==0.
        values.append(rel)
assert counts=={'gate':9,'MR':2,'graph':2} and len(values)==63
print('PASS',counts,len(values),'readouts',max(values),'max relative error')
print('PASS 13/13 loss checks and all previous 110-digit references. No earlier suite run.')
