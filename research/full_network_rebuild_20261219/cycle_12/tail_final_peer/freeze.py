"""Select only prior residuals, both sides of the half-unit and one standard gate control."""
from pathlib import Path
import json, os, hashlib
old=Path(os.environ.get('OLD','/tmp/dn_tail_peer12_recheck.dnDokwMh'))
manifest=old/'SHA256SUMS'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(manifest)=='2361f4a41c880218ef3f337b6d7d6c52af19a865d655ce2859c3ca2f69bdff4f'
for l in manifest.read_text().splitlines():
    digest,name=l.split()
    assert sha(old/name)==digest
e=json.loads((old/'extra.json').read_text())
near=json.loads((old/'independent.json').read_text())['near']
graphs=json.loads((old/'graph_probe.json').read_text())
assert e['revision']=='14423066868be8e1cf04868b848f771f1e956544'
out=dict(base=e['revision'],candidate='bcdfd852a3c81eff32728b219eee35888b643459',manifest_sha256=sha(manifest),
         reference='110-digit Decimal with exact binary64 inputs, final rounding once per quantity. Keep all values finite and nonnegative, compare positive vs zero and relative error to the correctly rounded reference.',rtol=1e-10,atol=0.,cases=[])
def add(group,r):
    x={k:r[k] for k in 'dt tau start stop w target weight arrival true_right true_exact true_peak rounded_right rounded_exact rounded_peak'.split() if k in r}
    if 'receipt' in r:
        x.update(arrival=r['receipt']['first_arrival_tick'],target=r['receipt']['target_population'],gain=r['receipt']['gain_nS_per_pa'])
    out['cases'].append(dict(group=group,**x))
for row in e['gates'][1:4]:add('fast',row)
for row in e['weak_MR']:add('weak_MR',row)
add('fine',e['gates'][-1])
for row in near:add('half_unit',row)
for row in graphs:add('graph',row)
out['cases'].append(dict(group='control',dt=.1,tau=1.2,start=10,stop=110,arrival=1,target='Lat_E_L',w=1.,gain=5.))
assert len(out['cases'])==13
p=Path('freeze.json');raw=json.dumps(out,indent=2)+'\n'
if p.exists():assert p.read_text()==raw
else:p.write_text(raw)
print(len(out['cases']),sha(p))
