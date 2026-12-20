"""Check the immutable prior fixture list and all delivered numerical outcomes, including failures."""
import json,hashlib,math,pathlib
p=pathlib.Path(__file__).resolve().parent
def read(x): return json.loads((p/(x+'.json')).read_text())
f=read('freeze')
assert hashlib.sha256((p/'freeze.json').read_bytes()).hexdigest()=='da24702e4b40ed6fe67e84a582415b7554984d482e120de5a92ae3e7fed25fe0'
first,second,last=[read(k) for k in ['first_replay','second_replay','replay']]
assert first['candidate']==second['candidate']==last['candidate']==f['candidate']
assert len(f['cases'])==len(last['cases'])==39
assert [x['detail'] for x in first['cases']]==[x['detail'] for x in last['cases']]
assert second==last
n=0
for x,y in zip(last['cases'],f['cases']):
    t=x['detail']
    assert t['case']==y['case'] and t['start']==y['start'] and t['stop']==y['stop']
    assert t['true_right']==y['true_right'] and t['rounded_right']==y['rounded_right']
    assert x['ok'] and not x['errors'] and not x['exceptions'] and not x['root_mismatch']
    for k in x['readings']:
        v=t[k]
        assert math.isfinite(v['value']) and v['value']>=0 and v['close_1e10'] and v['same_positive']
        assert v['rel_to_float'] is None or v['rel_to_float']<=1e-10
        n+=1
assert n==229
e=read('extra');ind=read('independent');g=read('graph_probe')
assert e['revision']==last['candidate']
assert e['clock']['rejected']
assert e['coincident']['merged']==math.ulp(0.) and sum(e['coincident']['each'])==0. and e['coincident']['rel_guard']==0.
assert all(r['measured']['same_positive'] and not r['gate_ref']['same_positive'] for r in e['gates'][1:4])
assert all(r['native_peak']['same_rounded'] and not r['analytical_peak']['close_1e10'] for r in e['weak_MR'])
assert e['gates'][-1]['gate_ref']['close_1e10'] and not e['gates'][-1]['measured']['close_1e10']
assert not ind['near'][1]['measured']['same_positive']
assert ind['fine']['delta_compensated']['close_1e10']
assert not g[0]['graph']['same_positive'] and not g[1]['graph']['close_1e10']
assert all(r['verify_sources']=='pass' for r in g)
print('Verified 39 fixed cases, 229 readings, identical raw observations across 3 runs.')
print('Verified coincidence, low clock rejection, fast alpha, weak MR, fine scale, half-unit and graph-only residuals.')
