import pandas as pd
x=pd.read_csv('rederived_deltas.csv')
q=x.groupby(['batch','condition']).skew_eq6.agg(negative=lambda v:(v< -1e-9).sum(),near_zero=lambda v:(v.abs()<=1e-9).sum(),positive=lambda v:(v>1e-9).sum())
q.to_csv('signs_at_tolerance.csv')
print(q)
