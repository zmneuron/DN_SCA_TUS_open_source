"""After A12: re-express 8/2 ms in samples and compare all native confirmations with 49 s events."""
import sys, csv, json, itertools, numpy as np
from pathlib import Path
A=Path(__file__).resolve().parents[2];S=A/'snapshot/spindle_length';N=S/'nominal_target/record'
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
D=Path(sys.argv[1]);sr=rows(D/'event_series.csv')
def key(x):return x['grid'],int(x['seed']),float(x['amplitude_mm'])
master={key(r):r for r in rows(S/'results/batch/trials.csv')}
log=[]
for g,s,a in sorted(master):
    m=master[g,s,a];t0=float(m['td0_t_ms'])
    with np.load(S/m['raw_folder']/'exact_contacts.npz') as z:
        x=z['confirmations']
    recorded=[(int(k),float(t-t0)) for t,k in x[:,:2] if t0<t<=t0+1000]
    for arm in ('native','nominal'):
        q=N/f'{g}_{s}'/f'{arm}_{a:+g}'/'trace.npz'
        data=np.load(q)['values'];step=data[1,0]-data[0,0]
        assert data[0,0]==t0
        compared=[(int(r['rung']),float(r['confirm_ms'])) for r in sr if (r['grid'],int(r['seed']),float(r['cmd']),r['arm'])==(g,s,a,arm)]
        active=False;streak=unloaded=0;last=-1;sequence=[]
        for item in data:
            k=int(item[7])
            if not item[8]:
                unloaded+=1;streak=0
                if unloaded>=1+round(8/step):active=True
            else:
                unloaded=0
                if active:
                    streak=streak+1 if k==last else 1
                    last=k
                    if streak>=1+round(2/step):
                        active=False;sequence.append((k,item[0]-t0))
        assert compared==sequence,(g,s,a,compared,sequence)
        if arm=='native':assert recorded==compared,(g,s,a,recorded,compared)
        log.append(dict(grid=g,seed=s,amplitude=a,arm=arm,confirmations=len(sequence),state_machine_match=True,full_trial_match=True if arm=='native' else 'no_full_run'))
print('Number of branches',len(log),'total confirmations',sum(x['confirmations'] for x in log),'including native 49s-matched',sum(x['confirmations'] for x in log if x['arm']=='native'))
with (D/'check.csv').open('x') as f:
    w=csv.DictWriter(f,fieldnames=list(log[0]));w.writeheader();w.writerows(log)
