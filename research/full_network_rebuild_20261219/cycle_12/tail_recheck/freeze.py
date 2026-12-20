"""Lock the original fixtures, reference numbers and admission rules without reading the candidate."""
import json,pathlib,hashlib,os
old=pathlib.Path(os.environ.get('OLD','/tmp/dn_tail_peer12.I2QC0X6R'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(old/'SHA256SUMS')=='3c306f0ad6a9e44b6ff80f294f7a5b9d0f8f31c20e495240201b3426f115a3f9'
for l in (old/'SHA256SUMS').read_text().splitlines():
    digest,file=l.split()
    assert sha(old/file)==digest
base=json.loads((old/'evidence.json').read_text())
keep='case dt tau w start stop solver graph real_schedule events true_right true_exact true_peak rounded_right rounded_exact rounded_peak'.split()
def item(row):
    return {k:row[k] for k in keep if k in row}
cases=[item(x) for x in base['cases']]
for k in ('graph_only','late'):
    cases.extend([dict(item(x),case=k) for x in base['extra'][k]])
assert len(cases)==39
lock=dict(base=base['revision'],base_sha256=sha(old/'evidence.json'),original_source_sha256=sha(old/'peer12.py'),candidate='14423066868be8e1cf04868b848f771f1e956544',
          reference='110 digit Decimal using the exact binary64 inputs, one final binary64 conversion after actual weights and window aggregation',
          rtol=1e-10,atol=0.,require_positive_iff_rounded_ref_positive=True,
          compare=['Original 35 primary fixtures and 4 additional probes, no sample or time changes','Observable finite and nonnegative, positive status and relative accuracy against each correctly rounded reference','Check native combined and source-resolved areas. Use unrounded references to sum before casting totals; retain independent native verification outcomes','Compare supplied gate schedules, MP and MR native and analytic endpoint readouts; distinguish right-edge and continuous area','Require source and projection verification, or record the exact failure for a new boundary. No failure masking','No old kernel rerun. Extra tests and non-network probes reported separately'],
          rounding=base['extra']['rounding'],cases=cases)
path=pathlib.Path('freeze.json')
s=json.dumps(lock,indent=2,allow_nan=False)+'\n'
if path.exists(): assert path.read_text()==s
else: path.write_text(s)
print(sha(path),len(cases))
