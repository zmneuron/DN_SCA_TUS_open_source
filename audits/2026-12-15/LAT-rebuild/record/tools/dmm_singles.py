"""Sensitivity to the unobserved number of mice represented by a single recorded unit."""
import numpy as np
import pandas as pd
from pathlib import Path
from fig3_read import extract
from dmm_bounds import certify
import sys
out=Path(sys.argv[1])
out.mkdir(exist_ok=False)
_,s,q=extract('results/public/dmm1/original.jpeg')
df=pd.read_csv('results/synthetic/dmm1/feasibility.csv')
df=df.loc[df.case=='1-5']
rows=[]
for px in (3,4):
    cert={}
    for g,count in [('WT',6),('SCA3',3)]:
        for i in range(count+1):
            cert[g,i]=certify(g,(1,5,i),np.polyval(s,q[g]),-s[0]*px)[0]
    for h in range(7):
        for d in range(4):
            subset=df.loc[(df.WT<=h)&(df.SCA3<=d)&df.opposite]
            lo=cert['WT',h]+cert['SCA3',d]
            assert subset.empty or lo<0
            a={'pixel':px,'WT_max':h,'SCA3_max':d,'lower_bound':lo,
               'state':'positive' if lo>0 else 'either' if len(subset) else 'unknown'}
            for sample in ['tight','wide']:
                tab=subset.loc[subset.scenario==sample]
                a[sample+'_counter']=tab.delta_A.min()
            rows.append(a)
d=pd.DataFrame(rows)
print(d.loc[d.pixel==3].pivot(index='SCA3_max',columns='WT_max',values='state'))
print(d.loc[d.pixel==3].pivot(index='SCA3_max',columns='WT_max',values='lower_bound'))
d.to_csv(out/'singleton_limits.csv',index=False)
