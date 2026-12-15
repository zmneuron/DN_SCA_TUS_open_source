from util import *
from collections import Counter
checks=[]
for g,s,a in prod(grids,seeds,amps):
    f=full(g,s,a);r=read(f/'run.json')
    for file,dig in r['sources'].items():
        actual=sha(P('live')/file)
        checks.append(dict(grid=g,seed=s,command=a,file=file,expected=dig,actual=actual,ok=dig==actual))
assert all(i['ok'] for i in checks)
write('runtime_checks.csv',checks)
print('runtime',len(checks),len(set(v['file'] for v in checks)))
for g in grids:
    r=read(P(g+'_video_check.json'))
    print(g,[sum(v) for v in r['pixel_denominators']],[sum(v) for v in r['pixel_hits']])
    t=full(g,18041,1.5);df=load(t/'force_window.npz');i0,j0,r0,i1,j1,r1,tgt,err=endpoint(df);print(df[j1]);print('first load drop sample',df[j1:][df[j1:,8]==0][0])
    assert read(full(g,18041,0)/'run.json')['graph_sha256']==read(full(g,18041,1.5)/'run.json')['graph_sha256']
    assert np.array_equal(load(full(g,18041,0)/'body.npz','t_ms'),load(full(g,18041,1.5)/'body.npz','t_ms'))
for path in [B,R,N/'landing_audit',N/'clock_audit',M/'record',M/'review',M/'split_record']:
    j=read(path/'run.json');print(path,j['started_at_utc'],j['completed_at_utc'],'parents',len(j['parents']))
print('readings',len(rows(M/'figures/readings.csv')))
for s in seeds:
    assert read(full('base',s,0)/'run.json')['graph_sha256']==read(full('fine',s,0)/'run.json')['graph_sha256']
assert sha(P('pivot_rigid.json'))==sha(inp/'physiology_v2/trunk_support/frozen.json')
assert sha(P('body_joint.json'))==sha(inp/'model/body_parameters.json')
assert sha(P('rotating_apparatus.json'))==sha(inp/'physiology_v2/adoption_round/rotating_rungs/data/apparatus.json')
