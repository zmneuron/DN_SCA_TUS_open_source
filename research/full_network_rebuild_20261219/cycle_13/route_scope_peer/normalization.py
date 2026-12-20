"""Post-hoc algebra on new recipe A only. No code or data from earlier tests."""
import csv, json, pathlib, sys
from decimal import Decimal as D, getcontext
getcontext().prec=55
base=pathlib.Path(sys.argv[1])
dest=pathlib.Path(sys.argv[2])
def read(name):
    with (base/name).open() as f:
        return list(csv.DictReader(f))
a={(r['grid_ms'],target,r['window']):D(r['alpha_right_norm_ms']) for r in read('areas.csv')
   if r['recipe']=='A' for target in r['targets'].split('|')}
targets=read('targets.csv')
n={t['target']:int(t['N']) for t in targets}
ref='Lat_E_L'
rows=[]
for h in ('0.1','0.05','0.025'):
    for t,count in n.items():
        if t==ref: continue
        assert a[h,t,'full']>0 and a[h,t,'tail']>0
        f=a[h,t,'full']*count/(a[h,ref,'full']*n[ref])
        b=a[h,t,'tail']*count/(a[h,ref,'tail']*n[ref])
        s=2/(f+b); low=abs(f-b)/(f+b)
        assert abs(abs(s*f-1)-low)<D('1e-45') and abs(abs(s*b-1)-low)<D('1e-45')
        assert (low<D('1e-45'))==(t=='Lat_I_local_L')
        rows.append(dict(grid_ms=h,ref=ref,target=t,scale_for_group_peak=str(D(n[ref])/count),
             scale_for_full=str(1/f),scale_for_tail=str(1/b),
             tail_relative_error_after_full_match=str(b/f-1),
             full_relative_error_after_tail_match=str(f/b-1),
             residual_lower_bound_relative=str(low),scale_at_bound=str(s)))
with dest.open('x',newline='') as file:
    out=csv.DictWriter(file,fieldnames=list(rows[0]),lineterminator='\n')
    out.writeheader();out.writerows(rows)
for r in rows[:6]:
    print(r['grid_ms'],r['target'],*(f"{D(r[k]):.9g}" for k in list(r)[3:]))
print('rows',len(rows))
