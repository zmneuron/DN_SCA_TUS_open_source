"""Independent arithmetic checks of proposed local repairs. No production patches."""
import math,json,sys
from pathlib import Path
from fractions import Fraction as Q
p=Path(sys.argv[1])
data=json.loads((p/'probe.json').read_text())
binary=json.loads((p/'binary.json').read_text())
rows=[]
for t in data['A_rebin']:
    h=t['spacing_us']*1_000_000
    dt=100_000_000
    period=t['period_pA']
    bins=len(period)*h//dt
    means=[]
    for j in range(bins):
        contributions=[]
        for i,val in enumerate(period):
            left=max(i*h,j*dt)
            right=min((i+1)*h,(j+1)*dt)
            if right>left:contributions.append(val*(right-left))
        means.append(math.fsum(contributions)/dt)
    assert list(map(Q,means))==list(map(Q,t['exact_period_means_pA']))
    integral=math.fsum(means)*.1*t['repeats']
    assert integral==0.
    rows.append(dict(spacing_us=t['spacing_us'],means=means,charge_pA_ms=integral))
c=data['C_provenance']
a=Q(str(c['source_start_ms']))
b=Q(str(c['shifted_start_ms']))
k=int((b-a)*10)
selected=[-v for v in c['original_source_pA'][k:k+2]]
assert c['metadata_only_command_pA'][1:3]!=selected==c['fresh_command_pA'][1:3]
err={}
for kind in ('signed','absolute'):
    t=binary[kind];q=Q(t['exact_pA_ms'])
    err[kind]=[float(Q(t[key])-q) for key in ('direct','regrouped')]
    assert max(map(abs,err[kind]))<=1e-9 and abs(t['gap'])>1e-9
print(json.dumps(dict(rebin_integer_overlap=rows,correct_accepted_inward_bins=selected,
    midpoint_atomic_errors=err,scope='examples only, not a general error bound'),indent=2))
