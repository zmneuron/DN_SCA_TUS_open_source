"""Independent paired check, one old and one new synthetic p994 archive only."""
from fractions import Fraction as Q
from pathlib import Path
from hashlib import sha256
import numpy as np
import json,sys
root=Path(__file__).resolve().parent
cycle=root/'pinned/research/full_network_rebuild_20261219/cycle_13'
fp=json.loads((root/'pinned/src/dn_sca_tus/full_network/backend/neural_parameters.json').read_text())
T=Q(1,10**9)
rows={}
for version in ['native_before_01','native_01']:
    p=cycle/version/'p994'
    raw=json.loads((p/'readback.json').read_bytes())
    before=raw['before'];charges=raw['native']
    with np.load(p/'capture.npz',allow_pickle=False) as a:
        x,src,plan,mask,events=(a[k] for k in ['received','source','planned','excluded','events'])
    step=Q(str(before['recording']['dt_ms']))
    assert step==Q(1,10) and len(src)==994 and len(x)==995 and before['pending_ticks']==0
    assert sha256(src.tobytes()).hexdigest()==before['recording']['waveform_sha256']
    assert x.tobytes()==plan.tobytes() and x[1:].tobytes()==(-src).tobytes() and x[0]==0
    assert sha256(x.tobytes()).hexdigest()==before['command_sha256']
    ref=Q(str(fp['populations']['Lat_E_L'][fp['membrane_columns'].index('refractory_ms')]))/step
    assert ref==6 and before['gid']==1582
    ticks=[int(i) for i,gid in events if gid==before['gid']]
    observed=set(i for i,m in enumerate(mask) if m)
    assert ticks==[2] and observed==set(range(ticks[0],ticks[0]+int(ref)))
    signed=Q(0);absolute=Q(0)
    by_group={k:Q(0) for k in charges}
    for k,y in enumerate(x):
        current=Q(float(y))
        signed+=current*step
        absolute+=abs(current)*step
        which='refractory_excluded' if k in observed else 'applied'
        by_group[which+'_inward_pA_ms']+=current*step
        by_group[which+'_absolute_pA_ms']+=abs(current)*step
    errors={k:Q(v)-by_group[k] for k,v in charges.items()}
    errors['raw_signed_sum']=sum(Q(v) for k,v in charges.items() if k.endswith('inward_pA_ms'))-signed
    errors['raw_absolute_sum']=sum(Q(v) for k,v in charges.items() if k.endswith('absolute_pA_ms'))-absolute
    errors['scheduled']=Q(before['scheduled_inward_pA_ms'])-signed
    errors['pending']=Q(before['pending_outward_pA_ms'])
    errors['source_signed']=Q(before['recording']['charge_pA_ms'])+signed
    rows[version]=dict(native=charges,target_ticks=ticks,n_events=int(len(events)),mask_indices=sorted(observed),
        errors_pA_ms={k:float(v) for k,v in errors.items()},exact_group_charges={k:str(v) for k,v in by_group.items()},
        exceeded=[k for k,v in errors.items() if abs(v)>T],checked_arrays={k:sha256(arr.tobytes()).hexdigest() for k,arr in [
            ('received',x),('source',src),('planned',plan),('excluded',mask),('events',events)]})
rows['unchanged_arrays']=rows['native_before_01']['checked_arrays']==rows['native_01']['checked_arrays']
rows['scope']='paired archived p994 only, no new simulation'
print(json.dumps(rows,ensure_ascii=False,allow_nan=False,indent=2,sort_keys=True))
sys.exit(0 if rows['unchanged_arrays'] and not rows['native_01']['exceeded'] else 1)
